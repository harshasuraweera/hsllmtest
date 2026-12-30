# HSLLMTest

Run the same tests against a Python RAG pipeline, an HTTP endpoint, OpenAI, Google GenAI or saved responses. Keep integration code in one adapter, questions in JSON and thresholds in named suites. Inspect failures in a searchable report.

[PyPI](https://pypi.org/project/hsllmtest/) · [GitHub](https://github.com/harshasuraweera/hsllmtest) · [Builds](https://github.com/harshasuraweera/hsllmtest/actions/workflows/ci.yml)

## Nine checks in one run

Install the optional judge integration and set GOOGLE_API_KEY. From an initialized project:

```sh
pip install 'hsllmtest[deepeval]==0.5.0'
hsllmtest test --suite full --judge gemini:gemini-3.5-flash-lite --allure
```

The starter target is local with zero application cost. The judge makes external, potentially paid calls. Use `--target custom` to test your application. Return answer, docs, evidence and cost_usd for each request. Add `--include-docs` only when sharing retrieved text is appropriate. Open results/index.html or results/allure.html. Allure requires npx and downloads Allure 3. Omit --allure for Python-only reporting. Rebuild saved reports without new model calls using `hsllmtest report results/run.json --allure`.

| Metric | Default pass rule | Meaning |
| --- | --- | --- |
| context_precision | ≥ 70% | Relevant chunks rank higher |
| context_recall | ≥ 70% | Retrieved text covers the reference |
| faithfulness | ≥ 70% | Retrieved text supports the answer |
| answer_relevancy | ≥ 70% | Response addresses the question |
| correctness | ≥ 90% | DeepEval G-Eval compares meaning against the expected answer |
| hallucination | ≥ 70% | DeepEval 4.3.7 scores agreement with trusted context. Higher is better |
| latency | ≤ 3000 ms | Slowest timed application call, excluding evaluation |
| cost | ≤ $0.01 | Most expensive application call in USD |
| consistency | ≥ 90% | Fraction in the largest answer group across three calls |

The first reply gets the six quality checks. Provide a reviewed answer and a trusted context array (or reference evidence quote). Each repeat contributes to latency, cost and consistency. Identical answers ignore whitespace and case. With a judge, different answers are grouped in order against the first answer of each group using G-Eval at 90%. Without a judge, consistency uses normalized equality. Additional semantic checks can incur charges.

Set repeats and thresholds in suites.json or pass --repeats. To estimate application cost from input_tokens and output_tokens, supply a pricing object with input_per_million and output_per_million in USD. OpenAI Responses and Google GenAI token metadata are also supported. Explicit cost_usd takes precedence. Missing costs raise an error. Supply your own cost for caching, tools, embeddings or other billing rules. Judge charges are excluded.

```json
{"full":{"file":"data/golden.json","metrics":["full"],"repeats":3,"thresholds":{"latency":3000,"cost":0.01,"faithfulness":0.85}}}
```

For older projects use `assess.run(ask)` in your spec to capture timing and repeats, and add the full suite above. Single-call `assess(reply)` still works for quality checks.

## First run in an empty folder

Python 3.11+. The demo needs no key.

```sh
pip install -U hsllmtest
hsllmtest init
hsllmtest test
```

Open **results/index.html**. Both example questions should pass. Now try a saved wrong answer.

```sh
hsllmtest test --target replay
```

One failure is intentional. The answer says 30 days while the retrieved document says 14. The evidence check passes because the quote is genuine. The exact answer check catches the error.

**Upgrading from 0.1** — Existing files are preserved. Run `hsllmtest init new-suite` in the parent directory and move your reviewed cases and custom adapters into the new structure. Keep the new conftest.py and generated spec to enable the suite options. Reapply custom specs using `from hsllmtest import expect`. Update old requirements pins to `hsllmtest~=0.5.0`.

## Connect your application

| Target | How to run | Setup |
| --- | --- | --- |
| REST | `hsllmtest test --target api` | Set RAG_URL and optionally RAG_TOKEN for HTTPS |
| Direct RAG | `hsllmtest test --target custom` | Define ask(question) in custom.py |
| HSRag | `hsllmtest test --target hsrag` | Set GOOGLE_API_KEY and optionally RAG_FILE |
| OpenAI Responses | `hsllmtest test --target openai --model MODEL_ID` | Set OPENAI_API_KEY |
| Google GenAI | `hsllmtest test --target gemini --model MODEL_ID` | Set GOOGLE_API_KEY |
| Saved outputs | `hsllmtest test --target replay --responses data/responses.json` | JSON object keyed by exact question |
| Local demo | `hsllmtest test` | Two fictional leave policy questions |

Install `pip install 'hsllmtest[all]'` for all integrations. Smaller extras include `[openai]`, `[gemini]`, `[rag]` and `[deepeval]`. Replace MODEL_ID with an available model. OpenAI and Gemini default to the text-only chat suite. They receive only the question. The other targets default to regression. For existing endpoints edit the HTTP body and response mapping once in adapters.py. The default posts `{"question":"..."}` and accepts a JSON reply.

For a direct Python integration, create **custom.py** in the generated folder.

```python
from my_app import rag

def ask(question):
    result = rag.invoke({"input": question})
    return {
        "answer": result["answer"],
        "docs": result["context"],
        "evidence": result["quote"],
    }
```

If your object already returns an HSRag-style reply, simply use `ask = rag.ask`. Plain strings, OpenAI Responses and Chat Completions, Google GenAI text responses and LangChain messages work with text checks. Use `--answers-only` for exact answers. Return actual retrieved chunks in docs, retrieval_context or source_documents to run retrieval checks. Model-generated JSON text cannot supply retrieved chunks. Adapt streaming or asynchronous clients to one synchronous result.

## Maintain cases and suites

```sh
hsllmtest suites
hsllmtest test --suite smoke
hsllmtest test --suite regression --case-id case-1
hsllmtest test --target openai --model MODEL_ID --suite chat --tag translation
hsllmtest generate policy.pdf --count 10
```

Review draft.json before adopting it. Keep reviewed data fixed across comparisons. Use `--golden path.json` to override a suite's file. Each case can have a stable ID and tags. Without an ID the position supplies case-1, case-2 and so on.

```json
[
  {"id":"leave-01","tags":["hr","smoke"],"question":"How many days of annual leave?","answer":"14 days"}
]
```

Save this as data/leave.json and add a named entry to **suites.json**. IDs and tags are optional. A tag list matches any of the listed tags. Unknown IDs and empty selections fail the run.

```json
{
  "leave": {
    "file": "data/leave.json",
    "tags": ["hr"],
    "metrics": ["exact", "faithfulness", "context_relevancy"],
    "thresholds": {"faithfulness": 0.85}
  }
}
```

Run with `hsllmtest test --target api --suite leave --judge gemini:MODEL_ID`. Keep the original suites alongside this entry.

## Choose the checks

```sh
hsllmtest metrics
hsllmtest test --target api --metrics exact,evidence
hsllmtest test --target custom --metrics rag --judge openai:MODEL_ID
hsllmtest test --target api --suite quality --judge gemini:MODEL_ID
```

The target normally answers once per case, except for repeats. The judge scores the captured result. Judges may make several paid calls and transmit text to a provider. Review provider and DeepEval settings before testing private data.

| Selection | What runs | Required information |
| --- | --- | --- |
| exact, contains | Case-insensitive comparisons with normalized whitespace | Reference answer |
| evidence | Verbatim quote in one retrieved chunk | Evidence and documents |
| rag | faithfulness, answer_relevancy, context_relevancy | Retrieved chunks for faithfulness and context |
| retrieval | context_relevancy, context_precision, context_recall | Retrieved chunks and a reference answer for precision and recall |
| safety | bias, toxicity | Answer |
| hallucination | Contradiction against a reference context | A separate context array on the case |
| summarization | DeepEval summarization | Source text as input and summary as output |

Use individual names or presets. Quality adds context precision and recall to rag. Missing required fields fail the check. The judge verdict follows each metric's own threshold direction. DeepEval 4.3.7 scores hallucination as agreement, bias as lack of bias and toxicity as lack of toxicity. Reference quotes in the golden file never substitute for retrieved text.

## Write assertions or extend DeepEval

Add a file such as specs/test_leave.py in the generated project.

```python
from hsllmtest import expect

def test_leave(ask):
    question = "How many days of annual leave do employees get?"
    reply = ask(question)
    expect(reply).to_contain("14 days").to_have_evidence(question)
```

For a response already in memory, use `expect(reply).to_pass("rag", question=question, judge="gemini:MODEL_ID")`. Use `hsllmtest.evaluate(question, reply, metrics="rag", judge=...)` to return results without assertions.

For other DeepEval single-turn metrics, register a factory in **metric_registry.py**. Each case gets a fresh instance. Use `hsllmtest test --metrics custom:strict` for the built-in native ExactMatchMetric example. Factories configure their own judge and thresholds. Custom metrics may incur charges.

For specialized inputs such as conversations, construct the native DeepEval test case and metric in a Python spec and call `assert hsllmtest.measure(metric, native_case).passed`. This helper requires a synchronous metric with a numeric score, threshold and verdict. The JSON suite runner handles single-turn text. It cannot infer tool calls or conversation traces from an answer.

## Reports and CI

* **results/index.html** opens locally. Filter by outcome or search questions, answers and reasons. Failures appear first. Each suite case includes expected and actual answers, evidence, duration and per-check verdicts.
* **results/run.json** contains the same run data. Add `--include-docs` to include raw retrieved chunks in the detailed reports.
* **report.html** is the pytest HTML report, including custom specs. Metrics from standalone assertions appear as test outcomes. The generated assess fixture adds detailed metric rows.
* Run `hsllmtest test -q` in CI and archive the outputs before running another suite. Reports are overwritten and may contain sensitive content, including answers, quotes and tracebacks. Use a single pytest process for the detailed report.

## Development and publishing

Install `pip install '.[test]'` in a checkout and run `python -m pytest -q`. Push a matching version tag separately after merging a version bump. GitHub Actions tests Python 3.11 and 3.12, verifies a clean install and publishes via PyPI Trusted Publishing.

## Which package do I need?

| Task | Package | Use it to |
| --- | --- | --- |
| Split documents | [`hschunk`](https://pypi.org/project/hschunk/) | Turn a file into text chunks for indexing |
| Ask a document | [`hsrag`](https://pypi.org/project/hsrag/) | Get an answer, quote and retrieved chunks |
| Draft test cases | [`hsgolden`](https://pypi.org/project/hsgolden/) | Prepare questions and reference answers for review |
| Measure retrieval | [`hsrank`](https://pypi.org/project/hsrank/) | Check the order and coverage of retrieved IDs |
| Check an answer | [`hseval`](https://pypi.org/project/hseval/) | Verify a response inside your Python code |
| Run a test suite | [`hsllmtest`](https://pypi.org/project/hsllmtest/) | Connect a system, run cases and inspect failures |

## Compare two or more runs

Save each results/run.json before starting the next run. Use the same questions and references. Add --include-docs to test commands only when it is safe to share retrieved text.

```sh
hsllmtest test
cp results/run.json baseline.json
hsllmtest test --target replay
# The starter replay intentionally fails one answer.
hsllmtest compare Baseline=baseline.json Replay=results/run.json
```

Open **results/comparison.html** to compare mean scores, pass counts, answers and judge explanations. Select a case ID to inspect its evidence. Use --title and -o to customize the heading and destination. Comparison runs locally and accepts saved 0.2 reports. Match case IDs, questions and reference answers. Duplicate or unscored cases stop comparison. A missing metric is marked incomplete. Quality scores use a 0–1 scale. Latency uses milliseconds and cost uses USD. Compare runs with the same judge and thresholds for a controlled experiment.

## Dashboard and Allure

```sh
hsllmtest compare Before=before.json After=after.json --allure
```

Use saved run.json files from two or more runs. Open **results/comparison.html** for pass rates, score changes in percentage points, search, fixed cases and regressions. Use --include-docs when collecting results for highlighted passages. Reports can contain private responses.

The optional --allure flag also writes **results/allure.html** beside the dashboard. It uses npx to install and run Allure 3.34.1 and needs a compatible Node.js installation and initial npm access. Allure combines the runs as separate suites. Omit the flag to build the dashboard with Python alone.

Existing projects keep their own pytest.ini. To remove legacy XML output, delete the XML option from addopts. New projects produce HTML and JSON by default.
