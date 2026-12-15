"""Conditions: trigger blocks stored as raw script plus extracted references.

A condition node records the script text, the triggers it uses, and the
entities it mentions. References found inside an odd number of NOT/NOR blocks
are recorded with ont:referencesNegated instead of ont:references, so "applies
to Catholics" and "applies to non-Catholics" stay distinguishable.
"""

from __future__ import annotations

from . import pdx
from .context import IDENT_RE, TAG_RE, Context
from .rdf import IRI, Lit, ident, num, ont

# Script keys whose block is a condition (evaluated, not executed)
CONDITION_KEYS = {
    "potential", "trigger", "allow", "limit", "can_select", "is_valid", "can_start", "can_end",
    "can_stop", "can_pick", "build_trigger", "keep_trigger", "can_upgrade_trigger", "can_buy_idea",
    "can_revoke", "potential_on_load", "notify_trigger", "can_use_modifiers_trigger", "requirements",
    "condition", "visible", "valid_for_nation_designer_trigger", "provinces_to_highlight", "ruler_allow",
    "heir_allow", "abdicate_trigger", "can_change_back",
}


def is_condition_key(key: str) -> bool:
    return key in CONDITION_KEYS or key.endswith("_trigger") or (key.startswith("can_") and key not in {"can_be_moved"})


LOGIC = {"AND", "OR", "NOT", "NOR", "NAND", "if", "else", "else_if", "custom_trigger_tooltip", "hidden_trigger", "calc_true_if"}
NEGATING = {"NOT", "NOR", "NAND"}
SCOPE_WORDS = {"ROOT", "FROM", "PREV", "THIS", "FROMFROM", "PREVPREV", "owner", "controller", "emperor", "capital"}
SCOPE_WORDS_UPPER = {w.upper() for w in SCOPE_WORDS} | {"CAPITAL", "PREVPREVPREV", "FROMFROMFROM", "EMPEROR"}
SPECIAL_VALUES = {"heathen", "heretic", "any", "none"}

# trigger key -> entity kind of its value
REF_KEYS = {
    "has_dlc": "dlc",
    "tag": "country", "was_tag": "country", "exists": "country", "is_subject_of": "country",
    "alliance_with": "country", "vassal_of": "country", "overlord_of": "country", "war_with": "country",
    "junior_union_with": "country", "senior_union_with": "country", "truce_with": "country",
    "owned_by": "country", "controlled_by": "country", "is_core": "country", "is_claim": "country",
    "is_permanent_claim": "country", "is_neighbor_of": "country", "marriage_with": "country",
    "religion": "religion", "dominant_religion": "religion", "secondary_religion": "religion",
    "religion_group": "religion_group", "culture": "culture", "primary_culture": "culture",
    "accepted_culture": "culture", "culture_group": "culture_group",
    "has_idea_group": "idea_group", "full_idea_group": "idea_group", "has_idea": "idea",
    "has_reform": "reform", "government": "government",
    "has_country_modifier": "event_modifier", "has_province_modifier": "event_modifier",
    "has_ruler_modifier": "event_modifier",
    "has_building": "building", "has_institution": "institution", "is_institution_enabled": "institution",
    "has_estate_privilege": "privilege", "has_disaster": "disaster", "current_age": "age",
    "technology_group": "technology_group", "trade_goods": "trade_good", "has_terrain": "terrain",
    "has_climate": "climate", "has_winter": "climate", "has_monsoon": "climate",
    "region": "region", "area": "area", "superregion": "superregion", "continent": "continent",
    "colonial_region": "colonial_region", "province_id": "province", "owns": "province",
    "owns_core_province": "province", "owns_or_non_sovereign_subject_of": "province",
    "owns_or_vassal_of": "province", "controls": "province", "has_discovered": "province",
    "has_estate": "estate", "has_church_aspect": "church_aspect", "personal_deity": "personal_deity",
    "mission_completed": "mission", "has_government_mechanic": "government_mechanic",
    "has_active_policy": "policy", "has_unit_type": None, "is_religion_enabled": "religion",
    "has_holy_order": "holy_order", "has_state_edict": "state_edict", "has_active_estate_agenda": None,
}

# entity kinds that can appear as a scope key, e.g. `FRA = { ... }` or `north_america = { ... }`
SCOPE_KINDS = ("region", "area", "superregion", "continent", "trade_node", "colonial_region")


