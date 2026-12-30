"""Portable comparison components and optional Allure 3 renderer."""

from .display import value as fmt, gate, sample_text, label as metric_label
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid5, NAMESPACE_URL
from .report import esc


def cards(labels, groups):
    html = '<div class="grid">'
    for label, g in zip(labels, groups):
        count = sum(r["status"] == "passed" for r in g.values())
        rate = count / len(g)
        html += f'<article class="card"><div class="ring" style="background:conic-gradient(#098570 {rate:.2%},#e6735b 0)"><b>{rate:.0%}</b></div><div><small>{esc(label)}</small><strong>{count} / {len(g)} passed</strong><small>{len(g) - count} failed</small></div></article>'
    return html + "</div><h2>Quality gates</h2>"


def cases(labels, groups):
    html = (
        """<input id="query" type="search" aria-label="Search cases" placeholder="Search ID or question">
<select id="filter" aria-label="Filter by result"><option value="">All cases</option><option value="fixed">Failed → Passed</option><option value="regressed">Passed → Failed</option><option value="failed">Still failing</option><option value="passed">Still passing</option></select>
<small>Changes compare the first and last runs. Select a case to inspect its answers.</small>
<section><table><thead><tr><th>Question</th>"""
        + "".join("<th>" + esc(x) + "</th>" for x in labels)
        + "</tr></thead><tbody>"
    )
    for i, (key, r) in enumerate(groups[0].items()):
        a, b = r["status"], groups[-1][key]["status"]
        change = a if a == b else ("fixed" if b == "passed" else "regressed")
        html += f'<tr data-change="{change}" onclick="choose({i},true)"><td><button>{esc(key)}</button><small>{esc(r["question"])}</small></td>'
        for g in groups:
            row = g[key]
            status = row["status"]
            html += f'<td><strong class="{status}">{status.title()}</strong><small>{esc(row.get("answer"))}</small></td>'
        html += "</tr>"
    return (
        html
        + '</tbody></table></section><p id="empty" hidden>No matching cases</p><div id="detail">'
    )


SCRIPT = """</div></main><script>
const rows=[...document.querySelectorAll('tr[data-change]')], query=document.querySelector('#query'), filter=document.querySelector('#filter');
function choose(i,scroll){
 document.querySelectorAll('.case').forEach((x,j)=>x.hidden=i!==j);
 rows.forEach((row,j)=>row.querySelector('button').setAttribute('aria-pressed',String(i===j)));
 document.querySelector('#empty').hidden=i!==-1;
 if(scroll)document.querySelector('#detail').scrollIntoView({behavior:'smooth'});
}
function update(){
 rows.forEach(row=>row.hidden=(!row.cells[0].textContent.toLowerCase().includes(query.value.toLowerCase()) || (filter.value && filter.value!==row.dataset.change)));
 choose(rows.findIndex(row=>!row.hidden));
}
query.oninput=filter.onchange=update;update();
</script></html>"""
CSS = """.card{display:flex;gap:18px;align-items:center}.card strong{font-size:22px}.ring{width:74px;height:74px;flex-shrink:0;border-radius:50%;display:grid;place-items:center}.ring b{background:white;width:56px;height:56px;display:grid;place-items:center}input,select{padding:10px;border:1px solid #a9bcc9;border-radius:7px;margin:0 8px 10px 0;font:inherit;max-width:100%}section{margin:14px 0}tr[data-change]{cursor:pointer}tr[data-change]:hover{background:#edf5ff}mark{background:#bcf2df;color:#114634}"""


def export_allure(labels, groups, title, dest):
    npx = shutil.which("npx")
    if not npx:
        raise ValueError(
            "Allure HTML requires Node.js with npx. The dashboard works without --allure."
        )
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        raw = root / "allure-results"
        raw.mkdir()
        for label, g in zip(labels, groups):
            for key, row in g.items():
                uid = str(uuid5(NAMESPACE_URL, json.dumps([label, key])))
                steps = []
                for s in row["scores"]:
                    steps.append(
                        dict(
                            name=f"{metric_label(s['name']).title()} · {fmt(s['name'], s['score'])} · {gate(s['name'], s['threshold'])}",
                            status="passed" if s["passed"] else "failed",
                            statusDetails=dict(message=s.get("reason") or ""),
                        )
                    )
                for index, step in enumerate(steps):
                    reason = step["statusDetails"]["message"]
                    if reason:
                        filename = f"{uid}-{index}-attachment.txt"
                        (raw / filename).write_text(reason, encoding="utf-8")
                        step["attachments"] = [
                            dict(
                                name="Evaluation reason",
                                source=filename,
                                type="text/plain",
                            )
                        ]
                samples = row.get("samples", [])
                if samples:
                    steps.append(
                        dict(
                            name=f"Application requests ({len(samples)})",
                            status="passed",
                            steps=[
                                dict(name=sample_text(sample), status="passed")
                                for sample in samples
                            ],
                        )
                    )
                description = "\n\n".join(
                    [
                        f"{field.title()}: {row.get(field) or '—'}"
                        for field in ("question", "expected", "answer", "evidence")
                    ]
                    + list(row.get("chunks", []))
                    + [sample_text(s) for s in samples]
                    + [row.get("note", "")]
                )
                result = dict(
                    uuid=uid,
                    historyId=uid,
                    fullName=label + "." + key,
                    name=key + " · " + row["question"],
                    description=description,
                    status=row["status"],
                    stage="finished",
                    labels=[
                        dict(name="suite", value=label),
                        dict(name="feature", value="RAG quality"),
                        dict(name="severity", value="normal"),
                    ],
                    parameters=[dict(name="Requests", value=str(len(samples)))]
                    if samples
                    else [],
                    steps=steps,
                )
                if row["status"] == "failed":
                    result["statusDetails"] = dict(
                        message="\n".join(
                            s["name"] for s in steps if s["status"] == "failed"
                        )
                        or row.get("error")
                        or "Case failed"
                    )
                (raw / (uid + "-result.json")).write_text(
                    json.dumps(result), encoding="utf-8"
                )
        config = dict(
            name=title, plugins={"awesome": {"options": {"singleFile": True}}}
        )
        (root / "allurerc.json").write_text(json.dumps(config), encoding="utf-8")
        proc = subprocess.run(
            [
                npx,
                "--yes",
                "allure@3.34.1",
                "generate",
                "allure-results",
                "-c",
                "allurerc.json",
                "-o",
                "report",
            ],
            cwd=root,
        )
        if proc.returncode:
            raise ValueError(
                "Allure generation failed. Check Node.js and npm connectivity."
            )
        shutil.copyfile(root / "report/index.html", dest)
