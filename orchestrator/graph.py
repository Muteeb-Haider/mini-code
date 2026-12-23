"""The mini-code command: a small state graph, retrieve -> plan -> act -> (replan | review) -> end."""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
import time
from pathlib import Path

from agents import coder, planner, reviewer, tester
from agents.llm import gemini
from orchestrator.mcp_client import Tools
from orchestrator.state import BudgetExceeded, Session, State
from rag.indexer import build_index
from rag.retriever import format_chunks, retrieve

MAX_REPLANS = 3


class Graph:
    """Each node does its work and returns the name of the next node."""

    def __init__(self, session: Session, tools, index) -> None:
        self.session, self.state, self.tools, self.index = session, session.state, tools, index
        self.failure = ""

    async def run(self) -> State:
        node = "retrieve"
        try:
            while node != "end":
                self.session.record("node", name=node)
                node = await getattr(self, node)()
        except BudgetExceeded as e:
            self.state.status = "budget_exceeded"
            self.session.log(f"[budget] {e}")
        except RuntimeError as e:  # Gemini stayed unreachable; the edits so far still get reported
            self.state.status = "error"
            self.session.log(f"[error] {e}")
        self.state.diffs = await self.tools.call("session_diff", {})
        self.session.record(
            "end", status=self.state.status, steps=self.state.steps, replans=self.state.replans,
            tokens=self.state.token_usage, cost_usd=self.state.cost_usd, diff=self.state.diffs,
        )
        return self.state

    async def retrieve(self) -> str:
        chunks = retrieve(self.index, self.state.task)
        self.state.retrieved_context = format_chunks(chunks)
        self.session.log("[retriever] " + (", ".join(f"{c.path}:{c.start}-{c.end}" for c in chunks) or "nothing found"))
        return "plan"

    async def plan(self) -> str:
        files = await self.session.tool(self.tools, "planner", "list_files", {})
        try:
            self.state.plan = planner.make_plan(self.session, files[:10000], self.failure)
        except ValueError as e:  # not JSON, or not a usable plan
            self.failure = f"the plan was not usable: {e}"
            return "replan"
        for step in self.state.plan:
            self.session.log(f"[plan] {step['id']}. ({step['agent']}) {step['description']}")
        return "act"

    async def act(self) -> str:
        for i, step in enumerate(self.state.plan):
            self.session.log(f"[step {step['id']}] {step['description']}")
            if step["agent"] == "coder":
                # shortcut: the index is not refreshed after edits; re-index here if stale context misleads the coder
                context = format_chunks(retrieve(self.index, step["description"]))
                try:
                    self.session.log(f"[coder] {await coder.run_step(self.session, self.tools, step, context)}")
                except coder.StepFailed as e:
                    self.failure = str(e)
                    return "replan"
                continue
            result = await tester.run_tests(self.session, self.tools)
            self.session.log(f"[tester] {result.status} {' '.join(result.failures)}".rstrip())
            edits_left = any(s["agent"] == "coder" for s in self.state.plan[i + 1 :])
            if result.status == "failed" and not edits_left:  # an early failure is expected while edits remain
                self.failure = result.output
                return "replan"
        self.state.status = result.status  # every plan ends with a tester step
        return "review"

    async def replan(self) -> str:
        if self.state.replans == MAX_REPLANS:
            self.state.status = "failed"
            return "end"
        self.state.replans += 1
        self.session.log(f"[replan {self.state.replans}/{MAX_REPLANS}]")
        self.state.diffs = await self.tools.call("session_diff", {})
        return "plan"

    async def review(self) -> str:
        self.state.diffs = await self.tools.call("session_diff", {})
        if self.state.diffs:
            try:
                self.state.review = reviewer.review(self.session)
            except (BudgetExceeded, RuntimeError, ValueError) as e:  # advice only, so it cannot undo a passing run
                self.state.review = [f"review skipped: {e}"]
        return "end"


async def run_task(task: str, repo: Path, trace: Path, client=gemini, log=print, **limits) -> State:
    session = Session(State(task), trace, client, log=log, **limits)
    async with Tools.for_repo(repo) as tools:
        return await Graph(session, tools, build_index(repo)).run()


def edited_tests(diff: str) -> list[str]:
    """Test files that existed before the run and were changed by it. A new file's first hunk starts with "@@ -0,0"."""
    paths = re.findall(r"^--- a/(.+)\n\+\+\+ b/.+\n@@ -(?!0,0 )", diff, re.M)
    return [p for p in paths if re.search(r"(^|/)(tests?/|test_|conftest\.py$)|_test\.py$", p)]


def report(s: State, trace: Path) -> str:
    tests, changed = s.test_results.strip().splitlines(), edited_tests(s.diffs)
    return "\n".join([
        "\n=== diff ===", s.diffs or "(no changes)",
        "=== tests ===", tests[-1] if tests else "(not run)",
        *([f"WARNING: existing tests were edited, so check them before trusting this result: {', '.join(changed)}"] if changed else []),
        "=== review ===", *([f"- {r}" for r in s.review] or ["nothing flagged" if s.diffs and s.status == "passed" else "(not run)"]),
        "=== summary ===",
        f"{s.status}: {s.steps} model calls, {s.tool_calls} tool calls, {s.replans} re-plans, "
        f"{s.token_usage['input_tokens']} tokens in, {s.token_usage['output_tokens']} out, ${s.cost_usd:.4f} at paid prices",
        f"trace: {trace}",
    ])


def main() -> None:
    ap = argparse.ArgumentParser(prog="mini-code", description="Plan, edit and test a change in a local repository.")
    ap.add_argument("task")
    ap.add_argument("--repo", type=Path, default=Path("."))
    ap.add_argument("--trace", type=Path, default=Path("traces") / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl")
    args = ap.parse_args()
    if not args.repo.is_dir():
        ap.error(f"not a folder: {args.repo}")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows pipes default to a codepage that lacks many characters
    state = asyncio.run(run_task(args.task, args.repo.resolve(), args.trace))
    print(report(state, args.trace))
    sys.exit(state.status not in ("passed", "no_tests"))


if __name__ == "__main__":
    main()
