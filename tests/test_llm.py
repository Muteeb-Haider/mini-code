import io
import os
import urllib.error

import pytest

from agents import llm


def test_load_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comment\nMC_A="quoted"\nMC_B=\nMC_C=from_file\n\nnot a setting\n', encoding="utf-8")
    monkeypatch.delenv("MC_A", raising=False)
    monkeypatch.delenv("MC_B", raising=False)
    monkeypatch.setenv("MC_C", "real_env")
    llm.load_env(env)
    assert os.environ["MC_A"] == "quoted"
    assert "MC_B" not in os.environ  # empty value skipped, so defaults still apply
    assert os.environ["MC_C"] == "real_env"  # real environment wins
    monkeypatch.delenv("MC_A")


@pytest.mark.parametrize("failure, attempts", [
    (lambda: TimeoutError("slow"), 4),
    (lambda: urllib.error.HTTPError("u", 503, "busy", {}, io.BytesIO(b"busy")), 4),
    (lambda: urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b"bad")), 1),
])
def test_gemini_retries_only_what_can_recover(monkeypatch, failure, attempts):
    seen = []

    def urlopen(req, timeout):
        seen.append(req)
        raise failure()

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(llm.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError):
        llm.gemini({})
    assert len(seen) == attempts
