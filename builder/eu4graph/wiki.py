"""Fetch and parse the EU4 wiki's Modifier list page (MediaWiki wikitext)."""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

API = (
    "https://eu4.paradoxwikis.com/api.php?action=query&prop=revisions&titles=Modifier_list"
    "&rvprop=ids%7Ctimestamp%7Ccontent&rvslots=main&format=json"
)
PAGE_URL = "https://eu4.paradoxwikis.com/Modifier_list"
API_BROWSER = API.replace("%7C", "|")
KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass
class WikiModifier:
    key: str
    scope: str
    category: str
    example: str = ""
    description: str = ""
    effect_type: str = ""
    version: str = ""


@dataclass
class WikiPage:
    revid: int | None
    timestamp: str | None
    text: str
    modifiers: list[WikiModifier] = field(default_factory=list)


BOT_CHECK_HELP = (
    "the wiki answered with an HTML page instead of JSON, most likely its bot check. Open {url} in a "
    "browser, save the JSON it shows as wiki-modifier-list.json in the project folder, and build again."
)


class WikiUnavailable(Exception):
    pass


def _decode(raw: bytes, where: str) -> dict:
    text = raw.decode("utf-8", errors="replace").lstrip("\ufeff").lstrip()
    if text.startswith("<"):
        raise WikiUnavailable(f"{where}: " + BOT_CHECK_HELP.format(url=API_BROWSER))
    data = json.loads(text)
    if "query" not in data:
        raise WikiUnavailable(f"{where}: unexpected JSON (no 'query' key)")
    return data


def fetch(cache: Path, timeout: int = 30) -> dict:
    req = urllib.request.Request(API, headers={"User-Agent": "eu4graph-builder/0.2 (personal research tool)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    data = _decode(raw, "wiki fetch")  # raises before a bot-check page can overwrite a good cache
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(raw)
    return data


def page_from_api(data: dict) -> WikiPage:
    pages = data["query"]["pages"]
    page = next(iter(pages.values()))
    rev = page["revisions"][0]
    slot = rev.get("slots", {}).get("main", rev)
    text = slot.get("*") or slot.get("content") or ""
    return WikiPage(rev.get("revid"), rev.get("timestamp"), text)


# ------------------------------------------------------------------ wikitext cleanup
def _strip_templates(s: str) -> str:
    # innermost first, repeat until no templates remain
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\{\{\s*(?:icon|plainlist|clear)[^{}]*\}\}", "", s, flags=re.I)
        s = re.sub(r"\{\{[^{}|]*\|([^{}]*)\}\}", lambda m: m.group(1).split("|")[0], s)
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    return s


def clean(s: str) -> str:
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.I)
    s = _strip_templates(s)
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("'''", "").replace("''", "")
    s = s.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return re.sub(r"\s+", " ", s).strip()


def _split_cells(line: str, sep: str) -> list[str]:
    """Split `| a || b` style lines on the separator, ignoring separators inside [[ ]] and {{ }}."""
    cells, depth, buf, i = [], 0, "", 0
    while i < len(line):
        two = line[i:i + 2]
        if two in ("[[", "{{"):
            depth += 1
            buf += two
            i += 2
        elif two in ("]]", "}}"):
            depth = max(0, depth - 1)
            buf += two
            i += 2
        elif depth == 0 and line.startswith(sep, i):
            cells.append(buf)
            buf = ""
            i += len(sep)
        else:
            buf += line[i]
            i += 1
    cells.append(buf)
    return cells


def _drop_attributes(cell: str) -> str:
    """`style="x" | content` -> `content` (a single pipe outside links/templates)."""
    parts = _split_cells(cell, "|")
    if len(parts) > 1 and "=" in parts[0] and not parts[0].strip().startswith(("[", "{")):
        return "|".join(parts[1:])
    return cell


def parse_tables(text: str) -> list[WikiModifier]:
    out: list[WikiModifier] = []
    h2 = h3 = ""
    in_table = False
    header: list[str] = []
    row: list[str] = []

    def finish_row():
        nonlocal row
        if row and header:
            emit(row)
        row = []

    def emit(cells: list[str]):
        cols = {name: clean(cells[i]) if i < len(cells) else "" for i, name in enumerate(header)}
        raw_key = cols.get("modifier") or cols.get("name") or ""
        keys = [t for t in re.split(r"[\s,/]+", raw_key) if KEY_RE.match(t)]
        scope = "province" if "province" in h2.lower() else "country" if "country" in h2.lower() else h2.lower()
        for key in keys:
            out.append(WikiModifier(
                key=key, scope=scope, category=h3 or h2,
                example=cols.get("example", ""), description=cols.get("description", ""),
                effect_type=cols.get("effect type", cols.get("type", "")).lower(),
                version=cols.get("version added", cols.get("version", "")),
            ))

    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"^(={2,3})\s*(.*?)\s*\1\s*$", s)
        if m and not in_table:
            if len(m.group(1)) == 2:
                h2, h3 = m.group(2), ""
            else:
                h3 = m.group(2)
            continue
        if s.startswith("{|"):
            in_table, header, row = True, [], []
            continue
        if not in_table:
            continue
        if s.startswith("|}"):
            finish_row()
            in_table = False
            continue
        if s.startswith("|-"):
            finish_row()
            continue
        if s.startswith("|+"):
            continue
        if s.startswith("!"):
            for c in _split_cells(s[1:], "!!"):
                for c2 in _split_cells(c, "||"):
                    header.append(clean(_drop_attributes(c2)).lower())
            continue
        if s.startswith("|"):
            for c in _split_cells(s[1:], "||"):
                row.append(_drop_attributes(c))
        elif row:
            row[-1] += "\n" + line  # cell content continues on the next line
    return out


def load(cache_dir: Path, wiki_file: Path | None, offline: bool, log=print) -> WikiPage | None:
    cache = cache_dir / "wiki-modifier-list.json"
    data = None
    if wiki_file and wiki_file.is_file():
        try:
            data = _decode(wiki_file.read_bytes(), str(wiki_file))
            log(f"wiki: using {wiki_file}")
        except (WikiUnavailable, ValueError) as e:
            log(f"warning: {e}")
    if data is None and not offline:
        try:
            data = fetch(cache)
            log("wiki: fetched Modifier list")
        except WikiUnavailable as e:
            log(f"warning: {e}")
        except Exception as e:
            log(f"warning: could not fetch the wiki ({e})")
    if data is None and cache.is_file():
        try:
            data = _decode(cache.read_bytes(), str(cache))
            log(f"wiki: using cached copy {cache}")
        except (WikiUnavailable, ValueError) as e:
            log(f"warning: {e}")
    if data is None:
        return None
    page = page_from_api(data)
    page.modifiers = parse_tables(page.text)
    log(f"wiki: revision {page.revid} ({page.timestamp}), {len(page.modifiers)} modifier rows")
    return page
