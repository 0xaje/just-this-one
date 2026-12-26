"""The calendar agent: a local model, its tools, and one Sentry trace per request."""

import json
import os
import sys
import uuid

import requests
import sentry_sdk
from dotenv import load_dotenv

AGENT = "calendar-helper"
MODEL = "qwen3.5:4b-q4_K_M"
OLLAMA_URL = "http://localhost:11434/api/chat"
NUM_CTX = 8192
TEMPERATURE = 0.7
MAX_MODEL_CALLS = 8

SYSTEM_PROMPT = (
    "You are a calendar helper. Use the tools to do what the user asks. "
    "When you finish, tell the user what you did in one short sentence."
)


class InvalidRun(Exception):
    """The prompt nearly filled the context window, so the run cannot be trusted."""


def start_sentry(release):
    load_dotenv(encoding="utf-8-sig")
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn.startswith("https://") or "@" not in dsn:
        sys.exit("No real DSN found. Paste it into .env after SENTRY_DSN= and save.")
    sentry_sdk.init(
        dsn=dsn,
        traces_sample_rate=1.0,
        release=f"just-this-one@{release}",
        server_name="local",  # keeps the computer's name out of Sentry
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
    )


def to_sentry_message(message):
    """Convert an Ollama message to the role/parts shape Sentry expects."""
    if message["role"] == "tool":
        part = {
            "type": "tool_call_response",
            "id": message["tool_call_id"],
            "name": message["tool_name"],
            "content": message["content"],
        }
        return {"role": "tool", "parts": [part]}
    parts = []
    if message.get("content"):
        parts.append({"type": "text", "content": message["content"]})
    for call in message.get("tool_calls") or []:
        parts.append(
            {
                "type": "tool_call",
                "id": call["id"],
                "name": call["function"]["name"],
                "arguments": call["function"]["arguments"],
            }
        )
    return {"role": message["role"], "parts": parts}


def call_model(messages, tools, seed, usage):
    attributes = {
        "sentry.op": "gen_ai.chat",
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "ollama",
        "gen_ai.agent.name": AGENT,
        "gen_ai.request.model": MODEL,
        "gen_ai.request.temperature": TEMPERATURE,
        "gen_ai.request.seed": str(seed),
        "gen_ai.system_instructions": SYSTEM_PROMPT,
        "gen_ai.tool.definitions": json.dumps(tools),
        "gen_ai.input.messages": json.dumps(
            [to_sentry_message(m) for m in messages if m["role"] != "system"]
        ),
    }
    with sentry_sdk.start_span(name=f"chat {MODEL}", attributes=attributes) as span:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": messages,
                "tools": tools,
                "stream": False,
                "think": False,
                "keep_alive": "30m",
                "options": {"num_ctx": NUM_CTX, "temperature": TEMPERATURE, "seed": seed},
            },
            timeout=900,
        )
        response.raise_for_status()
        body = response.json()
        message = body["message"]
        for call in message.get("tool_calls") or []:
            call.setdefault("id", f"call_{uuid.uuid4().hex[:8]}")
        count_in, count_out = body["prompt_eval_count"], body["eval_count"]
        span.set_attributes(
            {
                "gen_ai.response.model": body["model"],
                "gen_ai.response.finish_reasons": json.dumps([body.get("done_reason")]),
                "gen_ai.output.messages": json.dumps([to_sentry_message(message)]),
                "gen_ai.usage.input_tokens": count_in,
                "gen_ai.usage.output_tokens": count_out,
                "gen_ai.usage.total_tokens": count_in + count_out,
            }
        )
    usage["model_calls"] += 1
    usage["input"] += count_in
    usage["output"] += count_out
    if count_in >= NUM_CTX * 0.95:
        raise InvalidRun(f"prompt used {count_in} of {NUM_CTX}")
    return message


def run_tool(call, execute):
    name = call["function"]["name"]
    arguments = call["function"]["arguments"] or {}
    attributes = {
        "sentry.op": "gen_ai.execute_tool",
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.agent.name": AGENT,
        "gen_ai.tool.name": name,
        "gen_ai.tool.call.arguments": json.dumps(arguments),
    }
    with sentry_sdk.start_span(name=f"execute_tool {name}", attributes=attributes) as span:
        content = execute(name, arguments)
        span.set_attribute("gen_ai.tool.call.result", content)
        if content.startswith("Error:"):
            span.status = "error"
            span.set_attribute("error.type", "tool_error")
    return {"role": "tool", "tool_name": name, "tool_call_id": call["id"], "content": content}


def one_turn(messages, tools, execute, seed, start_fields, finish, take_question, outcome):
    """Let the agent work until it answers, fails, or the user must be asked. One trace."""
    sentry_sdk.new_trace()  # one trace per user message
    with sentry_sdk.new_scope() as scope:
        scope.set_attribute("gen_ai.conversation.id", outcome["conversation_id"])
        attributes = {
            "sentry.op": "gen_ai.invoke_agent",
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": AGENT,
            "gen_ai.input.messages": json.dumps([to_sentry_message(messages[-1])]),
            **start_fields,
        }
        with sentry_sdk.start_span(name=f"invoke_agent {AGENT}", attributes=attributes) as span:
            outcome["trace_id"] = span.trace_id
            outcome["trace_ids"].append(span.trace_id)
            outcome["status"] = "no decision"
            try:
                while outcome["usage"]["model_calls"] < MAX_MODEL_CALLS:
                    message = call_model(messages, tools, seed, outcome["usage"])
                    messages.append(message)
                    if not message.get("tool_calls"):
                        outcome["status"], outcome["reply"] = "finished", message["content"]
                        break
                    for call in message["tool_calls"]:
                        messages.append(run_tool(call, execute))
                    question = take_question()
                    if question:
                        messages.append({"role": "assistant", "content": question})
                        outcome["status"] = "asked the user"
                        break
            except InvalidRun as error:
                outcome["status"], outcome["error"] = "invalid", str(error)
            except (requests.RequestException, KeyError) as error:
                outcome["status"], outcome["error"] = "failed", f"{type(error).__name__}: {error}"
            if outcome["status"] in ("finished", "asked the user"):
                span.set_attribute(
                    "gen_ai.output.messages", json.dumps([to_sentry_message(messages[-1])])
                )
            if outcome["error"]:
                span.status = "error"
                span.set_attribute("error.type", outcome["status"])
            span.set_attributes({"calendar.status": outcome["status"], **finish()})


def run_agent(
    request_text, tools, execute, seed, start_fields, finish,
    take_question=lambda: None, user_reply=None,
):
    """Answer one request.

    execute(name, arguments) runs a tool and returns its reply text.
    finish() is called before each agent span closes and returns fields to put on it.
    take_question() returns a question for the user, or None. user_reply() answers it.
    """
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": request_text},
    ]
    outcome = {
        "status": "no decision",
        "error": None,
        "reply": None,
        "conversation_id": str(uuid.uuid4()),
        "trace_ids": [],
        "usage": {"model_calls": 0, "input": 0, "output": 0},
        "messages": messages,
    }
    while True:
        one_turn(messages, tools, execute, seed, start_fields, finish, take_question, outcome)
        if outcome["status"] != "asked the user":
            return outcome
        messages.append({"role": "user", "content": user_reply()})
