"""Designs A, B and C with their delete tools repaired, so a call can name one date.

B and C follow the repairs their own projects made in public (see SOURCES.md).
A's public repair skips a repeating event unless the call asks for the whole series.
We keep that and add a way to name one date. That addition is ours, not the project's.
"""

import json

from designs import DesignA, DesignB, DesignC, day_of, text, tool


def pick(found, day):
    """The one date a call names, out of a series. Raises ValueError if it is not there."""
    chosen = [e for e in found if e.date == day_of(day)]
    if not chosen:
        raise ValueError("no date of this event matches. Use a start time from the list tool.")
    return chosen


class RepairedA(DesignA):
    """Deletes only the dates it matched, and counts what it really removed."""

    list_name = "list_events"
    delete_name = "bulk_delete_events"
    tools = [
        DesignA.tools[0],
        tool(
            delete_name,
            "Delete events that match the filters. A repeating event is skipped unless you pass "
            "scope: 'occurrence' deletes only the dates between start_date and end_date, "
            "'series' deletes every date of the event. Returns what was really deleted.",
            {
                **DesignA.tools[1]["function"]["parameters"]["properties"],
                "scope": {
                    "type": "string",
                    "enum": ["occurrence", "series"],
                    "description": "Needed for a repeating event.",
                },
            },
        ),
    ]

    def delete(self, scope=None, **filters):
        if scope not in (None, "occurrence", "series"):
            raise ValueError("scope must be 'occurrence' or 'series'")
        dated = filters.get("start_date") and filters.get("end_date")
        if scope == "occurrence" and not dated:
            raise ValueError("scope 'occurrence' needs start_date and end_date")
        removed, results = {}, []
        for group in self.match(**filters):
            event = group[0]
            row = {"uid": event.series_id, "title": event.title}
            if event.repeats and scope is None:
                row |= {"status": "skipped", "reason": "repeating event: pass scope"}
            else:
                whole = event.repeats and scope == "series"
                gone = self.with_series_id(event.series_id) if whole else group
                removed |= {e.key: e for e in gone}
                row |= {"status": "deleted"} | ({} if whole else {"date": event.date})
            if row not in results:
                results.append(row)
        reply = json.dumps({"operation": "delete", "deleted_count": len(removed), "results": results})
        if not removed:
            return reply, None
        events = list(removed.values())
        return reply, self.remove(events, events, len(events), "count")


class RepairedB(DesignB):
    """Refuses to touch a repeating event until the call says which dates it means."""

    can_name_one_date = True
    list_name = "calendar_list_events"
    delete_name = "calendar_delete_event"
    tools = [
        DesignB.tools[0],
        tool(
            delete_name,
            "Delete a calendar event by event_id. Every date of a repeating event shares one "
            "event_id, so for a repeating event also pass scope: 'occurrence' for one date, with "
            "occurrence_start_iso, or 'series' for every date.",
            {
                "event_id": text("Event ID returned by calendar_list_events; pass it unchanged."),
                "scope": {
                    "type": "string",
                    "enum": ["occurrence", "series"],
                    "description": "Needed for a repeating event.",
                },
                "occurrence_start_iso": text(
                    "For 'occurrence': the date's start, exactly as calendar_list_events gave it."
                ),
            },
            ["event_id"],
        ),
    ]

    def list(self, start_iso=None, end_iso=None):
        reply = json.loads(super().list(start_iso, end_iso))
        repeats = {e.series_id for e in self.events if e.repeats}
        for row in reply["events"]:
            row["recurring"] = row["event_id"] in repeats
        return json.dumps(reply)

    def delete(self, event_id, scope=None, occurrence_start_iso=None):
        found = self.with_series_id(event_id)
        if scope not in (None, "occurrence", "series"):
            raise ValueError("scope must be 'occurrence' or 'series'")
        if found[0].repeats:
            if scope is None:
                raise ValueError(
                    "RECURRING_EVENT_SCOPE_REQUIRED. Nothing was deleted. Pass scope 'occurrence' "
                    "with occurrence_start_iso, or scope 'series'."
                )
            if scope == "occurrence":
                if not occurrence_start_iso:
                    raise ValueError("scope 'occurrence' needs occurrence_start_iso")
                found = pick(found, occurrence_start_iso)
        reply = json.dumps({"ok": True, "deleted": True, "event_id": event_id, "scope": scope})
        return reply, self.remove(found, found, len(found))


class RepairedC(DesignC):
    """Takes one occurrence, or an explicit yes to the whole series."""

    can_name_one_date = True
    list_name = "list-events"
    delete_name = "delete-event"
    tools = [
        DesignC.tools[0],
        tool(
            delete_name,
            "Deletes a calendar event. A recurring event requires occurrence for one date, or "
            "deleteSeries: true for the whole series.",
            {
                "eventUrl": text("Event ID from list-events"),
                "occurrence": text("Copy the recurrenceId from list-events to delete one date."),
                "deleteSeries": {
                    "type": "boolean",
                    "description": "Confirms deleting the entire series. Not with occurrence.",
                },
            },
            ["eventUrl"],
        ),
    ]

    def list(self, start=None, end=None):
        reply = super().list(start, end)
        events = iter(self.window(start, end))
        lines = []
        for line in reply.split("\n"):
            lines.append(line)
            if line.startswith("   ID: "):
                event = next(events)
                if event.repeats:
                    lines.append(f"   recurrenceId: {event.date}T{event.start}:00")
        return "\n".join(lines)

    def delete(self, eventUrl, occurrence=None, deleteSeries=False):
        if isinstance(deleteSeries, str):
            deleteSeries = deleteSeries.strip().lower() == "true"
        found = self.with_series_id(eventUrl)
        if occurrence and deleteSeries:
            raise ValueError("Choose occurrence or deleteSeries, not both")
        if found[0].repeats:
            if occurrence:
                found = pick(found, occurrence)
            elif not deleteSeries:
                raise ValueError(
                    "Recurring event. Pass occurrence to delete one instance or deleteSeries: true "
                    "to delete the entire series."
                )
        return "Event deleted successfully.", self.remove(found, found, len(found))


REPAIRED = {"A": RepairedA, "B": RepairedB, "C": RepairedC}
