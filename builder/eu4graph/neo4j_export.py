"""Write the dataset as CSV for `neo4j-admin database import full`.

Mapping from RDF to a property graph:
  - every IRI becomes a node with label :Resource plus one label per ont: class
    (Country, Province, ModifierKey, ...), and properties `uri` and `dataset`
    (which output file it came from);
  - literals become properties named after the predicate's local name
    (rdfs:label -> name, rdfs:comment -> description); keys that can repeat become arrays;
  - IRI objects become relationships typed UPPER_SNAKE_CASE (ont:adjacentTo -> ADJACENT_TO);
    symmetric ones are written once, so query them undirected: (a)-[:ADJACENT_TO]-(b);
  - each modifier grant also gets a direct shortcut relationship
    (source)-[:GRANTS_MODIFIER {value, path}]->(modifier key), since edges can carry
    properties here. The grant nodes stay, because conditions hang off their blocks.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from pathlib import Path

from .rdf import IRI, ONT, RDF_TYPE, RDFS, XSD, Lit
from .schema import SYMMETRIC

ARRAY_DELIM = "|"
SKIP_GRAPHS = ("ontology", "shapes")
RENAME = {RDFS + "label": "name", RDFS + "comment": "description"}


def local(iri: str) -> str:
    return re.split(r"[#/]", iri)[-1]


def rel_type(pred: str) -> str:
    return re.sub(r"(?<!^)([A-Z])", r"_\1", local(pred)).upper()


def _col_type(values: list) -> str:
    kinds = set()
    for v in values:
        if isinstance(v, bool):
            kinds.add("boolean")
        elif isinstance(v, int):
            kinds.add("long")
        elif isinstance(v, float):
            kinds.add("double")
        elif isinstance(v, Lit) and v.datatype == XSD + "date":
            kinds.add("date")
        elif isinstance(v, Lit) and v.datatype == XSD + "dateTime":
            kinds.add("datetime")
        else:
            kinds.add("string")
    if kinds <= {"long"}:
        return "long"
    if kinds <= {"long", "double"}:
        return "double"
    if len(kinds) == 1:
        return kinds.pop()
    return "string"


def _text(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Lit):
        return str(v.value)
    return str(v)


def export(ds, out: Path, log=print, skip=()) -> dict:
    """skip: graph IRIs to leave out (state graphs other than the default snapshot)."""
    out.mkdir(parents=True, exist_ok=True)
    nodes: dict[str, dict] = {}
    labels: dict[str, set] = defaultdict(set)
    props: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    rels: list[tuple[str, str, str, dict]] = []
    seen_sym: set = set()
    grant_parts: dict[str, dict] = defaultdict(dict)

    def node(iri: str, dataset: str | None) -> None:
        if iri not in nodes:
            nodes[iri] = {"dataset": dataset}
        elif dataset and not nodes[iri]["dataset"]:
            nodes[iri]["dataset"] = dataset

    for g, triples in sorted(ds.graphs.items()):
        name = g.rsplit("/", 1)[-1]
        if name in SKIP_GRAPHS or g in skip:
            continue
        for s, p, o in triples:
            node(s, name)
            if p == RDF_TYPE:
                labels[s].add(local(o))  # ont: classes, plus prov:Activity, void:Dataset, ...
                continue
            if isinstance(o, IRI):
                node(o, None)
                if p == ONT + "inBlock":
                    grant_parts[s]["block"] = o
                elif p == ONT + "modifier":
                    grant_parts[s]["key"] = o
                pl = local(p)
                if pl in SYMMETRIC:
                    k = (min(s, o), max(s, o), pl)
                    if k in seen_sym:
                        continue
                    seen_sym.add(k)
                rels.append((s, o, rel_type(p), {}))
            else:
                key = RENAME.get(p, local(p))
                v = o.value if not (o.datatype in (XSD + "date", XSD + "dateTime")) else o
                if key == "value" and isinstance(v, bool):
                    key = "boolValue"  # keep the numeric `value` column numeric
                if v not in props[s][key]:  # the same label can arrive from two files
                    props[s][key].append(v)
                if key in ("value", "boolValue"):
                    grant_parts[s][key] = v

    # shortcut: source -[:GRANTS_MODIFIER {value}]-> modifier key
    block_source = {}
    block_path = {}
    for s, o, t, _ in rels:
        if t == "IN_SOURCE":
            block_source[s] = o
    for s, vals in props.items():
        if "path" in vals and s in block_source:
            block_path[s] = vals["path"][0]
    n_short = 0
    for g, parts in grant_parts.items():
        src = block_source.get(parts.get("block"))
        if src and parts.get("key"):
            rp = {"grant": g, "path": block_path.get(parts["block"], "")}
            if "value" in parts:
                rp["value"] = parts["value"]
            if "boolValue" in parts:
                rp["boolValue"] = parts["boolValue"]
            rels.append((src, parts["key"], "GRANTS_MODIFIER", rp))
            n_short += 1

    # ------------------------------------------------------------------ nodes.csv
    all_keys: dict[str, list] = defaultdict(list)
    multi: set[str] = set()
    for s, kv in props.items():
        for k, vs in kv.items():
            all_keys[k].extend(vs)
            if len(vs) > 1:
                multi.add(k)
    columns = sorted(all_keys)
    types = {k: _col_type(all_keys[k]) for k in columns}
    header = ["uri:ID", ":LABEL", "dataset"] + [
        f"{k}:{types[k]}{'[]' if k in multi else ''}" for k in columns
    ]
    with open(out / "nodes.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
        w.writerow(header)
        for iri in sorted(nodes):
            labs = sorted(labels.get(iri, ())) or ["Unresolved"]
            row = [iri, ARRAY_DELIM.join(["Resource"] + labs), nodes[iri]["dataset"] or ""]
            kv = props.get(iri, {})
            for k in columns:
                vs = kv.get(k)
                if not vs:
                    row.append("")
                elif k in multi:
                    row.append(ARRAY_DELIM.join(_text(v).replace(ARRAY_DELIM, "/") for v in vs))
                else:
                    row.append(_text(vs[0]))
            w.writerow(row)

    # ------------------------------------------------------------------ relationships.csv
    rel_props = sorted({k for *_, rp in rels for k in rp})
    rel_types = {"value": "double", "boolValue": "boolean", "grant": "string", "path": "string"}
    with open(out / "relationships.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
        w.writerow([":START_ID", ":END_ID", ":TYPE"] + [f"{k}:{rel_types.get(k, 'string')}" for k in rel_props])
        for s, o, t, rp in sorted(rels, key=lambda r: (r[2], r[0], r[1])):
            w.writerow([s, o, t] + [_text(rp[k]) if k in rp else "" for k in rel_props])

    unresolved = sum(1 for iri in nodes if not labels.get(iri))
    stats = {"nodes": len(nodes), "relationships": len(rels), "grantShortcuts": n_short,
             "unresolvedNodes": unresolved, "properties": len(columns)}
    log(f"neo4j: {stats['nodes']} nodes, {stats['relationships']} relationships "
        f"({unresolved} referenced IRIs have no type and are labelled :Unresolved)")
    return stats
