# Just This One

![The same request, asked three times. With no guard, all 8 calls were removed. With a guard, nothing was removed. With a guard and a repaired tool, only the call on 17 January was removed.](docs/three-answers.svg)

Tolu calls Mama every Sunday at 4. One Sunday he will be travelling, so he asks his AI to cancel **just that one call**. The AI says it is done, and that all the other Sundays are safe.

They are all gone.

**[Watch the video](https://youtu.be/gs84UDOxbTI)** (2:29): the story, the traces and two real runs.

**[Try it yourself](https://0xaje.github.io/just-this-one/)**: pick a calendar tool, skip one Sunday, and walk through the weeks that follow. No login, nothing to install.

*Tolu and Mama are invented. The bug is real, and every AI answer is a recorded run. In the picture, the third calendar is a practice run. An entry for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

## What happened

| | |
| --- | --- |
| Tolu asked to remove | **1** call |
| The tool reported | **1** removed |
| The calendar lost | **8** |
| The AI said | *"All other Sunday calls remain in your calendar."* |

No error. No red line. The first sign would be a Sunday when the phone does not ring.

So who was at fault: the AI, the tool, or the way the tool was designed? This project answers that, one trace at a time.

## Why Sentry matters here

The AI's answer was wrong. The tool's reply was wrong too. Reading the chat would never have shown it. **Only the trace holds all three: what the AI asked for, what the tool said, and what really changed.**

![Three parts of one Sentry trace. The AI asked for 17 January only. The tool answered deleted_count 1. The calendar fields show changed 8, damage 7, cause tool](docs/screenshots/9-who-was-at-fault.png)

Here is what each part of Sentry did in this project:

| Sentry feature | What it showed |
| --- | --- |
| **Traces** | The AI named only 17 January. The tool removed all eight. So it was the tool, not the AI |
| **Custom fields on the agent span** | One search, `calendar.damage` above 0, finds [every run that hurt the calendar](docs/screenshots/3-search-for-damage.jpg) |
| **Releases** | Each version of the helper is a release, so one table says which fix worked |
| **Issues** | [A warning](docs/screenshots/7-false-done-warning.jpg) each time the AI says "done" and nothing was removed. It needs no answer key, so a real app could use it |
| **Monitors** | An alarm on `calendar.damage` opened an issue while the broken tools ran, and closed it by itself after the repaired tools took over |
| **Conversations** | When the guard asks Tolu a question, his answer starts a new trace. [Sentry keeps both together](docs/screenshots/2-same-request-with-guard.jpg) |
| **Token counts** | [One run](docs/screenshots/5-repeated-delete.jpg) tried the same blocked delete again and again: 6,885 tokens in, and no answer |

A normal trace knows what the agent *did*. It does not know what happened to the *calendar*. So plain code compares the calendar before and after, and writes the answer on the span:

```text
invoke_agent calendar-helper          one user message = one trace
│    calendar.asked      1            what Tolu asked to remove
│    calendar.reported   1            what the tool said
│    calendar.changed    8            what really left the calendar
│    calendar.damage     7            what nobody asked to remove
│    calendar.cause      tool         ai, tool or design
├─ chat qwen3.5:4b                    messages and tokens
├─ execute_tool bulk_delete_events    arguments and result
└─ chat qwen3.5:4b                    "All other Sunday calls remain..."
```

## What fixed it

I tried three things. Every version ran on the same fresh requests, with the code locked first. These are the three broken tool designs, 30 runs for each version:

| Version | Runs with damage | Done exactly right |
| --- | ---: | ---: |
| No guard | 15 | 11 |
| Guard: count first, then ask | 0 | 9 |
| Guard and clearer instructions | 0 | 7 |
| **The same, with a repaired tool** | **0** | **23** |

- **The guard** stopped all the harm, but most jobs were not finished.
- **Telling the AI more** did not help.
- **Repairing the tool** took it from 7 to 23 out of 30, with the same AI.

> A guard can stop the harm. A better tool lets the AI finish the job.

Sentry counts the same 23, 11, 9 and 7, grouped by release:

![A Sentry table grouped by release: v2-repaired-tools 23, before 11, after 9, v2 7](docs/screenshots/6-exactly-right-by-version.jpg)

## The alarm that opens and closes by itself

A Sentry monitor watches the average of `calendar.damage` over 10 minutes. Above 0, it opens an issue. I wrote the rule down before the test, then ran 18 extra runs that are not in the scores:

| Runs | Damage | Exactly right | Sentry |
| --- | ---: | ---: | --- |
| 9 with the broken tools, no guard | 9 | 0 | Opened an issue about 8 minutes after the first damage |
| 9 with the guard and repaired tools | 0 | 8 | Closed it by itself, 17 minutes after it opened |

![The Sentry issue "Calls are vanishing from the calendar", marked Resolved and Back to baseline](docs/screenshots/8-alarm-back-to-baseline.jpg)

Later, the broken run I recorded for the video opened the same issue again, and it closed again by itself.

The alarm must know what the user asked for. A test knows that. A live app often does not, so there the "said done, nothing removed" warning is the better start.

## Check the numbers yourself

You need only Python for this. No AI, no Sentry account, no packages, no internet:

```bash
python check_results.py
```

It takes every tool call the AI made, runs it again on a fresh calendar with the same tool and guard, and marks the result again. It does this for all 340 scored runs in about a second:

```text
Replayed 340 runs without the AI. Different from the saved result: 0
Replayed 18 alarm runs (not scored) without the AI. Different from the saved result: 0
Replayed 2 video runs (not scored) without the AI. Different from the saved result: 0
```

All runs are in [`results/`](results), including every failure. Each one keeps its Sentry trace ID.

## The five tools

Each design is rebuilt from a public project. I rebuilt how the tools behave and did not run their software. They are volunteer projects. A, B and C found and fixed their problem in the open, and that is why others can learn from them. D had no bug reported, and E is a proposal. Details and links are in [SOURCES.md](SOURCES.md).

| Design | How it deletes one Sunday | What happened to Tolu's calls on the page |
| --- | --- | --- |
| A | Finds the date, then deletes by an ID the whole series shares | All 8 go, and it reports 1 |
| B | Has one ID for every Sunday | The first Sunday goes, not the one he meant |
| C | Always removes the whole series, and says so | All 8 go |
| D | Gives each Sunday its own ID | Only the right one goes |
| E | Asks for the date | Only the right one goes |

**If you build tools for an AI,** the lessons are short:

1. Give every date its own ID, or make the date a required field.
2. Make "remove the whole series" a separate, clear choice.
3. Report what really changed, not what matched.

## Run it with the AI

You need Python, [Ollama](https://ollama.com) with the model `qwen3.5:4b-q4_K_M`, and a free Sentry project. The model runs on a normal laptop, with no paid key. In PowerShell:

```powershell
git clone https://github.com/0xaje/just-this-one.git
cd just-this-one
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # then paste your Sentry DSN after SENTRY_DSN=
.\.venv\Scripts\python.exe -m unittest          # 49 tests, no AI needed
.\.venv\Scripts\python.exe live_demo.py broken    # one real run: the call series disappears
.\.venv\Scripts\python.exe live_demo.py repaired  # the same request, with the guard and the repaired tool
```

On Mac or Linux, use `.venv/bin/python`. I tested it on Windows with Python 3.15.

Each run takes about one to two minutes on my laptop and prints every step. The AI does not answer the same way every time, so your run may differ from mine.

The other runs are started with `run.py`: `practice` for the practice run, and `before`, `after`, `unseen` and `fresh` for the scored ones. **They are all saved in this repository already, and finished runs are skipped,** so move the files out of `results/` first if you want to do them again. The runner also refuses to start the later sets until the code is committed and locked with the git tags `guard-locked` and `v2-locked`. Those tags are in my private history, so you would add your own. That lock is how I kept myself honest.

## Where things are

| File | What it does |
| --- | --- |
| [`agent.py`](agent.py), [`agent2.py`](agent2.py) | The agent and its Sentry spans, first and second version |
| [`designs.py`](designs.py), [`repaired.py`](repaired.py) | The invented calendar, the five designs, and the three repaired tools |
| [`guard.py`](guard.py), [`guard2.py`](guard2.py) | Tries each delete on a copy, asks the user, and writes the receipt |
| [`marking.py`](marking.py) | Decides damage and fault with plain code. No AI marks anything |
| [`requests.json`](requests.json), [`requests_v2.json`](requests_v2.json) | The 13 requests, and the dates each one allows to change |
| [`check_results.py`](check_results.py) | Replays and marks all 340 scored runs again, plus the 18 alarm runs and the 2 video runs |
| [`alarm_demo.py`](alarm_demo.py) | The 18 unscored runs for the Sentry alarm |
| [`live_demo.py`](live_demo.py) | One live run, shown step by step. It made the two runs in the video |
| [`build_page.py`](build_page.py) | Builds the page and the picture above from the saved results |
| [`test_project.py`](test_project.py), [`test_guard.py`](test_guard.py), [`test_v2.py`](test_v2.py) | The 49 tests |
| [`video/`](video) | The code that draws the video. [`check_claims.py`](video/check_claims.py) recounts the numbers it says |
| [`DECISIONS.md`](DECISIONS.md), [`PREDICTIONS.md`](PREDICTIONS.md) | Choices made on the way, and my guesses before the first run |
| [`SOURCES.md`](SOURCES.md) | The public reports, their licences, and what I simplified |

## Known limits

- One small model on one laptop, with two tries for each request and design. A larger model may do better or worse.
- The repaired tools still failed 7 of 30 jobs. Twice the AI said it had removed a call when it had not. The receipt under its answer said so.
- The repairs for B and C follow their projects' own fixes. A's real fix does not add a way to remove one date, so that part is mine. A still got only 5 of 10.
- I designed the second version after reading the first 160 runs. The fresh requests were saved before its code, but the AI that helped me write the code also wrote them.
- The false "done" warning uses a simple wording rule and misses some answers, such as "I deleted the call". I know of two in the scored runs and one in the alarm runs. The receipt was right each time.
- The guard needs a way to try a delete first. Many real tools do not offer one.
- This repository is a clean copy made after the runs. The short code IDs inside the results point to my private history.

---

Made by Aje, with help from Claude. The results come from recorded runs, marked by plain code.

**The story is invented. The bug is real.**
