from collections.abc import Callable

import pytest
from pydantic import BaseModel, ValidationError

from eval_loop_studio.domain import (
    AttemptOutput,
    RunState,
    TaskSpec,
    TimeoutAttemptReceipt,
)
from tests.unit.test_domain_receipts import failure_receipt


def _valid_task(*, goal: str = "g", max_iterations: int = 1) -> TaskSpec:
    return TaskSpec.model_validate(
        {
            "goal": goal,
            "checks": [{"kind": "valid_json"}],
            "max_iterations": max_iterations,
        }
    )


@pytest.mark.parametrize(
    "build",
    [
        lambda: _valid_task(goal="\ud800"),
        lambda: TaskSpec.model_validate(
            {
                "goal": "g",
                "checks": [{"kind": "contains", "value": "\ud800"}],
                "max_iterations": 1,
            }
        ),
        lambda: TaskSpec.model_validate(
            {
                "goal": "g",
                "checks": [{"kind": "json_has_keys", "keys": ["\ud800"]}],
                "max_iterations": 1,
            }
        ),
        lambda: AttemptOutput(candidate="\ud800"),
        lambda: failure_receipt(TimeoutAttemptReceipt, message="\ud800"),
    ],
)
def test_text_boundaries_reject_isolated_surrogates(
    build: Callable[[], BaseModel],
) -> None:
    # Given / When / Then
    with pytest.raises(ValidationError, match="valid UTF-8"):
        _ = build()


def test_task_spec_accepts_each_safe_check_kind() -> None:
    # Given
    raw_task = {
        "goal": "Return a JSON profile",
        "checks": [
            {"kind": "contains", "value": "Ada"},
            {"kind": "not_contains", "value": "error"},
            {"kind": "min_chars", "value": 2},
            {"kind": "max_chars", "value": 200},
            {"kind": "valid_json"},
        ],
        "max_iterations": 3,
    }
    # When
    task = TaskSpec.model_validate(raw_task)

    # Then
    assert tuple(check.kind for check in task.checks) == (
        "contains",
        "not_contains",
        "min_chars",
        "max_chars",
        "valid_json",
    )
    assert task.max_iterations == 3


@pytest.mark.parametrize("length", [1, 4_000])
def test_goal_accepts_exact_length_boundaries(length: int) -> None:
    # Given
    goal = "x" * length

    # When
    task = _valid_task(goal=goal)

    # Then
    assert len(task.goal) == length


@pytest.mark.parametrize("length", [0, 4_001])
def test_goal_rejects_out_of_range_lengths(length: int) -> None:
    # Given
    goal = "x" * length

    # When / Then
    with pytest.raises(ValidationError):
        _ = _valid_task(goal=goal)


@pytest.mark.parametrize(
    "raw_check",
    [
        {"kind": "contains", "value": "x"},
        {"kind": "contains", "value": "x" * 500},
        {"kind": "not_contains", "value": "x"},
        {"kind": "not_contains", "value": "x" * 500},
        {"kind": "min_chars", "value": 0},
        {"kind": "min_chars", "value": 20_000},
        {"kind": "max_chars", "value": 0},
        {"kind": "max_chars", "value": 20_000},
        {"kind": "json_has_keys", "keys": ["x"]},
        {"kind": "json_has_keys", "keys": ["x"] * 20},
        {"kind": "json_has_keys", "keys": ["x" * 100]},
    ],
)
def test_check_models_accept_exact_boundaries(
    raw_check: dict[str, str | int | list[str]],
) -> None:
    # Given
    raw_task = {"goal": "g", "checks": [raw_check], "max_iterations": 1}

    # When
    task = TaskSpec.model_validate(raw_task)

    # Then
    assert len(task.checks) == 1


@pytest.mark.parametrize(
    "raw_check",
    [
        {"kind": "contains", "value": ""},
        {"kind": "contains", "value": "x" * 501},
        {"kind": "not_contains", "value": ""},
        {"kind": "not_contains", "value": "x" * 501},
        {"kind": "min_chars", "value": -1},
        {"kind": "min_chars", "value": 20_001},
        {"kind": "max_chars", "value": -1},
        {"kind": "max_chars", "value": 20_001},
        {"kind": "json_has_keys", "keys": []},
        {"kind": "json_has_keys", "keys": ["x"] * 21},
        {"kind": "json_has_keys", "keys": [""]},
        {"kind": "json_has_keys", "keys": ["x" * 101]},
    ],
)
def test_check_models_reject_out_of_range_values(
    raw_check: dict[str, str | int | list[str]],
) -> None:
    # Given
    raw_task = {"goal": "g", "checks": [raw_check], "max_iterations": 1}

    # When / Then
    with pytest.raises(ValidationError):
        _ = TaskSpec.model_validate(raw_task)


@pytest.mark.parametrize("count", [1, 5])
def test_task_accepts_exact_check_count_boundaries(count: int) -> None:
    # Given
    checks = [{"kind": "valid_json"}] * count

    # When
    task = TaskSpec.model_validate({"goal": "g", "checks": checks, "max_iterations": 1})

    # Then
    assert len(task.checks) == count


@pytest.mark.parametrize("count", [0, 6])
def test_task_rejects_out_of_range_check_counts(count: int) -> None:
    # Given
    raw_task = {
        "goal": "g",
        "checks": [{"kind": "valid_json"}] * count,
        "max_iterations": 1,
    }

    # When / Then
    with pytest.raises(ValidationError):
        _ = TaskSpec.model_validate(raw_task)


@pytest.mark.parametrize("iterations", [1, 5])
def test_task_accepts_exact_iteration_boundaries(iterations: int) -> None:
    # Given / When
    task = _valid_task(max_iterations=iterations)

    # Then
    assert task.max_iterations == iterations


@pytest.mark.parametrize("iterations", [0, 6])
def test_task_rejects_out_of_range_iterations(iterations: int) -> None:
    # Given / When / Then
    with pytest.raises(ValidationError):
        _ = _valid_task(max_iterations=iterations)


@pytest.mark.parametrize("kind", ["regex", "shell", "url"])
def test_task_rejects_unknown_or_hostile_check_kinds(kind: str) -> None:
    # Given
    raw_task = {
        "goal": "untrusted; rm -rf /",
        "checks": [{"kind": kind, "value": "https://example.invalid"}],
        "max_iterations": 1,
    }

    # When / Then
    with pytest.raises(ValidationError, match="union_tag_invalid"):
        _ = TaskSpec.model_validate(raw_task)


def test_task_rejects_extra_fields() -> None:
    # Given
    raw_task = {
        "goal": "g",
        "checks": [{"kind": "valid_json", "script": "exit 0"}],
        "max_iterations": 1,
        "model": "user-controlled",
    }

    # When / Then
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        _ = TaskSpec.model_validate(raw_task)


def test_run_state_is_the_exact_closed_lifecycle_set() -> None:
    # Given / When
    values = tuple(state.value for state in RunState)

    # Then
    assert "|".join(values) == (
        "DRAFT|QUEUED|RUNNING|PASSED|EXHAUSTED|FAILED|CANCELLED|INTERRUPTED"
    )
