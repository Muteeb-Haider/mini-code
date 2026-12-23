import subprocess
from types import SimpleNamespace

import pytest

from mcp_servers import shell_server


@pytest.fixture(autouse=True)
def fresh_docker_check():
    shell_server.docker_image.cache_clear()
    yield
    shell_server.docker_image.cache_clear()


def test_allowlist(tmp_path):
    assert shell_server.check(tmp_path, "pytest -q tests/test_a.py") == ["pytest", "-q", "tests/test_a.py"]
    for bad in ["", "rm -rf .", "python -c 1", "pytest ../other", "ruff check --config=../x", "mypy /etc"]:
        with pytest.raises(PermissionError):
            shell_server.check(tmp_path, bad)


def test_run_reports_failure_then_pass(sample):
    args = ["pytest", "-q", "-p", "no:cacheprovider"]
    assert shell_server.run(sample, args).startswith("exit code 1")  # the planted bug
    users = sample / "users.py"
    users.write_text(users.read_text(encoding="utf-8").replace("page * size", "(page - 1) * size"), encoding="utf-8")
    out = shell_server.run(sample, args)
    assert out.startswith("exit code 0") and "2 passed" in out


def test_no_network_and_timeout(tmp_path, monkeypatch):
    (tmp_path / "test_net.py").write_text(
        "import socket, pytest\ndef test_net():\n    with pytest.raises(OSError, match='blocked by mini-code'):\n"
        "        socket.create_connection(('127.0.0.1', 9))\n", encoding="utf-8")
    assert shell_server.run(tmp_path, ["pytest", "-q"]).startswith("exit code 0")
    monkeypatch.setattr(shell_server, "TIMEOUT", 1)
    (tmp_path / "test_net.py").write_text("import time\ndef test_slow():\n    time.sleep(30)\n", encoding="utf-8")
    assert shell_server.run(tmp_path, ["pytest", "-q"]) == "timed out after 1s"


def test_docker_command_when_available(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setenv("MINI_CODE_DOCKER_IMAGE", "my-image")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: seen.append(cmd) or SimpleNamespace(returncode=0, stdout="ok", stderr=""))
    assert shell_server.run(tmp_path, ["pytest"]) == "exit code 0\nok"
    cmd = " ".join(seen[-1])
    assert cmd.startswith("docker run --rm") and "--network none" in cmd and cmd.endswith("my-image python -m pytest")
