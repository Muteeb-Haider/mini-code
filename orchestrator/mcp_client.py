"""MCP client: starts the tool servers, discovers their tools, and routes each call to the server that owns it."""
from __future__ import annotations

import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVERS = ("mcp_servers.fs_git_server", "mcp_servers.shell_server")
PROJECT = Path(__file__).resolve().parent.parent


def server_params(module: str, repo: Path) -> StdioServerParameters:
    # The SDK passes servers only a safe subset of our environment, so the API key never reaches code the tests run.
    env = {"PYTHONPATH": str(PROJECT), "PYTHONUTF8": "1"}
    if "MINI_CODE_DOCKER_IMAGE" in os.environ:
        env["MINI_CODE_DOCKER_IMAGE"] = os.environ["MINI_CODE_DOCKER_IMAGE"]
    return StdioServerParameters(command=sys.executable, args=["-m", module, str(repo)], env=env)


class Tools:
    """Use as `async with Tools(servers)`. A server is anything mcp.Client accepts."""

    def __init__(self, servers: list) -> None:
        self._servers, self._stack = servers, AsyncExitStack()
        self._tools: dict[str, tuple] = {}  # name -> (client, tool)

    @classmethod
    def for_repo(cls, repo: Path) -> Tools:
        return cls([server_params(m, repo) for m in SERVERS])

    async def __aenter__(self) -> Tools:
        async with AsyncExitStack() as stack:  # closes the servers already started if a later one fails
            for server in self._servers:
                client = await stack.enter_async_context(Client(server))
                self._tools |= {t.name: (client, t) for t in (await client.list_tools()).tools}
            self._stack = stack.pop_all()
        return self

    async def __aexit__(self, *exc) -> None:
        await self._stack.__aexit__(*exc)

    def declarations(self, names: list[str]) -> list[dict]:
        """The named tools in Gemini's function-declaration format."""
        tools = [self._tools[n][1] for n in names]
        return [{"name": t.name, "description": t.description, "parametersJsonSchema": t.input_schema} for t in tools]

    async def call(self, name: str, args: dict) -> str:
        if name not in self._tools:
            raise ValueError(f"unknown tool: {name}")
        result = await self._tools[name][0].call_tool(name, args)
        text = "\n".join(c.text for c in result.content if c.type == "text")
        if result.is_error:
            raise RuntimeError(text)
        return text
