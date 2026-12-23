"""Gemini over plain HTTPS, plus the .env loader."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


def load_env(path: str | Path = ".env") -> None:
    """Load KEY=VALUE lines into os.environ. Real environment variables win; empty values are skipped."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        value = value.strip().strip("\"'")
        if sep and value and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value)


load_env()  # before the settings below read the environment; .env is looked up in the current folder

MODEL = os.environ.get("MINI_CODE_MODEL", "gemini-flash-latest")
API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def gemini(body: dict) -> dict:
    """POST one generateContent request. Retries rate limits, overloads and dropped connections."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("Set GEMINI_API_KEY (free key from aistudio.google.com).")
    req = urllib.request.Request(
        API_URL.format(model=MODEL),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            error = f"Gemini API {e.code}: {e.read().decode(errors='replace')[:500]}"
            if e.code not in (429, 500, 503):
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            error = f"Gemini API unreachable: {e}"
        if attempt < 3:
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(error)


def text_of(response: dict) -> str:
    """The visible text of a response, without the model's thoughts."""
    content = (response.get("candidates") or [{}])[0].get("content") or {}
    return "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))
