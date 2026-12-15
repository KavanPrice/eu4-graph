"""Scripted grants: effects such as add_country_modifier, wherever script can run them.

Walks events, decisions, missions, and every common/ folder. Each effect found
becomes an ont:ScriptedGrant linked to the script object that runs it (event
option, decision, mission, scripted effect, on-action, or common/ definition),
the named modifier it applies, its duration, the scope changes on the way, and
every condition guarding it (event trigger, option trigger, if/limit, ...).
Calls to scripted effects are recorded too, so grants can be traced back
through them.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from . import pdx
from .conditions import ConditionWriter, LOGIC, is_condition_key
from .context import Context, TAG_RE, humanise
from .mechanics import MECH_SPECS
from .modifiers import AI_KEYS, SPECS
from .rdf import Lit, graph, ident, num, ont

G_SCRIPT = graph("scripted-grants")

GRANT_RE = re.compile(r"^add_[a-z_]*modifier$")
# effect -> (kind of the named thing it applies, field holding the name, target)
EFFECT_TARGETS = {
    "add_country_modifier": ("event_modifier", "name", "country"),
    "add_province_modifier": ("event_modifier", "name", "province"),
    "add_permanent_province_modifier": ("event_modifier", "name", "province"),
    "add_ruler_modifier": ("event_modifier", "name", "ruler"),
    "add_disaster_modifier": ("event_modifier", "name", "country"),
    "add_province_triggered_modifier": ("province_triggered_modifier", "name", "province"),
}
# keys that change what an effect applies to without being conditions
FLOW = {"if", "else", "else_if", "hidden_effect", "random", "random_list", "tooltip", "custom_tooltip"} | LOGIC
# folders loaded by dedicated code in modifiers.py, so their IRIs use these kinds
FOLDER_KINDS = {"ideas": "idea_group", "religions": "religion_group", "tradegoods": "trade_good",
                "technologies": "technology"}
NOT_SCRIPT_FOLDERS = {"bookmarks", "country_colors", "custom_country_colors", "custom_gui", "defines",
                      "dynasty_colors", "province_names", "region_colors", "units_display", "countries",
                      "country_tags", "cultures", "prices", "insults", "ai_attitudes", "ai_army",
                      "ai_personalities", "estates_preload", "graphicalculturetype"}


VALUE_EFFECT_RE = re.compile(r"^(add|change|set|remove|reduce|increase)_[a-z_]+$")
# effects whose value names an entity: effect -> kind (a TAG or a province id is detected separately)
EFFECT_REFS = {
    "add_core": "country", "remove_core": "country", "add_claim": "country", "add_permanent_claim": "country",
    "remove_claim": "country", "cede_province": "country", "change_controller": "country",
    "change_religion": "religion", "change_culture": "culture", "change_primary_culture": "culture",
    "add_accepted_culture": "culture", "remove_accepted_culture": "culture", "add_idea_group": "idea_group",
    "remove_idea_group": "idea_group", "add_government_reform": "reform", "remove_government_reform": "reform",
    "change_government": "government", "add_building": "building", "remove_building": "building",
    "change_trade_goods": "trade_good", "set_estate_privilege": "privilege", "remove_estate_privilege": "privilege",
    "create_alliance": "country", "create_marriage": "country", "vassalize": "country", "inherit": "country",
    "release": "country", "create_union": "country", "change_tag": "country", "add_truce_with": "country",
    "break_union": "country", "add_institution_embracement": "institution", "enable_religion": "religion",
    "change_technology_group": "technology_group", "change_unit_type": "technology_group",
    "add_country_modifier": None, "add_province_modifier": None, "add_province_triggered_modifier": None,
    "remove_country_modifier": "event_modifier", "remove_province_modifier": "event_modifier",
    "set_country_flag": None, "set_province_flag": None, "set_global_flag": None,
}
SCOPE_PREFIXES = ("every_", "any_", "random_", "all_")
# values that name a scope or a special case, not an entity: `change_religion = owner`
NOT_ENTITIES = {"root", "owner", "controller", "capital", "emperor", "from", "prev", "this", "fromfrom",
                "prevprev", "random", "secondary", "heretic", "heathen", "overlord", "native_sponsor_scope"}
SCOPE_WORDS = {"ROOT", "FROM", "PREV", "THIS", "FROMFROM", "PREVPREV", "owner", "controller", "capital_scope",
               "emperor", "overlord", "colonial_parent", "home_trade_node", "employer", "location"}


class ScriptedGrantExtractor:
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.ds = ctx.ds
        self.conds = ConditionWriter(ctx, G_SCRIPT)
        self.scripted_effects: set[str] = set()
        self.n = 0
        self.calls = 0
        self.unresolved: dict[str, int] = {}
        self.n_triggers = 0
        self.n_values = 0
        self.effects_used: set[str] = set()
        self._granter_effects: set = set()
        self._refs = 0

    # ------------------------------------------------------------------ objects
    def obj(self, iri: str, cls: str, key: str, path, label: str | None = None) -> str:
        ds, g = self.ds, G_SCRIPT
        ds.type(iri, ont(cls), g)
        ds.add(iri, ont("key"), key, g)
        ds.add(iri, ont("definedIn"), self.ctx.rel(path), g)
        if label:
            ds.label(iri, label, g)
        return iri

    # ------------------------------------------------------------------ walking
    def walk(self, granter: str, block: pdx.Block, path: list[str], scopes: list[str],
             inherited: list, counter: list) -> None:
        """Walk an effect block, recording grants and scripted-effect calls."""
        here = []
        for e in block.entries:
            if e.key and is_condition_key(e.key) and isinstance(e.value, pdx.Block):
                here.append((e.key, e.value))
        conds = inherited + [(f"{'/'.join(path) or 'root'}:{k}", v) for k, v in here]
        idx: dict[str, int] = {}
        for e in block.entries:
            k, v = e.key, e.value
            if k is None or is_condition_key(k) or k in AI_KEYS:
                continue
            i = idx.get(k, 0)
            idx[k] = i + 1
            step = k if i == 0 else f"{k}[{i}]"
            if k in self.scripted_effects:
                self.ds.link(granter, ont("callsScriptedEffect"), ident("scripted_effect", k), G_SCRIPT)
                self.calls += 1
                continue
            if GRANT_RE.match(k) and isinstance(v, pdx.Block):
                self.grant(granter, k, v, path + [step], scopes, conds, counter)
                self.use_effect(granter, k)
                continue
            if k in ("country_event", "province_event") and isinstance(v, pdx.Block):
                self.event_trigger(granter, k, v, path + [step], scopes, conds, counter)
                continue
            if k in ("events", "random_events") and isinstance(v, pdx.Block) and "/on_action/" in granter:
                self.on_action_events(granter, k, v, path + [step], conds, counter)
                continue
            if isinstance(v, pdx.Block):
                is_flow = k in FLOW or k.startswith("random_list") or k in ("while", "trigger_switch")
                is_scope = not is_flow and self.is_scope(k)
                if not is_flow and not is_scope:
                    self.use_effect(granter, k)
                    self.effect_refs(granter, k, v)
                self.walk(granter, v, path + [step], scopes + [k] if is_scope else scopes, conds, counter)
            else:
                self.use_effect(granter, k)
                self.effect_refs(granter, k, v)
                if isinstance(v, float) and VALUE_EFFECT_RE.match(k) and k not in EFFECT_REFS:
                    self.value_effect(granter, k, v, path + [step], scopes, counter)

    def _activity(self) -> tuple:
        return (self.n, self.calls, self.n_triggers, self.n_values, len(self._granter_effects), self._refs)

    # ------------------------------------------------------------------ effects
    def is_scope(self, k: str) -> bool:
        if k.startswith(SCOPE_PREFIXES) or k in SCOPE_WORDS or k.startswith("event_target:"):
            return True
        if TAG_RE.match(k) or k.isdigit():
            return True
        known = self.ctx.known
        return any(k in known.get(kind, ()) for kind in ("region", "area", "superregion", "continent",
                                                         "trade_node", "colonial_region"))

    def use_effect(self, granter: str, k: str) -> None:
        if not re.match(r"^[a-z][a-z0-9_]*$", k):
            return
        key = (granter, k)
        if key in self._granter_effects:
            return
        self._granter_effects.add(key)
        self.effects_used.add(k)
        self.ds.link(granter, ont("usesEffect"), ident("effect", k), G_SCRIPT)

    def effect_refs(self, granter: str, k: str, v) -> None:
        if k not in EFFECT_REFS:
            return
        kind = EFFECT_REFS[k]
        if isinstance(v, pdx.Block):
            v = v.get("name") if kind is None else (v.get("privilege") or v.get("institution") or v.get("who"))
            kind = kind or "event_modifier"
        if isinstance(v, str) and v.lower() in NOT_ENTITIES:
            return
        target = None
        if isinstance(v, float) and v.is_integer() and v > 0:
            target = ident("province", int(v))
        elif isinstance(v, str) and TAG_RE.match(v):
            target = ident("country", v)
        elif isinstance(v, str) and kind and kind != "country" and re.match(r"^[a-z][a-z0-9_]*$", v):
            target = ident(kind, v)
        if isinstance(v, str) and v.lower() in NOT_ENTITIES:
            return
        if target:
            self.ds.link(granter, ont("effectReferences"), target, G_SCRIPT)
            self._refs += 1

    def value_effect(self, granter: str, k: str, v: float, path: list[str], scopes: list[str], counter: list) -> None:
        ds, g = self.ds, G_SCRIPT
        counter[0] += 1
        vi = f"{granter}/value-effect/{counter[0]}"
        ds.type(vi, ont("ValueEffect"), g)
        ds.link(vi, ont("appliedBy"), granter, g)
        ds.add(vi, ont("effect"), k, g)
        ds.add(vi, ont("amount"), num(v), g)
        ds.add(vi, ont("path"), "/".join(path), g)
        if scopes:
            ds.add(vi, ont("scopePath"), " > ".join(scopes), g)
        self.n_values += 1

    def event_trigger(self, granter: str, k: str, body: pdx.Block, path: list[str], scopes: list[str],
                      conds: list, counter: list) -> None:
        eid = body.get("id")
        if eid is None:
            return
        eid = str(int(eid)) if isinstance(eid, float) else str(eid)
        if "$" in eid:
            return  # a parameter inside a scripted effect; the real id is chosen at the call site
        ds, g = self.ds, G_SCRIPT
        counter[0] += 1
        ti = f"{granter}/event-trigger/{counter[0]}"
        ev = ident("event", eid)
        ds.type(ti, ont("EventTrigger"), g)
        ds.link(ti, ont("triggeredBy"), granter, g)
        ds.link(ti, ont("event"), ev, g)
        ds.link(granter, ont("triggersEvent"), ev, g)
        ds.add(ti, ont("path"), "/".join(path), g)
        ds.add(ti, ont("effect"), k, g)
        for field, prop in (("days", "delayDays"), ("random", "randomDays")):
            val = body.get(field)
            if isinstance(val, float):
                ds.add(ti, ont(prop), Lit(int(val)), g)
        if scopes:
            ds.add(ti, ont("scopePath"), " > ".join(scopes), g)
        for j, (role, cblock) in enumerate(conds):
            self.conds.write(ti, f"{ti}/condition/{j}", role, cblock)
        self.n_triggers += 1

    def on_action_events(self, granter: str, k: str, body: pdx.Block, path: list[str], conds: list, counter: list) -> None:
        ds, g = self.ds, G_SCRIPT
        pairs = []
        if k == "events":
            pairs = [(None, v) for v in body.bare()]
        else:
            pairs = [(w, v) for w, v in body.keyed()]
        for weight, eid in pairs:
            if isinstance(eid, float):
                if eid == 0:
                    continue  # `0 = 0` is a "nothing happens" weight in random_events
                eid = str(int(eid))
            if not isinstance(eid, str) or not eid or "$" in eid:
                continue
            counter[0] += 1
            ti = f"{granter}/event-trigger/{counter[0]}"
            ev = ident("event", eid)
            ds.type(ti, ont("EventTrigger"), g)
            ds.link(ti, ont("triggeredBy"), granter, g)
            ds.link(ti, ont("event"), ev, g)
            ds.link(granter, ont("triggersEvent"), ev, g)
            ds.add(ti, ont("path"), "/".join(path), g)
            ds.add(ti, ont("effect"), k, g)
            if weight is not None and re.fullmatch(r"\d+", str(weight)):
                ds.add(ti, ont("weight"), Lit(int(weight)), g)
            for j, (role, cblock) in enumerate(conds):
                self.conds.write(ti, f"{ti}/condition/{j}", role, cblock)
            self.n_triggers += 1

    def define_effects(self) -> None:
        for k in self.effects_used:
            ei = ident("effect", k)
            self.ds.type(ei, ont("Effect"), G_SCRIPT)
            self.ds.add(ei, ont("key"), k, G_SCRIPT)

    def grant(self, granter: str, effect: str, body: pdx.Block, path: list[str], scopes: list[str],
              conds: list, counter: list) -> None:
        ds, g = self.ds, G_SCRIPT
        counter[0] += 1
        gi = f"{granter}/scripted-grant/{counter[0]}"
        ds.type(gi, ont("ScriptedGrant"), g)
        ds.link(gi, ont("grantedBy"), granter, g)
        ds.add(gi, ont("effect"), effect, g)
        ds.add(gi, ont("path"), "/".join(path), g)
        ds.add(gi, ont("effectScript"), pdx.dump(body), g)
        if scopes:
            ds.add(gi, ont("scopePath"), " > ".join(scopes), g)
        kind, field, target = EFFECT_TARGETS.get(effect, (None, None, None))
        if target:
            ds.add(gi, ont("target"), target, g)
        if kind:
            name = body.get(field)
            if isinstance(name, str) and "$" in name:
                # inside a scripted effect: the name is built from parameters at the call site
                ds.add(gi, ont("modifierNameTemplate"), name, g)
            elif isinstance(name, str) and name:
                ds.link(gi, ont("appliesModifier"), ident(kind, name), g)
                if name not in self.ctx.known[kind]:
                    self.unresolved[f"{kind}/{name}"] = self.unresolved.get(f"{kind}/{name}", 0) + 1
        dur = body.get("duration")
        if isinstance(dur, float):
            ds.add(gi, ont("duration"), Lit(int(dur)), g)
        elif effect == "add_permanent_province_modifier":
            ds.add(gi, ont("duration"), Lit(-1), g)
        if body.get("hidden") is True:
            ds.add(gi, ont("hidden"), Lit(True), g)
        for j, (role, cblock) in enumerate(conds):
            self.conds.write(gi, f"{gi}/condition/{j}", role, cblock)
        self.n += 1

    # ------------------------------------------------------------------ sources
    def load_events(self) -> None:
        for path in self.ctx.files("events"):
            for key, body in self.ctx.parse(path).keyed():
                if key not in ("country_event", "province_event") or not isinstance(body, pdx.Block):
                    continue
                eid = body.get("id")
                if eid is None:
                    continue
                eid = str(eid if not isinstance(eid, float) else int(eid))
                ev = ident("event", eid)
                title = body.get("title")
                self.obj(ev, "Event", eid, path,
                         self.ctx.name(title, fallback=eid) if isinstance(title, str) else eid)
                self.ds.add(ev, ont("eventId"), eid, G_SCRIPT)
                self.ds.add(ev, ont("eventScope"), key, G_SCRIPT)
                self.own_conditions(ev, body, ("trigger",))
                ev_conds = [(f"event:{k}", v) for k, v in body.keyed()
                            if k in ("trigger",) and isinstance(v, pdx.Block)]
                counter = [0]
                for part in ("immediate", "after"):
                    b = body.get(part)
                    if isinstance(b, pdx.Block):
                        self.walk(ev, b, [part], [], ev_conds, counter)
                for i, opt in enumerate(body.get_all("option"), 1):
                    if not isinstance(opt, pdx.Block):
                        continue
                    oi = f"{ev}/option/{i}"
                    name = opt.get("name")
                    label = self.ctx.name(name, fallback=f"Option {i}") if isinstance(name, str) else f"Option {i}"
                    self.obj(oi, "EventOption", f"{eid}.option.{i}", path, label)
                    self.ds.link(oi, ont("partOf"), ev, G_SCRIPT)
                    self.ds.add(oi, ont("optionIndex"), Lit(i), G_SCRIPT)
                    self.own_conditions(oi, opt, ("trigger",))
                    opt_conds = [(f"option:{k}", v) for k, v in opt.keyed()
                                 if k == "trigger" and isinstance(v, pdx.Block)]
                    self.walk(oi, opt, [], [], ev_conds + opt_conds, [0])

    def own_conditions(self, owner: str, body: pdx.Block, keys: tuple[str, ...]) -> None:
        """The entity's own conditions (an event's trigger, a decision's allow, ...), as Conditions with trees."""
        for k in keys:
            v = body.get(k)
            if isinstance(v, pdx.Block):
                self.conds.write(owner, f"{owner}/condition/{k}", k, v)

    def load_decisions(self) -> None:
        for path in self.ctx.files("decisions"):
            for wrapper, decs in self.ctx.parse(path).keyed():
                if not isinstance(decs, pdx.Block):
                    continue
                for key, body in decs.keyed():
                    if not isinstance(body, pdx.Block):
                        continue
                    di = self.obj(ident("decision", key), "Decision", key, path,
                                  self.ctx.name(f"{key}_title", key, fallback=humanise(key)))
                    self.ctx.known["decision"].add(key)
                    self.own_conditions(di, body, ("potential", "allow"))
                    conds = [(f"decision:{k}", v) for k, v in body.keyed()
                             if k in ("potential", "allow") and isinstance(v, pdx.Block)]
                    eff = body.get("effect")
                    if isinstance(eff, pdx.Block):
                        self.walk(di, eff, ["effect"], [], conds, [0])

    def load_missions(self) -> None:
        series_keys = {"slot", "generic", "ai", "has_country_shield", "potential", "potential_on_load"}
        for path in self.ctx.files("missions"):
            for skey, series in self.ctx.parse(path).keyed():
                if not isinstance(series, pdx.Block):
                    continue
                si = self.obj(ident("mission_series", skey), "MissionSeries", skey, path, humanise(skey))
                self.own_conditions(si, series, ("potential",))
                s_conds = [(f"series:{k}", v) for k, v in series.keyed()
                           if k == "potential" and isinstance(v, pdx.Block)]
                for mkey, mission in series.keyed():
                    if mkey in series_keys or not isinstance(mission, pdx.Block):
                        continue
                    mi = self.obj(ident("mission", mkey), "Mission", mkey, path,
                                  self.ctx.name(f"{mkey}_title", fallback=humanise(mkey)))
                    self.ctx.known["mission"].add(mkey)
                    self.ds.link(mi, ont("partOf"), si, G_SCRIPT)
                    self.own_conditions(mi, mission, ("trigger",))
                    for req in (mission.get("required_missions") or pdx.Block()).bare():
                        if isinstance(req, str):
                            self.ds.link(mi, ont("requiresMission"), ident("mission", req), G_SCRIPT)
                    conds = s_conds + [(f"mission:{k}", v) for k, v in mission.keyed()
                                       if k == "trigger" and isinstance(v, pdx.Block)]
                    eff = mission.get("effect")
                    if isinstance(eff, pdx.Block):
                        self.walk(mi, eff, ["effect"], [], conds, [0])

    def load_common(self) -> None:
        # names of scripted effects first, so calls can be recognised everywhere
        for path in self.ctx.files("common/scripted_effects"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block):
                    self.scripted_effects.add(key)
        for path in self.ctx.files("common/scripted_effects"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block):
                    si = self.obj(ident("scripted_effect", key), "ScriptedEffect", key, path, humanise(key))
                    self.walk(si, body, [], [], [], [0])
        for path in self.ctx.files("common/on_actions"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block):
                    oi = self.obj(ident("on_action", key), "OnAction", key, path, key)
                    self.walk(oi, body, [], [], [], [0])
        common = self.ctx.game / "common"
        for folder in sorted(p.name for p in common.iterdir() if p.is_dir()):
            if folder in NOT_SCRIPT_FOLDERS or folder in ("scripted_effects", "on_actions", "scripted_triggers"):
                continue
            kind = SPECS[folder][0] if folder in SPECS else MECH_SPECS[folder][0] if folder in MECH_SPECS \
                else FOLDER_KINDS.get(folder, folder)
            for path in self.ctx.files(f"common/{folder}"):
                for key, body in self.ctx.parse(path).keyed():
                    if not isinstance(body, pdx.Block):
                        continue
                    granter = ident(kind, key)
                    counter = [0]
                    before = self._activity()
                    self._walk_effects_only(granter, body, [], counter)
                    if self._activity() != before and folder not in SPECS and folder not in FOLDER_KINDS \
                            and folder not in MECH_SPECS:
                        self.obj(granter, "ScriptObject", key, path, humanise(key))
                        self.ds.add(granter, ont("sourceKind"), kind, G_SCRIPT)

    def _walk_effects_only(self, granter: str, block: pdx.Block, path: list[str], counter: list) -> None:
        """In common/ definitions, only effect blocks run script; find them and walk them."""
        for e in block.entries:
            k, v = e.key, e.value
            if k is None or not isinstance(v, pdx.Block) or is_condition_key(k) or k in AI_KEYS:
                continue
            if k in ("effect", "immediate", "after", "option", "removed_effect", "complete_effect") or k.startswith("on_") \
                    or k.endswith("_effect"):
                conds = [(f"{'/'.join(path) or 'root'}:{ck}", cv) for ck, cv in block.keyed()
                         if is_condition_key(ck) and isinstance(cv, pdx.Block)]
                self.walk(granter, v, path + [k], [], conds, counter)
            else:
                self._walk_effects_only(granter, v, path + [k], counter)

    def run(self) -> dict:
        for path in self.ctx.files("common/scripted_triggers"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block):
                    self.ctx.known["scripted_trigger"].add(key)
        self.load_common()
        self.load_events()
        self.load_decisions()
        self.load_missions()
        self.define_effects()
        return {"scripted_grants": self.n, "event_triggers": self.n_triggers, "value_effects": self.n_values,
                "effects_used": len(self.effects_used), "unresolved_names": len(self.unresolved)}
