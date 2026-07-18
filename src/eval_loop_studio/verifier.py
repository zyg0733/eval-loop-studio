"""Pure deterministic candidate verifier."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from json import JSONDecodeError
from typing import Final, Protocol, assert_never

from eval_loop_studio.domain import (
    AttemptOutput,
    Check,
    CheckKind,
    CheckReceipt,
    ContainsCheck,
    JsonHasKeysCheck,
    MaxCharsCheck,
    MinCharsCheck,
    NotContainsCheck,
    TaskSpec,
    ValidJsonCheck,
    VerificationResult,
)


@dataclass(frozen=True, slots=True)
class _JsonObject:
    keys: frozenset[str]


type _JsonValue = str | int | float | bool | None | list[_JsonValue] | _JsonObject


class _JsonLoader(Protocol):
    def __call__(
        self,
        s: str,
        *,
        object_pairs_hook: Callable[[list[tuple[str, _JsonValue]]], _JsonObject],
    ) -> _JsonValue: ...


_JSON_LOADS: Final[_JsonLoader] = json.loads


@dataclass(frozen=True, slots=True)
class _ParsedObject:
    keys: frozenset[str]


@dataclass(frozen=True, slots=True)
class _ParsedNonObject:
    pass


@dataclass(frozen=True, slots=True)
class _InvalidJson:
    line: int
    column: int


type _ParsedJson = _ParsedObject | _ParsedNonObject | _InvalidJson


def _parse_json(candidate: str) -> _ParsedJson:
    root_keys: frozenset[str] = frozenset()

    def capture_keys(pairs: list[tuple[str, _JsonValue]]) -> _JsonObject:
        nonlocal root_keys
        root_keys = frozenset(key for key, _value in pairs)
        return _JsonObject(keys=root_keys)

    try:
        _JSON_LOADS(
            candidate,
            object_pairs_hook=capture_keys,
        )
    except JSONDecodeError as error:
        return _InvalidJson(line=error.lineno, column=error.colno)
    except ValueError:
        return _InvalidJson(line=1, column=1)
    except RecursionError:
        return _InvalidJson(line=1, column=1)

    if candidate.lstrip().startswith("{"):
        return _ParsedObject(keys=root_keys)
    return _ParsedNonObject()


def _json_observation(parsed: _ParsedJson) -> tuple[bool, str]:
    match parsed:
        case _ParsedObject() | _ParsedNonObject():
            return True, "valid JSON"
        case _InvalidJson(line=line, column=column):
            return False, f"invalid JSON at line {line}, column {column}"
        case unreachable:
            assert_never(unreachable)


def _keys_observation(
    parsed: _ParsedJson,
    required_keys: tuple[str, ...],
) -> tuple[bool, str]:
    match parsed:
        case _ParsedObject(keys=keys):
            missing = tuple(key for key in required_keys if key not in keys)
            if missing:
                rendered = json.dumps(
                    missing,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                return False, f"missing keys: {rendered}"
            return True, "all keys present"
        case _ParsedNonObject():
            return False, "top-level JSON value is not an object"
        case _InvalidJson(line=line, column=column):
            return False, f"invalid JSON at line {line}, column {column}"
        case unreachable:
            assert_never(unreachable)


def _verify_check(
    check: Check,
    candidate: str,
    position: int,
    parsed: _ParsedJson,
) -> CheckReceipt:
    match check:
        case ContainsCheck(value=value):
            present = value in candidate
            return CheckReceipt(
                position=position,
                kind=CheckKind.CONTAINS,
                passed=present,
                expected=value,
                observed="present" if present else "absent",
            )
        case NotContainsCheck(value=value):
            present = value in candidate
            return CheckReceipt(
                position=position,
                kind=CheckKind.NOT_CONTAINS,
                passed=not present,
                expected=value,
                observed="present" if present else "absent",
            )
        case MinCharsCheck(value=minimum):
            length = len(candidate)
            return CheckReceipt(
                position=position,
                kind=CheckKind.MIN_CHARS,
                passed=length >= minimum,
                expected=str(minimum),
                observed=str(length),
            )
        case MaxCharsCheck(value=maximum):
            length = len(candidate)
            return CheckReceipt(
                position=position,
                kind=CheckKind.MAX_CHARS,
                passed=length <= maximum,
                expected=str(maximum),
                observed=str(length),
            )
        case ValidJsonCheck():
            passed, observed = _json_observation(parsed)
            return CheckReceipt(
                position=position,
                kind=CheckKind.VALID_JSON,
                passed=passed,
                expected="valid JSON",
                observed=observed,
            )
        case JsonHasKeysCheck(keys=keys):
            passed, observed = _keys_observation(parsed, keys)
            return CheckReceipt(
                position=position,
                kind=CheckKind.JSON_HAS_KEYS,
                passed=passed,
                expected=json.dumps(
                    keys,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                observed=observed,
            )
        case unreachable:
            assert_never(unreachable)


def verify(task: TaskSpec, output: AttemptOutput) -> VerificationResult:
    """Evaluate one typed candidate without external state or side effects."""
    parsed = _parse_json(output.candidate)
    receipts = tuple(
        _verify_check(check, output.candidate, position, parsed)
        for position, check in enumerate(task.checks, start=1)
    )
    return VerificationResult(checks=receipts)
