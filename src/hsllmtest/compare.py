"""Compare saved HSLLMTest results without calling the provider."""

from .display import value as fmt, gate, sample_text, label as metric_label
import json
import math
from pathlib import Path
from statistics import mean
from .report import esc
from . import dashboard

HELP = {
    "correctness": "Semantic match to the reference using G-Eval.",
    "latency": "Slowest application request per case.",
    "cost": "Highest reported USD per request.",
    "consistency": "Share in the largest answer group.",
    "faithfulness": "Does the retrieved text support the answer?",
    "answer_relevancy": "Does the answer address the question?",
    "context_relevancy": "How much retrieved information helps answer the question?",
    "exact": "Does the answer match the reference?",
    "evidence": "Does the quote appear in a retrieved passage?",
    "hallucination": "Agreement with trusted context. Higher is better in DeepEval 4.3.7.",
}


def read(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = {}
    for r in data["cases"]:
        key = r["id"]
        if (
            key in rows
            or r["status"] not in ("passed", "failed")
            or not r.get("scores")
        ):
            raise ValueError(f"Duplicate or unscored case {key} in {path}")
        scores = {s["name"]: s for s in r["scores"]}
        if len(scores) != len(r["scores"]) or not all(
            math.isfinite(s["score"]) for s in scores.values()
        ):
            raise ValueError(f"Invalid scores for {key}")
        rows[key] = {**r, "metrics": scores}
    if not rows:
        raise ValueError("No cases to compare")
    return data["run"], rows


def compare(inputs, output, title="Run comparison", *, allure=False):
    if len(inputs) < 2:
        raise ValueError("Provide at least two runs")
    companion = Path(output).with_name("allure.html")
    if allure and companion.resolve() == Path(output).resolve():
        raise ValueError("Choose a dashboard filename other than allure.html")
    labels = []
    groups = []
    for item in inputs:
        label, sep, path = item.partition("=")
        if not sep or not label or label in labels:
            raise ValueError("Use distinct LABEL=path arguments")
        if Path(path).resolve() == Path(output).resolve() or (
            allure and Path(path).resolve() == companion.resolve()
        ):
            raise ValueError("Output would overwrite input")
        meta, rows = read(path)
        if groups and rows.keys() != groups[0].keys():
            raise ValueError("Case IDs differ")
        labels.append(label)
        groups.append(rows)
        for key, r in rows.items():
            ref = groups[0][key]
            if any(r.get(f) != ref.get(f) for f in ("question", "expected")):
                raise ValueError(f"Question or reference differs for {key}")
            r["meta"] = meta
    first = groups[0]
    n = len(first)
    names = list(
        dict.fromkeys(m for g in groups for r in g.values() for m in r["metrics"])
    )
    html = (
        STYLE.replace("</style>", dashboard.CSS + "</style>")
        + f"<main><header>HSLLMTEST &nbsp; / &nbsp; COMPARISON</header><h1>{esc(title)}</h1><p>{n} matched cases · {len(groups)} runs · {len(names)} metrics</p>"
    )

    html += dashboard.cards(labels, groups)

    def line(label, cells, hint=""):
        return (
            "<tr><th>"
            + esc(label)
            + "<small>"
            + esc(hint)
            + "</small></th>"
            + "".join("<td>" + v + "</td>" for v in cells)
            + "</tr>"
        )

    html += (
        "<section><table><thead>"
        + line("Measure", list(map(esc, labels)))
        + "</thead><tbody>"
    )
    html += line(
        "Cases passed",
        [f"{sum(r['status'] == 'passed' for r in g.values())} / {n}" for g in groups],
        "All required checks",
    )
    if all(r.get("expected") for r in first.values()):
        html += line(
            "Exact answers",
            [
                f"{sum(r.get('answer') == r['expected'] for r in g.values())} / {n}"
                for g in groups
            ],
            "Literal match to reference",
        )
    for name in names:
        cells = []
        averages = []
        for g in groups:
            scores = [r["metrics"][name] for r in g.values() if name in r["metrics"]]
            if len(scores) != n:
                cells.append(f"Incomplete · {len(scores)}/{n} scored")
                continue
            avg = mean(s["score"] for s in scores)
            averages.append(avg)
            cells.append(
                f'<b>{fmt(name, avg)}</b><progress max="1" value="{sum(s["passed"] for s in scores) / n}"></progress><small>{sum(s["passed"] for s in scores)}/{n} passed</small>'
            )
        hint = HELP.get(name, "")
        if len(averages) == len(groups) and name not in ("cost", "latency"):
            hint += f" Change: {(averages[-1] - averages[0]) * 100:+.2f} pp"
        html += line(metric_label(name).capitalize(), cells, hint)
    if all("chunks" in r for g in groups for r in g.values()):
        html += line(
            "Retrieved characters",
            [
                f"{mean(sum(map(len, r['chunks'])) for r in g.values()):,.1f}"
                for g in groups
            ],
            "Average per question",
        )
    html += "</tbody></table></section><p>Values show mean scores. Bars show pass rates. Pass counts use each run’s own thresholds. Expand the checks below for verdicts and reasons.</p><h2>Inspect a question</h2>"
    html += dashboard.cases(labels, groups)
    for i, (key, base) in enumerate(first.items()):
        html += f"""<div class="case" {"" if not i else "hidden"}><h3>{esc(base["question"])}</h3><p>Expected · {esc(base.get("expected"))}</p><div class="grid">"""
        for label, g in zip(labels, groups):
            r = g[key]
            meta = r["meta"]
            html += f"""<article><b>{esc(label)} · {esc(r["status"])}</b><small>{esc(meta.get("model") or meta.get("target"))} · Judge {esc(meta.get("judge"))}</small><h3>{esc(r.get("answer"))}</h3>"""
            if r.get("evidence"):
                html += "<blockquote>" + esc(r["evidence"]) + "</blockquote>"
            for s in r["scores"]:
                state = "passed" if s["passed"] else "failed"
                html += f"""<details><summary class="{state}">{esc(metric_label(s["name"]))} · {fmt(s["name"], s["score"])} · {state}</summary>Threshold {gate(s["name"], s["threshold"])}<p>{esc(s.get("reason"))}</p></details>"""
            if r.get("samples"):
                html += (
                    "<details><summary>Requests</summary><ol>"
                    + "".join(
                        "<li>" + esc(sample_text(t)) + "</li>" for t in r["samples"]
                    )
                    + "</ol></details>"
                )
            if r.get("error") and r["error"] != "Failed":
                html += "<p>" + esc(r["error"]) + "</p>"
            if r.get("chunks"):
                html += (
                    f"<details open><summary>Retrieved passages ({len(r['chunks'])})</summary>"
                    + "".join(
                        "<blockquote>"
                        + (
                            esc(t).replace(
                                esc(r["evidence"]),
                                "<mark>" + esc(r["evidence"]) + "</mark>",
                            )
                            if r.get("evidence")
                            else esc(t)
                        )
                        + "</blockquote>"
                        for t in r["chunks"]
                    )
                    + "</details>"
                )
            html += "</article>"
        html += "</div></div>"
    html += dashboard.SCRIPT
    dest = Path(output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(html, encoding="utf-8")
    if allure:
        dashboard.export_allure(labels, groups, title, companion)


STYLE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>HSLLMTest comparison</title><style>
*{box-sizing:border-box}body{background:#f4f6f9;color:#132f45;font:16px/1.5 system-ui,sans-serif;margin:0}main{max-width:1140px;margin:auto;padding:32px 4%}
header{font:600 13px monospace;letter-spacing:.08em;padding-bottom:16px;border-bottom:1px solid #a8b9c6}h1{font-size:clamp(30px,4vw,44px);letter-spacing:-.04em;line-height:1.15;margin:28px 0 12px}h2{font-size:23px;margin:32px 0 8px}h3{margin:10px 0}p{margin:8px 0 18px}aside{padding:22px;background:#112e45;color:white;border-radius:14px;margin:20px 0}aside b{color:#84e7d0}aside p{margin:4px 0}
section,article{background:white;border:1px solid #d9e2e9;border-radius:14px;overflow:auto}
table{width:100%;border-collapse:collapse;min-width:620px}th,td{padding:13px 18px;width:22%;text-align:left;border-bottom:1px solid #e4eaf0}th:first-child{width:34%}thead{background:#e6edf4}small{display:block;color:#485f73;font-size:14px;font-weight:400}
.track{height:7px;background:#e8edf1;border-radius:6px;margin-top:5px}.track div{background:#087a73;height:100%;border-radius:6px}td:nth-child(3) .track div{background:#436daf}td:nth-child(4) .track div{background:#7558a6}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));gap:12px}article{padding:16px;overflow-wrap:anywhere}button{border:1px solid #a9bcc9;background:white;color:#16324a;padding:10px 14px;border-radius:9px;cursor:pointer;font:inherit;margin:0 4px 6px 0}button[aria-pressed=true]{color:white;background:#143b54}summary{cursor:pointer;font-weight:600}details{padding:12px 0;border-top:1px solid #e1e7ee;font-size:14px}.passed{color:#006d55}.failed{color:#ac3818}blockquote{margin:12px 0;padding:10px;background:#f1f5f8;font-size:14px;white-space:pre-line}footer{margin:28px 0;color:#475f72;font-size:14px}
@media(max-width:760px){.grid{grid-template-columns:1fr}th,td{padding:10px}table{min-width:520px}}
progress{display:block;width:100%;accent-color:#087a73}td,th{min-width:140px}thead{font-weight:bold}</style>"""
