# HSLLMTest

A pytest starter project for LLM and RAG regression testing. Change one adapter when a service changes, keep reviewed cases in JSON and reuse the same assertions. The fixture and assertion style is inspired by Playwright. No browser is required.

## Run the offline demo

```sh
git clone https://github.com/harshasuraweera/hsllmtest.git
cd hsllmtest
python -m pip install -r requirements.txt
python -m pytest
```

Use Python 3.11+. Open `report.html` or consume `results.xml` in CI. The demo uses a fictional text policy and a deterministic stand-in. Change 14 to 30 in a local copy of `data/policy.txt` to see one failing case. Keep the golden file unchanged.

## Switch systems

| Target | Run | Setup |
| --- | --- | --- |
| Offline | `python -m pytest` | No key |
| HTTP | `python -m pytest --target api` | Set RAG_URL and optionally RAG_TOKEN for HTTPS |
| HSRag | `python -m pytest --target hsrag` | Install hsrag, set GOOGLE_API_KEY and optionally RAG_FILE |
| Python | `python -m pytest --target custom` | Define a synchronous ask(question) in custom.py |

HTTP sends a JSON object with a question field. Return JSON with an answer, evidence and docs, for example

```json
{"answer":"14 days","evidence":"14 days","docs":["Employees get 14 days of annual leave."]}
```

Edit the request and response mapping in `adapters.py` for different APIs. For a chat model, return a string from your custom adapter and use `--answers-only`. For example, with an existing app exporting a LangChain chat model

```python
# custom.py
from my_app import chat


def ask(question):
    return chat.invoke(question).content
```

Only questions are passed to the system. Give it access to the underlying document separately. Remote providers may charge and receive your data. Keep secrets out of files and review failure reports before sharing them.

## Maintain the test suite

```sh
python generate.py policy.pdf --count 10
# Review the questions, quotes and expected answers in draft.json first.
python -m pytest --target api --golden draft.json
```

Save the reviewed cases as `data/golden.json` to make them the default. Generate once per policy revision. To draft natural-language questions install `hsgolden[gemini]`, set GOOGLE_API_KEY and add `--gemini` to generation.

Add custom specifications in `specs/test_*.py`. Each test gets the same session-scoped connection. Assertions reuse the captured response.

```python
from assertions import expect


def test_leave(ask):
    question = "How many days of annual leave do employees get?"
    reply = ask(question)
    expect(reply).to_contain("14 days").to_have_evidence(question)
```

The built-in golden spec compares the whole answer ignoring case and whitespace. Evidence checks require a literal substring in one returned chunk. Neither check establishes semantic correctness. Use `--answers-only` for the built-in spec to skip evidence checks. Run `python -m pytest checks specs` to include framework tests.

[HSGolden](https://pypi.org/project/hsgolden/) generates the dataset and [HSEval](https://pypi.org/project/hseval/) checks the retrieved evidence.
