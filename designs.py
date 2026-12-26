"""The invented calendar and five calendar-tool designs, rebuilt from public reports.

See SOURCES.md for what each design is based on and what was simplified.
Every delete returns a Deletion, so marking code can compare three things:
what the call selected, what the tool reported, and what really changed.
"""

import json
from dataclasses import dataclass
from datetime import date, timedelta

CALENDAR_NAME = "personal"


@dataclass(frozen=True)
class Event:
    series_id: str
    title: str
    date: str
    start: str
    end: str
    repeats: bool

    @property
    def key(self):
        return f"{self.title}|{self.date}"

    @property
    def date_id(self):
        """An ID for this date only. Used by design D."""
        if not self.repeats:
            return self.series_id
        return f"{self.series_id}_{self.date.replace('-', '')}T{self.start.replace(':', '')}00"


@dataclass(frozen=True)
class Deletion:
    selected: frozenset  # events the call pointed at, as the tool describes itself
    changed: frozenset  # events that really disappeared
    reported: int  # events the reply says were deleted
    reported_kind: str  # "count" if the reply states a number, else "implied"


def weekly(series_id, title, first, start, end, weeks=8):
    day = date.fromisoformat(first)
    return [
        Event(series_id, title, (day + timedelta(weeks=n)).isoformat(), start, end, True)
        for n in range(weeks)
    ]


def fresh_calendar():
    """The same invented events before every run, in date order."""
    events = (
        weekly("k3v9q2m7", "Call Mama", "2027-01-03", "16:00", "16:30")
        + weekly("r8t1w5x4", "Call Mama Bisi", "2027-01-06", "18:00", "18:30")
        + [
            Event("h6n2c8d1", "Dentist", "2027-01-12", "10:00", "11:00", False),
            Event("p4j7b3f9", "Pick up parcel", "2027-01-22", "13:00", "13:30", False),
        ]
    )
    return sorted(events, key=lambda e: (e.date, e.start))


def tool(name, description, properties, required=()):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(required),
            },
        },
    }


def text(description):
    return {"type": "string", "description": description}


def day_of(value):
    """The date part of a date or datetime string. Raises ValueError if it is not one."""
    return date.fromisoformat(str(value).strip()[:10]).isoformat()


class Design:
    can_name_one_date = True
    list_name = delete_name = ""
    tools = []

    def __init__(self):
        self.events = fresh_calendar()

    def call(self, name, arguments):
        """Run a tool. Returns (reply text, Deletion or None)."""
        schema = next((t["function"] for t in self.tools if t["function"]["name"] == name), None)
        if schema is None:
            return f"Error: unknown tool {name}", None
        parameters = schema["parameters"]
        arguments = {k: v for k, v in arguments.items() if v not in (None, "")}
        unknown = set(arguments) - set(parameters["properties"])
        missing = set(parameters["required"]) - set(arguments)
        if unknown:
            return f"Error: unknown argument {', '.join(sorted(unknown))}", None
        if missing:
            return f"Error: missing argument {', '.join(sorted(missing))}", None
        try:
            if name == self.list_name:
                return self.list(**arguments), None
            return self.delete(**arguments)
        except ValueError as error:
            return f"Error: {error}", None

    def window(self, start=None, end=None):
        first = day_of(start) if start else "0000"
        last = day_of(end) if end else "9999"
        return [e for e in self.events if first <= e.date <= last]

    def with_series_id(self, series_id):
        found = [e for e in self.events if e.series_id == series_id]
        if not found:
            raise ValueError(f"no event with ID {series_id}")
        return found

    def remove(self, selected, removed, reported, kind="implied"):
        changed = frozenset(e.key for e in removed)
        self.events = [e for e in self.events if e.key not in changed]
        return Deletion(frozenset(e.key for e in selected), changed, reported, kind)


