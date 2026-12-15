"""Descriptions from English localisation, and DLC nodes for has_dlc references.

Runs last, over everything already in the dataset. Descriptions go in their own
graph (text.ttl) because they are the most text-heavy, most clearly copyrighted
part of the game data: easy to leave out of a public release.

Lookup order for an entity with ont:key K: K_desc, desc_K, K_DESC, then for
events K.d (the usual EU4 convention; events whose desc key does not follow it
get none). Only the first match is kept.
"""

from __future__ import annotations

from .context import Context
from .mechanics import G_MECH
from .rdf import ID, IRI, RDF, Lit, graph, ont

G_TEXT = graph("text")
SKIP_TYPES = {"ModifierKey", "Define", "Trigger", "Effect", "Province"}


def run(ctx: Context) -> dict:
    ds = ctx.ds
    key_p, type_p = ont("key"), RDF + "type"
    keys: dict[str, str] = {}
    types: dict[str, set[str]] = {}
    dlcs: set[str] = set()
    for g, triples in ds.graphs.items():
        for s, p, o in triples:
            if p == key_p and isinstance(o, Lit) and isinstance(o.value, str):
                keys.setdefault(s, o.value)
            elif p == type_p:
                types.setdefault(s, set()).add(o.rsplit("#", 1)[-1])
            if isinstance(o, IRI) and o.startswith(ID + "dlc/"):
                dlcs.add(o)
    n = 0
    for iri, key in keys.items():
        t = types.get(iri, set())
        if t & SKIP_TYPES:
            continue
        cands = [f"{key}_desc", f"desc_{key}", f"{key.upper()}_DESC", f"{key}_DESC"]
        if "Event" in t:
            cands.append(f"{key}.d")
        for c in cands:
            text = ctx.loc.get(c)
            if text and text.strip():
                ds.add(iri, ont("description"), Lit(text.strip(), lang="en"), G_TEXT)
                ds.add(iri, ont("descriptionKey"), c, G_TEXT)
                n += 1
                break
    from urllib.parse import unquote
    for d in sorted(dlcs):
        ds.type(d, ont("Dlc"), G_MECH)
        ds.label(d, unquote(d.rsplit("/", 1)[-1]), G_MECH)
    ctx.counts["descriptions"] = n
    ctx.counts["dlcs"] = len(dlcs)
    return {"descriptions": n, "dlcs": len(dlcs)}
