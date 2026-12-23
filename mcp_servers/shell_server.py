"""MCP server: runs tests and allowlisted commands, in Docker if it is running. Run: python -m mcp_servers.shell_server <repo>"""
from __future__ import annotations

import functools
import os
import shlex
import subprocess
import sys
import uuid
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

ALLOWED = {"pytest", "ruff", "mypy"}  # each is run as `python -m <name>`
TIMEOUT = 120
DEFAULT_IMAGE = "mini-code-sandbox"
DOCKERFILE = "FROM python:3.13-slim\nRUN pip install --no-cache-dir pytest ruff mypy\n"
NO_NETWORK = Path(__file__).parent / "no_network"


@functools.cache
def docker_image() -> str | None:
    """The image to run in, or None to use a subprocess. MINI_CODE_DOCKER_IMAGE picks another image; "off" disables Docker."""
    image = os.environ.get("MINI_CODE_DOCKER_IMAGE", DEFAULT_IMAGE)
    if image == "off":
        return None
    quiet = {"capture_output": True, "text": True}
    try:
        if subprocess.run(["docker", "info"], stdin=subprocess.DEVNULL, timeout=15, **quiet).returncode:
            return None
        if image == DEFAULT_IMAGE and subprocess.run(["docker", "image", "inspect", image], stdin=subprocess.DEVNULL, timeout=15, **quiet).returncode:
            subprocess.run(["docker", "build", "-t", image, "-"], input=DOCKERFILE, timeout=600, check=True, **quiet)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Docker not usable, running in a subprocess: {e}", file=sys.stderr)
        return None
    return image


def run(root: Path, args: list[str]) -> str:
    """Run `python -m args` in the repo with no network and a timeout."""
    image, name = docker_image(), f"mini-code-{uuid.uuid4().hex[:12]}"
    if image:
        cmd = ["docker", "run", "--rm", "--name", name, "--network", "none", "--memory", "1g", "--pids-limit", "256",
               "-v", f"{root}:/repo", "-w", "/repo", image, "python", "-m", *args]
        env = None
    else:
        cmd = [sys.executable, "-m", *args]
        # shortcut: blocks Python sockets only, so hostile code can get round it; start Docker when that matters
        env = {**os.environ, "PYTHONPATH": str(NO_NETWORK), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        r = subprocess.run(
            cmd, cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=TIMEOUT,  # the server's own stdin is the MCP connection
        )
    except subprocess.TimeoutExpired:
        if image:
            subprocess.run(["docker", "kill", name], stdin=subprocess.DEVNULL, capture_output=True)
        return f"timed out after {TIMEOUT}s"
    return f"exit code {r.returncode}\n{(r.stdout + r.stderr)[-4000:]}"  # the tail holds the failures and the summary


def check(root: Path, command: str) -> list[str]:
    """Split a command, or raise PermissionError if it is not allowed."""
    args = shlex.split(command)
    if not args or args[0] not in ALLOWED:
        raise PermissionError(f"command not allowed; use one of: {', '.join(sorted(ALLOWED))}")
    for arg in args[1:]:
        value = arg.split("=", 1)[-1]
        if not (root / value).resolve().is_relative_to(root):
            raise PermissionError(f"path outside repo root: {arg}")
    return args


def build_server(root: str | Path) -> MCPServer:
    server, repo = MCPServer("shell", log_level="WARNING"), Path(root).resolve()

    @server.tool(structured_output=False)
    def run_tests() -> str:
        """Run the repository's whole pytest suite and return the exit code and output."""
        return run(repo, ["pytest", "-q", "-p", "no:cacheprovider"])

    @server.tool(structured_output=False)
    def run_command(command: str) -> str:
        """Run one allowlisted command in the repo root: pytest, ruff or mypy, with arguments. No shell syntax."""
        try:
            return run(repo, check(repo, command))
        except (PermissionError, ValueError) as e:  # shlex raises ValueError on unbalanced quotes
            raise ToolError(str(e)) from e

    return server


if __name__ == "__main__":
    build_server(sys.argv[1]).run()