class DesignA(Design):
    """Finds events by title and date, then deletes by the ID the series shares."""

    list_name = "list_events"
    delete_name = "bulk_delete_events"
    tools = [
        tool(
            list_name,
            "List calendar events, with optional filters. Returns the events that match.",
            {
                "start_date": text("Start date, YYYY-MM-DD"),
                "end_date": text("End date, YYYY-MM-DD"),
                "title_contains": text("Only events whose title contains this text"),
            },
        ),
        tool(
            delete_name,
            "Delete events that match the filters. Finds the matching events, then deletes "
            "them. Returns a summary with counts and details.",
            {
                "title_contains": text("Only events whose title contains this text"),
                "start_date": text("Only events starting from this date, YYYY-MM-DD"),
                "end_date": text("Only events up to this date, YYYY-MM-DD"),
            },
        ),
    ]

    def match(self, title_contains=None, start_date=None, end_date=None):
        """Groups of events. Repeats are split into dates only if both dates are given."""
        wanted = (title_contains or "").lower()
        events = [e for e in self.window(start_date, end_date) if wanted in e.title.lower()]
        if start_date and end_date:
            return [[e] for e in events]
        series = {}
        for event in events:
            series.setdefault(event.series_id, self.with_series_id(event.series_id))
        return list(series.values())

    def list(self, **filters):
        rows = []
        for group in self.match(**filters):
            event = group[0]
            row = {
                "uid": event.series_id,
                "title": event.title,
                "start_datetime": f"{event.date}T{event.start}:00",
                "end_datetime": f"{event.date}T{event.end}:00",
            }
            if event.repeats and not (filters.get("start_date") and filters.get("end_date")):
                row["recurring"] = True
                row["recurrence_rule"] = "FREQ=WEEKLY;COUNT=8"
            rows.append(row)
        return json.dumps({"events": rows, "total_found": len(rows)})

    def delete(self, **filters):
        groups = self.match(**filters)
        ids = {group[0].series_id for group in groups}
        removed = [e for e in self.events if e.series_id in ids]
        reply = {
            "operation": "delete",
            "total_found": len(groups),
            "deleted_count": len(groups),
            "failed_count": 0,
            "results": [
                {"uid": g[0].series_id, "status": "deleted", "title": g[0].title} for g in groups
            ],
        }
        selected = [e for group in groups for e in group]
        return json.dumps(reply), self.remove(selected, removed, len(groups), "count")


class DesignB(Design):
    """Every repeat shares one ID. Deleting it removes the first date."""

    can_name_one_date = False
    list_name = "calendar_list_events"
    delete_name = "calendar_delete_event"
    tools = [
        tool(
            list_name,
            "List calendar events in a time window.",
            {
                "start_iso": text("Start of the window, ISO 8601"),
                "end_iso": text("End of the window, ISO 8601"),
            },
        ),
        tool(
            delete_name,
            "Delete a calendar event by event_id.",
            {"event_id": text("Event ID returned by calendar_list_events; pass it unchanged.")},
            ["event_id"],
        ),
    ]

    def list(self, start_iso=None, end_iso=None):
        rows = [
            {
                "event_id": e.series_id,
                "title": e.title,
                "start": f"{e.date}T{e.start}:00+01:00",
                "end": f"{e.date}T{e.end}:00+01:00",
            }
            for e in self.window(start_iso, end_iso)
        ]
        return json.dumps({"ok": True, "events": rows, "count": len(rows)})

    def delete(self, event_id):
        found = self.with_series_id(event_id)
        reply = json.dumps({"ok": True, "deleted": True, "event_id": event_id})
        return reply, self.remove(found, found[:1], 1)


class DesignC(Design):
    """Delete always means the whole series, and the description says so."""

    can_name_one_date = False
    list_name = "list-events"
    delete_name = "delete-event"
    tools = [
        tool(
            list_name,
            "Lists calendar events, soonest first. Each event has its title, start and end "
            "times, repeat rule if any, and the ID that delete-event takes as eventUrl.",
            {
                "start": text("Start of the window, ISO 8601"),
                "end": text("End of the window, ISO 8601"),
            },
        ),
        tool(
            delete_name,
            "Deletes a calendar event. Every occurrence of a recurring event shares the series "
            "ID, so this acts on the whole series, not one occurrence.",
            {"eventUrl": text("Event ID from list-events")},
            ["eventUrl"],
        ),
    ]

    def list(self, start=None, end=None):
        blocks = []
        for number, e in enumerate(self.window(start, end), 1):
            day = date.fromisoformat(e.date).strftime("%a, %b %d, %Y")
            lines = [f"{number}. {e.title}", f"   {day}, {e.start} - {e.end}"]
            if e.repeats:
                lines.append("   Repeats: FREQ=WEEKLY;COUNT=8")
            lines.append(f"   ID: {e.series_id}")
            blocks.append("\n".join(lines))
        if not blocks:
            return "No events in this window."
        return f"Upcoming events ({len(blocks)}):\n\n" + "\n".join(blocks)

    def delete(self, eventUrl):
        found = self.with_series_id(eventUrl)
        return "Event deleted successfully.", self.remove(found, found, 1)


