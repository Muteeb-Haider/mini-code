import asyncio
import json

import pytest

from conftest import call, reply
from mcp_servers import fs_git_server, shell_server
from orchestrator import graph
from orchestrator.mcp_client import Tools

BUGGY, FIXED = "page * size", "(page - 1) * size"


def plan(*agents):
    return reply({"text": json.dumps([{"id": i, "description": "fix paginate", "agent": a, "expected_output": "ok"} for i, a in enumerate(agents, 1)])})


@pytest.fixture
def run(sample, make_session, monkeypatch):
    shell_server.docker_image.cache_clear()
    monkeypatch.setattr(graph, "retrieve", lambda index, query: [])  # test_rag.py covers retrieval

    def go(*responses, **limits):
        session = make_session(responses, **limits)

        async def main():
            # in-process servers; test_mcp_client.py covers the real subprocesses
            async with Tools([fs_git_server.build_server(sample), shell_server.build_server(sample)]) as tools:
                return await graph.Graph(session, tools, None).run()

        return asyncio.run(main())

    return go


def test_replans_until_tests_pass(run, sample):
    source = (sample / "users.py").read_text(encoding="utf-8")
    s = run(
        plan("coder", "tester"), reply({"text": "did nothing"}),  # tests still fail, so it re-plans
        plan("tester", "coder", "tester"),  # the first test run is allowed to fail: edits are still to come
        call("write_file", path="users.py", content=source.replace(BUGGY, FIXED)), reply({"text": "fixed"}),
        reply({"text": "[]"}),
    )
    assert (s.status, s.replans, s.review) == ("passed", 1, [])
    assert f"+    start = {FIXED}" in s.diffs
    assert "2 passed" in graph.report(s, "t.jsonl")


def test_gives_up_after_three_replans(run):
    s = run(*[r for _ in range(4) for r in (plan("coder", "tester"), reply({"text": "did nothing"}))])
    assert (s.status, s.replans, s.steps) == ("failed", 3, 8)


def test_budget_stops_the_run_and_keeps_the_diff(run):
    s = run(plan("coder"), *[call("write_file", path="a.txt", content="x\n")] * 5, max_steps=3)
    assert (s.status, s.steps) == ("budget_exceeded", 3)
    assert "+x" in s.diffs


def test_failed_review_does_not_undo_a_pass(run, sample):
    source = (sample / "users.py").read_text(encoding="utf-8")
    s = run(plan("coder"), call("write_file", path="users.py", content=source.replace(BUGGY, FIXED)), reply({"text": "ok"}), max_steps=3)
    assert s.status == "passed" and "review skipped" in s.review[0]


def test_report_warns_when_existing_tests_were_edited(run, sample):
    s = run(
        plan("coder"), call("write_file", path="tests/test_users.py", content="def test_nothing():\n    pass\n"),
        call("write_file", path="tests/test_new.py", content="def test_new():\n    pass\n"),
        call("write_file", path="users.py", content="x = 1\n"), reply({"text": "ok"}), reply({"text": "[]"}),
    )
    assert s.status == "passed" and graph.edited_tests(s.diffs) == ["tests/test_users.py"]
    assert "WARNING: existing tests were edited" in graph.report(s, "t.jsonl")
