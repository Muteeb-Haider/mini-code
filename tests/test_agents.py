import asyncio
import json

import pytest

from agents import coder, planner, reviewer, tester
from conftest import call, reply

STEP = {"id": 1, "description": "fix it", "agent": "coder", "expected_output": "fixed"}


class FakeTools:
    def __init__(self, result="ok"):
        self.result, self.calls = result, []

    def declarations(self, names):
        return [{"name": n} for n in names]

    async def call(self, name, args):
        self.calls.append(name)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_coder_runs_tools_and_stops(make_session):
    s, tools = make_session([call("write_file", path="a", content="b"), reply({"text": "fixed"})]), FakeTools()
    assert asyncio.run(coder.run_step(s, tools, STEP, "")) == "fixed"
    assert tools.calls == ["write_file"] and s.state.steps == 2


def test_tool_errors_go_back_to_the_model(make_session):
    s = make_session([call("read_file", path="../x"), call("session_diff"), reply({"text": "gave up"})])
    asyncio.run(coder.run_step(s, FakeTools(PermissionError("outside repo root")), STEP, ""))
    answers = [b["contents"][-1]["parts"][0]["functionResponse"]["response"]["error"] for b in s.bodies[1:]]
    assert answers == ["outside repo root", "unknown tool: session_diff"]  # a tool the coder was not given


def test_coder_cut_off_is_a_failed_step(make_session):
    with pytest.raises(coder.StepFailed, match="MAX_TOKENS"):
        asyncio.run(coder.run_step(make_session([reply({"text": "..."}, finish="MAX_TOKENS")]), FakeTools(), STEP, ""))


def test_planner_always_ends_with_the_tester(make_session):
    s = make_session([reply({"text": json.dumps([STEP])}), reply({"text": "[]"}), reply({"text": "not json"})])
    assert [p["agent"] for p in planner.make_plan(s, "users.py", failure="boom")] == ["coder", "tester"]
    assert "boom" in s.bodies[0]["contents"][0]["parts"][0]["text"]
    for _ in range(2):
        with pytest.raises(ValueError):
            planner.make_plan(s, "users.py")


def test_tester_parses_pytest_output():
    r = tester.parse("exit code 1\nFAILED tests/test_a.py::test_x - assert 1 == 2\nERROR tests/test_b.py\n1 failed")
    assert (r.status, r.failures) == ("failed", ["tests/test_a.py::test_x", "tests/test_b.py"])
    assert tester.parse("exit code 0\n2 passed").status == "passed"
    assert tester.parse("exit code 5\nno tests ran").status == "no_tests"
    assert tester.parse("timed out after 120s").status == "failed"


def test_reviewer_returns_issues(make_session):
    assert reviewer.review(make_session([reply({"text": '["renamed an unrelated function"]'})])) == ["renamed an unrelated function"]
