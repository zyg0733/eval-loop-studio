"""Canonical text and JSON helpers."""

import hashlib
import json
import unicodedata
from typing import Final

from pydantic import BaseModel
from pydantic_core import PydanticCustomError

_INVALID_UTF8_CODE: Final[str] = "invalid_utf8"
_INVALID_UTF8_MESSAGE: Final[str] = "Text must be valid UTF-8"


def normalize_text(value: str) -> str:
    """Return text with LF line endings and NFC Unicode composition."""
    lf_text = value.replace("\r\n", "\n").replace("\r", "\n")
    normalized = unicodedata.normalize("NFC", lf_text)
    try:
        _ = normalized.encode("utf-8")
    except UnicodeEncodeError as error:
        raise PydanticCustomError(
            _INVALID_UTF8_CODE,
            _INVALID_UTF8_MESSAGE,
        ) from error
    return normalized


def canonical_json_bytes(model: BaseModel) -> bytes:
    """Serialize a Pydantic model to stable canonical UTF-8 JSON bytes."""
    return json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_sha256(model: BaseModel) -> str:
    """Return the lowercase SHA-256 digest of canonical model bytes."""
    return hashlib.sha256(canonical_json_bytes(model)).hexdigest()
