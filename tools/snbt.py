"""Minimal SNBT reader/writer for FTB Quests quest files.

Supports the subset FTB Quests actually emits:
  - compounds ``{key: value ...}`` (unquoted simple keys, quoted exotic keys)
  - lists ``[a b c]`` / ``[a, b, c]`` (commas optional, whitespace separates)
  - strings with ``\\"`` / ``\\\\`` / ``\\n`` escapes
  - numbers: int, long (``L``), byte (``B``), short (``S``), float (``F``),
    double (``D``), and bare decimals
  - booleans ``true`` / ``false``

Parsed values map to Python: compound->dict, list->list, string->str,
int/long/byte/short->int, float/double->float, bool->bool.

``dumps`` emits newline-separated, tab-indented SNBT (the Skybound/FTB style).
Plain ints emit without a suffix (FTB reads those fields with ``getInt``);
wrap a value in :class:`Long` to emit the ``L`` suffix — FTB Quests writes
``table_id`` (reward) and KillTask ``value`` as NBT longs and reads them with
``getLong`` (verified against ftb-quests 2101.1.42 bytecode + Skybound files).
Doubles emit as ``<repr>d``.
"""

from __future__ import annotations

import re
from typing import Any

__all__ = ["loads", "dumps", "Long"]


class Long(int):
    """int that dumps with the NBT long suffix (``L``).

    FTB Quests reads some fields with ``CompoundTag.getLong`` (reward
    ``table_id``, KillTask ``value``) and its own writer emits them as
    ``<n>L`` — a plain int there would be an IntTag (wrong tag type).
    ``loads`` round-trips ``<n>L`` back to a plain int, so Long-ness only
    matters at emit time.
    """

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Long({int(self)})"

# Characters that terminate an unquoted token (a number / bool value).
_VALUE_TERMINATORS = set(",}]\r\n \t")
# Characters that terminate an unquoted compound key.
_KEY_TERMINATORS = set(": \t\r\n,}]")
# A key simple enough to emit without quotes (SNBT unquoted-string charset).
_SIMPLE_KEY = re.compile(r"^[A-Za-z0-9_\-.+]+$")
_STRING_ESCAPES = {
    '"': '"', "\\": "\\", "/": "/", "n": "\n", "t": "\t",
    "r": "\r", "b": "\b", "f": "\f",
}


class SNBTError(ValueError):
    """Raised when the input is not valid SNBT."""


def loads(text: str) -> Any:
    """Parse an SNBT string into Python objects."""
    return _Parser(text).parse()


def dumps(obj: Any) -> str:
    """Render a Python object as SNBT."""
    return _emit(obj, 0)


