"""Eval harness. Each task is a copy of evals/repo plus one test file that defines success.

python -m evals.run_evals               run the tasks not yet in results.jsonl, then rewrite results.md
python -m evals.run_evals --retrieval   only measure whether retrieval finds the right file (no API calls)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import tempfile
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents.llm import MODEL
from mcp_servers.shell_server import run
from orchestrator.graph import run_task
from rag.indexer import build_index
from rag.retriever import retrieve

HERE = Path(__file__).parent
RESULTS = HERE / "results.jsonl"
TEST_FILE = "tests/test_task.py"


def load_tasks() -> dict[str, dict]:
    return {p.stem: tomllib.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "tasks").glob("*.toml"))}


def apply_edits(repo: Path, task: dict, key: str) -> None:
    for edit in task.get(key, []):
        path = repo / edit.get("file", task["file"])
        text = path.read_text(encoding="utf-8")
        if text.count(edit["old"]) != 1:
            raise ValueError(f"{key} edit must match exactly once in {path.name}: {edit['old']!r}")
        path.write_text(text.replace(edit["old"], edit["new"]), encoding="utf-8")


def prepare(task: dict, folder: Path) -> Path:
    repo = Path(shutil.copytree(HERE / "repo", folder / "repo", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache")))
    apply_edits(repo, task, "setup")
    return repo


def passes(repo: Path, task: dict) -> bool:
    (repo / TEST_FILE).write_text(task["test"], encoding="utf-8")  # restored first, in case the agent edited it
    return run(repo, ["pytest", "-q", "-p", "no:cacheprovider"]).startswith("exit code 0")


def run_one(name: str, task: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        repo = prepare(task, Path(tmp))
        (repo / TEST_FILE).write_text(task["test"], encoding="utf-8")
        start = time.perf_counter()
        s = asyncio.run(run_task(task["prompt"], repo, Path("traces") / f"eval-{name}-{time.time():.0f}.jsonl", log=lambda *_: None))
        return {
            "task": name, "kind": task["kind"], "model": MODEL, "success": passes(repo, task), "status": s.status,
            "steps": s.steps, "tool_calls": s.tool_calls, "tool_errors": s.tool_errors, "replans": s.replans,
            "seconds": round(time.perf_counter() - start, 1), **s.token_usage, "cost_usd": s.cost_usd,
            "last_log": s.step_log[-1],
        }


def measure_retrieval(tasks: dict[str, dict]) -> dict[str, int | None]:
    """For each task, the rank of the file that has to change among the files retrieved, or None if it was missed."""
    ranks = {}
    for name, task in tasks.items():
        with tempfile.TemporaryDirectory() as tmp:
            files = list(dict.fromkeys(c.path for c in retrieve(build_index(prepare(task, Path(tmp))), task["prompt"])))
            ranks[name] = files.index(task["file"]) + 1 if task["file"] in files else None
    return ranks


def write_report(results: list[dict], ranks: dict[str, int | None], total: int) -> str:
    lines = ["# Eval results", "", f"Written by `python -m evals.run_evals` on {time.strftime('%Y-%m-%d')}.", "", "## Agent", ""]
    if results:
        n = len(results)
        mean = lambda key: sum(r[key] for r in results) / n
        calls = sum(r["tool_calls"] for r in results)
        lines += [
            f"Model: {', '.join(sorted({r['model'] for r in results}))}. Tasks run: {n} of {total}.", "",
            "| Metric | Value |", "|---|---|",
            f"| Task success rate | {sum(r['success'] for r in results)}/{n} ({100 * mean('success'):.0f}%) |",
            f"| Average steps (model calls) | {mean('steps'):.1f} |",
            f"| Average tokens in / out | {mean('input_tokens'):.0f} / {mean('output_tokens'):.0f} |",
            f"| Average cost at paid prices | ${mean('cost_usd'):.4f} |",
            f"| Tool error rate | {sum(r['tool_errors'] for r in results)}/{calls} ({100 * sum(r['tool_errors'] for r in results) / max(calls, 1):.1f}%) |",
            f"| Average time | {mean('seconds'):.0f}s |", "",
            "| Task | Kind | Success | Agent's status | Steps | Re-plans | Tokens in / out |", "|---|---|---|---|---|---|---|",
            *(f"| {r['task']} | {r['kind']} | {'yes' if r['success'] else 'no'} | {r['status']} | {r['steps']} | {r['replans']} | {r['input_tokens']} / {r['output_tokens']} |"
              for r in sorted(results, key=lambda r: r["task"])),
        ]
    else:
        lines.append("No tasks have been run yet.")
    hit = lambda k: sum(r is not None and r <= k for r in ranks.values())
    lines += [
        "", "## Retrieval", "", "Whether the file that has to change is among the files in the top 5 chunks, given only the task text.", "",
        "| Metric | Value |", "|---|---|", f"| Right file first | {hit(1)}/{len(ranks)} |", f"| Right file in the results | {hit(99)}/{len(ranks)} |", "",
        "Not ranked first: " + (", ".join(f"{t} ({'missed' if r is None else f'file {r}'})" for t, r in ranks.items() if r != 1) or "none") + ".",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tasks", nargs="*", help="task names; default is all")
    ap.add_argument("--retrieval", action="store_true", help="measure retrieval only")
    ap.add_argument("--fresh", action="store_true", help="discard saved results and run everything again")
    ap.add_argument("--jobs", type=int, default=1, help="tasks at once; the free tier allows about 15 requests a minute")
    args = ap.parse_args()
    tasks = load_tasks()
    if unknown := set(args.tasks) - set(tasks):
        ap.error(f"unknown tasks: {', '.join(sorted(unknown))}")
    if args.fresh:
        RESULTS.unlink(missing_ok=True)
    results = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines()] if RESULTS.exists() else []
    if not args.retrieval:
        done = {r["task"] for r in results}
        todo = [n for n in args.tasks or tasks if n not in done]
        with ThreadPoolExecutor(args.jobs) as pool:
            runs = {pool.submit(run_one, n, tasks[n]): n for n in todo}
            for future in as_completed(runs):  # saved as each one finishes, so a crash loses only its own task
                if future.exception():
                    print(f"{runs[future]}: crashed, not recorded: {future.exception()!r}", flush=True)
                    continue
                r = future.result()
                if r["status"] == "error":  # the API was down, which says nothing about the agent; the next run retries it
                    print(f"{r['task']}: not recorded: {r['last_log']}", flush=True)
                    continue
                print(f"{r['task']}: {'ok' if r['success'] else 'FAILED'} ({r['status']}, {r['steps']} steps, {r['seconds']}s)", flush=True)
                results.append(r)
                with RESULTS.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(r) + "\n")
    report = write_report(results, measure_retrieval(tasks), len(tasks))
    (HERE / "results.md").write_text(report, encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
