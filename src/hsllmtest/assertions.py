"""Small assertions that never invoke a model twice."""

import hseval

from .outputs import normalize


class Expect:
    def __init__(self, reply):
        self.reply = normalize(reply)
        self.answer = self.reply.answer

    def to_pass(self, metrics, *, question, **kwargs):
        from .metrics import evaluate

        if not isinstance(metrics, (tuple, list, str)):
            metrics = [metrics]
        verdicts = evaluate(question, self.reply, metrics=metrics, **kwargs)
        failed = [
            f"{v.name} ({v.score:.2f}): {v.reason}" for v in verdicts if not v.passed
        ]
        if failed:
            raise AssertionError("\n".join(failed))
        return self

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
        case = hseval.case(question, self.reply)
        if not case.evidence_valid:
            raise AssertionError("Missing verbatim quote in retrieved documents")
        return self


def expect(reply):
    return Expect(reply)
