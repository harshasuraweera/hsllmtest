"""Shared units and threshold directions."""


def value(name, x):
    if name == "latency":
        return f"{x:,.1f} ms"
    if name == "cost":
        return f"${x:.8f}"
    return f"{x:.2%}"


def gate(name, x):
    return ("≤ " if name in ("latency", "cost") else "≥ ") + value(name, x)


def sample_text(s):
    return " · ".join(
        [
            str(s.get("answer", "")),
            *(
                value(n, s[k])
                for k, n in [("latency_ms", "latency"), ("cost_usd", "cost")]
                if k in s
            ),
            *(
                [f"{s['input_tokens']} in / {s['output_tokens']} out"]
                if "input_tokens" in s and "output_tokens" in s
                else []
            ),
        ]
    )


def label(name):
    return {
        "hallucination": "Hallucination check (agreement)",
        "bias": "Bias check (unbiased)",
        "toxicity": "Toxicity check (non-toxic)",
    }.get(name, name.replace("_", " "))
