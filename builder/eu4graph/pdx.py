"""Tolerant parser for Paradox Clausewitz script (the format of EU4's game files).

The format is a sequence of `key op value` entries, where `op` is usually `=`
but can be a comparison (`<`, `>`, `<=`, `>=`, `!=`, `?=`), and `value` is
either a scalar or a `{ ... }` block. Blocks may also contain bare values
(e.g. `{ 1 2 3 }`), and keys may repeat, so a block is kept as an ordered list
rather than a dict.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Union

Scalar = Union[str, float, bool]
Value = Union[Scalar, "Block"]

_NUMBER = re.compile(r"^-?(\d+\.?\d*|\.\d+)$")
_OPERATORS = {"=", "<", ">", "<=", ">=", "!=", "?=", "=="}


@dataclass
class Entry:
    key: str | None  # None for a bare value inside a list-like block
    op: str | None
    value: Value


@dataclass
class Block:
    entries: list[Entry] = field(default_factory=list)

    def __iter__(self) -> Iterator[Entry]:
        return iter(self.entries)

    def keyed(self) -> Iterator[tuple[str, Value]]:
        for e in self.entries:
            if e.key is not None:
                yield e.key, e.value

    def get(self, key: str, default: Value | None = None) -> Value | None:
        for e in self.entries:
            if e.key == key:
                return e.value
        return default

    def get_all(self, key: str) -> list[Value]:
        return [e.value for e in self.entries if e.key == key]

    def bare(self) -> list[Value]:
        return [e.value for e in self.entries if e.key is None]

    def walk(self) -> Iterator[Entry]:
        """Depth-first iteration over every entry in this block and its children."""
        for e in self.entries:
            yield e
            if isinstance(e.value, Block):
                yield from e.value.walk()


def _tokenise(text: str) -> Iterator[str]:
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c == "#":
            j = text.find("\n", i)
            i = n if j == -1 else j + 1
        elif c in "{}":
            yield c
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                else:
                    buf.append(text[j])
                    j += 1
            yield '"' + "".join(buf)  # leading quote marks a string literal
            i = j + 1
        elif c in "=<>!?":
            j = i + 1
            if j < n and text[j] == "=":
                j += 1
            yield text[i:j]
            i = j
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '{}=<>!?#"':
                j += 1
            if j == i:  # lone unexpected character; skip it
                j += 1
            yield text[i:j]
            i = j


def _scalar(tok: str) -> Scalar:
    if tok.startswith('"'):
        return tok[1:]
    if tok == "yes":
        return True
    if tok == "no":
        return False
    if _NUMBER.match(tok):
        return float(tok)
    return tok


def parse(text: str) -> Block:
    tokens = list(_tokenise(text.lstrip("﻿")))
    pos = 0
    n = len(tokens)

    def parse_block(top: bool) -> Block:
        nonlocal pos
        block = Block()
        while pos < n:
            tok = tokens[pos]
            if tok == "}":
                pos += 1
                if top:
                    continue  # stray closing brace in the file; ignore it
                return block
            if tok == "{":
                pos += 1
                block.entries.append(Entry(None, None, parse_block(False)))
                continue
            if tok in _OPERATORS:  # operator with no key; skip it
                pos += 1
                continue
            pos += 1
            if pos < n and tokens[pos] in _OPERATORS:
                op = tokens[pos]
                pos += 1
                if pos >= n:
                    break
                if tokens[pos] == "{":
                    pos += 1
                    value: Value = parse_block(False)
                else:
                    value = _scalar(tokens[pos])
                    pos += 1
                key = tok[1:] if tok.startswith('"') else tok
                block.entries.append(Entry(key, op, value))
            else:
                block.entries.append(Entry(None, None, _scalar(tok)))
        return block

    return parse_block(True)


def read_text(path: Path) -> str:
    """EU4 script files are mostly Windows-1252; a few are UTF-8 with a BOM."""
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def parse_file(path: Path) -> Block:
    return parse(read_text(path))


def _scalar_text(v: Scalar) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    s = str(v)
    if s == "" or any(c.isspace() or c in '{}="#' for c in s):
        return '"' + s.replace('"', '\\"') + '"'
    return s


def dump(block: Block) -> str:
    """Serialise a block back to compact one-line script, e.g. `OR = { a = 1 b = yes }`."""
    parts = []
    for e in block.entries:
        val = "{ " + dump(e.value) + " }" if isinstance(e.value, Block) else _scalar_text(e.value)
        if isinstance(e.value, Block) and not e.value.entries:
            val = "{ }"
        parts.append(val if e.key is None else f"{_scalar_text(e.key)} {e.op} {val}")
    return " ".join(parts)
