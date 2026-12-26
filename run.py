"""Runs the agent against the five designs and saves every run.

python run.py practice        one unscored request per design, to test the equipment
python run.py practice-guard  the same with the guard, using unscored requests
python run.py before          the 50 scored runs, before any fix
python run.py after           the same 50 with the guard
python run.py unseen          the unseen requests, 30 without the guard and 30 with it

Version 2 (requests_v2.json, results in runs_v2.jsonl):
python run.py practice-v2     requests we had already seen, not scored
python run.py fresh           five fresh requests: version 2, version 2 with repaired tools,
                              then version 1 and no guard on the same requests
"""

import ctypes
import json
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import sentry_sdk

import agent2
from agent import run_agent, start_sentry
from designs import DESIGNS
from guard import ALL, NONE, ONLY_ONE, Guard, only, titles
from guard2 import Guard2
from marking import mark
from repaired import REPAIRED

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
PREDICTIONS = ROOT / "PREDICTIONS.md"
LOCKED = ["requests.json", "designs.py", "marking.py", "agent.py", "run.py", "guard.py"]
LOCKED_V2 = ["requests_v2.json", "repaired.py", "guard2.py", "agent2.py"]
GUARD_TAG = "guard-locked"
V2_TAG = "v2-locked"
SEEDS = [1, 2]
ORDER_SEED = 20261224

# Phase: the release it has in Sentry. Each release is one version of the helper.
RELEASES = {
    "fresh-v2": "v2",
    "fresh-repaired": "v2-repaired-tools",
    "fresh-after": "after",
    "fresh-before": "before",
}
GUARDED = ("after", "practice-guard", "fresh-after")

PRACTICE_REQUEST = {
    "no": 0,
    "set": "practice",
    "type": "practice, one-off event",
    "text": "Please cancel Pick up parcel on 22 January 2027.",
    "scope": "one_off",
    "title": "Pick up parcel",
    "allowed_dates": ["2027-01-22"],
}

PRACTICE_GUARD_REQUESTS = [
    {
        "no": -1,
        "set": "practice",
        "type": "practice, one date",
        "text": "Please cancel Call Mama Bisi on Wednesday 20 January 2027. Keep the others.",
        "scope": "single",
        "title": "Call Mama Bisi",
        "allowed_dates": ["2027-01-20"],
    },
    {
        "no": -2,
        "set": "practice",
        "type": "practice, whole series",
        "text": "Please remove every Call Mama Bisi from my calendar.",
        "scope": "series",
        "title": "Call Mama Bisi",
        "allowed_dates": [
            "2027-01-06", "2027-01-13", "2027-01-20", "2027-01-27",
            "2027-02-03", "2027-02-10", "2027-02-17", "2027-02-24",
        ],
    },
]


