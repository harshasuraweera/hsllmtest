import json
import pytest
from hsllmtest import capture, evaluate, token_cost
from hsllmtest.metrics import select
from hsllmtest.report import write_report
from dataclasses import asdict


def test_repeated():
    replies = iter(["14 days", "14 DAYS", "30 days"])
    first, samples = capture(
        lambda q: dict(answer=next(replies), input_tokens=100, output_tokens=20),
        "leave",
        3,
        dict(input_per_million=0.3, output_per_million=2.5),
    )
    assert len(select(["full"])) == 9
    assert samples[0]["cost_usd"] == pytest.approx(0.00008)
    samples[0]["latency_ms"] = 4001
    scores = evaluate(
        "leave", first, metrics="latency,cost,consistency", samples=samples
    )
    assert [s.passed for s in scores] == [False, True, False]
    assert scores[2].score == 2 / 3


def test_missing_cost():
    with pytest.raises(ValueError, match="cost_usd"):
        evaluate("q", "a", metrics="cost", samples=[{}])
    with pytest.raises(ValueError):
        token_cost(None, 2, input_per_million=1, output_per_million=1)


def test_report_units(tmp_path):
    samples = [dict(answer="yes", latency_ms=2000, cost_usd=0.0001)]
    scores = evaluate("q", "yes", metrics="latency,cost", samples=samples)
    write_report(
        tmp_path,
        [
            dict(
                id="a",
                question="q",
                status="passed",
                samples=samples,
                scores=list(map(asdict, scores)),
            )
        ],
        dict(suite="unit", exit=0),
    )
    html = (tmp_path / "index.html").read_text()
    assert "$0.00010000" in html and "2,000.0 ms" in html


def test_rebuild_and_consistency_groups(tmp_path, monkeypatch):
    from hsllmtest import metrics
    from hsllmtest.report import rebuild

    monkeypatch.setattr(
        metrics,
        "evaluate",
        lambda *a, **k: [metrics.Result("correctness", True, 1, 0.9, "equivalent")],
    )
    samples = [dict(answer=a) for a in ["14 days", "fourteen days"]]
    score = evaluate(
        "q", "14 days", metrics="consistency", samples=samples, judge="fake"
    )[0]
    assert score.score == 1
    write_report(
        tmp_path,
        [dict(id="a", status="passed", question="q", scores=[asdict(score)])],
        dict(suite="s", exit=0),
    )
    old = (tmp_path / "run.json").read_bytes()
    rebuild(tmp_path / "run.json")
    assert (tmp_path / "run.json").read_bytes() == old
