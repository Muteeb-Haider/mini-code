"""Tester: runs the suite and parses the outcome. No model call: pytest's exit code is the verdict."""
from __future__ import annotations

import re
from dataclasses import dataclass

from orchestrator.state import Session


@dataclass
class TestResult:
    __test__ = False  # the name starts with "Test", so tell pytest not to collect it
    status: str  # "passed", "failed" or "no_tests"
    failures: list[str]
    output: str


def parse(output: str) -> TestResult:
    code = re.match(r"exit code (-?\d+)", output)
    status = {"0": "passed", "5": "no_tests"}.get(code[1] if code else "", "failed")  # pytest exits 5 when it finds no tests
    return TestResult(status, re.findall(r"^(?:FAILED|ERROR) (\S+)", output, re.M), output)


async def run_tests(session: Session, tools) -> TestResult:
    result = parse(await session.tool(tools, "tester", "run_tests", {}))
    session.state.test_results = result.output
    return result
