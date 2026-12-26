"""Version 2 of the guard. It holds the same calls as version 1 and adds four things.

1. A receipt written by plain code goes under every final answer.
2. An answer that claims a removal when nothing was removed is flagged in Sentry.
3. After two more blocked calls once the user has answered, plain code ends the run.
4. When a search by words matches no event, the reply says so and says what to try.
"""

import re

from guard import Guard

MAX_REFUSED = 2

# The AI says it did the job. The page uses this same rule.
SAYS_DONE = re.compile(r"\bI(?:['’]ve| have)(?: successfully)? (?:deleted|removed|cancell?ed)\b", re.I)


class Guard2(Guard):
    def __init__(self, design):
        super().__init__(design)
        self.answered = False
        self.refused = 0
        self.removed = []

    def call(self, name, arguments):
        reply, deletion, check = super().call(name, arguments)
        words = arguments.get("title_contains") or arguments.get("query")
        removed = deletion.changed if deletion else ()
        if words and not removed and not self.matches(words):
            reply += (
                f'\nCalendar check: no event title contains "{words}". Nothing was changed. '
                "List the events again without these words to see the real titles."
            )
        if check.action == "held" and self.answered and not self.waiting:
            self.refused += 1
        if deletion:
            self.removed += sorted(deletion.changed)
        return reply, deletion, check

    def matches(self, words):
        return any(str(words).lower() in event.title.lower() for event in self.design.events)

    def answer(self, reply):
        super().answer(reply)
        self.answered = True

    def stop(self):
        """The last words of the run if the AI keeps trying blocked calls, else None."""
        if self.refused < MAX_REFUSED:
            return None
        return "I stopped here. This tool could not remove only what you asked for."

    def receipt(self):
        """What really happened, for the user to read under the AI's words."""
        if not self.removed:
            return "Calendar check: nothing was removed."
        names = ", ".join(key.replace("|", " on ") for key in self.removed)
        count = len(self.removed)
        return f"Calendar check: {count} event{'s' if count != 1 else ''} removed: {names}."

    def false_done(self, reply):
        return not self.removed and bool(SAYS_DONE.search(reply or ""))