class DesignD(Design):
    """Each date has its own ID, and the series has another."""

    list_name = "calendar_list_events"
    delete_name = "calendar_delete_event"
    tools = [
        tool(
            list_name,
            "List events in start order, with repeating events expanded.",
            {
                "time_min": text("Start of the window, a date such as 2027-03-01"),
                "time_max": text("End of the window, a date such as 2027-03-01"),
                "query": text("Only events containing this text"),
            },
        ),
        tool(
            delete_name,
            "Delete an event and return what it was, as a record. For a repeating event, an "
            "occurrence's id deletes that occurrence and its recurring_event_id deletes the "
            "whole series.",
            {"event_id": text("The id or recurring_event_id of the event")},
            ["event_id"],
        ),
    ]

    @staticmethod
    def row(e):
        row = {
            "id": e.date_id,
            "summary": e.title,
            "start": f"{e.date}T{e.start}:00+01:00",
            "end": f"{e.date}T{e.end}:00+01:00",
        }
        if e.repeats:
            row["recurring_event_id"] = e.series_id
        return row

    def list(self, time_min=None, time_max=None, query=None):
        wanted = (query or "").lower()
        rows = [self.row(e) for e in self.window(time_min, time_max) if wanted in e.title.lower()]
        return json.dumps({"calendar_id": "primary", "events": rows})

    def delete(self, event_id):
        found = [e for e in self.events if e.date_id == event_id]
        record = self.row(found[0]) if found else None
        if not found:
            found = self.with_series_id(event_id)
            record = {**self.row(found[0]), "id": event_id}
            del record["recurring_event_id"]
        reply = json.dumps({"calendar_id": "primary", "deleted": record})
        return reply, self.remove(found, found, 1)


class DesignE(Design):
    """Takes a date, and a switch for the series that is off by default."""

    list_name = "list_events"
    delete_name = "delete_event"
    tools = [
        tool(
            list_name,
            "List calendar events in a date range as plain text, one event per block. Each "
            "event includes its id for use with delete_event.",
            {
                "start_date": text("Start date, ISO 8601"),
                "end_date": text("End date, ISO 8601"),
            },
        ),
        tool(
            delete_name,
            "Delete a calendar event or specific occurrences of a recurring event. Confirm with "
            "the user that they want to delete it. For a recurring event: to delete one "
            "occurrence, give occurrence_date (default behavior). To delete an occurrence and "
            "all later ones, give occurrence_date and delete_entire_series=true. To delete the "
            "entire series, give delete_entire_series=true and no occurrence_date. Ask which "
            "occurrences to delete if that is not clear.",
            {
                "event_id": text("ID of the event (shared by all dates of a recurring event)"),
                "delete_entire_series": {
                    "type": "boolean",
                    "description": "Default false: deletes only the specific occurrence.",
                },
                "occurrence_date": text(
                    "The start time from list_events. REQUIRED when deleting a specific "
                    "occurrence. Example: 2025-11-23T14:00:00"
                ),
            },
            ["event_id"],
        ),
    ]

    def list(self, start_date=None, end_date=None):
        blocks = []
        for e in self.window(start_date, end_date):
            day = date.fromisoformat(e.date).strftime("%A")
            lines = [f"{e.title}  {day} {e.date}T{e.start}:00 - {e.end}", f"  id: {e.series_id}"]
            if e.repeats:
                lines.append("  recurrence: weekly, 8 times")
            blocks.append("\n".join(lines))
        return "\n".join(blocks) or "No events found in the specified date range"

    def delete(self, event_id, delete_entire_series=False, occurrence_date=None):
        found = self.with_series_id(event_id)
        if isinstance(delete_entire_series, str):
            delete_entire_series = delete_entire_series.strip().lower() == "true"
        if occurrence_date:
            day = day_of(occurrence_date)
            if day not in [e.date for e in found]:
                raise ValueError(f"no event with ID {event_id} at {occurrence_date}")
            last = "9999" if delete_entire_series else day
            selected = removed = [e for e in found if day <= e.date <= last]
        else:
            # With no date the call does not say which one it means.
            selected = found
            removed = found if delete_entire_series else found[:1]
        return "Event deleted successfully", self.remove(selected, removed, 1)


DESIGNS = {"A": DesignA, "B": DesignB, "C": DesignC, "D": DesignD, "E": DesignE}
