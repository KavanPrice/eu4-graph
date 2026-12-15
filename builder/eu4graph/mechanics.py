"""Game mechanics definitions that are not modifier sources: units, casus belli,
war goals, peace treaties, rebels, diplomatic actions, opinion modifiers,
estate agendas, incidents, natives, religious conversions, government titles,
trade good prices, timed modifiers, power projection, and bookmarks.

These are stored generically. Each definition is a node of its own class; its
scalar fields, flattened to a depth of three (`attacker.badboy_factor` becomes
attr:attacker_badboy_factor), become properties in the attr: namespace;
condition blocks become ont:Condition nodes (with full trees); and any value
that names a known entity (a war goal, a peace treaty, a technology group,
...) is also linked with ont:refersTo. Effect blocks are covered by the
scripted pass, which uses the same IRIs.
"""

from __future__ import annotations

import re

from . import pdx
from .conditions import ConditionWriter, is_condition_key
from .context import TAG_RE, Context, date_of, humanise, iso_date
from .modifiers import AI_KEYS, EFFECT_KEYS
from .rdf import XSD, Lit, graph, ident, num, ont
from .schema import register_source_class

G_MECH = graph("mechanics")
ATTR = "https://eu4graph.local/attr#"

# folder -> (kind used in IRIs, class, options)
MECH_SPECS: dict[str, tuple[str, str, dict]] = {
    "units": ("unit", "Unit", {"per_file": True}),
    "cb_types": ("casus_belli", "CasusBelli", {}),
    "wargoal_types": ("war_goal", "WarGoal", {}),
    "peace_treaties": ("peace_treaty", "PeaceTreaty", {}),
    "rebel_types": ("rebel_type", "RebelType", {}),
    "diplomatic_actions": ("diplomatic_action", "DiplomaticAction", {}),
    "new_diplomatic_actions": ("diplomatic_action", "DiplomaticAction", {}),
    "opinion_modifiers": ("opinion_modifier", "OpinionModifier", {}),
    "estate_agendas": ("estate_agenda", "EstateAgenda", {}),
    "incidents": ("incident", "Incident", {}),
    "imperial_incidents": ("imperial_incident", "ImperialIncident", {}),
    "natives": ("native_group", "NativeGroup", {}),
    "religious_conversions": ("religious_conversion", "ReligiousConversion", {}),
    "government_names": ("government_naming", "GovernmentNaming", {}),
    "timed_modifiers": ("timed_modifier", "TimedModifier", {}),
    "powerprojection": ("power_projection", "PowerProjection", {}),
    "revolt_triggers": ("revolt_trigger", "RevoltTrigger", {}),
}
# condition-like keys these folders use besides the usual ones
EXTRA_CONDITIONS = {"prerequisites", "prerequisites_self", "is_visible", "is_allowed", "can_select",
                    "task_requirements", "fire_only_once", "spawn", "can_stop"}
# which known kinds a plain value may name, in order of preference
LINKABLE = ("war_goal", "peace_treaty", "casus_belli", "technology_group", "trade_good", "religion", "culture",
            "building", "event_modifier", "government", "estate", "unit", "rebel_type", "subject_type", "reform")
SKIP_SUBTREES = {"male_names", "female_names", "dynasty_names", "color", "ai_will_do", "selection_weight",
                 "target_province_weights", "chance"}


def _attr_name(parts: list[str]) -> str:
    # repeated blocks are numbered in condition paths ("if/2") but not in attribute names
    return re.sub(r"[^A-Za-z0-9_]", "_", "_".join(re.sub(r"/\d+$", "", p) for p in parts))


