from pathlib import Path

import hsgolden
import pytest

from adapters import DATA, connect


def pytest_addoption(parser):
    parser.addoption(
        "--target", default="demo", choices=["demo", "api", "hsrag", "custom"]
    )
    parser.addoption("--golden", default=str(DATA / "golden.json"))
    parser.addoption("--answers-only", action="store_true")


@pytest.fixture(scope="session")
def ask(pytestconfig):
    return connect(pytestconfig.getoption("--target"))


def pytest_generate_tests(metafunc):
    if "golden" in metafunc.fixturenames:
        cases = hsgolden.load(Path(metafunc.config.getoption("--golden")))
        metafunc.parametrize(
            "golden", cases.records, ids=[f"case-{i}" for i in range(1, len(cases) + 1)]
        )
