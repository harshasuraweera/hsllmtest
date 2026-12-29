"""Local checks and optional DeepEval measurements."""

import math
from dataclasses import dataclass

import hseval

from .outputs import normalize

# Each entry specifies the DeepEval class, required fields and default threshold.
METRICS = {
    "exact": (None, "expected", 1.0),
    "contains": (None, "expected", 1.0),
    "evidence": (None, "docs", 1.0),
    "faithfulness": ("FaithfulnessMetric", "docs", 0.7),
    "answer_relevancy": ("AnswerRelevancyMetric", "", 0.7),
    "context_relevancy": ("ContextualRelevancyMetric", "docs", 0.7),
    "context_precision": ("ContextualPrecisionMetric", "docs expected", 0.7),
    "context_recall": ("ContextualRecallMetric", "docs expected", 0.7),
    "hallucination": ("HallucinationMetric", "context", 0.3),
    "bias": ("BiasMetric", "", 0.3),
    "toxicity": ("ToxicityMetric", "", 0.3),
    "summarization": ("SummarizationMetric", "", 0.7),
}
GROUPS = {
    "rag": ["faithfulness", "answer_relevancy", "context_relevancy"],
    "retrieval": ["context_relevancy", "context_precision", "context_recall"],
    "safety": ["bias", "toxicity"],
}


@dataclass(frozen=True)
class Result:
    name: str
    passed: bool
    score: float
    threshold: float
    reason: str


def select(names):
    selected = []
    for item in names:
        key = item.strip().lower().replace("-", "_").replace("contextual_", "context_")
        for name in GROUPS.get(key, [key]):
            if name not in METRICS:
                raise ValueError(f"Unknown metric {name!r}. Run hsllmtest metrics.")
            if name not in selected:
                selected.append(name)
    if not selected:
        raise ValueError("Choose at least one metric")
    return selected


def judge_model(judge):
    if not judge:
        raise ValueError("Set --judge openai:MODEL_ID or gemini:MODEL_ID for DeepEval.")
    if not isinstance(judge, str):
        return judge
    provider, _, name = judge.partition(":")
    if not name or provider not in ("openai", "gemini"):
        raise ValueError("Judge must be openai:MODEL_ID or gemini:MODEL_ID")
    from deepeval.models import GeminiModel, OpenAIModel

    return (OpenAIModel if provider == "openai" else GeminiModel)(model=name)


def measure(metric, case):
    """Use the metric's own pass rule, including lower-is-better scores."""
    metric.measure(case)
    success = metric.is_successful()
    if (
        success is None
        or getattr(metric, "error", None)
        or not math.isfinite(metric.score)
    ):
        raise ValueError(
            "DeepEval returned no usable verdict. Check the metric threshold and inputs."
        )
    return Result(
        getattr(metric, "__name__", type(metric).__name__),
        bool(success),
        float(metric.score),
        float(metric.threshold),
        metric.reason or "",
    )


def evaluate(
    question,
    reply,
    *,
    expected=None,
    metrics=("exact", "evidence"),
    judge=None,
    thresholds=None,
    context=None,
):
    """Score a captured response without re-running the application."""
    case = hseval.case(question, normalize(reply), expected=expected)
    if isinstance(metrics, str):
        metrics = metrics.split(",")
    if isinstance(context, str):
        context = [context]
    results = []
    model = None
    for m in metrics:
        if not isinstance(m, str):
            native = case.to_deepeval()
            native.context = context
            results.append(measure(m, native))
            continue
        for name in select([m]):
            cls, needs, default = METRICS[name]
            limit = (thresholds or {}).get(name, default)
            if not 0 <= limit <= 1:
                raise ValueError("Thresholds must be between zero and one")
            missing = [
                field
                for field in needs.split()
                if not {"expected": expected, "context": context, "docs": case.docs}[
                    field
                ]
            ]
            if missing:
                results.append(
                    Result(
                        name, False, 0, limit, "Missing required " + ", ".join(missing)
                    )
                )
            elif cls is None:
                actual = " ".join(case.answer.casefold().split())
                ref = " ".join((expected or "").casefold().split())
                passed = {
                    "exact": actual == ref,
                    "contains": ref in actual,
                    "evidence": case.evidence_valid,
                }[name]
                reason = {
                    "exact": "Expected answer differs",
                    "contains": "Expected phrase absent",
                    "evidence": "Quote missing or absent from retrieved chunks",
                }[name]
                results.append(
                    Result(
                        name, passed, float(passed), 1, "Matched" if passed else reason
                    )
                )
            else:
                from deepeval import metrics as library

                if model is None:
                    model = judge_model(judge)
                metric = getattr(library, cls)(model=model, threshold=limit)
                native = case.to_deepeval()
                native.context = context
                verdict = measure(metric, native)
                results.append(
                    Result(
                        name,
                        verdict.passed,
                        verdict.score,
                        verdict.threshold,
                        verdict.reason,
                    )
                )
    if not results:
        raise ValueError("Choose at least one metric")
    return results
