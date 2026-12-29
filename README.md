# HSLLMTest

Generate an editable pytest project for testing LLM and RAG applications. Run reviewed questions against different systems with one adapter per integration. No browser or API key is needed for the demo.

[PyPI](https://pypi.org/project/hsllmtest/) · [GitHub](https://github.com/harshasuraweera/hsllmtest) · [Workflow](https://github.com/harshasuraweera/hsllmtest/actions/workflows/ci.yml)

## Quick start

Use Python 3.11+ in an empty project directory.

```sh
pip install hsllmtest
hsllmtest init
hsllmtest test
```

Expect two passing tests. Open `report.html` for the results or use `results.xml` in CI. To see one failure, change 14 to 30 in the fictional `data/policy.txt` while keeping the reviewed answers fixed.

Use `hsllmtest init my-tests` to create a folder and then `cd my-tests`. Initialization preserves an existing .gitignore and stops on other template conflicts. If the console script is outside PATH, use `python -m hsllmtest` with the same commands.

```text
my-tests/
├── adapters.py             # Connect your application here
├── conftest.py             # Session fixture and case loading
├── data/
│   ├── golden.json         # Reviewed reference answers
│   └── policy.txt          # Fictional source
├── specs/test_golden.py    # One test per question
├── pytest.ini              # Reports and discovery
├── requirements.txt
├── .gitignore
└── README.md
```

## Switch systems

| Target | Run | Setup |
| --- | --- | --- |
| Offline | `hsllmtest test` | No key |
| HTTP | `hsllmtest test --target api` | Set RAG_URL and optionally RAG_TOKEN for HTTPS |
| HSRag | `hsllmtest test --target hsrag` | Install `hsllmtest[rag]`, set GOOGLE_API_KEY and optionally RAG_FILE |
| Python | `hsllmtest test --target custom` | Define a synchronous ask(question) in custom.py |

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
hsllmtest generate policy.pdf --count 10
# Review the questions, quotes and expected answers in draft.json first.
hsllmtest test --target api --golden draft.json
```

Save the reviewed cases as `data/golden.json` to make them the default. Generate once per policy revision. To draft natural-language questions install `hsllmtest[gemini]`, set GOOGLE_API_KEY and add `--gemini` to generation.

Add custom specifications in `specs/test_*.py`. Each test gets the same session-scoped connection. Assertions reuse the captured response.

```python
from hsllmtest import expect


def test_leave(ask):
    question = "How many days of annual leave do employees get?"
    reply = ask(question)
    expect(reply).to_contain("14 days").to_have_evidence(question)
```

The built-in golden spec compares the whole answer ignoring case and whitespace. Evidence checks require a literal substring in one returned chunk. Neither check establishes semantic correctness. Use `--answers-only` for the built-in spec to skip evidence checks. Pass pytest flags such as `hsllmtest test -k case-1 -v` to filter tests. The CLI returns pytest's exit code.

[HSGolden](https://pypi.org/project/hsgolden/) generates the dataset and [HSEval](https://pypi.org/project/hseval/) checks the retrieved evidence.

## Development and releases

In the source repository run `python -m pip install '.[test]'` and `python -m pytest -q`. For a release, merge a version bump in pyproject.toml and push the matching tag separately, for example `git tag v0.1.1 && git push origin v0.1.1`. GitHub Actions tests the project, validates the distributions, runs the installed CLI from a clean directory and publishes through PyPI Trusted Publishing.
