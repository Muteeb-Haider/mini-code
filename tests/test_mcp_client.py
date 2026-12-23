import asyncio

import pytest

from agents.coder import TOOLS
from orchestrator.mcp_client import Tools


def test_discovers_and_routes_over_stdio(sample, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "must-not-leak")
    (sample / "tests" / "test_env.py").write_text("import os\ndef test_env():\n    assert 'GEMINI_API_KEY' not in os.environ\n", encoding="utf-8")

    async def go():
        async with Tools.for_repo(sample) as tools:
            write = next(d for d in tools.declarations(TOOLS) if d["name"] == "write_file")
            assert write["description"] and set(write["parametersJsonSchema"]["required"]) == {"path", "content"}
            assert "def paginate" in await tools.call("read_file", {"path": "users.py"})
            assert (await tools.call("run_command", {"command": "pytest -q tests/test_env.py"})).startswith("exit code 0")
            with pytest.raises(RuntimeError, match="outside repo root"):
                await tools.call("read_file", {"path": "../secret"})
            with pytest.raises(RuntimeError, match="not allowed"):
                await tools.call("run_command", {"command": "rm -rf ."})
            with pytest.raises(ValueError, match="unknown tool"):
                await tools.call("nope", {})

    asyncio.run(go())
