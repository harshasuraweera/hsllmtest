"""Pytest integration, loaded only in projects created with hsllmtest init."""

import math
import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import hseval
import pytest

from .metrics import METRICS, evaluate, select
from .outputs import normalize
from .report import write_report


def pytest_addoption(parser):
    group = parser.getgroup("hsllmtest")
    group.addoption(
        "--target",
        default="demo",
        choices=["demo", "api", "hsrag", "custom", "openai", "gemini", "replay"],
    )
    group.addoption("--allure", action="store_true", help="Render Allure HTML via npx")
    group.addoption("--repeats", type=int)
    group.addoption("--suite", default=None)
    for name in ("golden", "tag", "case-id", "metrics", "judge", "model", "responses"):
        group.addoption("--" + name)
    group.addoption("--answers-only", action="store_true")
    group.addoption(
        "--include-docs",
        action="store_true",
        help="Include retrieved text in the detailed report",
    )


def pytest_configure(config):
    if not config.option.suite:
        config.option.suite = (
            "chat" if config.option.target in ("openai", "gemini") else "regression"
        )
    config.hs_rows = {}
    config.hs_settings = {}


def load(config):
    get = config.getoption
    suites = json.loads(Path("suites.json").read_text(encoding="utf-8"))
    suite = suites[get("--suite")]
    if set(suite) - {
        "file",
        "ids",
        "tags",
        "metrics",
        "thresholds",
        "repeats",
        "pricing",
    }:
        raise ValueError("Unknown suite setting. Check suites.json.")
    src = get("--golden") or suite["file"]
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError("Expected a JSON list of cases")
    ids = suite.get("ids", [])
    tags = suite.get("tags", [])
    if not isinstance(ids, list) or not isinstance(tags, list):
        raise TypeError("Suite ids and tags must be lists")
    rows = []
    seen = set()
    for i, row in enumerate(data, 1):
        ident = row.get("id", f"case-{i}")
        if not isinstance(ident, str) or not ident.strip() or ident in seen:
            raise ValueError(f"Invalid or duplicate case ID {ident!r}")
        seen.add(ident)
        labels = row.get("tags", [])
        if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
            raise ValueError(f"Invalid tags for {ident}")
        if ids and ident not in ids or tags and not set(tags).intersection(labels):
            continue
        if (
            get("--tag")
            and get("--tag") not in labels
            or get("--case-id")
            and get("--case-id") != ident
        ):
            continue
        q = row["question"]
        expected = row.get("expected", row.get("answer"))
        if (
            not isinstance(q, str)
            or not q.strip()
            or expected is not None
            and (not isinstance(expected, str) or not expected.strip())
        ):
            raise ValueError(f"Invalid question or expected answer for {ident}")
        rows.append(
            SimpleNamespace(
                id=ident,
                question=q,
                answer=expected,
                tags=labels,
                context=row.get("context")
                or ([row["evidence"]] if row.get("evidence") else None),
                source=row.get("source", ""),
                evidence=row.get("evidence", ""),
                chunk=row.get("chunk"),
            )
        )
    if set(ids) - seen:
        raise ValueError(f"Unknown case IDs: {set(ids) - seen}")
    if not rows:
        raise ValueError("No matching cases. Check the suite, tags and case IDs.")
    choices = get("--metrics")
    requested = (
        choices.split(",") if choices else suite.get("metrics", ["exact", "evidence"])
    )
    if not isinstance(requested, list) or not requested:
        raise ValueError("Metrics must be a nonempty list")
    custom = [x.strip()[7:] for x in requested if x.strip().startswith("custom:")]
    plain = [x for x in requested if not x.strip().startswith("custom:")]
    names = select(plain) if plain else []
    if get("--answers-only"):
        if choices:
            raise ValueError("Use --metrics or --answers-only separately")
        names = ["exact"]
        custom = []
    repeat = get("--repeats")
    if repeat is None:
        repeat = suite.get("repeats", 3 if "consistency" in names else 1)
    if type(repeat) is not int or repeat < 1 or ("consistency" in names and repeat < 2):
        raise ValueError("Use positive repeats, at least two for consistency")
    config.hs_repeats = repeat
    config.hs_pricing = suite.get("pricing")
    limits = suite.get("thresholds", {})
    for key, value in limits.items():
        if (
            key not in METRICS
            or (not METRICS[key][0] and key not in ("latency", "cost", "consistency"))
            or type(value) not in (int, float)
            or not math.isfinite(value)
            or value < 0
            or (value > 1 and key not in ("latency", "cost"))
        ):
            raise ValueError(f"Invalid threshold for {key}")
    if any(METRICS[n][0] for n in names):
        if not get("--judge"):
            raise ValueError(
                "Specify --judge openai:MODEL_ID or gemini:MODEL_ID. This can incur costs."
            )
        from importlib.util import find_spec

        if not find_spec("deepeval"):
            raise ValueError("Install 'hsllmtest[deepeval]' for judge metrics")
    config.hs_settings = {
        "metrics": names,
        "thresholds": limits,
        "judge": get("--judge"),
    }
    config.hs_factories = []
    if custom:
        from metric_registry import METRICS as registry

        for name in custom:
            if name not in registry:
                raise ValueError(f"Unknown metric {name} in metric_registry.py")
            config.hs_factories.append(registry[name])
    return rows


