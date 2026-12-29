"""Normalize live SDK objects and saved JSON without importing provider SDKs."""

import json
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Reply:
    answer: str
    evidence: str = ""
    docs: tuple = ()


def _value(obj, field):
    return obj.get(field) if isinstance(obj, Mapping) else getattr(obj, field, None)


def _parts(items):
    return "".join(x if isinstance(x, str) else _value(x, "text") or "" for x in items)


def normalize(reply):
    """Accept plain text, an SDK result or an application response."""
    if isinstance(reply, str):
        text = reply
    else:
        text = (
            _value(reply, "answer")
            or _value(reply, "output_text")
            or _value(reply, "text")
            or _value(reply, "content")
        )
        if not text and (choices := _value(reply, "choices")):
            text = _value(_value(choices[0], "message"), "content")
        if not text and (candidates := _value(reply, "candidates")):
            text = _parts(_value(_value(candidates[0], "content"), "parts") or [])
        if not text and (outputs := _value(reply, "output")):
            text = "".join(
                _parts(_value(o, "content") or [])
                for o in outputs
                if _value(o, "type") == "message"
            )
        if isinstance(text, list):
            text = _parts(text)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("No answer text. Map this response in adapters.py.")
    evidence = _value(reply, "evidence") or ""
    if text.strip().startswith("{") and not _value(reply, "answer"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict) and "answer" in data:
            # Generated text cannot establish which chunks retrieval actually returned.
            text = data["answer"]
            evidence = data.get("evidence", evidence)
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Empty structured answer")
    docs = _value(reply, "docs")
    if docs is None:
        docs = _value(reply, "retrieval_context")
    if docs is None:
        docs = _value(reply, "source_documents")
    if isinstance(docs, (str, Mapping)):
        docs = [docs]
    return Reply(text, evidence, tuple(docs or ()))


def provider(target, model):
    if not model:
        raise ValueError("Supply --model MODEL_ID for this provider.")
    if target == "openai":
        from openai import OpenAI

        client = OpenAI()
        return lambda q: client.responses.create(model=model, input=q, store=False)
    if target == "gemini":
        from google import genai

        client = genai.Client()
        return lambda q: client.models.generate_content(model=model, contents=q)
    raise ValueError(f"Unknown provider {target}")
