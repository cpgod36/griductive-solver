"""Small helpers for validating decoded JSON values.

``where`` is a human-readable location such as ``characters[3].clue`` and is
included in every error so a puzzle author can find the mistake.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping, TypeVar

from .errors import PuzzleFormatError

E = TypeVar("E", bound=Enum)


def require_mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PuzzleFormatError(f"{where}: expected an object")
    return value


def require_keys(data: Mapping[str, Any], keys: set[str], where: str) -> None:
    missing = sorted(keys - data.keys())
    if missing:
        raise PuzzleFormatError(f"{where}: missing field(s) {missing}")
    unknown = sorted(data.keys() - keys)
    if unknown:
        raise PuzzleFormatError(f"{where}: unknown field(s) {unknown}")


def require_str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PuzzleFormatError(f"{where}: expected a non-empty string")
    return value


def require_int(value: Any, where: str) -> int:
    # bool is a subclass of int, but JSON true/false is never a valid count.
    if isinstance(value, bool) or not isinstance(value, int):
        raise PuzzleFormatError(f"{where}: expected an integer")
    return value


def require_list(value: Any, where: str) -> list[Any]:
    if not isinstance(value, list):
        raise PuzzleFormatError(f"{where}: expected a list")
    return value


def require_enum(enum_type: type[E], value: Any, where: str) -> E:
    try:
        return enum_type(value)
    except ValueError:
        allowed = [member.value for member in enum_type]
        raise PuzzleFormatError(f"{where}: expected one of {allowed}") from None
