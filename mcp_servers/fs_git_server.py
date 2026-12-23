"""MCP server: file and git tools confined to one repo. Run: python -m mcp_servers.fs_git_server <repo>"""
from __future__ import annotations

import difflib
import functools
import subprocess
import sys
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

SKIP = {".git", "__pycache__", ".venv", "node_modules", ".pytest_cache"}


class Repo:
    """File tools confined to one root. Remembers originals so it can produce a diff."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.originals: dict[str, str] = {}

    @staticmethod
    def _hidden(rel: Path) -> bool:
        # .git holds hooks that git would run, and .env holds secrets that would be sent to the model
        parts = [p.lower() for p in rel.parts]  # Windows ignores case
        return bool(SKIP & set(parts)) or any(p.startswith(".env") and p != ".env.example" for p in parts)

    def _path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()  # resolve() follows symlinks and "..", so the checks below are real
        if not p.is_relative_to(self.root):
            raise PermissionError(f"path outside repo root: {rel}")
        if self._hidden(p.relative_to(self.root)):
            raise PermissionError(f"path is off limits: {rel}")
        return p

    def list_files(self) -> str:
        """List all files in the repository, as paths relative to the repo root."""
        return "\n".join(
            p.relative_to(self.root).as_posix()
            for p in sorted(self.root.rglob("*"))
            if p.is_file() and not p.is_symlink() and not self._hidden(p.relative_to(self.root))
        )

    def read_file(self, path: str) -> str:
        """Read a text file. Path is relative to the repo root."""
        return self._path(path).read_text(encoding="utf-8")

    def write_file(self, path: str, content: str) -> str:
        """Overwrite (or create) a text file with the full new contents. Path is relative to the repo root."""
        p = self._path(path)
        key = p.relative_to(self.root).as_posix()
        newline = "\r\n" if p.exists() and b"\r\n" in p.read_bytes() else "\n"  # keep the file's own line endings
        if key not in self.originals:
            self.originals[key] = p.read_text(encoding="utf-8") if p.exists() else ""
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content.replace("\r\n", "\n"), encoding="utf-8", newline=newline)
        return f"wrote {len(content)} chars to {key}"

    def search_code(self, query: str) -> str:
        """Find lines containing the query text, ignoring case. Returns path:line: text, at most 50 matches."""
        hits = []
        for path in self.list_files().splitlines():
            try:
                lines = self.read_file(path).splitlines()
            except UnicodeDecodeError:
                continue  # binary file
            hits += [f"{path}:{n}: {line.strip()[:200]}" for n, line in enumerate(lines, 1) if query.lower() in line.lower()]
            if len(hits) >= 50:
                break
        return "\n".join(hits[:50]) or "no matches"

    def _git(self, *args: str) -> str:
        # stdin must be closed: the server's own stdin is the MCP connection
        r = subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=30,
        )
        if r.returncode:
            raise RuntimeError(r.stderr.strip()[:500])
        return r.stdout[:20000] or "(no changes)"

    def git_diff(self) -> str:
        """Show uncommitted changes to tracked files. Fails if the repo is not a git repository."""
        return self._git("diff", "--no-ext-diff", "--no-textconv", "--", ".")

    def git_status(self) -> str:
        """Show changed and untracked files. Fails if the repo is not a git repository."""
        return self._git("status", "--short", "--", ".")

    def session_diff(self) -> str:
        """Unified diff of every file written since this server started. Works without git."""
        out = []
        for key, old in self.originals.items():
            new = (self.root / key).read_text(encoding="utf-8")
            for line in difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{key}", f"b/{key}"):
                out.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
        return "".join(out)


def build_server(root: str | Path) -> MCPServer:
    server, repo = MCPServer("fs-git", log_level="WARNING"), Repo(root)

    def expose(method):
        @functools.wraps(method)
        def tool(*args, **kwargs):
            try:
                return method(*args, **kwargs)
            except (OSError, UnicodeDecodeError, RuntimeError, subprocess.SubprocessError) as e:
                raise ToolError(str(e)) from e  # the model needs the reason, so it can correct itself

        server.tool(structured_output=False)(tool)

    for method in (repo.list_files, repo.read_file, repo.write_file, repo.search_code, repo.git_diff, repo.git_status, repo.session_diff):
        expose(method)
    return server


if __name__ == "__main__":
    build_server(sys.argv[1]).run()
