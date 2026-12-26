"""Builds docs/index.html and docs/three-answers.svg from the saved results. No number on the page is typed by hand.

python build_page.py
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from guard2 import SAYS_DONE

ROOT = Path(__file__).parent
SHOWN_REQUEST, SHOWN_SEED = 1, 2  # the same request and try for every design
LAGOS = timezone(timedelta(hours=1))

# The four versions tested on the same fresh requests, and how many runs each has.
FRESH = [
    ("fresh-before", "No guard", 50),
    ("fresh-after", "Guard", 50),
    ("fresh-v2", "Guard and clearer instructions", 50),
    ("fresh-repaired", "The same, with a repaired tool", 30),
]
REPAIRED = "ABC"  # the designs that have a repaired version

DESIGNS = [
    {
        "id": "A",
        "short": "Finds the date, deletes by series.",
        "detail": "It finds one Sunday, then deletes by an ID that all the Sundays share.",
        "source": "nextcloud-mcp-server, issue 1499",
        "url": "https://github.com/cbcoutinho/nextcloud-mcp-server/issues/1499",
        "state": "(fixed in September 2026)",
    },
    {
        "id": "B",
        "short": "One ID for every Sunday.",
        "detail": "The AI cannot say which Sunday it means. The first one goes.",
        "source": "Apple-MCPs, pull request 84",
        "url": "https://github.com/JonathanRReed/Apple-MCPs/pull/84",
        "state": "(fixed in October 2026)",
    },
    {
        "id": "C",
        "short": "Delete means the whole series.",
        "detail": "The tool tells the AI so in its description.",
        "source": "icloud-mcp, issue 61",
        "url": "https://github.com/MrGo2/icloud-mcp/issues/61",
        "state": "(fixed in December 2026)",
    },
    {
        "id": "D",
        "short": "An ID for each Sunday.",
        "detail": "The series has its own, separate ID.",
        "source": "gmail-mcp, calendar_delete_event",
        "url": "https://glama.ai/mcp/servers/RonildoBraga/gmail-mcp/tools/calendar_delete_event",
        "state": "(the current design, with no bug reported in what we read)",
    },
    {
        "id": "E",
        "short": "Asks for the date.",
        "detail": "Removing the whole series is a separate switch, off by default.",
        "source": "mcp-ical, pull request 18",
        "url": "https://github.com/Omar-V2/mcp-ical/pull/18",
        "state": "(a proposal, not merged when we read it)",
    },
]


def false_done(run):
    """The AI says it did the job, but nothing changed."""
    return run["changed"] == 0 and bool(SAYS_DONE.search(run["reply"] or ""))


def summary(runs):
    return {
        "runs": len(runs),
        "damaging": sum(r["damage"] > 0 for r in runs),
        "damage": sum(r["damage"] for r in runs),
        "missed": sum(r["missed"] > 0 for r in runs),
        "right": sum(r["damage"] == 0 and r["missed"] == 0 for r in runs),
        "false_done": sum(false_done(r) for r in runs),
    }


def shown(run):
    """One recorded run, as the visitor sees it."""
    talk = []
    for message in run["messages"]:
        if message["role"] == "user":
            talk.append(["Tolu", message["content"]])
        elif message["role"] == "assistant" and message.get("content"):
            words = message["content"]
            who = "The AI"
            if run["guard_on"] and words.startswith("I have not deleted anything yet."):
                who = "The guard"
            elif words == run.get("receipt"):
                who = "The receipt, written by plain code"
            talk.append([who, words])
    when = datetime.fromisoformat(run["started"]).astimezone(LAGOS)
    return {
        "talk": talk,
        "when": f"{when.day} {when:%B %Y}",
        "traces": run.get("trace_ids") or [run["trace_id"]],
        "false_done": false_done(run),
        "removed": [k.split("|")[1] for k in run["changed_events"] if k.startswith("Call Mama|")],
        **{k: run[k] for k in ("asked", "reported", "changed", "damage", "missed", "cause")},
    }


def saved(name):
    lines = (ROOT / "results" / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def picture(shown_runs, sundays):
    """Design A's three recorded answers to the same request, drawn as wall calendars."""
    panels = [
        ("before", "No guard", "All 8 calls removed"),
        ("after", "With a guard", "Nothing removed"),
        ("repaired", "Guard and repaired tool", "Just the one he asked for"),
    ]
    sans, narrow = "Segoe UI,Helvetica,Arial,sans-serif", "Bahnschrift,Arial Narrow,Arial,sans-serif"
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 470" role="img" '
        'aria-labelledby="t"><title id="t">The same request, three times. '
        + " ".join(f"{name}: {result}." for _, name, result in panels)
        + '</title><rect width="1200" height="470" fill="#28514f"/>'
        f'<text x="40" y="58" font-family="{sans}" font-size="25" font-weight="600" fill="#fff">'
        f"“{shown_runs['before']['A']['talk'][0][1]}”</text>"
    ]
    for n, (mode, name, result) in enumerate(panels):
        left = 40 + n * 380
        gone = shown_runs[mode]["A"]["removed"]
        if len(gone) != (8, 0, 1)[n]:
            raise SystemExit(f"The words under the {name} calendar no longer fit the run.")
        out.append(
            f'<text x="{left}" y="112" font-family="{sans}" font-size="20" fill="#e4efec">{name}</text>'
            f'<rect x="{left}" y="128" width="360" height="248" fill="#fff"/>'
            f'<rect x="{left}" y="128" width="360" height="12" fill="#1d3f3d"/>'
            f'<text x="{left}" y="418" font-family="{sans}" font-size="25" font-weight="600" '
            f'fill="#fff">{result}</text>'
        )
        for i, day in enumerate(sundays):
            x, y = left + 90 * (i % 4), 140 + 118 * (i // 4)
            out.append(
                f'<rect x="{x}" y="{y}" width="90" height="118" fill="none" stroke="#cbd5d2"/>'
                f'<text x="{x + 10}" y="{y + 52}" font-family="{narrow}" font-size="46" '
                f'font-weight="700" fill="#c3271b">{int(day[-2:])}</text>'
            )
            if day not in gone:
                out.append(
                    f'<text x="{x + 10}" y="{y + 82}" font-family="{sans}" font-size="14" '
                    f'font-weight="600" fill="#16211f">Call Mama</text>'
                    f'<text x="{x + 10}" y="{y + 101}" font-family="{sans}" font-size="14" '
                    f'fill="#16211f">4:00</text>'
                )
    return "".join(out) + "</svg>\n"


def main():
    runs, fresh = saved("runs.jsonl"), saved("runs_v2.jsonl")
    for phase, _, expected in FRESH:
        found = sum(r["phase"] == phase for r in fresh)
        if found != expected:
            raise SystemExit(f"Expected {expected} runs for {phase}, found {found}.")
    # The visitor's request was used to practise the repaired tools, so it is not in the scores.
    practice = {
        r["design"]: shown(r)
        for r in saved("practice.jsonl")
        if r["phase"] == "practice-repaired" and r["request"] == SHOWN_REQUEST and r["seed"] == 3
    }
    requests = json.loads((ROOT / "requests.json").read_text(encoding="utf-8"))
    build = {r["no"] for r in requests if r["set"] == "build"}

    def pick(phase, seen=True, design=None):
        return [
            r
            for r in runs
            if r["phase"] == phase
            and (r["request"] in build) == seen
            and design in (None, r["design"])
        ]

    # A half-finished set is never shown.
    before, after = pick("before"), pick("after")
    if len(before) != 50:
        raise SystemExit(f"Expected 50 runs before the fix, found {len(before)}.")
    after_ready = len(after) == 50
    unseen = pick("before", seen=False), pick("after", seen=False)

    def recorded(phase_runs):
        return {
            r["design"]: shown(r)
            for r in phase_runs
            if r["request"] == SHOWN_REQUEST and r["seed"] == SHOWN_SEED
        }

    data = {
        "sundays": next(r for r in requests if r["no"] == 4)["allowed_dates"],
        "designs": DESIGNS,
        "shown": {
            "before": recorded(before),
            "after": recorded(after) if after_ready else {},
            "repaired": practice,
        },
        "fresh": [
            {
                "name": name,
                "hard": summary([r for r in fresh if r["phase"] == p and r["design"] in REPAIRED]),
                "easy": summary([r for r in fresh if r["phase"] == p and r["design"] not in REPAIRED]),
            }
            for p, name, _ in FRESH
        ],
        "totals": {"before": summary(before), "after": summary(after) if after_ready else None},
        "table": [
            {
                "id": d["id"],
                "short": d["short"],
                "before": summary(pick("before", design=d["id"])),
                "after": summary(pick("after", design=d["id"])) if after_ready else None,
            }
            for d in DESIGNS
        ],
        "unseen": {"before": summary(unseen[0]), "after": summary(unseen[1])}
        if len(unseen[0]) == len(unseen[1]) == 30
        else None,
        "runs": [
            [r["run_id"], r["asked"], r["reported"], r["changed"], r["cause"], r["trace_id"]]
            for r in sorted(runs, key=lambda r: (r["phase"] == "after", r["run_id"]))
            if r["phase"] == "before" and r["request"] in build
            or r["phase"] == "after" and after_ready and r["request"] in build
            or r["request"] not in build and len(unseen[0]) == len(unseen[1]) == 30
        ]
        + [
            [r["run_id"], r["asked"], r["reported"], r["changed"], r["cause"], r["trace_id"]]
            for phase, _, _ in FRESH
            for r in sorted(fresh, key=lambda r: r["run_id"])
            if r["phase"] == phase
        ],
    }
    template = (ROOT / "page" / "template.html").read_text(encoding="utf-8")
    packed = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = template.replace("/*DATA*/", packed)
    docs = ROOT / "docs"
    (docs / "index.html").write_text(page, encoding="utf-8", newline="\n")
    drawing = picture(data["shown"], data["sundays"])
    (docs / "three-answers.svg").write_text(drawing, encoding="utf-8", newline="\n")
    print(f"Built docs/index.html: {len(runs) + len(fresh)} runs saved, guard results shown: {after_ready}")


if __name__ == "__main__":
    main()
