"""Local checks and optional DeepEval measurements."""

import math
from dataclasses import dataclass

import hseval

from .outputs import normalize

# Each entry specifies the DeepEval class, required fields and default threshold.
METRICS = {
    "latency": (None, "", 3000),
    "cost": (None, "", 0.01),
    "consistency": (None, "", 0.9),
    "correctness": ("GEval", "expected", 0.9),
    "exact": (None, "expected", 1.0),
    "contains": (None, "expected", 1.0),
    "evidence": (None, "docs", 1.0),
    "faithfulness": ("FaithfulnessMetric", "docs", 0.7),
    "answer_relevancy": ("AnswerRelevancyMetric", "", 0.7),
    "context_relevancy": ("ContextualRelevancyMetric", "docs", 0.7),
    "context_precision": ("ContextualPrecisionMetric", "docs expected", 0.7),
    "context_recall": ("ContextualRecallMetric", "docs expected", 0.7),
    "hallucination": ("HallucinationMetric", "context", 0.7),
    "bias": ("BiasMetric", "", 0.7),
    "toxicity": ("ToxicityMetric", "", 0.7),
    "summarization": ("SummarizationMetric", "", 0.7),
}
GROUPS = {
    "full": [
        "context_precision",
        "context_recall",
        "faithfulness",
        "answer_relevancy",
        "correctness",
        "hallucination",
        "latency",
        "cost",
        "consistency",
    ],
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
    samples=None,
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
            if (
                not math.isfinite(limit)
                or limit < 0
                or (limit > 1 and name not in ("latency", "cost"))
            ):
                raise ValueError(f"Invalid threshold for {name}")
            if name in ("latency", "cost", "consistency"):
                if (
                    name == "consistency"
                    and judge
                    and samples
                    and len(samples) > 1
                    and len({" ".join(x["answer"].casefold().split()) for x in samples})
                    > 1
                ):
                    # Compare each distinct answer to the representative of each cluster.
                    clusters = []
                    for item in samples:
                        text = item["answer"]
                        for cluster in clusters:
                            if (
                                text == cluster[0]
                                or evaluate(
                                    question,
                                    text,
                                    expected=cluster[0],
                                    metrics=["correctness"],
                                    judge=judge,
                                    thresholds={"correctness": 0.9},
                                )[0].passed
                            ):
                                cluster.append(text)
                                break
                        else:
                            clusters.append([text])
                    count = max(map(len, clusters))
                    score = count / len(samples)
                    results.append(
                        Result(
                            name,
                            score >= limit,
                            score,
                            limit,
                            f"{count}/{len(samples)} answers in the largest semantic group (G-Eval ≥ 90%)",
                        )
                    )
                else:
                    results.append(observed(name, samples, limit))
                continue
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
                if name == "correctness":
                    from deepeval.test_case import SingleTurnParams as P

                    metric = library.GEval(
                        name="Correctness",
                        model=model,
                        threshold=limit,
                        evaluation_params=[P.INPUT, P.ACTUAL_OUTPUT, P.EXPECTED_OUTPUT],
                        evaluation_steps=[
                            "Compare the answer to the reference in the context of the question.",
                            "Accept equivalent wording and units. Give full credit for an equivalent answer.",
                            "Penalize incorrect quantities, contradictions, missing necessary facts or invented facts.",
                        ],
                    )
                else:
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


def observed(name, samples, limit):
    """Performance budgets apply to the worst observed request."""
    from collections import Counter

    if not samples:
        raise ValueError(f"{name} requires captured samples")
    if name == "consistency":
        if len(samples) < 2:
            raise ValueError("Consistency needs at least two answers")
        answers = [" ".join(s["answer"].casefold().split()) for s in samples]
        if not all(answers):
            raise ValueError("Missing answer in repeat")
        n = max(Counter(answers).values())
        score = n / len(samples)
        return Result(
            name,
            score >= limit,
            score,
            limit,
            f"{n}/{len(samples)} answers agree after case and whitespace normalization",
        )
    field = "latency_ms" if name == "latency" else "cost_usd"
    values = [s.get(field) for s in samples]
    if any(
        type(v) not in (float, int) or not math.isfinite(v) or v < 0 for v in values
    ):
        raise ValueError(
            f"Provide a nonnegative {field} for each request. Missing values are not zero."
        )
    score = max(values)
    return Result(
        name,
        score <= limit,
        score,
        limit,
        f"Maximum {field} across {len(values)} requests. Mean {sum(values) / len(values):.8g}",
    )


def capture(ask, question, repeats=1, pricing=None):
    """Time only the application. Return its first reply and repeated observations."""
    import time

    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    samples = []
    for i in range(repeats):
        start = time.perf_counter()
        reply = ask(question)
        elapsed = (time.perf_counter() - start) * 1000
        if i == 0:
            first = reply
        sample = dict(answer=normalize(reply).answer, latency_ms=elapsed)
        for key in ("cost_usd", "input_tokens", "output_tokens"):
            value = (
                reply.get(key) if isinstance(reply, dict) else getattr(reply, key, None)
            )
            if value is not None:
                sample[key] = value
        if pricing is not None and "cost_usd" not in sample:
            usage = getattr(reply, "usage", None) or getattr(
                reply, "usage_metadata", None
            )
            if usage is not None:

                def get(k):
                    return (
                        usage.get(k)
                        if isinstance(usage, dict)
                        else getattr(usage, k, None)
                    )

                if get("prompt_token_count") is not None:
                    sample.update(
                        input_tokens=get("prompt_token_count"),
                        output_tokens=get("total_token_count")
                        - get("prompt_token_count"),
                    )
                else:
                    sample.update(
                        input_tokens=get("input_tokens"),
                        output_tokens=get("output_tokens"),
                    )
            sample["cost_usd"] = token_cost(
                sample.get("input_tokens"), sample.get("output_tokens"), **pricing
            )
        samples.append(sample)
    return first, samples


def token_cost(input_tokens, output_tokens, *, input_per_million, output_per_million):
    """Estimate USD from provider token counts and caller-supplied rates."""
    if any(type(n) is not int or n < 0 for n in (input_tokens, output_tokens)):
        raise ValueError("Input and output token counts required for cost estimation")
    if any(
        type(n) not in (int, float) or not math.isfinite(n) or n < 0
        for n in (input_per_million, output_per_million)
    ):
        raise ValueError("Provide nonnegative USD rates per million tokens")
    return (
        input_tokens * input_per_million + output_tokens * output_per_million
    ) / 1_000_000
