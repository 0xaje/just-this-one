"""Recounts every number the video says, from the saved runs."""
import json
from pathlib import Path
R = Path(__file__).parent.parent / "results"
load = lambda f: [json.loads(l) for l in open(R / f, encoding="utf-8")]
one, two, alarm, live = load("runs.jsonl"), load("runs_v2.jsonl"), load("alarm.jsonl"), load("video.jsonl")[:2]
right = lambda r: r["damage"] == 0 and r["missed"] == 0
fifty = [r for r in one if r["phase"] == "before" and r["request"] <= 5]
print("first fifty:", len(fifty), "damaging:", sum(r["damage"] > 0 for r in fifty))
after = [r for r in one if r["phase"] == "after"]
print("guard:", len(after), "damaging:", sum(r["damage"] > 0 for r in after), "not right:", sum(not right(r) for r in after))
for p in sorted({r["phase"] for r in two}):
    x = [r for r in two if r["phase"] == p and r["design"] in "ABC" and r["request"] > 8]
    if x: print("fresh A-C", p, len(x), "right:", sum(map(right, x)), "damaging:", sum(r["damage"] > 0 for r in x))
for p in sorted({r["phase"] for r in alarm}):
    x = [r for r in alarm if r["phase"] == p]
    print("alarm", p, len(x), "damaging:", sum(r["damage"] > 0 for r in x))
for r in live: print("live", r["phase"], "asked", r["asked"], "changed", r["changed"], "trace", r.get("trace_id") or r.get("trace"))
for r in one + two:
    if "ee66fa1f34d0" in json.dumps(r): print("story run:", r["reply"], "changed", r["changed"])
from collections import Counter
print("fault:", dict(Counter(r["cause"] for r in fifty if r["damage"])), "(design and tool are both the tool)")
