"""search.json: every labelled entity, for the explorer's search box when it
queries a remote SPARQL endpoint instead of loading the data into the browser.

Format: {"base": ID, "types": [class names], "items": [[iri minus base, label, type index], ...]}
Each entity appears once, with its most specific class.
"""

from __future__ import annotations

import json
from pathlib import Path

from .rdf import ID, ONT, RDF, RDFS, Lit

GENERIC = {"ModifierSource", "ScriptObject", "MechanicDefinition", "Resource"}
SKIP = {"ProvinceName", "Condition", "ModifierBlock", "ModifierGrant", "ScriptedGrant", "EventTrigger", "ValueEffect",
        "DefineOverride", "Snapshot"}


def write(ds, path: Path) -> int:
    label_p, type_p = RDFS + "label", RDF + "type"
    labels: dict[str, str] = {}
    types: dict[str, set[str]] = {}
    for triples in ds.graphs.values():
        for s, p, o in triples:
            if not s.startswith(ID):
                continue
            if p == label_p and isinstance(o, Lit):
                labels.setdefault(s, str(o.value))
            elif p == type_p and o.startswith(ONT):
                types.setdefault(s, set()).add(o[len(ONT):])
    names: list[str] = []
    index: dict[str, int] = {}
    items = []
    for s in sorted(labels):
        ts = types.get(s, set())
        if not ts or ts & SKIP:
            continue
        specific = sorted(ts - GENERIC) or sorted(ts)
        t = specific[0]
        if t not in index:
            index[t] = len(names)
            names.append(t)
        items.append([s[len(ID):], labels[s], index[t]])
    path.write_text(json.dumps({"base": ID, "types": names, "items": items}, ensure_ascii=False,
                               separators=(",", ":")), encoding="utf-8")
    return len(items)
