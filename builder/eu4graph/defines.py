"""Game constants from common/defines.lua, plus difficulty overrides.

defines.lua is a Lua table of groups (NGame, NEconomy, NMilitary, ...), each a
list of `KEY = value, -- comment` lines. Each define becomes an ont:Define
with its group, value, and the developers' comment as its description. The
files in common/defines/ override individual values per difficulty level.
"""

from __future__ import annotations

import re

from .context import Context
from .rdf import RDFS, Lit, graph, ident, ont

G_DEFINES = graph("defines")

_GROUP = re.compile(r"^\s*(N[A-Za-z0-9_]+)\s*=\s*\{\s*(--.*)?$")
_ENTRY = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*,?\s*(?:--\s*(.*))?$")
_OVERRIDE = re.compile(r"^\s*NDefines\.(N[A-Za-z0-9_]+)\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*(?:--\s*(.*))?$")


def _value(text: str):
    t = text.strip().rstrip(",;").strip()
    if t.startswith('"') and t.endswith('"'):
        return t[1:-1]
    if t in ("true", "false"):
        return t == "true"
    try:
        return int(t) if re.fullmatch(r"-?\d+", t) else float(t)
    except ValueError:
        return t  # a table literal or expression, kept as text


def _split_comment(line: str) -> tuple[str, str]:
    """Split off a `--` comment that is not inside a string."""
    in_str = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_str = not in_str
        elif not in_str and line.startswith("--", i):
            return line[:i], line[i + 2:].strip()
    return line, ""


def parse_defines(text: str) -> list[dict]:
    out = []
    group = None
    pending_comment: list[str] = []
    depth = 0
    table_buf = None  # collecting a multi-line table value
    for raw in text.splitlines():
        code, comment = _split_comment(raw)
        if table_buf is not None:
            table_buf["value"] += " " + code.strip()
            depth += code.count("{") - code.count("}")
            if depth <= 1:
                table_buf["value"] = table_buf["value"].strip().rstrip(",")
                out.append(table_buf)
                table_buf = None
            continue
        m = _GROUP.match(code)
        if m and depth <= 1:
            group = m.group(1)
            depth = 2 if depth == 1 else 1
            pending_comment = []
            continue
        stripped = code.strip()
        if stripped.startswith("NDefines") and "{" in stripped:
            depth = 1
            continue
        if stripped in ("}", "},"):
            depth -= 1
            if depth <= 1:
                group = None if depth <= 0 else group
            pending_comment = []
            continue
        if not stripped:
            if comment:
                pending_comment.append(comment)
            else:
                pending_comment = []
            continue
        m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", code)
        if m and group:
            key, rest = m.group(1), m.group(2).strip()
            desc = comment or " ".join(pending_comment)
            pending_comment = []
            entry = {"group": group, "key": key, "value": rest.rstrip(",").strip(), "comment": desc}
            if rest.startswith("{") and rest.count("{") > rest.count("}"):
                table_buf = entry
                depth += rest.count("{") - rest.count("}")
                continue
            out.append(entry)
    return out


def parse_overrides(text: str) -> list[dict]:
    out = []
    for raw in text.splitlines():
        code, comment = _split_comment(raw)
        m = re.match(r"^\s*NDefines\.(N[A-Za-z0-9_]+)\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", code)
        if m:
            out.append({"group": m.group(1), "key": m.group(2), "value": m.group(3).strip(), "comment": comment})
    return out


class DefinesExtractor:
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def run(self) -> int:
        ds, g = self.ctx.ds, G_DEFINES
        path = self.ctx.game / "common" / "defines.lua"
        if not path.is_file():
            self.ctx.warn("missing common/defines.lua")
            return 0
        from . import pdx

        entries = parse_defines(pdx.read_text(path))
        groups = set()
        for e in entries:
            di = ident("define", f"{e['group']}.{e['key']}")
            groups.add(e["group"])
            ds.type(di, ont("Define"), g)
            ds.add(di, ont("key"), e["key"], g)
            ds.add(di, ont("defineGroup"), e["group"], g)
            ds.label(di, f"{e['group']}.{e['key']}", g)
            v = _value(e["value"])
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                ds.add(di, ont("value"), Lit(v), g)
            elif isinstance(v, bool):
                ds.add(di, ont("value"), Lit(v), g)
            else:
                ds.add(di, ont("textValue"), str(v), g)
            if e["comment"]:
                ds.add(di, RDFS + "comment", Lit(e["comment"], lang="en"), g)
            ds.add(di, ont("definedIn"), "common/defines.lua", g)
            self.ctx.known["define"].add(f"{e['group']}.{e['key']}")
        # difficulty overrides
        n_over = 0
        for opath in self.ctx.files("common/defines", "*.lua"):
            level = opath.stem.replace("difficulty_", "")
            for e in parse_overrides(pdx.read_text(opath)):
                di = ident("define", f"{e['group']}.{e['key']}")
                oi = f"{di}/override/{level}"
                ds.type(oi, ont("DefineOverride"), g)
                ds.link(oi, ont("overrides"), di, g)
                ds.add(oi, ont("difficulty"), level, g)
                v = _value(e["value"])
                if isinstance(v, (int, float)):
                    ds.add(oi, ont("value"), Lit(v), g)
                else:
                    ds.add(oi, ont("textValue"), str(v), g)
                ds.add(oi, ont("definedIn"), self.ctx.rel(opath), g)
                n_over += 1
        self.ctx.counts["defines"] = len(entries)
        self.ctx.counts["define_groups"] = len(groups)
        self.ctx.counts["define_overrides"] = n_over
        return len(entries)