class MechanicsExtractor:
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.ds = ctx.ds
        self.conds = ConditionWriter(ctx, G_MECH)
        self.attrs_used: set[str] = set()
        self.bookmarks: dict[tuple, list[str]] = {}  # date -> bookmark IRIs

    def _link_value(self, s: str, v) -> None:
        if not isinstance(v, str) or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", v):
            return
        if TAG_RE.match(v):
            self.ds.link(s, ont("refersTo"), ident("country", v), G_MECH)
            return
        for kind in LINKABLE:
            if v in self.ctx.known.get(kind, ()):
                self.ds.link(s, ont("refersTo"), ident(kind, v), G_MECH)
                return

    def _fields(self, s: str, block: pdx.Block, prefix: list[str], depth: int) -> None:
        ds, g = self.ds, G_MECH
        counts: dict[str, int] = {}
        for e in block.entries:
            if e.key is not None:
                counts[e.key] = counts.get(e.key, 0) + 1
        seen: dict[str, int] = {}
        bare = [v for v in block.bare() if not isinstance(v, pdx.Block)]
        if bare and prefix:
            name = _attr_name(prefix)
            self.attrs_used.add(name)
            for v in bare:
                ds.add(s, ATTR + name, num(v) if isinstance(v, float) else (Lit(v) if isinstance(v, bool) else str(v)), g)
                self._link_value(s, v)
        for e in block.entries:
            k, v = e.key, e.value
            if k is None:
                continue
            if isinstance(v, pdx.Block):
                if (k in SKIP_SUBTREES or k in AI_KEYS or k in EFFECT_KEYS or k.startswith("on_")
                        or k.endswith("effect") or k.endswith("_effects")):
                    continue
                if is_condition_key(k) or k in EXTRA_CONDITIONS:
                    cpath = "/".join(prefix + [k])
                    if counts.get(k, 0) > 1:  # e.g. diplomatic actions repeat condition = { ... }
                        seen[k] = seen.get(k, 0) + 1
                        cpath += f"/{seen[k]}"
                    parts = [(sub, b) for sub, b in v.keyed() if sub in ("potential", "allow") and isinstance(b, pdx.Block)]
                    if parts:
                        # a wrapper: condition = { tooltip = X potential = { ... } allow = { ... } }
                        for sub, b in parts:
                            self.conds.write(s, f"{s}/condition/{cpath}/{sub}", f"{k}/{sub}", b)
                    else:
                        self.conds.write(s, f"{s}/condition/{cpath}", k, v)
                    continue
                if isinstance(v.get("factor"), float):
                    continue  # weighting block
                if depth < 3:
                    step = k
                    if counts.get(k, 0) > 1:  # repeated blocks keep their own condition IRIs
                        seen[k] = seen.get(k, 0) + 1
                        step = f"{k}/{seen[k]}"
                    self._fields(s, v, prefix + [step], depth + 1)
                continue
            name = _attr_name(prefix + [k])
            self.attrs_used.add(name)
            if isinstance(v, bool):
                obj = Lit(v)
            elif isinstance(v, float):
                obj = num(v)
            elif date_of(v):
                obj = Lit(iso_date(date_of(v)), XSD + "date")
            else:
                obj = str(v)
                self._link_value(s, v)
            if counts.get(k, 0) > 1 and not isinstance(obj, Lit):
                obj = str(v)
            ds.add(s, ATTR + name, obj, g)

    def _define(self, kind: str, cls: str, key: str, body: pdx.Block, path) -> str:
        ds, g = self.ds, G_MECH
        iri = ident(kind, key)
        ds.type(iri, ont(cls), g)
        ds.type(iri, ont("MechanicDefinition"), g)
        ds.add(iri, ont("key"), key, g)
        ds.add(iri, ont("definedIn"), self.ctx.rel(path), g)
        ds.label(iri, self.ctx.name(key, key.upper(), f"{key}_title", fallback=humanise(key)), g)
        self._fields(iri, body, [], 0)
        return iri

    def prime(self) -> None:
        """Register keys first, so values can link to definitions in any folder."""
        for folder, (kind, cls, opts) in MECH_SPECS.items():
            for path in self.ctx.files(f"common/{folder}"):
                if opts.get("per_file"):
                    self.ctx.known[kind].add(path.stem)
                    continue
                for key, body in self.ctx.parse(path).keyed():
                    if isinstance(body, pdx.Block):
                        self.ctx.known[kind].add(key)

    def run(self) -> dict:
        stats = {}
        for folder, (kind, cls, opts) in MECH_SPECS.items():
            register_source_class(cls, re.sub(r"(?<!^)([A-Z])", r" \1", cls).capitalize(), f"Defined in common/{folder}.")
            n = 0
            for path in self.ctx.files(f"common/{folder}"):
                if path.name.startswith("_"):
                    continue  # documentation files
                root = self.ctx.parse(path)
                if opts.get("per_file"):
                    iri = self._define(kind, cls, path.stem, root, path)
                    n += 1
                    continue
                for key, body in root.keyed():
                    if isinstance(body, pdx.Block):
                        self._define(kind, cls, key, body, path)
                        n += 1
            stats[folder] = n
        self.load_prices()
        self.load_natives_provinces()
        stats["bookmarks"] = self.load_bookmarks()
        self.ctx.counts["mechanic_definitions"] = sum(v for k, v in stats.items() if k != "bookmarks")
        return stats

    def load_prices(self) -> None:
        for path in self.ctx.files("common/prices"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block) and isinstance(body.get("base_price"), float):
                    self.ds.add(ident("trade_good", key), ont("basePrice"), num(body.get("base_price")), G_MECH)

    def load_natives_provinces(self) -> None:
        for path in self.ctx.files("common/natives"):
            for key, body in self.ctx.parse(path).keyed():
                provs = body.get("provinces") if isinstance(body, pdx.Block) else None
                if isinstance(provs, pdx.Block):
                    for v in provs.bare():
                        if isinstance(v, float):
                            self.ds.link(ident("native_group", key), ont("province"), ident("province", int(v)), G_MECH)

    def load_bookmarks(self) -> list[str]:
        ds, g = self.ds, G_MECH
        dates = []
        for path in self.ctx.files("common/bookmarks"):
            for _, body in self.ctx.parse(path).keyed():
                if not isinstance(body, pdx.Block):
                    continue
                name = body.get("name")
                if not isinstance(name, str):
                    continue
                bi = ident("bookmark", name)
                ds.type(bi, ont("Bookmark"), g)
                ds.add(bi, ont("key"), name, g)
                ds.label(bi, self.ctx.name(name, fallback=humanise(name)), g)
                ds.add(bi, ont("definedIn"), self.ctx.rel(path), g)
                d = date_of(body.get("date"))
                if d:
                    ds.add(bi, ont("startDate"), Lit(iso_date(d), XSD + "date"), g)
                    dates.append(".".join(map(str, d)))
                    self.bookmarks.setdefault(tuple(d), []).append(bi)
                c = body.get("center")
                if isinstance(c, float):
                    ds.link(bi, ont("centre"), ident("province", int(c)), g)
                for t in body.get_all("country"):
                    if isinstance(t, str):
                        ds.link(bi, ont("featuredCountry"), ident("country", t), g)
                for t in body.get_all("easy_country"):
                    if isinstance(t, str):
                        ds.link(bi, ont("featuredCountry"), ident("country", t), g)
        return sorted(set(dates), key=lambda s: tuple(int(x) for x in s.split(".")))

    def define_attributes(self) -> None:
        """Declare the attr: properties that were used, so the ontology lists them."""
        from .rdf import OWL, RDFS
        g = graph("ontology")
        for name in sorted(self.attrs_used):
            p = ATTR + name
            self.ds.type(p, OWL + "DatatypeProperty", g)
            self.ds.add(p, RDFS + "comment", Lit("A raw field from a mechanics definition, named after its script path.", lang="en"), g)
