import pytest
from pydantic import ValidationError

from eval_loop_studio.canonical import canonical_json_bytes, canonical_sha256
from eval_loop_studio.domain import (
    AttemptOutput,
    Check,
    ContainsCheck,
    JsonHasKeysCheck,
    MaxCharsCheck,
    MinCharsCheck,
    NotContainsCheck,
    TaskSpec,
    ValidJsonCheck,
    VerificationResult,
)
from eval_loop_studio.verifier import verify


def _verify_one(check: Check, candidate: str) -> VerificationResult:
    task = TaskSpec(goal="verify", checks=(check,), max_iterations=1)
    return verify(task, AttemptOutput(candidate=candidate))


def test_attempt_output_normalizes_text_before_enforcing_limit() -> None:
    # Given
    decomposed_candidate = ("e\u0301" * 10_001).replace(
        "e\u0301e\u0301", "e\u0301\r\ne\u0301", 1
    )

    # When
    output = AttemptOutput(candidate=decomposed_candidate)

    # Then
    assert len(output.candidate) == 10_002
    assert output.candidate.startswith("é\né")


@pytest.mark.parametrize("length", [0, 20_000])
def test_candidate_accepts_only_its_upper_length_boundary(length: int) -> None:
    # Given
    candidate = "x" * length

    # When
    output = AttemptOutput(candidate=candidate)

    # Then
    assert len(output.candidate) == length


def test_candidate_rejects_more_than_twenty_thousand_normalized_chars() -> None:
    # Given
    candidate = "x" * 20_001

    # When / Then
    with pytest.raises(ValidationError):
        _ = AttemptOutput(candidate=candidate)


def test_task_spec_has_fixed_canonical_utf8_vector_and_hash() -> None:
    # Given
    task = TaskSpec.model_validate(
        {
            "goal": "Cafe\u0301\r\nJSON",
            "checks": [
                {"kind": "contains", "value": "e\u0301"},
                {"kind": "valid_json"},
            ],
            "max_iterations": 2,
        }
    )
    expected_bytes = (
        b'{"checks":[{"kind":"contains","value":"\xc3\xa9"},'
        b'{"kind":"valid_json"}],"goal":"Caf\xc3\xa9\\nJSON","max_iterations":2}'
    )

    # When
    canonical_bytes = canonical_json_bytes(task)
    digest = canonical_sha256(task)

    # Then
    assert canonical_bytes == expected_bytes
    assert digest == "beb9dbec3ec493716803019613cd0f4b5198fe423cc9829b98cd24aac2ee3f27"


def test_json_candidate_passes_valid_json_and_required_keys() -> None:
    # Given
    task = TaskSpec.model_validate(
        {
            "goal": "Return a named JSON object",
            "checks": [
                {"kind": "valid_json"},
                {"kind": "json_has_keys", "keys": ["name"]},
            ],
            "max_iterations": 1,
        }
    )
    output = AttemptOutput(candidate='{"name":"Ada"}')
    # When
    result = verify(task, output)

    # Then
    assert result.passed is True
    assert tuple(receipt.passed for receipt in result.checks) == (True, True)
    assert result.checks[1].observed == "all keys present"


@pytest.mark.parametrize(
    ("check", "candidate", "expected_passed", "expected_observed"),
    [
        (ContainsCheck(kind="contains", value="Ada"), "Ada", True, "present"),
        (ContainsCheck(kind="contains", value="ada"), "Ada", False, "absent"),
        (NotContainsCheck(kind="not_contains", value="error"), "ok", True, "absent"),
        (
            NotContainsCheck(kind="not_contains", value="error"),
            "error",
            False,
            "present",
        ),
        (MinCharsCheck(kind="min_chars", value=3), "Ada", True, "3"),
        (MinCharsCheck(kind="min_chars", value=4), "Ada", False, "3"),
        (MaxCharsCheck(kind="max_chars", value=3), "Ada", True, "3"),
        (MaxCharsCheck(kind="max_chars", value=2), "Ada", False, "3"),
        (ValidJsonCheck(kind="valid_json"), "42", True, "valid JSON"),
        (
            ValidJsonCheck(kind="valid_json"),
            '{"name":}',
            False,
            "invalid JSON at line 1, column 9",
        ),
        (
            JsonHasKeysCheck(kind="json_has_keys", keys=("name",)),
            '{"name":"Ada"}',
            True,
            "all keys present",
        ),
        (
            JsonHasKeysCheck(kind="json_has_keys", keys=("name",)),
            '{"other":1}',
            False,
            'missing keys: ["name"]',
        ),
        (
            JsonHasKeysCheck(kind="json_has_keys", keys=("name",)),
            '["name"]',
            False,
            "top-level JSON value is not an object",
        ),
        (
            JsonHasKeysCheck(kind="json_has_keys", keys=("name",)),
            '{"name":}',
            False,
            "invalid JSON at line 1, column 9",
        ),
    ],
)
def test_each_check_returns_exact_deterministic_evidence(
    check: Check,
    candidate: str,
    expected_passed: bool,
    expected_observed: str,
) -> None:
    # Given / When
    result = _verify_one(check, candidate)

    # Then
    assert result.passed is expected_passed
    assert result.checks[0].passed is expected_passed
    assert result.checks[0].observed == expected_observed


def test_normalized_equivalent_inputs_produce_byte_identical_results() -> None:
    # Given
    decomposed_task = TaskSpec.model_validate(
        {
            "goal": "Cafe\u0301\r\nline",
            "checks": [{"kind": "contains", "value": "e\u0301\r\n"}],
            "max_iterations": 1,
        }
    )
    composed_task = TaskSpec.model_validate(
        {
            "goal": "Café\nline",
            "checks": [{"kind": "contains", "value": "é\n"}],
            "max_iterations": 1,
        }
    )

    # When
    decomposed = verify(decomposed_task, AttemptOutput(candidate="e\u0301\rvalue"))
    composed = verify(composed_task, AttemptOutput(candidate="é\nvalue"))

    # Then
    assert decomposed_task == composed_task
    assert canonical_json_bytes(decomposed) == canonical_json_bytes(composed)


def test_character_checks_count_normalized_unicode_code_points() -> None:
    # Given
    task = TaskSpec.model_validate(
        {
            "goal": "count",
            "checks": [
                {"kind": "min_chars", "value": 1},
                {"kind": "max_chars", "value": 1},
            ],
            "max_iterations": 1,
        }
    )

    # When
    result = verify(task, AttemptOutput(candidate="e\u0301"))

    # Then
    assert result.passed is True
    assert tuple(receipt.observed for receipt in result.checks) == ("1", "1")


def test_excessively_nested_json_fails_without_escaping_verifier() -> None:
    # Given
    deeply_nested = "[" * 9_999 + "0" + "]" * 9_999

    # When
    result = _verify_one(ValidJsonCheck(kind="valid_json"), deeply_nested)

    # Then
    assert result.passed is False
    assert result.checks[0].observed == "invalid JSON at line 1, column 1"


def test_oversized_json_integer_fails_without_escaping_verifier() -> None:
    # Given
    oversized_integer = "9" * 5_000

    # When
    result = _verify_one(ValidJsonCheck(kind="valid_json"), oversized_integer)

    # Then
    assert result.passed is False
    assert result.checks[0].observed == "invalid JSON at line 1, column 1"


def test_check_receipts_are_immutable() -> None:
    # Given
    receipt = _verify_one(
        ContainsCheck(kind="contains", value="Ada"),
        "Ada",
    ).checks[0]

    # When / Then
    with pytest.raises(ValidationError, match="Instance is frozen"):
        receipt.passed = False
