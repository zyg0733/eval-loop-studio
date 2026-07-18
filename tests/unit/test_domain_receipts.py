import pytest
from pydantic import TypeAdapter, ValidationError

from eval_loop_studio.domain import (
    AttemptReceipt,
    ContentFilterAttemptReceipt,
    FailureAttemptReceiptBase,
    GenerationFailureReceipt,
    InternalAttemptReceipt,
    InvalidOutputAttemptReceipt,
    ProviderAttemptReceipt,
    TimeoutAttemptReceipt,
    UsageLimitAttemptReceipt,
)


def failure_receipt[
    T: FailureAttemptReceiptBase,
](receipt_type: type[T], message: str = "safe diagnostic") -> T:
    return receipt_type(
        attempt_no=1,
        task_hash="a" * 64,
        app_version="0.1.0",
        model_version="demo-v1",
        verifier_version="1",
        message=message,
    )


def test_attempt_receipts_enforce_generated_and_failure_shapes() -> None:
    # Given
    common = {
        "attempt_no": 1,
        "task_hash": "a" * 64,
        "app_version": "0.1.0",
        "model_version": "demo-v1",
        "verifier_version": "1",
    }
    generated = {
        **common,
        "outcome": "GENERATED",
        "candidate": "Ada",
        "usage": {
            "request_count": 1,
            "input_tokens": 4,
            "output_tokens": 2,
            "total_tokens": 6,
        },
        "checks": [
            {
                "position": 1,
                "kind": "contains",
                "passed": True,
                "expected": "Ada",
                "observed": "present",
            }
        ],
    }
    failed = {**common, "outcome": "TIMEOUT", "message": "request timed out"}
    adapter: TypeAdapter[AttemptReceipt] = TypeAdapter(AttemptReceipt)

    # When
    _ = adapter.validate_python(generated)
    failed_receipt = adapter.validate_python(failed)
    invalid_checks = {**failed, "checks": generated["checks"]}

    # Then
    assert failed_receipt.candidate is None
    assert failed_receipt.checks == ()
    with pytest.raises(ValidationError):
        _ = adapter.validate_python({**failed, "candidate": "must be rejected"})
    with pytest.raises(ValidationError):
        _ = adapter.validate_python(invalid_checks)


@pytest.mark.parametrize(
    ("receipt", "expected_outcome"),
    [
        (failure_receipt(TimeoutAttemptReceipt), "TIMEOUT"),
        (failure_receipt(ProviderAttemptReceipt), "PROVIDER"),
        (failure_receipt(ContentFilterAttemptReceipt), "CONTENT_FILTER"),
        (failure_receipt(UsageLimitAttemptReceipt), "USAGE_LIMIT"),
        (failure_receipt(InvalidOutputAttemptReceipt), "INVALID_OUTPUT"),
        (failure_receipt(InternalAttemptReceipt), "INTERNAL"),
    ],
)
def test_each_generation_failure_has_the_closed_empty_shape(
    receipt: GenerationFailureReceipt,
    expected_outcome: str,
) -> None:
    # Given / When / Then
    assert receipt.outcome == expected_outcome
    assert receipt.candidate is None
    assert receipt.checks == ()
    assert receipt.usage is None
