import asyncio
import json

import pytest

from conftest import reply
from orchestrator.state import BudgetExceeded


def test_step_and_cost_budgets(make_session):
    s = make_session([reply({"text": "a"})] * 3, max_steps=2)
    s.llm("coder", {}), s.llm("coder", {})
    with pytest.raises(BudgetExceeded, match="2 agent steps"):
        s.llm("coder", {})
    assert s.state.token_usage == {"input_tokens": 20, "output_tokens": 10}
    s = make_session([reply({"text": "a"})] * 2, max_usd=0.00001)
    s.llm("coder", {})
    with pytest.raises(BudgetExceeded, match=r"\$"):
        s.llm("coder", {})


def test_trace_records_model_and_tool_calls(make_session):
    class Broken:
        async def call(self, name, args):
            raise RuntimeError("boom")

    s = make_session([reply({"text": "a"})])
    s.llm("coder", {})
    with pytest.raises(RuntimeError):
        asyncio.run(s.tool(Broken(), "coder", "read_file", {"path": "x"}))
    llm, tool = [json.loads(line) for line in s.trace.read_text(encoding="utf-8").splitlines()]
    assert (llm["event"], llm["agent"], llm["input_tokens"], llm["output_tokens"]) == ("llm_call", "coder", 10, 5)
    assert (tool["event"], tool["tool"], tool["error"]) == ("tool_call", "read_file", "boom") and tool["seconds"] >= 0
    assert (s.state.tool_calls, s.state.tool_errors) == (1, 1)
