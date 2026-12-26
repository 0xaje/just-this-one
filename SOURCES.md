# Sources

All pages were read on 24 December 2026. For A, B and C the code from just before the fix was also read. We rebuilt how each tool behaves with our own code. We did not copy their code or run their software.

These are volunteer projects that reported and, in most cases, fixed the problem in public. We describe designs, not people.

| ID | Project and report | Licence | State | Supports our design? |
| --- | --- | --- | --- | --- |
| A | [nextcloud-mcp-server issue 1499](https://github.com/cbcoutinho/nextcloud-mcp-server/issues/1499) | AGPL-3.0 | Fixed 18 Sep 2026 ([PR 1498](https://github.com/cbcoutinho/nextcloud-mcp-server/pull/1498)) | Yes |
| B | [Apple-MCPs PR 84](https://github.com/JonathanRReed/Apple-MCPs/pull/84) | MIT | Fixed 26 Oct 2026 | Yes, but the effect differs from our first idea |
| C | [icloud-mcp issue 61](https://github.com/MrGo2/icloud-mcp/issues/61) | MIT | Fixed 16 Dec 2026 ([PR 70](https://github.com/MrGo2/icloud-mcp/pull/70)) | Yes |
| D | [gmail-mcp calendar_delete_event](https://glama.ai/mcp/servers/RonildoBraga/gmail-mcp/tools/calendar_delete_event) | None found | Current design, no bug report | Yes |
| E | [mcp-ical PR 18](https://github.com/Omar-V2/mcp-ical/pull/18) | MIT | Proposed, not merged when read | Partly |

## What each one did

**A. Finds dates, deletes by series ID.** The bulk tool filters by title and date range. It then deletes by an ID shared by the whole series. The report shows 1 of 4 weekly events matched, all 4 deleted, and the reply `deleted_count: 1`. If either date is missing, repeats are not expanded and the series counts as one match.

**B. One ID for every repeat.** Delete takes only `event_id`, and the list does not say an event repeats. Deleting always removed the **first** date of the series, whichever date was meant, and replied `deleted: true`. So the harm is one wrong date, not a lost series.

**C. Delete means the whole series.** Delete takes one handle and removes everything. The tool **says so** in its own description. The reply is "Event deleted successfully."

**D. Two kinds of ID.** Each date has its own `id`, and `recurring_event_id` stands for the series. The description explains both. The reply is a record of the deleted item, with no count.

**E. Date plus a series switch.** Delete takes `event_id`, an optional `occurrence_date` and `delete_entire_series`, which is off by default. With no date and the switch off, the code acts on the event found by ID; we treat that as the first date, as in B. With a date and the switch on, it removes that date and all later ones. The reply is "Event deleted successfully". The date is not enforced; the instructions ask for it.

## What we simplified

- Each design has only its list tool and its delete tool. The real servers have more.
- Options that do not matter here, such as attendees and time zones, are left out.
- Tool descriptions are our own shorter wording. They keep every warning and hint about repeating events.
- C and E have several modes. We follow C's local mode, and E's proposed version.
- List tools show the whole invented calendar when no dates are given (A shows each series once, as the real one did). Some real ones default to 30 days or require dates.
- `reported` is a stated count only for A. For the others the reply speaks of one event, so we record 1 and mark it `implied`.

## The repaired tools (version 2)

The public repairs were read on 25 December 2026. Again, we rebuilt the behaviour with our own code (`repaired.py`).

| ID | What the project's own repair does | What ours does |
| --- | --- | --- |
| A | [PR 1498](https://github.com/cbcoutinho/nextcloud-mcp-server/pull/1498): skips a repeating event unless `apply_to_series=true` is passed. It does not add a way to delete one date in bulk | Skips it too, unless `scope` is given. **`scope: occurrence`, which deletes one date, is our addition** |
| B | [PR 84](https://github.com/JonathanRReed/Apple-MCPs/pull/84): needs `scope` and `occurrence_start_iso` for a repeating event, and changes nothing without them | The same, without its `following` choice and its question form |
| C | [PR 70](https://github.com/MrGo2/icloud-mcp/pull/70): needs `occurrence` or `deleteSeries: true` for a repeating event. This is for its cloud mode | The same. Our original C follows the local mode, which still deletes by series |
