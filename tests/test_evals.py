import pytest

from evals.run_evals import apply_edits, load_tasks, passes, prepare, write_report

TASKS = load_tasks()


def test_there_are_enough_tasks():
    assert len(TASKS) >= 20 and {t["kind"] for t in TASKS.values()} == {"bug", "feature", "refactor"}


@pytest.mark.parametrize("name", TASKS)
def test_task_fails_before_its_solution_and_passes_after(name, tmp_path):
    repo = prepare(TASKS[name], tmp_path)
    assert not passes(repo, TASKS[name])
    apply_edits(repo, TASKS[name], "solution")
    assert passes(repo, TASKS[name])


def test_report():
    result = {"task": "a", "kind": "bug", "model": "m", "success": True, "status": "passed", "steps": 4, "tool_calls": 8, "tool_errors": 2,
              "replans": 0, "seconds": 3.0, "input_tokens": 100, "output_tokens": 10, "cost_usd": 0.01}
    text = write_report([result, {**result, "task": "b", "success": False}], {"a": 1, "b": None}, total=2)
    assert "1/2 (50%)" in text and "4/16 (25.0%)" in text and "b (missed)" in text