class ConditionWriter:
    def __init__(self, ctx: Context, graph: str, trees: bool = True) -> None:
        self.ctx = ctx
        self.g = graph
        self.trees = TreeWriter(ctx, self) if trees else None

    def _ref(self, kind: str | None, value) -> str | None:
        if kind is None:
            return None
        if kind == "province":
            if isinstance(value, float) and value.is_integer() and value > 0:
                return ident("province", int(value))
            return None
        if kind == "dlc":
            return ident("dlc", value) if isinstance(value, str) and value.strip() else None
        if not isinstance(value, str) or value.upper() in SCOPE_WORDS_UPPER or not IDENT_RE.match(value):
            return None
        if TAG_RE.match(value):
            # `culture = HAB` means "the same culture as HAB": the reference is to the country
            return ident("country", value)
        if kind == "country" or value in SPECIAL_VALUES:
            return None
        return ident(kind, value)

    def _walk(self, block: pdx.Block, negated: bool, refs: set, neg_refs: set, triggers: set) -> None:
        known = self.ctx.known
        for e in block.entries:
            k, v = e.key, e.value
            if k is None:
                continue
            neg = negated ^ (k in NEGATING)
            target = neg_refs if neg else refs
            if k not in LOGIC:
                if TAG_RE.match(k) and isinstance(v, pdx.Block):
                    target.add(ident("country", k))  # country tag used as a scope
                elif k.isdigit() and isinstance(v, pdx.Block):
                    target.add(ident("province", int(k)))  # province id used as a scope
                else:
                    for kind in SCOPE_KINDS:
                        if k in known.get(kind, ()) and isinstance(v, pdx.Block):
                            target.add(ident(kind, k))
                            break
                    else:
                        if IDENT_RE.match(k):
                            kind = "scripted_trigger" if k in known["scripted_trigger"] else "trigger"
                            triggers.add(ident(kind, k))
                if k in REF_KEYS and not isinstance(v, pdx.Block):
                    r = self._ref(REF_KEYS[k], v)
                    if r:
                        (neg_refs if negated else refs).add(r)
            if isinstance(v, pdx.Block):
                self._walk(v, neg, refs, neg_refs, triggers)

    def write(self, owner: str, cond_iri: str, role: str, block: pdx.Block) -> str:
        """Write one condition node and link it from `owner` with ont:condition."""
        ds, g = self.ctx.ds, self.g
        ds.type(cond_iri, ont("Condition"), g)
        ds.add(cond_iri, ont("role"), role, g)
        ds.add(cond_iri, ont("script"), pdx.dump(block), g)
        ds.link(owner, ont("condition"), cond_iri, g)
        refs: set = set()
        neg: set = set()
        triggers: set = set()
        self._walk(block, False, refs, neg, triggers)
        for r in refs:
            ds.link(cond_iri, ont("references"), r, g)
        for r in neg:
            ds.link(cond_iri, ont("referencesNegated"), r, g)
        for t in triggers:
            ds.link(cond_iri, ont("usesTrigger"), t, g)
            self.ctx.counts["trigger:" + t] += 1
        self.ctx.counts["conditions"] += 1
        if self.trees is not None:
            self.trees.write(cond_iri, block)
        return cond_iri

    def define_triggers(self) -> None:
        """Type every trigger IRI that conditions used."""
        ds, g = self.ctx.ds, self.g
        for key in list(self.ctx.counts):
            if not key.startswith("trigger:"):
                continue
            iri = key[len("trigger:"):]
            if "/scripted_trigger/" in iri:
                ds.type(iri, ont("ScriptedTrigger"), g)
            else:
                ds.type(iri, ont("Trigger"), g)
            ds.add(iri, ont("key"), iri.rsplit("/", 1)[-1], g)


# ---------------------------------------------------------------------- condition trees
G_TREES = "https://eu4graph.local/graph/condition-trees"
OPS = {"AND": "And", "OR": "Or", "NOT": "Not", "NOR": "Not", "NAND": "Nand",
       "hidden_trigger": "And", "custom_trigger_tooltip": "And", "if": "And", "else_if": "And", "else": "And"}
INVERSE_OP = {">": "greaterThan", "<": "lessThan", ">=": "atLeast", "<=": "atMost", "!=": "notEqual"}


