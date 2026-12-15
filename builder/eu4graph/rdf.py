"""Small RDF toolkit: an in-memory dataset of named graphs, plus deterministic
Turtle and N-Quads writers. No third-party dependencies, so the builder stays
light; the test suite cross-checks the output with rdflib and pySHACL."""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal
from urllib.parse import quote

BASE = "https://eu4graph.local/"
ONT = BASE + "ontology#"
ID = BASE + "id/"
GRAPH = BASE + "graph/"

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
XSD = "http://www.w3.org/2001/XMLSchema#"
OWL = "http://www.w3.org/2002/07/owl#"
PROV = "http://www.w3.org/ns/prov#"
DCT = "http://purl.org/dc/terms/"
VOID = "http://rdfs.org/ns/void#"
SH = "http://www.w3.org/ns/shacl#"

RDF_TYPE = RDF + "type"
RDFS_LABEL = RDFS + "label"


def ont(name: str) -> str:
    return ONT + name


def ident(kind: str, *parts) -> str:
    return ID + kind + "/" + "/".join(quote(str(p), safe="-_.") for p in parts)


def graph(name: str) -> str:
    return GRAPH + name


class IRI(str):
    """Marks a string as an IRI (plain str values are written as literals)."""

    __slots__ = ()


class Lit:
    __slots__ = ("value", "datatype", "lang")

    def __init__(self, value, datatype: str | None = None, lang: str | None = None):
        self.value = value
        self.datatype = datatype
        self.lang = lang

    def key(self):
        return (str(self.value), self.datatype or "", self.lang or "", type(self.value).__name__)

    def __eq__(self, other):
        return isinstance(other, Lit) and self.key() == other.key()

    def __hash__(self):
        return hash(self.key())


def num(v) -> Lit:
    """A number from script: integers stay integers, everything else is xsd:decimal."""
    if isinstance(v, bool):
        return Lit(v)
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return Lit(int(v))
    return Lit(v)


