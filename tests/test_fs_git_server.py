import subprocess

import pytest

from mcp_servers.fs_git_server import Repo


def test_blocks_paths_outside_root_and_secrets(sample):
    repo = Repo(sample)
    (sample / ".env").write_text("SECRET=1", encoding="utf-8")
    for bad in ["../x.py", "/etc/passwd", "tests/../../x.py", ".git/hooks/pre-commit", ".GIT/config", ".env", ".env.local"]:
        with pytest.raises(PermissionError):
            repo.write_file(bad, "x")
        with pytest.raises(PermissionError):
            repo.read_file(bad)
    assert ".env" not in repo.list_files().splitlines()
    assert repo.search_code("SECRET") == "no matches"


def test_list_read_write_and_diff(sample):
    repo = Repo(sample)
    assert "users.py" in repo.list_files().splitlines()
    repo.write_file("users.py", repo.read_file("users.py").replace("page * size", "(page - 1) * size"))
    repo.write_file("new/a.txt", "no newline")
    assert "+    start = (page - 1) * size" in repo.session_diff()
    assert "+no newline\n\\ No newline at end of file\n" in repo.session_diff()
    assert repo.search_code("DEF PAGINATE").startswith("users.py:4: def paginate")


@pytest.mark.parametrize("ending", [b"\n", b"\r\n"])
def test_write_keeps_line_endings(tmp_path, ending):
    (tmp_path / "a.txt").write_bytes(b"one" + ending)
    Repo(tmp_path).write_file("a.txt", "one\ntwo\n")
    assert (tmp_path / "a.txt").read_bytes() == b"one" + ending + b"two" + ending


def test_git_tools(sample):
    repo = Repo(sample)
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=sample, check=True, capture_output=True)
    git("init"), git("add", "."), git("commit", "-m", "x")
    assert repo.git_status() == "(no changes)"
    repo.write_file("users.py", "x = 1\n")
    assert "M users.py" in repo.git_status() and "+x = 1" in repo.git_diff()
