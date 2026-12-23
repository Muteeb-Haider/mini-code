"""Shared state, the budget, and the JSONL trace. Every model and tool call goes through Session."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from agents.llm import MODEL, gemini

MAX_STEPS = int(os.environ.get("MINI_CODE_MAX_STEPS", "25"))
MAX_USD = float(os.environ.get("MINI_CODE_MAX_USD", "0.50"))
# USD per million tokens. Defaults are Gemini 3.8 Flash's paid price from January 2027; the free tier costs nothing.
PRICE_IN = float(os.environ.get("MINI_CODE_PRICE_IN", "1.50"))
PRICE_OUT = float(os.environ.get("MINI_CODE_PRICE_OUT", "7.50"))


class BudgetExceeded(Exception):
    pass


@dataclass
class State:
    task: str
    plan: list[dict] = field(default_factory=list)
    retrieved_context: str = ""
    diffs: str = ""
    test_results: str = ""
    step_log: list[str] = field(default_factory=list)
    token_usage: dict[str, int] = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    steps: int = 0  # model calls
    tool_calls: int = 0
    tool_errors: int = 0
    replans: int = 0
    review: list[str] = field(default_factory=list)
    status: str = "running"

    @property
    def cost_usd(self) -> float:
        return (self.token_usage["input_tokens"] * PRICE_IN + self.token_usage["output_tokens"] * PRICE_OUT) / 1e6


class Session:
    def __init__(self, state: State, trace: Path, client=gemini, max_steps: int = MAX_STEPS, max_usd: float = MAX_USD, log=print) -> None:
        self.state, self.trace, self.client, self.max_steps, self.max_usd, self._print = state, trace, client, max_steps, max_usd, log
        trace.parent.mkdir(parents=True, exist_ok=True)

    def log(self, line: str) -> None:
        self.state.step_log.append(line)
        self._print(line)

    def record(self, event: str, **data) -> None:
        with self.trace.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.time(), "event": event, **data}) + "\n")

    def llm(self, agent: str, body: dict) -> dict:
        s = self.state
        if s.steps >= self.max_steps:
            raise BudgetExceeded(f"reached {self.max_steps} agent steps")
        if s.cost_usd >= self.max_usd:
            raise BudgetExceeded(f"reached ${self.max_usd:.2f}")
        s.steps += 1
        start = time.perf_counter()
        try:
            response = self.client(body)
        except Exception as e:
            self.record("llm_call", agent=agent, model=MODEL, seconds=round(time.perf_counter() - start, 3), error=str(e))
            raise
        meta = response.get("usageMetadata", {})
        tokens_in = meta.get("promptTokenCount", 0)
        tokens_out = meta.get("candidatesTokenCount", 0) + meta.get("thoughtsTokenCount", 0)
        s.token_usage["input_tokens"] += tokens_in
        s.token_usage["output_tokens"] += tokens_out
        self.record(
            "llm_call", agent=agent, model=MODEL, seconds=round(time.perf_counter() - start, 3),
            input_tokens=tokens_in, output_tokens=tokens_out, response=response.get("candidates"),
        )
        return response

    async def tool(self, tools, agent: str, name: str, args: dict) -> str:
        self.state.tool_calls += 1
        self.log(f"[{agent}] {name}({args.get('path') or args.get('query') or args.get('command') or ''})")
        start = time.perf_counter()
        result = error = None
        try:
            result = await tools.call(name, args)
            return result
        except Exception as e:
            self.state.tool_errors += 1
            error = str(e)
            raise
        finally:
            self.record("tool_call", agent=agent, tool=name, args=args, seconds=round(time.perf_counter() - start, 3), result=result, error=error)
