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
    assert (tmp_path / "results.xml").exists()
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
