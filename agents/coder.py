"""Coder: a tool loop that reads and edits files until the model says its step is done."""
from __future__ import annotations

from agents.llm import text_of
from orchestrator.state import Session

SYSTEM = (
    "You are a coding agent working in a local repository. Read every file before you change it, and use write_file to "
    "save the full new contents. Change only what your step needs, and do not edit existing tests unless the task asks "
    "for it. When done, reply with a short summary and no tool call."
)
TOOLS = ["list_files", "read_file", "search_code", "write_file", "git_diff", "git_status", "run_command"]


class StepFailed(Exception):
    """The model gave up on a step, so the planner should try another way."""


async def run_step(session: Session, tools, step: dict, context: str) -> str:
    """Carry out one plan step and return the model's summary. The session's budget is what stops a runaway loop."""
    prompt = (
        f"Overall task: {session.state.task}\n\nYour step: {step['description']}\nExpected: {step['expected_output']}\n\n"
        f"Possibly relevant code, indexed before any edits:\n{context}"
    )
    contents: list = [{"role": "user", "parts": [{"text": prompt}]}]
    while True:
        response = session.llm("coder", {
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "tools": [{"functionDeclarations": tools.declarations(TOOLS)}],
            "contents": contents,
        })
        candidate = (response.get("candidates") or [{}])[0]
        content = candidate.get("content") or {"role": "model", "parts": []}
        contents.append(content)  # sent back verbatim: Gemini needs its thought signatures returned
        calls = [p["functionCall"] for p in content.get("parts", []) if "functionCall" in p]
        if not calls:
            if candidate.get("finishReason") != "STOP":
                raise StepFailed(f"coder stopped early: {candidate.get('finishReason', 'no answer')}")
            return text_of(response)

        results = []
        for c in calls:
            try:
                if c["name"] not in TOOLS:
                    raise ValueError(f"unknown tool: {c['name']}")
                out = {"result": await session.tool(tools, "coder", c["name"], c.get("args", {}))}
            except Exception as e:  # tool errors go back to the model, not up the stack
                out = {"error": str(e)}
            results.append({"functionResponse": {"name": c["name"], "response": out, **({"id": c["id"]} if "id" in c else {})}})
        contents.append({"role": "user", "parts": results})