def pytest_generate_tests(metafunc):
    if "golden" in metafunc.fixturenames:
        try:
            cases = load(metafunc.config)
        except (KeyError, AttributeError, OSError, ValueError, TypeError) as exc:
            raise pytest.UsageError(f"Suite configuration: {exc}") from exc
        metafunc.parametrize("golden", cases, ids=[r.id for r in cases])


@pytest.fixture
def assess(request, golden):
    def check(reply, samples=None):
        result = normalize(reply)
        details = request.node.hs_details = {}
        details.update(
            answer=result.answer, evidence=result.evidence, documents=len(result.docs)
        )
        if samples:
            details["samples"] = samples
        if request.config.getoption("--include-docs"):
            details["chunks"] = hseval.case(golden.question, result).docs
        opts = request.config.hs_settings.copy()
        opts["metrics"] = [
            *opts["metrics"],
            *(f() for f in request.config.hs_factories),
        ]
        scores = evaluate(
            golden.question,
            result,
            expected=golden.answer,
            context=golden.context,
            samples=samples,
            **opts,
        )
        details["scores"] = [asdict(s) for s in scores]
        failures = [f"{s.name}: {s.reason}" for s in scores if not s.passed]
        if failures:
            pytest.fail(
                f"{golden.id} | {golden.question}\nExpected {golden.answer!r}, received {result.answer!r}\n"
                + "\n".join(failures),
                pytrace=False,
            )

    def run(ask):
        from .metrics import capture

        reply, samples = capture(
            ask, golden.question, request.config.hs_repeats, request.config.hs_pricing
        )
        check(reply, samples)
        return reply

    check.run = run
    return check


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    if report.when != "call" and report.passed:
        return
    case = getattr(getattr(item, "callspec", None), "params", {}).get("golden")
    row = item.config.hs_rows.setdefault(
        item.nodeid, {"id": item.nodeid, "question": item.name}
    )
    if case:
        row.update(
            id=case.id,
            question=case.question,
            expected=case.answer,
            source=case.source,
            tags=case.tags,
        )
    row.update(getattr(item, "hs_details", {}))
    row.update(status=report.outcome, ms=round(report.duration * 1000))
    if call.excinfo:
        row["error"] = call.excinfo.typename
        if isinstance(call.excinfo.value, AssertionError):
            row["error"] = str(call.excinfo.value)[:500]


def pytest_sessionfinish(session, exitstatus):
    c = session.config
    if c.option.collectonly or hasattr(c, "workerinput"):
        return
    write_report(
        Path("results"),
        list(c.hs_rows.values()),
        {
            "suite": c.getoption("--suite"),
            "target": c.getoption("--target"),
            "model": c.getoption("--model"),
            "judge": c.getoption("--judge"),
            "exit": int(exitstatus),
        },
    )
    print("\nHSLLMTest report: results/index.html")
    if c.getoption("--allure") and c.hs_rows:
        from .dashboard import export_allure

        rows = {
            key: {**row, "scores": row.get("scores", [])}
            for key, row in c.hs_rows.items()
        }
        export_allure(
            [c.getoption("--suite")], [rows], "HSLLMTest", Path("results/allure.html")
        )
        print("Allure report: results/allure.html")
