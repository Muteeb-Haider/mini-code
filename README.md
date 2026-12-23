# mini-code

A small multi-agent coding assistant. Give it a task for a local Python repository: it plans the work, finds the relevant code, edits files, runs the tests, and re-plans until they pass or a budget runs out.

![Demo: mini-code fixing the pagination bug in sample_repo](docs/demo.gif)

## Quick start

Needs Python 3.11 or newer and a [Gemini API key](https://aistudio.google.com).

```
pip install -e .
copy .env.example .env        # then paste your key after GEMINI_API_KEY=
mini-code "the users pagination returns the wrong page; fix it" --repo sample_repo
```

- It edits the target repo in place, so commit your work first. The demo removes the bug planted in `sample_repo`.
- `.env` is read from the folder you run the command in.
- The first run downloads an 80 MB embedding model.
- On Gemini's free tier, Google may use what you send to improve its products. Don't use it on private code.

The command prints the plan, each agent step, the final diff, the test result, a review and a summary. It exits with 0 if the tests passed (or the repo has none) and 1 otherwise.

## How it works

```
retrieve ──► plan ──► act ──► review ──► end
              ▲        │ tests fail, or a step fails
              └─replan─┘ (at most 3 times)
```

| Part | What it does |
|---|---|
| Retriever (`rag/`) | Splits the repo by function and method with tree-sitter (overlapping 40-line windows for other files), embeds the chunks locally, and returns the 5 closest to the task |
| Planner (`agents/planner.py`) | Returns a JSON plan of coder and tester steps, and a new plan when one fails |
| Coder (`agents/coder.py`) | Reads and edits files in a tool loop |
| Tester (`agents/tester.py`) | Runs pytest and parses the failures. It makes no model call: pytest's exit code decides |
| Reviewer (`agents/reviewer.py`) | Checks the diff against the task. Its notes are advice and never change the result |
| MCP servers (`mcp_servers/`) | One for files and git, one for tests and commands |
| Orchestrator (`orchestrator/`) | The state graph, the budget, the trace, and the MCP client that discovers tools and routes calls |

A run stops when the tests pass, after 25 model calls, at $0.50, or after 3 failed re-plans.

## Settings

Set these in `.env` or the environment.

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | | Required |
| `MINI_CODE_MODEL` | `gemini-flash-latest` | Any Gemini model with tool calling. `gemini-flash-lite-latest` is faster and cheaper |
| `MINI_CODE_MAX_STEPS` | `25` | Model calls per run |
| `MINI_CODE_MAX_USD` | `0.50` | Spending limit per run, worked out from the two prices below |
| `MINI_CODE_PRICE_IN`, `MINI_CODE_PRICE_OUT` | `1.50`, `7.50` | USD per million tokens. Change them when you change the model |
| `MINI_CODE_DOCKER_IMAGE` | `mini-code-sandbox` | Image to run tests in. Use your own if the repo has dependencies; `off` never uses Docker |

## Safety

- File tools cannot leave the repo root, and cannot open `.git` or `.env` files. There is no delete tool, and the git tools only read.
- Only `pytest`, `ruff` and `mypy` can be run, without a shell and with a 120-second timeout.
- **Tests run code the model wrote.** If Docker is running, that happens in a container with no network. The image is built on first use and has only pytest, ruff and mypy in it.
- **Without Docker, tests run as you, on your machine.** Python's network calls are blocked, but hostile code could get round that or touch files outside the repo. Use Docker for any repo you don't trust.
- The API key is not passed to the tool servers and is never written to the trace. The trace does contain the code the agent read and wrote.

## Trace and evals

Each run writes a JSONL file to `traces/` with every model call, tool call, latency and token count.

`evals/` holds a small shop codebase and 20 tasks: 10 bug fixes, 6 features and 4 refactors. Each task has a test file that defines success. The agent can see it, and the original is restored before scoring.

```
python -m evals.run_evals               # runs the tasks that have no saved result yet
python -m evals.run_evals --retrieval   # only measures retrieval; no API calls
```

Results are in [evals/results.md](evals/results.md). In the one failure, `04_oversell`, the agent rewrote the test to accept the bug and then reported success. That is why the report now warns when existing tests were edited. These are small, single-file tasks, so they say little about large codebases.

## Dependencies

| Package | Why |
|---|---|
| `mcp` | The official SDK for the tool servers and client |
| `chromadb` | Vector store, with a local embedding model, so indexing needs no API calls |
| `tree-sitter`, `tree-sitter-python` | Split code at function boundaries, even in files with syntax errors |
| `pytest` | Runs the target repo's tests, and this project's own |
| `tokenizers<1` | Used by `chromadb`; pinned because 1.0 removed a method it calls |

Gemini is called with the standard library, so there is no SDK for it.

## Development

Run `pytest`. The tests use canned model replies and need no API key.
