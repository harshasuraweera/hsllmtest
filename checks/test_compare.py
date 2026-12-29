import json
import pytest
from hsllmtest.cli import main
from hsllmtest.report import write_report


def test_compare(tmp_path):
    row = dict(
        id="a",
        status="passed",
        question="<script>bad",
        expected="yes",
        answer="yes",
        ms=3,
        chunks=["<i>"],
        scores=[
            dict(
                name="faithfulness", passed=True, score=0.8, threshold=0.7, reason="ok"
            )
        ],
    )
    write_report(tmp_path, [row], {"suite": "x", "exit": 0})
    path = tmp_path / "run.json"
    assert "80.00%" in (tmp_path / "index.html").read_text()
    out = tmp_path / "summary.html"
    second = tmp_path / "b.json"
    second.write_bytes(path.read_bytes())
    args = ["compare", f"A={path}", f"B={second}", "-o", str(out)]
    assert main(args) == 0
    html = out.read_text()
    assert "80.00%" in html and "<script>bad" not in html and "&lt;i&gt;" in html
    data = json.loads(second.read_text())
    data["cases"][0]["expected"] = "no"
    second.write_text(json.dumps(data))
    with pytest.raises(SystemExit):
        main(args)


def test_dashboard_allure(tmp_path, monkeypatch):
    from hsllmtest import dashboard

    def render(args, cwd):
        raw = list((cwd / "allure-results").glob("*.json"))
        assert len(raw) == 2
        assert {json.loads(p.read_text())["status"] for p in raw} == {
            "failed",
            "passed",
        }
        (cwd / "report").mkdir()
        (cwd / "report/index.html").write_text("ok")
        return type("Process", (), {"returncode": 0})

    monkeypatch.setattr(dashboard.shutil, "which", lambda _: "npx")
    monkeypatch.setattr(dashboard.subprocess, "run", render)
    runs = []
    for label, passed in [("before", False), ("after", True)]:
        row = dict(
            id="A",
            question="Why?",
            status="passed" if passed else "failed",
            evidence="<x>",
            chunks=["<x>"],
            scores=[dict(name="exact", passed=passed, threshold=1, score=int(passed))],
        )
        path = tmp_path / (label + ".json")
        path.write_text(json.dumps(dict(run={}, cases=[row])))
        runs.append(label + "=" + str(path))
    page = tmp_path / "index.html"
    main(["compare", *runs, "--allure", "-o", str(page)])
    assert (tmp_path / "allure.html").read_text() == "ok"
    assert 'data-change="fixed"' in page.read_text()
    assert "<mark>&lt;x&gt;</mark>" in page.read_text()
