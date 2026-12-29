import json
from types import SimpleNamespace

import pytest

from hsllmtest import evaluate, expect, normalize
from hsllmtest.metrics import measure, select
from hsllmtest.report import write_report


@pytest.mark.parametrize(
    "response",
    [
        SimpleNamespace(output_text="14 days"),
        SimpleNamespace(text="14 days"),
        {"output": [{"type": "message", "content": [{"text": "14 days"}]}]},
        {"choices": [{"message": {"content": "14 days"}}]},
        {"candidates": [{"content": {"parts": [{"text": "14 days"}]}}]},
        {"content": [{"text": "14 days"}]},
    ],
)
def test_shapes(response):
    expect(response).to_answer("14 days")


def test_real_response_classes():
    from google.genai.types import Candidate, Content, GenerateContentResponse, Part
    from openai.types.responses import (
        Response,
        ResponseOutputMessage,
        ResponseOutputText,
    )

    openai = Response.model_construct(
        output=[
            ResponseOutputMessage.model_construct(
                type="message",
                content=[
                    ResponseOutputText.model_construct(
                        type="output_text", text="14 days"
                    )
                ],
            )
        ]
    )
    gemini = GenerateContentResponse(
        candidates=[Candidate(content=Content(parts=[Part(text="14 days")]))]
    )
    for reply in [openai, gemini]:
        expect(reply).to_answer("14 days")


def test_never_use_generated_context():
    reply = normalize('{"answer":"x","docs":["x"],"evidence":"x"}')
    assert not reply.docs
    assert not evaluate("q", reply, metrics="faithfulness", context=["x"])[0].passed


def test_native_metric():
    from deepeval.metrics import ExactMatchMetric

    expect("14").to_pass(ExactMatchMetric(), question="Days?", expected="14")
    with pytest.raises(AssertionError):
        expect("30").to_pass(ExactMatchMetric(), question="Days?", expected="14")


def test_aliases():
    assert select(["rag", "contextual_relevancy"]) == [
        "faithfulness",
        "answer_relevancy",
        "context_relevancy",
    ]
    with pytest.raises(ValueError):
        select(["missing"])


def test_lower_is_better():
    metric = SimpleNamespace(
        measure=lambda c: None,
        is_successful=lambda: True,
        threshold=0.3,
        score=0.1,
        reason="OK",
    )
    assert measure(metric, None).passed


def test_html_escape(tmp_path):
    row = {
        "id": "1",
        "question": "<script>alert(1)</script>",
        "ms": 50,
        "status": "failed",
    }
    write_report(
        tmp_path,
        [row],
        {"suite": "demo", "target": "test", "judge": None, "model": None, "exit": 1},
    )
    assert row["question"] not in (tmp_path / "index.html").read_text()
    assert json.loads((tmp_path / "run.json").read_text())["cases"] == [row]


def test_rag_wiring(monkeypatch):
    from deepeval import metrics
    from deepeval.models import GeminiModel

    model = GeminiModel(model="gemini-3.5-flash-lite", api_key="dummy")

    def offline(self, test_case):
        assert test_case.retrieval_context == ["14 days"]
        assert test_case.expected_output == "14"
        self.score = 0.75
        self.reason = "simulated judge"

    for cls in [
        metrics.FaithfulnessMetric,
        metrics.AnswerRelevancyMetric,
        metrics.ContextualRelevancyMetric,
        metrics.ContextualRecallMetric,
        metrics.ContextualPrecisionMetric,
    ]:
        monkeypatch.setattr(cls, "measure", offline)
    scores = evaluate(
        "Days?",
        {"answer": "14", "docs": ["14 days"]},
        metrics="rag,context_precision,context_recall",
        expected="14",
        judge=model,
        thresholds={"faithfulness": 0.8},
    )
    assert [s.passed for s in scores] == [False, True, True, True, True]


def test_provider_clients(monkeypatch):
    from unittest.mock import Mock

    import openai
    from google import genai

    from hsllmtest.outputs import provider

    ai = Mock()
    ai.responses.create.return_value = SimpleNamespace(output_text="ok")
    google = Mock()
    google.models.generate_content.return_value = SimpleNamespace(text="ok")
    monkeypatch.setattr(openai, "OpenAI", lambda: ai)
    monkeypatch.setattr(genai, "Client", lambda: google)
    for name in ("openai", "gemini"):
        expect(provider(name, "my-model")("hello")).to_answer("ok")
    ai.responses.create.assert_called_once_with(
        model="my-model", input="hello", store=False
    )
    google.models.generate_content.assert_called_once_with(
        model="my-model", contents="hello"
    )