def _esc(s: str) -> str:
    return (
        s.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def _decimal_text(v: float) -> str:
    txt = format(Decimal(repr(v)), "f")
    if "." not in txt:
        txt += ".0"
    return txt


def literal_nt(lit: Lit) -> str:
    v = lit.value
    if isinstance(v, bool):
        return f'"{"true" if v else "false"}"^^<{XSD}boolean>'
    if isinstance(v, int):
        return f'"{v}"^^<{XSD}integer>'
    if isinstance(v, float):
        return f'"{_decimal_text(v)}"^^<{XSD}decimal>'
    if lit.lang:
        return f'"{_esc(str(v))}"@{lit.lang}'
    if lit.datatype:
        return f'"{_esc(str(v))}"^^<{lit.datatype}>'
    return f'"{_esc(str(v))}"'


def literal_ttl(lit: Lit, pm: "PrefixMap") -> str:
    v = lit.value
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return _decimal_text(v)
    s = _esc(str(v))
    if lit.lang:
        return f'"{s}"@{lit.lang}'
    if lit.datatype:
        return f'"{s}"^^{pm.term(lit.datatype)}'
    return f'"{s}"'


_PN_LOCAL = re.compile(r"^[A-Za-z0-9_]([A-Za-z0-9_.-]*[A-Za-z0-9_-])?$")


class PrefixMap:
    def __init__(self, prefixes: dict[str, str]):
        self.prefixes = prefixes
        # longest namespace first, so id:province/ wins over id:
        self._ordered = sorted(prefixes.items(), key=lambda kv: -len(kv[1]))

    def term(self, iri: str) -> str:
        for p, ns in self._ordered:
            if iri.startswith(ns):
                local = iri[len(ns):]
                if local == "" or _PN_LOCAL.match(local):
                    return f"{p}:{local}"
        return f"<{iri}>"


def default_prefixes() -> dict[str, str]:
    kinds = [
        "modifier", "country", "province", "area", "region", "superregion", "continent",
        "colonial_region", "trade_node", "terrain", "climate", "culture", "culture_group",
        "religion", "religion_group", "trade_good", "technology_group", "government",
        "idea_group", "idea", "policy", "reform", "event_modifier", "static_modifier",
        "event", "decision", "mission", "mission_series", "scripted_effect", "scripted_trigger",
        "trigger", "building", "institution", "estate", "privilege", "subject_type", "war",
        "define", "value", "wiki_formula", "unit", "casus_belli", "war_goal", "peace_treaty", "rebel_type",
        "diplomatic_action", "opinion_modifier", "estate_agenda", "incident", "native_group", "bookmark", "dlc",
    ]
    p = {
        "rdf": RDF, "rdfs": RDFS, "xsd": XSD, "owl": OWL, "prov": PROV,
        "dcterms": DCT, "void": VOID, "sh": SH, "ont": ONT, "id": ID, "attr": BASE + "attr#",
    }
    for k in kinds:
        p[k.replace("_", "-")] = ID + k + "/"
    return p


class Dataset:
    def __init__(self) -> None:
        self.graphs: dict[str, set] = defaultdict(set)

    def add(self, s: str, p: str, o, g: str) -> None:
        if o is None:
            return
        if isinstance(o, Lit):
            obj = o
        elif isinstance(o, IRI):
            obj = o
        elif isinstance(o, (bool, int, float)):
            obj = num(o) if not isinstance(o, bool) else Lit(o)
        elif isinstance(o, str):
            obj = Lit(o)
        else:
            raise TypeError(f"unsupported object {o!r}")
        self.graphs[g].add((s, p, obj))

    def type(self, s: str, cls: str, g: str) -> None:
        self.graphs[g].add((s, RDF_TYPE, IRI(cls)))

    def label(self, s: str, text: str, g: str) -> None:
        if text:
            self.graphs[g].add((s, RDFS_LABEL, Lit(text, lang="en")))

    def link(self, s: str, p: str, o: str, g: str) -> None:
        self.graphs[g].add((s, p, IRI(o)))

    def __len__(self) -> int:
        return sum(len(t) for t in self.graphs.values())

    # ------------------------------------------------------------- writers
    @staticmethod
    def _obj_key(o):
        return (0, str(o)) if isinstance(o, IRI) else (1,) + o.key()

    def write_turtle(self, g: str, path, header: str = "", prefixes: dict | None = None) -> int:
        triples = self.graphs.get(g, set())
        pm = PrefixMap(prefixes or default_prefixes())
        by_subject: dict[str, list] = defaultdict(list)
        for s, p, o in triples:
            by_subject[s].append((p, o))
        used = set()

        def t(iri):
            out = pm.term(iri)
            if not out.startswith("<"):
                used.add(out.split(":", 1)[0])
            return out

        body = []
        for s in sorted(by_subject):
            pos = sorted(by_subject[s], key=lambda po: (po[0] != RDF_TYPE, po[0], self._obj_key(po[1])))
            lines = []
            current_p = None
            objs: list[str] = []

            def flush():
                if current_p is not None:
                    pname = "a" if current_p == RDF_TYPE else t(current_p)
                    lines.append(f"    {pname} " + " ,\n        ".join(objs))

            for p, o in pos:
                if p != current_p:
                    flush()
                    current_p, objs = p, []
                objs.append(t(o) if isinstance(o, IRI) else literal_ttl(o, pm))
                if isinstance(o, Lit) and o.datatype:
                    t(o.datatype)
            flush()
            body.append(t(s) + "\n" + " ;\n".join(lines) + " .\n")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            if header:
                for line in header.strip().splitlines():
                    f.write(f"# {line}\n".replace("# \n", "#\n"))
                f.write("\n")
            for p in sorted(used):
                f.write(f"@prefix {p}: <{pm.prefixes[p]}> .\n")
            f.write("\n")
            f.write("\n".join(body))
        return len(triples)

    def write_nquads(self, path, graphs: list[str] | None = None) -> int:
        n = 0
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for g in graphs or sorted(self.graphs):
                lines = []
                for s, p, o in self.graphs.get(g, ()):
                    obj = f"<{o}>" if isinstance(o, IRI) else literal_nt(o)
                    lines.append(f"<{s}> <{p}> {obj} <{g}> .\n")
                lines.sort()
                f.writelines(lines)
                n += len(lines)
        return n
