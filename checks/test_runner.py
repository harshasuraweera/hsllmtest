import httpx
import pytest

from adapters import api, demo
from assertions import expect


def test_string():
    expect("  Hello World ").to_answer("hello world").to_contain("WORLD")


def test_wrong_answer():
    with pytest.raises(AssertionError):
        expect("30 days").to_answer("14 days")


def test_invalid_evidence():
    with pytest.raises(AssertionError):
        expect({"answer": "14", "docs": ["30"], "evidence": "14"}).to_have_evidence(
            "Days?"
        )


def test_missing():
    with pytest.raises(ValueError):
        expect({})


def test_api(monkeypatch):
    monkeypatch.setenv("RAG_URL", "https://example.invalid/test")
    monkeypatch.delenv("RAG_TOKEN", raising=False)

    def post(url, json, **kwargs):
        return httpx.Response(
            200, json=demo(json["question"]), request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx, "post", post)
    expect(api("Annual leave?")).to_answer("14 days").to_have_evidence("Annual leave?")
