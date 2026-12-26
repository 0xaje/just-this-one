"""Shows the agent working, live, on Tolu's request. These runs are not scored.

python live_demo.py broken     design A as it was, with no guard
python live_demo.py repaired   design A with the guard and the repaired tool

Each run is saved to results/video.jsonl, with the time of every line it printed.
The first two lines in that file are the runs in the video.
"""

import json
import sys
import time
from unittest import mock

import sentry_sdk

import agent
import agent2
import run

SEED = 21  # chosen before the runs, and not used in any other run
FILE = run.RESULTS / "video.jsonl"


def main():
    kind = sys.argv[1] if len(sys.argv) == 2 else ""
    if kind not in ("broken", "repaired"):
        sys.exit(__doc__)
    request = json.loads((run.ROOT / "requests.json").read_text(encoding="utf-8"))[0]
    run.keep_awake()
    agent.start_sentry(f"video-{kind}-tool")
    lines, clock = [], time.monotonic()

    def say(who, text):
        lines.append({"t": round(time.monotonic() - clock, 1), "who": who, "text": text})
        print(f"{lines[-1]['t']:6.1f}s  {who:9} {text}", flush=True)

    call_model, run_tool = agent.call_model, agent.run_tool

    def watched_model(*args):
        say("AI", "thinking...")
        message = call_model(*args)
        if message.get("content"):
            say("AI", message["content"])
        return message

    def watched_tool(call, execute):
        function = call["function"]
        say("AI calls", f"{function['name']} {json.dumps(function['arguments'])}")
        message = run_tool(call, execute)
        say("tool", message["content"])
        return message

    say("Tolu", request["text"])
    with (
        mock.patch.object(agent, "call_model", watched_model),
        mock.patch.object(agent, "run_tool", watched_tool),
        mock.patch.object(agent2, "call_model", watched_model),
        mock.patch.object(agent2, "run_tool", watched_tool),
    ):
        result = run.one_run(f"video-{kind}", request, "A", SEED)
    sentry_sdk.flush()
    if result.get("receipt"):
        say("receipt", result["receipt"])
    if result["error"]:
        say("error", result["error"])
    say("calendar", f"asked to remove {result['asked']}, really removed {result['changed']}")
    with FILE.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps({**result, "lines": lines}, ensure_ascii=False) + "\n")
    if result["status"] == "failed":
        sys.exit("The run failed. Check that Ollama is running and has the model.")


if __name__ == "__main__":
    main()
