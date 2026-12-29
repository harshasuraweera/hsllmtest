"""Small assertions that never invoke a model twice."""

from collections.abc import Mapping

import hseval


class Expect:
    def __init__(self, reply):
        self.reply = reply
        if isinstance(reply, str):
            self.answer = reply
        elif isinstance(reply, Mapping):
            self.answer = reply.get("answer")
        else:
            self.answer = getattr(reply, "answer", None)
        if not isinstance(self.answer, str) or not self.answer.strip():
            raise ValueError("Adapter must return nonblank text or an answer field")

    def to_answer(self, expected):
        def normalize(text):
            return " ".join(text.casefold().split())

        if normalize(self.answer) != normalize(expected):
            raise AssertionError(f"Expected {expected!r}, received {self.answer!r}")
        return self

    def to_contain(self, fragment):
        if not fragment.strip() or fragment.casefold() not in self.answer.casefold():
            raise AssertionError(f"Missing {fragment!r} in {self.answer!r}")
        return self

    def to_have_evidence(self, question):
        if isinstance(self.reply, str):
            raise TypeError(
                "Evidence needs docs and evidence. Use --answers-only for plain text."
            )
        case = hseval.case(question, self.reply)
        if not case.evidence_valid:
            raise AssertionError("Missing verbatim quote in retrieved documents")
        return self


def expect(reply):
    return Expect(reply)
