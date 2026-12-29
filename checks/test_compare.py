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
