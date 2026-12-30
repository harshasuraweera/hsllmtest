"""A portable, escaped HTML summary and a matching machine-readable run."""

from .display import value as fmt, gate, sample_text, label as metric_label
import json
from datetime import UTC, datetime
from html import escape


def esc(value):
    return escape(str(value if value is not None else "—"))


def write_report(directory, rows, meta):
    directory.mkdir(exist_ok=True, parents=True)
    meta["time"] = meta.get("time") or datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    (directory / "run.json").write_text(
        json.dumps({"run": meta, "cases": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    counts = {
        k: sum(r["status"] == k for r in rows) for k in ("passed", "failed", "skipped")
    }
    totals = {}
    cards = []
    for r in sorted(rows, key=lambda x: x["status"] != "failed"):
        state = r["status"]
        metrics = []
        for m in r.get("scores", []):
            totals.setdefault(m["name"], []).append(m)
            label = "passed" if m["passed"] else "failed"
            metrics.append(
                f'<tr><td>{esc(metric_label(m["name"]))}</td><td class="{label}">{label}</td><td>{fmt(m["name"], m["score"])}</td><td>{gate(m["name"], m["threshold"])}</td><td>{esc(m["reason"])}</td></tr>'
            )
        table = (
            "<table><thead><tr><th>Check</th><th>Result</th><th>Score</th><th>Threshold</th><th>Reason</th></tr></thead><tbody>"
            + "".join(metrics)
            + "</tbody></table>"
            if metrics
            else ""
        )
        chunks = "".join(
            f"<pre>Passage {i}\n{esc(t)}</pre>"
            for i, t in enumerate(r.get("chunks", []), 1)
        )
        observations = "".join(
            "<li>" + esc(sample_text(s)) + "</li>" for s in r.get("samples", [])
        )
        if observations:
            chunks = "<b>Application requests</b><ol>" + observations + "</ol>" + chunks
        failure = (
            f'<p class="failed">{esc(r["error"])}</p>'
            if r.get("error") and (not metrics or r["error"] != "Failed")
            else ""
        )
        duration = f"Test time · {esc(r['ms'])} ms" if r.get("ms") is not None else ""
        cards.append(f"""<details data-state="{state}" {"open" if state == "failed" else ""}><summary><b class="{state}">{state.upper()}</b> <code>{esc(r["id"])}</code> {esc(r["question"])} <time>{duration}</time></summary>
<section>{failure}<div class="pair"><div>Expected<strong>{esc(r.get("expected"))}</strong></div><div>Actual<strong>{esc(r.get("answer"))}</strong></div></div>
<p>Evidence · {esc(r.get("evidence") or "—")}</p><p>Reference · {esc(r.get("source") or "—")} &nbsp; Retrieved chunks · {esc(r.get("documents"))}</p>{table}{chunks}</section></details>""")
    from .compare import HELP

    bars = ""
    for name, values in totals.items():
        passed = sum(v["passed"] for v in values)
        avg = sum(v["score"] for v in values) / len(values)
        fraction = passed / len(values)
        bars += f'<div>{esc(metric_label(name))} <b>{fmt(name, avg)}</b><progress max="1" value="{fraction}"></progress><small>{passed}/{len(values)} passed · {len(rows) - len(values)} unscored</small><p>{esc(HELP.get(name, ""))}</p></div>'
    status = (
        "Passed"
        if meta["exit"] == 0
        else "Failed"
        if meta["exit"] == 1
        else "Incomplete"
    )
    import math

    samples = [s for row in rows for s in row.get("samples", [])]
    summary = ""
    if samples and all("latency_ms" in s for s in samples):
        ms = sorted(s["latency_ms"] for s in samples)
        summary = f"<h2>{len(ms)} application requests</h2><p>" + " · ".join(
            f"P{q} {fmt('latency', ms[math.ceil(len(ms) * q / 100) - 1])}"
            for q in (50, 95, 99)
        )
        if all("cost_usd" in s for s in samples):
            summary += f" · Total {fmt('cost', sum(s['cost_usd'] for s in samples))}"
        summary += "</p>"
    head = f"""<header>HSLLMTEST &nbsp; / &nbsp; RUN REPORT <time>{meta["time"]}</time></header>
<h1>{esc(meta["suite"])} <small> / {status}</small></h1>
<p>Target · {esc(meta.get("target"))} &nbsp; Model · {esc(meta.get("model"))} &nbsp; Judge · {esc(meta.get("judge"))}</p>
<h2>{len(rows)} cases &nbsp; <span class="passed">{counts["passed"]} passed</span> &nbsp; <span class="failed">{counts["failed"]} failed</span> &nbsp; {counts["skipped"]} skipped</h2>
{summary}<p>{esc(meta.get("note", ""))}</p><h2>Mean scores by check</h2><p>Values average case scores. Bars show pass rates. Latency and cost use the slowest and most expensive request per case. Open a question below to see thresholds, reasons and evidence.</p><div class="bars">{bars}</div>"""
    html = (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HSLLMTest run</title>
<style>
*{box-sizing:border-box}body{font:15px/1.55 system-ui,sans-serif;background:#f5f7fa;color:#14273d;margin:0 auto;padding:4vw;max-width:1180px;overflow-wrap:anywhere}
header{font:600 13px monospace;color:#43566e;border-bottom:2px solid #1b3956;padding-bottom:18px}time{float:right;font:13px monospace;color:#56667a}
h1{font-size:clamp(26px,5vw,42px);margin-bottom:0}small,p{color:#53657b}h2{font-size:18px;margin:26px 0}
.passed{color:#087451}.failed{color:#b32736}.skipped{color:#82620d}
.bars,.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:16px}
.bars>div{padding:16px;background:white;border:1px solid #dae3eb;border-radius:10px}.bars b{float:right}progress{width:100%;accent-color:#0b886a;display:block;margin-top:6px}
nav{margin:32px 0 14px;display:flex;gap:12px}input{flex:1;min-width:0}input,select,details{font:inherit;background:white;padding:11px 15px;border:1px solid #d6dfe8;border-radius:8px}
details{padding:0;margin:10px 0}summary{cursor:pointer;padding:17px}summary b,code{font:600 13px monospace;margin-right:14px}
section{padding:18px;border-top:1px solid #dfe6ed;overflow:auto}strong{display:block;font-size:18px}table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:9px;border-bottom:1px solid #dfe6ed}pre{white-space:pre-wrap}
</style><main>"""
        + head
        + """<nav><input type="search" aria-label="Find cases" placeholder="Search questions, answers and reasons"><select aria-label="Result"><option value="">All results</option><option>failed</option><option>passed</option><option>skipped</option></select></nav>"""
        + "".join(cards)
        + """</main>
<script>
const q=document.querySelector('input'),state=document.querySelector('select');
function filter(){for(const row of document.querySelectorAll('details'))row.hidden=!!((state.value&&state.value!==row.dataset.state)||!row.textContent.toLowerCase().includes(q.value.toLowerCase()))}
q.oninput=state.onchange=filter;
</script></html>"""
    )
    (directory / "index.html").write_text(html, encoding="utf-8")


def rebuild(path, allure=False):
    """Refresh HTML in the run directory without making model requests."""
    from pathlib import Path
    from .dashboard import export_allure

    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    directory = path.parent
    if path.name != "run.json":
        raise ValueError("Choose a saved run.json")
    rows = data["cases"]
    meta = data["run"]
    # Keep the original JSON unchanged.
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        write_report(Path(tmp), rows, dict(meta))
        (directory / "index.html").write_bytes((Path(tmp) / "index.html").read_bytes())
    if allure:
        export_allure(
            [meta["suite"]],
            [{r["id"]: {**r, "scores": r.get("scores", [])} for r in rows}],
            meta["suite"],
            directory / "allure.html",
        )
