import copy
import shutil
from pathlib import Path

import pytest

from orchestrator.state import Session, State

SAMPLE = Path(__file__).parent.parent / "sample_repo"


@pytest.fixture(autouse=True)
def no_docker(monkeypatch):
    monkeypatch.setenv("MINI_CODE_DOCKER_IMAGE", "off")


@pytest.fixture
def sample(tmp_path):
    return Path(shutil.copytree(SAMPLE, tmp_path / "r", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache")))


@pytest.fixture
def make_session(tmp_path):
    def make(responses=(), task="fix pagination", **limits):
        """A session whose model plays back canned responses. The requests it got are in session.bodies."""
        it, bodies = iter(responses), []

        def client(body):
            bodies.append(copy.deepcopy(body))  # the coder keeps appending to the same list
            return next(it)

        session = Session(State(task), tmp_path / "trace.jsonl", client, log=lambda *_: None, **limits)
        session.bodies = bodies
        return session

    return make


def reply(*parts, finish="STOP"):
    return {
        "candidates": [{"content": {"role": "model", "parts": list(parts)}, "finishReason": finish}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5},
    }


def call(name, **args):
    return reply({"functionCall": {"name": name, "args": args}})
