"""Modifier catalogue and every game-file definition that carries modifiers.

Detection is catalogue-driven: a scalar line counts as a modifier grant when
its key is a known modifier key (from the wiki, plus keys used in the pure
modifier files: event, static, and triggered modifiers). Inside explicit
modifier containers (`modifier = { ... }`, `province_modifiers`, ...) any
numeric or `yes` line counts, and keys missing from the catalogue are reported.
Condition blocks, AI weights, and effect blocks are never searched for grants;
effects are handled by the scripted-grants pass.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import quote

from . import pdx
from .conditions import ConditionWriter, is_condition_key
from .context import Context, humanise
from .rdf import IRI, Lit, graph, ident, num, ont
from .schema import register_source_class

G_MOD = graph("modifiers")

AI_KEYS = {"ai_will_do", "chance", "ai_weight", "ai_chance", "mean_time_to_happen", "weight", "ai",
           "ai_importance", "ai_priority", "nation_designer_cost", "ai_value", "progress",
           "embracement_speed", "custom_trigger_tooltip", "calc_true_if"}
EFFECT_KEYS = {"effect", "immediate", "after", "option", "removed_effect", "complete_effect",
               "per_province_effect", "on_effect", "off_effect", "start_effect", "end_effect",
               "effect1", "effect2", "on_granted", "on_revoked", "on_invalid", "history",
               "on_start", "on_end", "on_monthly", "on_built", "on_destroyed", "on_upgraded",
               "on_downgraded", "on_obtained", "on_lost", "on_enabled", "on_disabled",
               "on_activation", "on_deactivation", "on_convert", "on_select", "on_deselect"}
# config fields that look numeric but are not modifiers, per container
RESERVED = {"year", "picture", "religion", "secondary_religion", "level", "cost", "time", "key",
            "range_from", "range_to", "category", "monarch_power", "icon", "sprite", "default",
            "max_level", "factor", "value", "duration", "isolation_value", "start", "date",
            "build_cost", "starting_tier", "type", "development", "color", "land_share", "loyalty",
            "influence", "sort", "is_janissary_modifier"}
CONTAINERS = {
    "modifier": None, "modifiers": None, "bonus": None, "benefits": None, "penalties": None,
    "base": None, "scale": None, "max": None, "start": None, "harsh": None, "neutral": None,
    "concilatory": None, "skill_scaled_modifier": None,
    "country_modifier": "country", "country_modifiers": "country", "global_modifiers": "country",
    "country": "country", "country_as_secondary": "country (secondary religion)",
    "province": "province", "province_modifier": "province", "province_modifiers": "province",
    "area_modifier": "area", "area_modifiers": "area", "state_modifiers": "state",
    "modifier_subject": "subject", "modifier_overlord": "overlord",
    "emperor": "emperor", "member": "member", "elector": "elector",
}

# folder -> (kind used in IRIs, class name, default appliesTo, options)
SPECS: dict[str, tuple[str, str, str | None, dict]] = {
    "advisortypes": ("advisor_type", "AdvisorType", "country", {}),
    "ages": ("age", "Age", "country", {}),
    "ancestor_personalities": ("ancestor_personality", "AncestorPersonality", "country", {}),
    "buildings": ("building", "Building", "province", {"loc": ["building_{k}"]}),
    "centers_of_trade": ("centre_of_trade", "CentreOfTrade", "province", {}),
    "church_aspects": ("church_aspect", "ChurchAspect", "country", {}),
    "custom_ideas": ("custom_idea_category", "CustomIdeaCategory", "country", {}),
    "decrees": ("decree", "Decree", "country", {}),
    "defender_of_faith": ("defender_of_faith_level", "DefenderOfFaithLevel", "country", {}),
    "disasters": ("disaster", "Disaster", "country", {}),
    "estate_crown_land": ("crown_land_bonus", "CrownLandBonus", "country", {}),
    "estate_privileges": ("privilege", "EstatePrivilege", "country", {}),
    "estates": ("estate", "Estate", "country", {}),
    "event_modifiers": ("event_modifier", "EventModifier", None, {"pure": True}),
    "factions": ("faction", "Faction", "country", {}),
    "federation_advancements": ("federation_advancement", "FederationAdvancement", "country", {}),
    "fervor": ("fervor_action", "FervorAction", "country", {"effect_is_modifier": True}),
    "fetishist_cults": ("fetishist_cult", "FetishistCult", "country", {}),
    "flagship_modifications": ("flagship_modification", "FlagshipModification", "country", {}),
    "golden_bulls": ("golden_bull", "GoldenBull", "country", {}),
    "government_mechanics": ("government_mechanic", "GovernmentMechanic", "country", {}),
    "government_ranks": ("government_rank", "GovernmentRank", "country", {}),
    "government_reforms": ("reform", "GovernmentReform", "country", {"skip": {"defaults_reform"}}),
    "great_projects": ("great_project", "GreatProject", "province", {}),
    "hegemons": ("hegemony", "Hegemony", "country", {}),
    "holy_orders": ("holy_order", "HolyOrder", "province", {}),
    "imperial_reforms": ("imperial_reform", "ImperialReform", "country", {}),
    "institutions": ("institution", "Institution", "country", {}),
    "isolationism": ("isolationism_level", "IsolationismLevel", "country", {}),
    "leader_personalities": ("leader_personality", "LeaderPersonality", "leader", {}),
    "mercenary_companies": ("mercenary_company", "MercenaryCompany", "country", {}),
    "naval_doctrines": ("naval_doctrine", "NavalDoctrine", "country", {}),
    "parliament_bribes": ("parliament_bribe", "ParliamentBribe", "country", {}),
    "parliament_issues": ("parliament_issue", "ParliamentIssue", "country", {}),
    "personal_deities": ("personal_deity", "PersonalDeity", "country", {}),
    "policies": ("policy", "Policy", "country", {}),
    "professionalism": ("professionalism_level", "ProfessionalismLevel", "country", {}),
    "province_triggered_modifiers": ("province_triggered_modifier", "ProvinceTriggeredModifier", "province", {"pure": True}),
    "religious_reforms": ("religious_reform", "ReligiousReform", "country", {}),
    "revolution": ("revolution_reform", "RevolutionReform", "country", {}),
    "ruler_personalities": ("ruler_personality", "RulerPersonality", "country", {}),
    "state_edicts": ("state_edict", "StateEdict", "province", {}),
    "static_modifiers": ("static_modifier", "StaticModifier", None, {"pure": True}),
    "subject_type_upgrades": ("subject_type_upgrade", "SubjectTypeUpgrade", "country", {}),
    "subject_types": ("subject_type", "SubjectType", "country", {}),
    "trade_companies": ("trade_company", "TradeCompany", "province", {}),
    "tradecompany_investments": ("trade_company_investment", "TradeCompanyInvestment", "province", {}),
    "trading_policies": ("trading_policy", "TradingPolicy", "country", {}),
    "triggered_modifiers": ("triggered_modifier", "TriggeredModifier", "country", {"pure": True}),
}
LABELS = {
    "CentreOfTrade": "Centre of trade", "DefenderOfFaithLevel": "Defender of the Faith level",
    "CrownLandBonus": "Crown land bonus", "GovernmentReform": "Government reform",
    "TradeCompanyInvestment": "Trade company investment", "AdvisorType": "Advisor type",
}


def _label_of_class(name: str) -> str:
    return LABELS.get(name) or re.sub(r"(?<!^)([A-Z])", r" \1", name).capitalize()


@dataclass
class Catalogue:
    wiki: dict[str, list] = field(default_factory=dict)  # key -> [WikiModifier]
    pure: set[str] = field(default_factory=set)  # keys seen in pure modifier files
    used: set[str] = field(default_factory=set)  # keys actually granted somewhere
    unrecognised: dict[str, int] = field(default_factory=dict)

    def __contains__(self, key: str) -> bool:
        return key in self.wiki or key in self.pure


class ModifierExtractor:
    def __init__(self, ctx: Context, wiki_page=None) -> None:
        self.ctx = ctx
        self.ds = ctx.ds
        self.cat = Catalogue()
        self.conds = ConditionWriter(ctx, G_MOD)
        self.wiki_page = wiki_page
        if wiki_page:
            for m in wiki_page.modifiers:
                self.cat.wiki.setdefault(m.key, []).append(m)

    # ------------------------------------------------------------------ helpers
    def key_iri(self, key: str) -> str:
        self.cat.used.add(key)
        return ident("modifier", key)

    def source(self, kind: str, key: str, cls: str, path, label: str | None = None) -> str:
        iri = ident(kind, key)
        ds, g = self.ds, G_MOD
        ds.type(iri, ont(cls), g)
        ds.type(iri, ont("ModifierSource"), g)
        ds.add(iri, ont("key"), key, g)
        ds.add(iri, ont("sourceKind"), kind, g)
        ds.add(iri, ont("definedIn"), self.ctx.rel(path), g)
        ds.label(iri, label or self.ctx.name(key, key.upper(), fallback=humanise(key)), g)
        self.ctx.known[kind].add(key)
        return iri

    def block(self, src: str, path: str, applies: str | None) -> str:
        b = f"{src}/block/{quote(path, safe='-_.') if path else 'root'}"
        ds, g = self.ds, G_MOD
        ds.type(b, ont("ModifierBlock"), g)
        ds.link(b, ont("inSource"), src, g)
        ds.link(src, ont("hasBlock"), b, g)
        ds.add(b, ont("path"), path, g)
        if applies:
            ds.add(b, ont("appliesTo"), applies, g)
        return b

    def grant(self, src: str, blk: str, key: str, value, seen: dict) -> None:
        n = seen.get(key, 0)
        seen[key] = n + 1
        gi = f"{blk}/{quote(key, safe='-_.')}" + (f"_{n}" if n else "")
        ds, g = self.ds, G_MOD
        k = self.key_iri(key)
        ds.type(gi, ont("ModifierGrant"), g)
        ds.link(gi, ont("inBlock"), blk, g)
        ds.link(gi, ont("modifier"), k, g)
        ds.add(gi, ont("value"), num(value), g)
        ds.link(src, ont("grants"), gi, g)
        ds.link(src, ont("affects"), k, g)
        self.ctx.counts["grants"] += 1

    @staticmethod
    def _is_mod_value(v) -> bool:
        return (isinstance(v, bool) and v) or isinstance(v, float)

    # ------------------------------------------------------------------ generic walker
    def walk_definition(self, src: str, body: pdx.Block, default_applies: str | None,
                        effect_is_modifier: bool = False, pure: bool = False) -> int:
        """Find modifier lines anywhere in a definition, grouped into blocks."""
        total = 0

        written: set[str] = set()

        def attach(target: str, inherited: list) -> None:
            for ciri, role, cblock in inherited:
                if ciri in written:
                    self.ds.link(target, ont("condition"), ciri, G_MOD)
                else:
                    self.conds.write(target, ciri, role, cblock)
                    written.add(ciri)

        def visit(block: pdx.Block, path: list[str], in_container: bool, applies: str | None, inherited: list):
            nonlocal total
            seen: dict = {}
            lines = []
            counts: dict[str, int] = {}
            for e in block.entries:
                if e.key is not None:
                    counts[e.key] = counts.get(e.key, 0) + 1
            idx: dict[str, int] = {}
            conds = []
            children = []
            for e in block.entries:
                k, v = e.key, e.value
                if k is None:
                    continue
                if is_condition_key(k) and isinstance(v, pdx.Block):
                    conds.append((k, v))
                    continue
                if k in AI_KEYS:
                    continue
                if (k in EFFECT_KEYS or k.startswith("on_")) and not (effect_is_modifier and k == "effect"):
                    continue
                if isinstance(v, pdx.Block):
                    if isinstance(v.get("factor"), float) or isinstance(v.get("add"), float):
                        continue  # a weighting block (`modifier = { factor = 2 <triggers> }`), not modifiers
                    i = idx.get(k, 0)
                    idx[k] = i + 1
                    name = k if counts[k] == 1 else f"{k}[{i}]"
                    children.append((k, name, v))
                elif e.op == "=" and self._is_mod_value(v) and k not in RESERVED:
                    if k in self.cat or ((in_container or pure) and re.match(r"^[a-z][a-z0-9_]*$", k)):
                        if k not in self.cat:
                            self.cat.unrecognised[k] = self.cat.unrecognised.get(k, 0) + 1
                        lines.append((k, v))
            here = [(f"{src}/condition/" + quote("/".join(path + [ck]), safe="-_."), ck, cv) for ck, cv in conds]
            if not path:
                attach(src, here)  # root conditions apply to the whole source
                here = []
            scope = inherited + here
            if lines:
                blk = self.block(src, "/".join(path), applies)
                attach(blk, scope)
                for k, v in lines:
                    self.grant(src, blk, k, v, seen)
                    total += 1
            for k, name, v in children:
                visit(v, path + [name], in_container or k in CONTAINERS or effect_is_modifier,
                      CONTAINERS.get(k) or applies, scope)

        visit(body, [], pure, default_applies, [])
        return total

    # ------------------------------------------------------------------ catalogue
    def prime_catalogue(self) -> None:
        """Collect keys from the pure modifier files before walking anything else."""
        for folder in ("event_modifiers", "static_modifiers", "triggered_modifiers", "province_triggered_modifiers"):
            for path in self.ctx.files(f"common/{folder}"):
                for _, body in self.ctx.parse(path).keyed():
                    if not isinstance(body, pdx.Block):
                        continue
                    for k, v in body.keyed():
                        if k in RESERVED or is_condition_key(k) or k in AI_KEYS:
                            continue
                        if self._is_mod_value(v) and re.match(r"^[a-z][a-z0-9_]*$", k):
                            self.cat.pure.add(k)

    def modifier_label(self, key: str) -> str:
        # MODIFIER_X is the display name; plain X is sometimes a tooltip sentence instead, so skip long text
        for candidate in ("MODIFIER_" + key.upper(), key, key.upper()):
            text = self.ctx.name(candidate)
            if text and len(text) <= 60 and ". " not in text:
                return text
        return humanise(key)

    def write_catalogue(self) -> None:
        ds, g = self.ds, G_MOD
        keys = set(self.cat.wiki) | self.cat.used
        self.ctx.known["modifier_key"] |= keys
        for key in sorted(keys):
            k = ident("modifier", key)
            ds.type(k, ont("ModifierKey"), g)
            ds.add(k, ont("key"), key, g)
            ds.label(k, self.modifier_label(key), g)
            ds.add(k, ont("inWikiCatalogue"), Lit(key in self.cat.wiki), g)
            ds.add(k, ont("inGameData"), Lit(key in self.cat.used), g)
            for w in self.cat.wiki.get(key, []):
                if w.scope == "removed modifiers":
                    ds.add(k, ont("removedPerWiki"), Lit(True), g)
                else:
                    ds.add(k, ont("scope"), "unique" if w.scope.startswith("unique") else w.scope, g)
                if w.category:
                    ds.add(k, ont("category"), w.category, g)
                if w.effect_type:
                    ds.add(k, ont("effectType"), w.effect_type.replace("additve", "additive"), g)
                if w.version:
                    ds.add(k, ont("versionAdded"), w.version, g)
                if w.example:
                    ds.add(k, ont("exampleScript"), w.example, g)
                if w.description:
                    ds.add(k, "http://www.w3.org/2000/01/rdf-schema#comment", Lit(w.description, lang="en"), g)

    # ------------------------------------------------------------------ folders
    def load_generic(self) -> dict[str, int]:
        per_folder = {}
        for folder, (kind, cls, applies, opts) in SPECS.items():
            register_source_class(cls, _label_of_class(cls), f"Defined in common/{folder}.")
            n_defs = n_grants = 0
            for path in self.ctx.files(f"common/{folder}"):
                root = self.ctx.parse(path)
                counts: dict[str, int] = {}
                for e in root.entries:
                    if e.key is not None:
                        counts[e.key] = counts.get(e.key, 0) + 1
                last = {e.key: i for i, e in enumerate(root.entries) if e.key is not None}
                for i, e in enumerate(root.entries):
                    key, body = e.key, e.value
                    if key is None or not isinstance(body, pdx.Block) or key in opts.get("skip", ()):
                        continue
                    name = key
                    if counts[key] > 1:
                        inner = body.get("key")
                        if isinstance(inner, str):
                            name = inner  # e.g. repeated `bonus = { key = crown_land_level_0 }` blocks
                        elif i != last[key]:
                            continue  # a repeated definition: the last one wins (earlier ones are often `x = {}` declarations)
                    loc_keys = [t.format(k=name) for t in opts.get("loc", [])] + [name, name.upper()]
                    src = self.source(kind, name, cls, path, self.ctx.name(*loc_keys, fallback=humanise(name)))
                    n_defs += 1
                    n_grants += self.walk_definition(src, body, applies, opts.get("effect_is_modifier", False),
                                                     opts.get("pure", False))
            per_folder[folder] = (n_defs, n_grants)
        return per_folder

    def load_ideas(self) -> tuple[int, int]:
        register_source_class("Idea", "Idea", "One idea, or the traditions/ambition of an idea group (common/ideas).")
        reserved_group = {"category", "start", "bonus", "trigger", "free", "ai_will_do", "important", "removed"}
        ds, g = self.ds, G_MOD
        groups = ideas = 0
        for path in self.ctx.files("common/ideas"):
            for gkey, gval in self.ctx.parse(path).keyed():
                if not isinstance(gval, pdx.Block):
                    continue
                groups += 1
                gi = ident("idea_group", gkey)
                self.ctx.known["idea_group"].add(gkey)
                national = gval.get("free") is True
                gname = self.ctx.name(gkey, fallback=humanise(gkey))
                ds.type(gi, ont("IdeaGroup"), g)
                ds.add(gi, ont("key"), gkey, g)
                ds.add(gi, ont("definedIn"), self.ctx.rel(path), g)
                ds.label(gi, gname, g)
                ds.add(gi, ont("national"), Lit(national), g)
                cat = gval.get("category")
                if isinstance(cat, str):
                    ds.add(gi, ont("category"), cat, g)
                trig = gval.get("trigger")
                if isinstance(trig, pdx.Block):
                    self.conds.write(gi, f"{gi}/condition/trigger", "trigger", trig)
                parts = [(r, gval.get(r)) for r in ("start", "bonus") if isinstance(gval.get(r), pdx.Block)]
                parts += [(k, v) for k, v in gval.keyed() if k not in reserved_group and isinstance(v, pdx.Block)]
                order = 0
                for key, block in parts:
                    if key in ("start", "bonus"):
                        role = ("traditions" if national else "start") if key == "start" else ("ambition" if national else "bonus")
                        ikey = f"{gkey}_{key}"
                        label = f"{gname}: " + {"traditions": "Traditions", "start": "Start bonus",
                                                "ambition": "Ambition", "bonus": "Completion bonus"}[role]
                    else:
                        order += 1
                        role, ikey = "idea", key
                        label = self.ctx.name(key, fallback=humanise(key))
                    ii = self.source("idea", ikey, "Idea", path, label)
                    ds.add(ii, ont("ideaRole"), role, g)
                    ds.link(ii, ont("partOf"), gi, g)
                    if role == "idea":
                        ds.add(ii, ont("ideaIndex"), Lit(order), g)
                    self.walk_definition(ii, block, "country", pure=True)
                    ideas += 1
        return groups, ideas

    def load_technologies(self) -> int:
        register_source_class("Technology", "Technology", "One technology level (common/technologies).")
        register_source_class("TechAheadOfTime", "Ahead-of-time bonus", "Bonus for being ahead of time in a technology category.")
        ds, g = self.ds, G_MOD
        n = 0
        for path in self.ctx.files("common/technologies"):
            root = self.ctx.parse(path)
            mp = root.get("monarch_power")
            cat = mp if isinstance(mp, str) else path.stem.upper()
            ahead = root.get("ahead_of_time")
            if isinstance(ahead, pdx.Block):
                ai = self.source("technology", f"{cat.lower()}_ahead_of_time", "TechAheadOfTime", path,
                                 f"{cat} ahead-of-time bonus")
                ds.add(ai, ont("category"), cat, g)
                self.walk_definition(ai, ahead, "country", pure=True)
            prev = None
            for level, tech in enumerate(root.get_all("technology")):
                if not isinstance(tech, pdx.Block):
                    continue
                ti = self.source("technology", f"{cat.lower()}_{level}", "Technology", path, f"{cat} tech {level}")
                ds.add(ti, ont("category"), cat, g)
                ds.add(ti, ont("level"), Lit(level), g)
                year = tech.get("year")
                if isinstance(year, float):
                    ds.add(ti, ont("year"), Lit(int(year)), g)
                if prev:
                    ds.link(ti, ont("previous"), prev, g)
                self.walk_definition(ti, tech, "country")
                prev = ti
                n += 1
        return n

    def load_religions(self) -> int:
        """Religions are both map entities and modifier sources: group > religion."""
        ds, g = self.ds, G_MOD
        n = 0
        for path in self.ctx.files("common/religions"):
            for gkey, gval in self.ctx.parse(path).keyed():
                if not isinstance(gval, pdx.Block):
                    continue
                gi = ident("religion_group", gkey)
                self.ctx.known["religion_group"].add(gkey)
                for rkey, rval in gval.keyed():
                    if not isinstance(rval, pdx.Block) or not isinstance(rval.get("icon"), float):
                        continue  # religions have an icon; other blocks are group settings
                    ri = self.source("religion", rkey, "Religion", path)
                    ds.link(ri, ont("inReligionGroup"), gi, g)
                    self.walk_definition(ri, rval, "country")
                    n += 1
        return n

    def load_trade_goods(self) -> int:
        register_source_class("TradeGood", "Trade good", "common/tradegoods.")
        n = 0
        for path in self.ctx.files("common/tradegoods"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block):
                    src = self.source("trade_good", key, "TradeGood", path)
                    # `modifier` applies to the country trading most of it; `province` to producers
                    self.walk_definition(src, body, "country (most traded)")
                    n += 1
        return n

    def load_terrain(self) -> int:
        path = self.ctx.game / "map" / "terrain.txt"
        if not path.is_file():
            self.ctx.warn("missing map/terrain.txt")
            return 0
        cats = self.ctx.parse(path).get("categories")
        n = 0
        if isinstance(cats, pdx.Block):
            for key, body in cats.keyed():
                if isinstance(body, pdx.Block):
                    src = self.source("terrain", key, "Terrain", path)
                    self.walk_definition(src, body, "province")
                    n += 1
        return n

    def run(self) -> dict:
        self.prime_catalogue()
        stats = {}
        stats["ideas"] = self.load_ideas()
        stats["technologies"] = self.load_technologies()
        stats["religions"] = self.load_religions()
        stats["trade_goods"] = self.load_trade_goods()
        stats["terrain"] = self.load_terrain()
        stats["folders"] = self.load_generic()
        return stats