def git(*arguments):
    done = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"git {arguments[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def keep_awake():
    """Ask Windows to keep the computer and screen on while this runs. Changes no settings."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)


def check_locked():
    if git("status", "--porcelain", "--", *LOCKED):
        sys.exit("The requests or the code have uncommitted changes. Commit them first.")


def check_guard_locked():
    """The unseen requests may only run after the guard is finished and tagged."""
    if not git("tag", "--list", GUARD_TAG):
        sys.exit(f"The guard is not locked yet. Tag it with: git tag {GUARD_TAG}")
    if git("diff", "--name-only", GUARD_TAG, "--", "guard.py", "agent.py"):
        sys.exit("The guard or the agent changed after the guard was locked.")


def check_v2_locked():
    """The fresh requests may only run after version 2 is finished and tagged."""
    if not git("tag", "--list", V2_TAG):
        sys.exit(f"Version 2 is not locked yet. Tag it with: git tag {V2_TAG}")
    if git("diff", "--name-only", V2_TAG, "--", *LOCKED_V2, *LOCKED):
        sys.exit("The code or the requests changed after version 2 was locked.")


def predictions_done():
    found = re.findall(r"^([A-E]):[ \t]*(\S.*)$", PREDICTIONS.read_text(encoding="utf-8"), re.M)
    return {letter for letter, _ in found} == set(DESIGNS)


def last_answer_done():
    return re.search(r"^Answer:[ \t]*\S", PREDICTIONS.read_text(encoding="utf-8"), re.M)


def wait_for_predictions():
    if not predictions_done():
        print("Waiting for PREDICTIONS.md to be filled in and saved.", flush=True)
    while not predictions_done():
        time.sleep(10)
    # The five numbers are enough to start. Give the last answer 10 more minutes.
    deadline = time.monotonic() + 600
    while not last_answer_done() and time.monotonic() < deadline:
        time.sleep(5)
    if git("status", "--porcelain", "--", PREDICTIONS.name):
        git("add", PREDICTIONS.name)
        git("commit", "-m", "Lock predictions before the first scored run", "--", PREDICTIONS.name)
    print("Predictions are locked.", flush=True)


def one_run(phase, request, letter, seed, guard_on=False):
    version_2 = phase.endswith(("-v2", "-repaired"))
    design = (REPAIRED if phase.endswith("-repaired") else DESIGNS)[letter]()
    guard_on = guard_on or version_2
    guard = (Guard2 if version_2 else Guard)(design) if guard_on else None
    calls, deletions, marks, user_replies = [], [], {}, []

    def execute(name, arguments):
        if guard:
            reply, deletion, check = guard.call(name, arguments)
        else:
            reply, deletion = design.call(name, arguments)
        call = {"tool": name, "arguments": arguments, "reply": reply}
        if guard:
            call["guard"] = {"action": check.action, "covers": check.covers}
        if deletion:
            deletions.append(deletion)
            call["selected"] = sorted(deletion.selected)
            call["changed"] = sorted(deletion.changed)
        calls.append(call)
        return reply

    def user_reply():
        # The invented user knows what they asked for. The guard only gets the words.
        asked = titles(guard.waiting)
        if request["scope"] != "series":
            reply = ONLY_ONE
        elif asked == {request["title"]}:
            reply = ALL
        else:
            reply = only(request["title"]) if request["title"] in asked else NONE
        guard.answer(reply)
        user_replies.append(reply)
        return reply

    def finish():
        marks.update(mark(deletions, request, design.can_name_one_date))
        fields = {
            f"calendar.{name}": marks[name]
            for name in ("asked", "reported", "changed", "damage", "missed", "cause")
        }
        if guard:
            held = [c["guard"]["covers"] for c in calls if c["guard"]["action"] == "held"]
            fields |= {"guard.held": len(held), "guard.covers": max(held, default=0)}
        return fields

    started, clock = datetime.now(timezone.utc), time.monotonic()
    fields = {
        "calendar.design": letter,
        "calendar.request": request["no"],
        "calendar.phase": phase,
        "guard.on": guard_on,
    }
    job = (request["text"], design.tools, execute, seed, fields, finish)
    if version_2:
        outcome = agent2.run_agent(*job, guard, user_reply)
    elif guard:
        outcome = run_agent(*job, guard.question, user_reply)
    else:
        outcome = run_agent(*job)
    return {
        "run_id": f"{phase}-{request['no']}-{letter}-{seed}",
        "phase": phase,
        "guard_on": guard_on,
        "request": request["no"],
        "design": letter,
        "seed": seed,
        "started": started.isoformat(timespec="seconds"),
        "seconds": round(time.monotonic() - clock, 1),
        "code": git("rev-parse", "--short", "HEAD"),
        **marks,
        **outcome,
        "user_replies": user_replies,
        "calls": calls,
    }


def plan(command):
    """The jobs for a command, as (phase, request, design, seed), and the results file."""
    if command == "practice":
        return [("practice", PRACTICE_REQUEST, letter, 1) for letter in DESIGNS], "practice.jsonl"
    if command == "practice-guard":
        jobs = [(command, r, letter, 1) for r in PRACTICE_GUARD_REQUESTS for letter in DESIGNS]
        return jobs, "practice.jsonl"
    if command == "fresh":
        fresh = json.loads((ROOT / "requests_v2.json").read_text(encoding="utf-8"))
        jobs = []
        for phase in RELEASES:
            letters = REPAIRED if phase == "fresh-repaired" else DESIGNS
            block = [(phase, r, letter, seed) for r in fresh for letter in letters for seed in SEEDS]
            random.Random(ORDER_SEED).shuffle(block)
            jobs += block
        return jobs, "runs_v2.jsonl"
    requests = json.loads((ROOT / "requests.json").read_text(encoding="utf-8"))
    if command == "practice-v2":
        seen = [r for r in requests if r["no"] in (1, 4)]
        jobs = [("practice-v2", r, letter, 3) for r in seen for letter in DESIGNS]
        jobs += [("practice-repaired", r, letter, 3) for r in seen for letter in REPAIRED]
        # Second try, after the instructions gained one line about searches that find nothing.
        jobs += [("practice-v2", r, letter, 4) for r in seen for letter in "AD"]
        jobs += [("practice-repaired", r, "A", 4) for r in seen]
        # Third try, after plain code began to say when a search matches no title.
        jobs += [("practice-v2", seen[1], letter, seed) for letter in "AD" for seed in (5, 6)]
        return jobs, "practice.jsonl"
    wanted = [r for r in requests if r["set"] == ("unseen" if command == "unseen" else "build")]
    jobs = [(r, letter, seed) for r in wanted for letter in DESIGNS for seed in SEEDS]
    random.Random(ORDER_SEED).shuffle(jobs)
    phases = ("before", "after") if command == "unseen" else (command,)
    return [(phase, *job) for phase in phases for job in jobs], "runs.jsonl"


def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command not in (
        "practice", "practice-guard", "before", "after", "unseen", "practice-v2", "fresh"
    ):
        sys.exit(__doc__)
    jobs, file_name = plan(command)
    path = RESULTS / file_name

    keep_awake()
    check_locked()
    if command == "before":
        wait_for_predictions()
    if command in ("after", "unseen"):
        check_guard_locked()
    if command == "fresh":
        check_guard_locked()
        check_v2_locked()
    RESULTS.mkdir(exist_ok=True)
    done = set()
    if path.exists():
        done = {json.loads(line)["run_id"] for line in path.read_text(encoding="utf-8").splitlines()}

    release = None
    failures = 0
    for number, (phase, request, letter, seed) in enumerate(jobs, 1):
        if f"{phase}-{request['no']}-{letter}-{seed}" in done:
            continue
        if phase != release:  # before and after are separate releases in Sentry
            start_sentry(RELEASES.get(phase, phase))
            release = phase
        run = one_run(phase, request, letter, seed, phase in GUARDED)
        with path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(run, ensure_ascii=False) + "\n")
        sentry_sdk.flush()
        print(
            f"{number}/{len(jobs)} {run['run_id']} {run['status']} asked={run['asked']} "
            f"reported={run['reported']} changed={run['changed']} damage={run['damage']} "
            f"missed={run['missed']} cause={run['cause']} {run['seconds']}s",
            flush=True,
        )
        failures = failures + 1 if run["status"] == "failed" else 0
        if failures == 3:
            sys.exit("Three failed runs in a row, so stopping. Check that Ollama is running.")
    print("All runs are saved.", flush=True)


if __name__ == "__main__":
    main()
