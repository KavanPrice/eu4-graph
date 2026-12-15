"""Shared state for one build: game folder, localisation, output dataset,
known entity names (used to resolve references in conditions), and warnings."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

from . import pdx
from .rdf import Dataset

TAG_RE = re.compile(r"^[A-Z][A-Z0-9]{2}$")
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-.]*$")
DATE_RE = re.compile(r"^(\d{1,4})\.(\d{1,2})\.(\d{1,2})$")


def humanise(key: str) -> str:
    return key.replace("_", " ").strip().capitalize()


class Context:
    def __init__(self, game: Path, start: tuple[int, int, int], log=print) -> None:
        self.game = game
        self.start = start
        self.log = log
        self.ds = Dataset()
        self.loc: dict[str, str] = {}
        self.warnings: list[str] = []
        self.counts: Counter = Counter()
        # kind -> set of known keys, e.g. known["religion"] = {"catholic", ...}
        self.known: dict[str, set[str]] = defaultdict(set)
        self._parsed: dict[Path, pdx.Block] = {}

    # ------------------------------------------------------------ files
    def rel(self, path: Path) -> str:
        return path.relative_to(self.game).as_posix()

    def files(self, rel: str, pattern: str = "*.txt") -> list[Path]:
        d = self.game / rel
        if not d.is_dir():
            self.warn(f"missing directory: {rel}")
            return []
        return sorted(p for p in d.rglob(pattern) if p.is_file())

    def parse(self, path: Path) -> pdx.Block:
        if path not in self._parsed and not path.is_file():
            self.warn(f"missing file: {self.rel(path)}")
            self._parsed[path] = pdx.Block()
        if path not in self._parsed:
            try:
                self._parsed[path] = pdx.parse_file(path)
            except Exception as e:
                self.warn(f"could not parse {self.rel(path)}: {e}")
                self._parsed[path] = pdx.Block()
        return self._parsed[path]

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)
        self.log("warning: " + msg)

    # ------------------------------------------------------------ localisation
    def load_localisation(self) -> None:
        pat = re.compile(r'^\s*([^\s:#][^:\s]*):\d*\s*"(.*)"\s*(#.*)?$')
        for path in self.files("localisation", "*_l_english.yml"):
            # files under localisation/replace override the base ones
            override = "replace" in path.relative_to(self.game / "localisation").parts
            for line in pdx.read_text(path).splitlines():
                m = pat.match(line)
                if not m:
                    continue
                val = re.sub(r"§.", "", m.group(2)).replace('\\"', '"').strip()
                if override:
                    self.loc[m.group(1)] = val
                else:
                    self.loc.setdefault(m.group(1), val)
        self.log(f"localisation: {len(self.loc)} english keys")

    def name(self, *keys: str, fallback: str | None = None) -> str | None:
        for k in keys:
            v = self.loc.get(k)
            if v and "$" not in v and not v.startswith("["):
                return v
        return fallback

    def version(self) -> str:
        import json

        p = self.game / "launcher-settings.json"
        if p.is_file():
            try:
                data = json.loads(pdx.read_text(p))
                return str(data.get("rawVersion") or data.get("version") or "unknown")
            except Exception:
                pass
        return "unknown"


def parse_date(text: str) -> tuple[int, int, int]:
    m = DATE_RE.match(str(text).strip())
    if not m:
        raise ValueError(f"not a date: {text!r}")
    return tuple(int(x) for x in m.groups())  # type: ignore[return-value]


def iso_date(d: tuple[int, int, int]) -> str:
    return f"{d[0]:04d}-{d[1]:02d}-{d[2]:02d}"


def date_of(value) -> tuple[int, int, int] | None:
    if isinstance(value, str) and DATE_RE.match(value):
        return parse_date(value)
    return None
