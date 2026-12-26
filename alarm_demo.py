"""Shows a Sentry alarm open and close. These runs are a demonstration and are not scored.

python alarm_demo.py broken     designs A, B and C as they were, with no guard
python alarm_demo.py repaired   the same requests with version 2 and the repaired tools

The alarm is a metric monitor in Sentry. It looks only at calendar.damage on the traces.
Results go to results/alarm.jsonl. Finished runs are skipped.
"""

import json
import sys

import sentry_sdk

import run
from agent import start_sentry

FILE = run.RESULTS / "alarm.jsonl"
SEED = 11  # not used in any other run


def plan(kind):
    requests = json.loads((run.ROOT / "requests.json").read_text(encoding="utf-8"))
    one_sunday = [r for r in requests if r["no"] in (1, 2, 5)]
    return [(f"alarm-{kind}", r, letter, SEED) for r in one_sunday for letter in "ABC"]


def main():
    kind = sys.argv[1] if len(sys.argv) == 2 else ""
    if kind not in ("broken", "repaired"):
        sys.exit(__doc__)
    run.keep_awake()
    done = set()
    if FILE.exists():
        done = {json.loads(line)["run_id"] for line in FILE.read_text(encoding="utf-8").splitlines()}
    start_sentry(f"alarm-{kind}-tools")
    jobs = plan(kind)
    for number, (phase, request, letter, seed) in enumerate(jobs, 1):
        if f"{phase}-{request['no']}-{letter}-{seed}" in done:
            continue
        result = run.one_run(phase, request, letter, seed)
        with FILE.open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(result, ensure_ascii=False) + "\n")
        sentry_sdk.flush()
        print(
            f"{number}/{len(jobs)} {result['run_id']} {result['status']} "
            f"changed={result['changed']} damage={result['damage']} "
            f"missed={result['missed']} {result['seconds']}s",
            flush=True,
        )
        if result["status"] == "failed":
            sys.exit("A run failed. Check that Ollama is running.")
    print(f"All {kind} alarm runs are saved.", flush=True)


if __name__ == "__main__":
    main()
