"""Change the request/response mapping here. Specs only need ask(question)."""

import os
from pathlib import Path

import httpx

DATA = Path(__file__).parent / "data"


def demo(question):
    """Local test double independent of the golden dataset."""
    for sentence in (DATA / "policy.txt").read_text(encoding="utf-8").splitlines():
        if any(
            topic in question.lower() and topic in sentence
            for topic in ("annual leave", "study leave")
        ):
            return {
                "answer": sentence.split(" of ")[0].split(" ", 2)[2],
                "evidence": sentence,
                "docs": [sentence],
            }
    return {"answer": "I don't know", "evidence": "", "docs": []}


def api(question):
    """Adapt these fields for your service. Keep credentials in the environment."""
    url = os.environ["RAG_URL"]
    token = os.getenv("RAG_TOKEN")
    if token and not url.startswith("https://"):
        raise ValueError("Use HTTPS for authenticated requests")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = httpx.post(url, json={"question": question}, headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


def connect(target):
    if target == "demo":
        return demo
    if target == "api":
        return api
    if target == "hsrag":
        import hsrag

        return hsrag.from_file(os.getenv("RAG_FILE", str(DATA / "policy.txt"))).ask
    if target == "custom":
        from custom import ask

        return ask
    raise ValueError(f"Unknown target {target!r}")
