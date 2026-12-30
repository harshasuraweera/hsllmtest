import subprocess
import sys

import pytest

from hsllmtest.cli import init


def run(path, *args):
    return subprocess.run(
        [sys.executable, "-m", "hsllmtest", *args],
        cwd=path,
        check=False,
        capture_output=True,
        text=True,
    )


def test_init_and_test(tmp_path):
    assert run(tmp_path, "init").returncode == 0
    result = run(tmp_path, "test", "-q")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 passed" in result.stdout
    assert (tmp_path / "report.html").stat().st_size > 0
    assert not (tmp_path / "results.xml").exists()
    policy = tmp_path / "data/policy.txt"
    policy.write_text(policy.read_text().replace("14 days", "30 days"))
    assert run(tmp_path, "test", "-q").returncode == 1


def test_collision(tmp_path):
    file = tmp_path / "README.md"
    file.write_text("mine")
    with pytest.raises(FileExistsError):
        init(tmp_path)
    assert list(tmp_path.iterdir()) == [file]
    assert file.read_text() == "mine"


def test_custom(tmp_path):
    root = tmp_path / "my suite"
    init(root)
    (root / "custom.py").write_text(
        'def ask(q): return "14 days" if "annual" in q else "3 days"'
    )
    result = run(root, "test", "--target", "custom", "--answers-only", "-q")
    assert result.returncode == 0, result.stdout + result.stderr


def test_generate(tmp_path):
    init(tmp_path)
    assert run(tmp_path, "generate", "data/policy.txt", "--count", "2").returncode == 0
    assert (tmp_path / "draft.json").read_bytes() == (
        tmp_path / "data/golden.json"
    ).read_bytes()
    assert run(tmp_path, "generate", "data/policy.txt").returncode != 0


def test_missing_project(tmp_path):
    assert run(tmp_path, "test").returncode == 2


def test_suites_and_replay(tmp_path):
    import json

    init(tmp_path)
    assert run(tmp_path, "test", "--suite", "smoke", "-q").returncode == 0
    report = tmp_path / "results/run.json"
    assert len(json.loads(report.read_text())["cases"]) == 1
    result = run(tmp_path, "test", "--target", "replay", "-q")
    assert result.returncode == 1, result.stdout + result.stderr
    rows = json.loads(report.read_text())["cases"]
    assert rows[0]["answer"] == "30 days"
    assert [r["passed"] for r in rows[0]["scores"]] == [False, True]
    assert "chunks" not in rows[0]
    assert run(tmp_path, "test", "--suite", "quality", "-q").returncode != 0
    assert run(tmp_path, "test", "--tag", "missing").returncode != 0


def test_custom_registry(tmp_path):
    init(tmp_path)
    result = run(
        tmp_path, "test", "--suite", "smoke", "--metrics", "custom:strict", "-q"
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "Exact Match" in (tmp_path / "results/index.html").read_text()


def test_tags(tmp_path):
    init(tmp_path)
    (tmp_path / "custom.py").write_text('def ask(q): return "hello"')
    result = run(
        tmp_path,
        "test",
        "--suite",
        "chat",
        "--tag",
        "translation",
        "--target",
        "custom",
        "-q",
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "1 passed" in result.stdout


def test_repeated_local(tmp_path):
    init(tmp_path)
    result = run(
        tmp_path, "test", "--suite", "full", "--metrics", "consistency,cost,latency"
    )
    assert result.returncode == 0, result.stdout + result.stderr
    import json

    rows = json.loads((tmp_path / "results/run.json").read_text())["cases"]
    assert len(rows[0]["samples"]) == 3