class TreeWriter:
    """Writes the full logic of a condition as a tree:

    Condition -root-> And / Or / Not (none true) / AtLeast (calc_true_if) / ScopeChange / TriggerCall,
    each logical node linking its children with ont:operand and ont:position.

    TriggerCall nodes carry the trigger, the script operator, and an inferred
    ont:comparison: `=` with a number is read as "atLeast", which is what EU4's
    integer triggers mean (e.g. `stability = 2`); `=` with anything else is "equals".
    """

    def __init__(self, ctx: Context, refs: ConditionWriter) -> None:
        self.ctx = ctx
        self.refs = refs
        self.nodes = 0

    def write(self, cond_iri: str, block: pdx.Block) -> None:
        root = self._node(f"{cond_iri}/t", "And", block, "AND")
        self.ctx.ds.link(cond_iri, ont("root"), root, G_TREES)

    def _node(self, iri: str, cls: str, block: pdx.Block, key: str | None) -> str:
        ds, g = self.ctx.ds, G_TREES
        ds.type(iri, ont(cls), g)
        if key:
            ds.add(iri, ont("key"), key, g)
        self.nodes += 1
        pos = 0
        for e in block.entries:
            k, v = e.key, e.value
            if k is None:
                continue
            child = f"{iri}.{pos}"
            if k in ("limit",) and isinstance(v, pdx.Block):
                self._node(child, "And", v, k)
            elif k in OPS and isinstance(v, pdx.Block):
                self._node(child, OPS[k], v, k)
            elif k == "calc_true_if" and isinstance(v, pdx.Block):
                self._node(child, "AtLeastN", v, k)
                amt = v.get("amount")
                if isinstance(amt, float):
                    ds.add(child, ont("amount"), Lit(int(amt)), g)
            elif k in ("amount", "desc", "tooltip") and not isinstance(v, pdx.Block):
                continue  # parameters of calc_true_if / custom_trigger_tooltip
            elif isinstance(v, pdx.Block) and self._is_scope(k):
                self._node(child, "ScopeChange", v, None)
                ds.add(child, ont("scopeKey"), k, g)
                ref = self._scope_ref(k)
                if ref:
                    ds.link(child, ont("scopeTarget"), ref, g)
            else:
                self._call(child, k, e.op, v)
            ds.link(iri, ont("operand"), child, g)
            ds.add(child, ont("position"), Lit(pos), g)
            pos += 1
        return iri

    def _is_scope(self, k: str) -> bool:
        if k.startswith(("any_", "every_", "all_", "random_")) or k in SCOPE_WORDS or k.startswith("event_target:"):
            return True
        if TAG_RE.match(k) or k.isdigit():
            return True
        known = self.ctx.known
        return any(k in known.get(kind, ()) for kind in SCOPE_KINDS) or k in ("capital_scope", "overlord",
                                                                               "colonial_parent", "employer")

    def _scope_ref(self, k: str) -> str | None:
        if TAG_RE.match(k):
            return ident("country", k)
        if k.isdigit():
            return ident("province", int(k))
        for kind in SCOPE_KINDS:
            if k in self.ctx.known.get(kind, ()):
                return ident(kind, k)
        return None

    def _call(self, iri: str, k: str, op: str | None, v) -> None:
        ds, g = self.ctx.ds, G_TREES
        ds.type(iri, ont("TriggerCall"), g)
        if IDENT_RE.match(k):
            kind = "scripted_trigger" if k in self.ctx.known["scripted_trigger"] else "trigger"
            ds.link(iri, ont("trigger"), ident(kind, k), g)
        ds.add(iri, ont("key"), k, g)
        ds.add(iri, ont("operator"), op or "=", g)
        if isinstance(v, pdx.Block):
            ds.add(iri, ont("script"), pdx.dump(v), g)  # e.g. has_opinion = { who = FRA value = 100 }
            ds.add(iri, ont("comparison"), "parameters", g)
            for pk, pv in v.keyed():
                if pk in REF_KEYS or pk in ("who", "target"):
                    r = self.refs._ref(REF_KEYS.get(pk, "country"), pv)
                    if r:
                        ds.link(iri, ont("argumentRef"), r, g)
            return
        if isinstance(v, bool):
            ds.add(iri, ont("argument"), Lit(v), g)
            ds.add(iri, ont("comparison"), "equals" if (op or "=") == "=" else INVERSE_OP.get(op, op), g)
        elif isinstance(v, float):
            ds.add(iri, ont("argument"), num(v), g)
            ds.add(iri, ont("comparison"), "atLeast" if (op or "=") == "=" else INVERSE_OP.get(op, op), g)
        else:
            ds.add(iri, ont("argument"), str(v), g)
            ds.add(iri, ont("comparison"), "equals" if (op or "=") == "=" else INVERSE_OP.get(op, op), g)
        if k in REF_KEYS:
            r = self.refs._ref(REF_KEYS[k], v)
            if r:
                ds.link(iri, ont("argumentRef"), r, g)