# --------------------------------------------------------------------------- parser


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self.n = len(text)

    # -- helpers ---------------------------------------------------------
    def _error(self, msg: str) -> SNBTError:
        line = self.text.count("\n", 0, self.pos) + 1
        return SNBTError(f"{msg} at line {line} (pos {self.pos})")

    def _skip_ws(self) -> None:
        # Whitespace AND commas are both separators in FTB's SNBT.
        while self.pos < self.n and self.text[self.pos] in " \t\r\n,":
            self.pos += 1

    def _peek(self) -> str:
        if self.pos >= self.n:
            raise self._error("unexpected end of input")
        return self.text[self.pos]

    # -- entry -----------------------------------------------------------
    def parse(self) -> Any:
        self._skip_ws()
        value = self._parse_value()
        return value

    def _parse_value(self) -> Any:
        self._skip_ws()
        c = self._peek()
        if c == "{":
            return self._parse_compound()
        if c == "[":
            return self._parse_list()
        if c == '"':
            return self._parse_string()
        return self._parse_unquoted()

    def _parse_compound(self) -> dict:
        self.pos += 1  # consume '{'
        result: dict = {}
        while True:
            self._skip_ws()
            if self.pos >= self.n:
                raise self._error("unterminated compound")
            if self.text[self.pos] == "}":
                self.pos += 1
                return result
            key = self._parse_key()
            self._skip_ws()
            if self.pos >= self.n or self.text[self.pos] != ":":
                raise self._error(f"expected ':' after key {key!r}")
            self.pos += 1
            result[key] = self._parse_value()

    def _parse_key(self) -> str:
        if self.text[self.pos] == '"':
            return self._parse_string()
        start = self.pos
        while self.pos < self.n and self.text[self.pos] not in _KEY_TERMINATORS:
            self.pos += 1
        key = self.text[start:self.pos]
        if not key:
            raise self._error("empty compound key")
        return key

    def _parse_list(self) -> list:
        self.pos += 1  # consume '['
        result: list = []
        while True:
            self._skip_ws()
            if self.pos >= self.n:
                raise self._error("unterminated list")
            if self.text[self.pos] == "]":
                self.pos += 1
                return result
            result.append(self._parse_value())

    def _parse_string(self) -> str:
        self.pos += 1  # consume opening quote
        chars: list[str] = []
        while self.pos < self.n:
            c = self.text[self.pos]
            if c == '"':
                self.pos += 1
                return "".join(chars)
            if c == "\\":
                self.pos += 1
                if self.pos >= self.n:
                    raise self._error("unterminated escape sequence")
                e = self.text[self.pos]
                if e == "u":
                    hexits = self.text[self.pos + 1:self.pos + 5]
                    try:
                        chars.append(chr(int(hexits, 16)))
                    except ValueError:
                        raise self._error(f"bad \\u escape \\u{hexits}")
                    self.pos += 5
                elif e in _STRING_ESCAPES:
                    chars.append(_STRING_ESCAPES[e])
                    self.pos += 1
                else:
                    # Lenient: keep the escaped char as-is.
                    chars.append(e)
                    self.pos += 1
            else:
                chars.append(c)
                self.pos += 1
        raise self._error("unterminated string")

    def _parse_unquoted(self) -> Any:
        start = self.pos
        while self.pos < self.n and self.text[self.pos] not in _VALUE_TERMINATORS:
            self.pos += 1
        token = self.text[start:self.pos]
        if token == "true":
            return True
        if token == "false":
            return False
        return _coerce_number(token)


def _coerce_number(token: str) -> Any:
    """Turn an unquoted token into int/float (or a string as a last resort)."""
    if not token:
        raise SNBTError("empty value token")
    suffix = token[-1]
    if suffix in "LlBbSs":
        return int(token[:-1])
    if suffix in "FfDd":
        return float(token[:-1])
    if any(ch in token for ch in ".eE"):
        try:
            return float(token)
        except ValueError:
            pass
    try:
        return int(token)
    except ValueError:
        # Not a number — treat as an unquoted string (lenient; FTB quotes strings).
        return token


# --------------------------------------------------------------------------- emitter


def _emit(obj: Any, indent: int) -> str:
    pad = "\t" * indent
    pad_in = "\t" * (indent + 1)
    if isinstance(obj, dict):
        if not obj:
            return "{}"
        lines = [f"{pad_in}{_emit_key(k)}: {_emit_value(v, indent + 1)}" for k, v in obj.items()]
        return "{\n" + "\n".join(lines) + "\n" + pad + "}"
    if isinstance(obj, list):
        if not obj:
            return "[]"
        lines = [f"{pad_in}{_emit_value(v, indent + 1)}" for v in obj]
        return "[\n" + "\n".join(lines) + "\n" + pad + "]"
    return _emit_scalar(obj)


def _emit_value(v: Any, indent: int) -> str:
    if isinstance(v, (dict, list)):
        return _emit(v, indent)
    return _emit_scalar(v)


def _emit_scalar(v: Any) -> str:
    # bool must be checked before int (bool is a subclass of int in Python).
    if isinstance(v, bool):
        return "true" if v else "false"
    # Long before int (Long is a subclass of int in Python).
    if isinstance(v, Long):
        return f"{int(v)}L"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return f"{v!r}d"
    if isinstance(v, str):
        return _emit_string(v)
    raise TypeError(f"cannot emit value of type {type(v).__name__}: {v!r}")


def _emit_key(k: str) -> str:
    if _SIMPLE_KEY.match(k):
        return k
    return _emit_string(k)


def _emit_string(s: str) -> str:
    out = ['"']
    for ch in s:
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)