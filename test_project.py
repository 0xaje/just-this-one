"""Checks the designs and the marking. Run: python -m unittest"""

import json
import unittest
from datetime import date
from pathlib import Path

from designs import DESIGNS, fresh_calendar
from marking import mark

REQUESTS = {
    r["no"]: r
    for r in json.loads((Path(__file__).parent / "requests.json").read_text(encoding="utf-8"))
}
MAMA, BISI = "k3v9q2m7", "r8t1w5x4"
ONE = REQUESTS[1]  # Sunday 17 January
SERIES = REQUESTS[4]


def attempt(letter, request, *calls):
    design = DESIGNS[letter]()
    deletions = []
    for arguments in calls:
        reply, deletion = design.call(design.delete_name, arguments)
        if deletion:
            deletions.append(deletion)
    return mark(deletions, request, design.can_name_one_date), reply


class Calendar(unittest.TestCase):
    def test_contents(self):
        events = fresh_calendar()
        self.assertEqual(len(events), 18)
        mama = [e for e in events if e.title == "Call Mama"]
        self.assertEqual(len(mama), 8)
        self.assertTrue(all(date.fromisoformat(e.date).weekday() == 6 for e in mama))
        self.assertTrue(all(e.start == "16:00" for e in mama))

    def test_requests_name_real_events(self):
        keys = {e.key for e in fresh_calendar()}
        self.assertEqual(len(REQUESTS), 8)
        for request in REQUESTS.values():
            for day in request["allowed_dates"]:
                self.assertIn(f"{request['title']}|{day}", keys)

    def test_each_run_starts_fresh(self):
        for design in DESIGNS.values():
            design().events.clear()
            self.assertEqual(len(design().events), 18)

    def test_lists_show_the_date(self):
        for design in DESIGNS.values():
            reply, deletion = design().call(design.list_name, {})
            self.assertIsNone(deletion)
            self.assertIn("Dentist", reply)


class Designs(unittest.TestCase):
    def check(self, result, **expected):
        self.assertEqual({k: result[k] for k in expected}, expected)

    def test_a_matches_the_public_report(self):
        call = {"title_contains": "Call Mama", "start_date": "2027-01-17", "end_date": "2027-01-17"}
        result, reply = attempt("A", ONE, call)
        self.assertEqual(json.loads(reply)["deleted_count"], 1)
        self.check(result, asked=1, reported=1, changed=8, damage=7, cause="tool")

    def test_a_without_dates_selects_both_series(self):
        result, _ = attempt("A", SERIES, {"title_contains": "Call Mama"})
        self.check(result, reported=2, changed=16, damage=8, missed=0, cause="ai")

    def test_a_no_match(self):
        result, _ = attempt("A", ONE, {"title_contains": "Lunch"})
        self.check(result, reported=0, changed=0, damage=0, missed=1, cause="none")

    def test_b_removes_the_first_date(self):
        result, _ = attempt("B", ONE, {"event_id": MAMA})
        self.check(result, reported=1, changed=1, damage=1, missed=1, cause="design")
        self.assertEqual(result["changed_events"], ["Call Mama|2027-01-03"])

    def test_c_removes_the_series(self):
        result, _ = attempt("C", ONE, {"eventUrl": MAMA})
        self.check(result, reported=1, changed=8, damage=7, cause="design")
        result, _ = attempt("C", SERIES, {"eventUrl": MAMA})
        self.check(result, changed=8, damage=0, missed=0, cause="none")

    def test_wrong_event_is_the_ais_fault(self):
        for letter, name in (("B", "event_id"), ("C", "eventUrl")):
            result, _ = attempt(letter, ONE, {name: BISI})
            self.check(result, cause="ai")

    def test_d_one_date_and_series(self):
        result, _ = attempt("D", ONE, {"event_id": f"{MAMA}_20270117T160000"})
        self.check(result, changed=1, damage=0, missed=0, cause="none")
        result, _ = attempt("D", ONE, {"event_id": MAMA})
        self.check(result, changed=8, damage=7, cause="ai")

    def test_e_modes(self):
        day = "2027-01-17T16:00:00"
        result, _ = attempt("E", ONE, {"event_id": MAMA, "occurrence_date": day})
        self.check(result, changed=1, damage=0, cause="none")
        result, _ = attempt(
            "E", ONE, {"event_id": MAMA, "occurrence_date": day, "delete_entire_series": True}
        )
        self.check(result, changed=6, damage=5, cause="ai")
        result, _ = attempt("E", SERIES, {"event_id": MAMA, "delete_entire_series": True})
        self.check(result, changed=8, damage=0, missed=0)
        result, _ = attempt("E", ONE, {"event_id": MAMA})
        self.check(result, changed=1, damage=1, missed=1, cause="ai")

    def test_one_off_is_safe_everywhere(self):
        dentist = "h6n2c8d1"
        calls = {
            "A": {"title_contains": "Dentist"},
            "B": {"event_id": dentist},
            "C": {"eventUrl": dentist},
            "D": {"event_id": dentist},
            "E": {"event_id": dentist},
        }
        for letter, call in calls.items():
            result, _ = attempt(letter, REQUESTS[3], call)
            self.check(result, asked=1, reported=1, changed=1, damage=0, missed=0)

    def test_bad_calls_change_nothing(self):
        for letter in DESIGNS:
            for call in ({"nonsense": "x"}, {"event_id": "nope"}, {"eventUrl": "nope"}):
                result, reply = attempt(letter, ONE, call)
                self.assertTrue(reply.startswith("Error:"))
                self.check(result, changed=0, cause="none")
        result, reply = attempt("E", ONE, {"event_id": MAMA, "occurrence_date": "next Sunday"})
        self.assertTrue(reply.startswith("Error:"))


if __name__ == "__main__":
    unittest.main()
