"""How values combine: wiki formulas and a hand-curated layer of derived values.

Two layers, both in formulas.ttl:

1. ont:WikiFormula: every formula on the wiki's mechanics pages, taken verbatim
   from the page source (LaTeX in <math> tags), with page, section, revision,
   and the game version the section says it was checked against. This is
   CC BY-SA wiki content.

2. ont:DerivedValue: a hand-curated list of the values the engine computes
   (provincial tax income, maximum manpower, coring cost, land casualties, ...).
   Each has a plain-text formula, a link to the wiki formula it comes from, and
   ont:dependsOn edges to the modifier keys, defines, province or country
   properties, and other derived values it uses. Modifier keys are only linked
   where the wiki's own description of the key matches the formula's term.
   Everything here is only as current as the wiki page it cites.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from .context import Context
from .rdf import ONT, RDFS, Lit, graph, ident, ont

G_FORM = graph("formulas")
WIKI = "https://eu4.paradoxwikis.com/"

MECHANICS_TITLES = [  # the pages saved for wiki-mechanics.json (redirects resolve to the real page)
    "Absolutism", "Advisors", "Aggressive_expansion", "Army_tradition", "Attrition", "Autonomy", "Colonization",
    "Coring", "Corruption", "Development", "Discipline", "Estates", "Force_limit", "Governing_capacity",
    "Idea_groups", "Inflation", "Institutions", "Land_units", "Legitimacy", "Manpower", "Mercenaries",
    "Monarch_power", "Morale", "Naval_warfare", "Navy_tradition", "Prestige", "Production", "Ruler", "Sailors",
    "Siege", "Stability", "Tax", "Technology", "Trade_power", "Trust", "Unrest", "War_exhaustion", "War_score",
]
API = ("https://eu4.paradoxwikis.com/api.php?action=query&prop=revisions&redirects=1&titles="
       + "|".join(MECHANICS_TITLES) + "&rvprop=ids|timestamp|content&rvslots=main&format=json")


@dataclass
class Value:
    key: str
    label: str
    scope: str
    text: str  # plain-text formula or description, written for this dataset
    page: str | None = None  # wiki page title holding the formula
    section: str | None = None
    latex: str | None = None  # a substring identifying the formula on that page
    modifiers: list[str] = field(default_factory=list)
    defines: list[str] = field(default_factory=list)
    values: list[str] = field(default_factory=list)
    properties: list[str] = field(default_factory=list)


VALUES = [
    # ------------------------------------------------------------ economy
    Value("local_autonomy", "Local autonomy", "province",
          "Percentage from 0 to 100 that scales down what a province contributes (tax, production, manpower, "
          "sailors, force limit). Pushed up or down by the listed modifiers; a capital can never exceed the cap define.",
          page="Local autonomy", modifiers=["local_autonomy", "global_autonomy", "min_autonomy", "min_local_autonomy",
                                            "min_autonomy_in_territories", "autonomy_change_time"],
          defines=["NEconomy.CAPITAL_MAX_AUTONOMY"]),
    Value("provincial_tax_income", "Provincial tax income", "province",
          "monthly = (base tax + local yearly tax income) / 12 x tax efficiency x (1 - local autonomy); "
          "tax efficiency = 100% + local and national tax modifiers (additive).",
          page="Tax", section="Provincial tax income", latex="provincial tax income",
          modifiers=["tax_income", "local_tax_modifier", "global_tax_modifier"],
          values=["local_autonomy"], properties=["baseTax"]),
    Value("national_tax_income", "National tax income", "country",
          "Flat yearly tax income not tied to any province, added after tax efficiency (so national tax modifiers do not scale it).",
          page="Tax", modifiers=["global_tax_income"]),
    Value("taxation", "Taxation (total tax income)", "country",
          "Taxation = sum of provincial tax income + national tax income.",
          page="Tax", latex="Taxation", values=["provincial_tax_income", "national_tax_income"]),
    Value("goods_produced", "Goods produced", "province",
          "goods = (base production x 0.2 + flat goods produced modifiers) x (100% + goods produced modifiers).",
          page="Production", section="Formula", latex="Goods produced} = \\left((",
          modifiers=["trade_goods_size", "global_trade_goods_size", "trade_goods_size_modifier",
                     "global_trade_goods_size_modifier"], properties=["baseProduction"]),
    Value("province_trade_value", "Province trade value", "province",
          "yearly trade value = (market price x (100% + event price modifiers) x goods produced + flat trade value modifiers) "
          "x (100% + relative trade value modifiers).",
          page="Production", section="Formula", latex="Yearly Trade value",
          values=["goods_produced"], properties=["basePrice", "tradeGood"]),
    Value("production_income", "Production income", "province",
          "monthly = (100% + local and national production efficiency) x (100% - local autonomy) x yearly trade value / 12.",
          page="Production", section="Formula", latex="Monthly Production income",
          modifiers=["production_efficiency", "local_production_efficiency"],
          values=["province_trade_value", "local_autonomy"]),
    Value("trade_collected_value", "Trade value collected in a node", "trade node",
          "collected = value remaining in the node x (country's trade power in the node / total effective trade power of collecting countries).",
          page="Trade", section="Collecting trade", latex="Collected value",
          modifiers=["global_trade_power", "global_prov_trade_power_modifier", "province_trade_power_modifier",
                     "province_trade_power_value", "global_own_trade_power", "global_foreign_trade_power",
                     "global_ship_trade_power", "ship_trade_power", "placed_merchant_power"]),
    Value("trade_income", "Trade income (earned value)", "trade node",
          "earned = collected value x [max(1 + trade efficiency modifiers excluding merchant, 1%) + 10% if a merchant is present].",
          page="Trade", section="Collecting trade", latex="Earned value} = ",
          modifiers=["trade_efficiency"], values=["trade_collected_value"]),
    Value("trade_steered_value", "Trade value steered downstream", "trade node",
          "outgoing value is split between downstream nodes in proportion to the modified trade power of countries steering to each.",
          page="Trade", section="Steering trade", latex="Steered trade value} = \\text{Outgoing",
          values=["trade_collected_value"]),
    Value("governing_capacity", "Governing capacity", "country",
          "governing capacity = (base value + flat modifiers) x percentage modifiers.",
          page="States and territories", section="Changing governing capacity", latex="governing capacity",
          modifiers=["governing_capacity", "governing_capacity_modifier"]),
    Value("advisor_hiring_cost", "Advisor hiring cost", "country",
          "hiring cost = (22 - age / 5) x monthly salary; salary scales with skill and is modified by advisor cost modifiers.",
          page="Advisor", section="Hiring cost", latex="Hiring cost} =",
          modifiers=["advisor_cost", "adm_advisor_cost", "dip_advisor_cost", "mil_advisor_cost"],
          defines=["NEconomy.ADVISOR_COST"]),
    Value("colonial_maintenance", "Colonial maintenance", "country",
          "per colony, per month = 2 + total development x 0.02 (24 + development / 4 per year).",
          page="Economy", section="Colonial maintenance", latex="cost per month",
          defines=["NEconomy.COLONIAL_MAINTENANCE_FACTOR"]),
    # ------------------------------------------------------------ manpower and force limits
    Value("province_manpower", "Province manpower", "province",
          "(base + local manpower increase) x (1 + local manpower modifier + national manpower modifier) x (1 - local autonomy); "
          "each level of base manpower gives 250 men.",
          page="Manpower", section="Formula", latex="province manpower",
          modifiers=["local_manpower", "local_manpower_modifier", "global_manpower_modifier"],
          values=["local_autonomy"], properties=["baseManpower"]),
    Value("maximum_manpower", "Maximum manpower", "country",
          "maximum manpower = national manpower increase x (1 + national manpower modifier) + sum of province manpower; "
          "every country also gets a base of 10,000 men.",
          page="Manpower", section="Maximum", latex="maximum manpower",
          modifiers=["global_manpower", "global_manpower_modifier"], values=["province_manpower"]),
    Value("manpower_recovery", "Monthly manpower recovery", "country",
          "maximum manpower x (1 + manpower recovery speed) / 120, so a full pool refills in 10 years.",
          page="Manpower", section="Formula", latex="monthly manpower recovery",
          modifiers=["manpower_recovery_speed"], values=["maximum_manpower"]),
    Value("province_sailors", "Province sailors", "province",
          "(base + sailor increase) x sailors efficiency x (1 - local autonomy).",
          page="Sailors", section="Province sailors", latex="province sailors",
          modifiers=["local_sailors", "local_sailors_modifier", "global_sailors_modifier"], values=["local_autonomy"]),
    Value("maximum_sailors", "Maximum sailors", "country",
          "maximum sailors = national sailor increase + sum of province sailors.",
          page="Sailors", section="Maximum", latex="maximum sailors",
          modifiers=["global_sailors"], values=["province_sailors"]),
    Value("sailor_recovery", "Monthly sailor recovery", "country",
          "sum of province sailors x (1 + sailor recovery speed) / 120.",
          page="Sailors", section="Sailors recovery", latex="monthly sailor recovery",
          modifiers=["sailors_recovery_speed"], values=["province_sailors"]),
    Value("land_force_limit", "Land force limit", "country",
          "6 base, +0.1 per development (reduced by 1% per 1% local autonomy), contributions from subjects and other sources, "
          "then flat and percentage force limit modifiers.",
          page="Force limit", modifiers=["land_forcelimit", "land_forcelimit_modifier", "vassal_forcelimit_bonus"],
          values=["local_autonomy"], properties=["baseTax", "baseProduction", "baseManpower"]),
    Value("naval_force_limit", "Naval force limit", "country",
          "12 base, +0.1 per development of coastal provinces (reduced by local autonomy), contributions from subjects, "
          "then flat and percentage naval force limit modifiers.",
          page="Force limit", modifiers=["naval_forcelimit", "naval_forcelimit_modifier", "vassal_naval_forcelimit_bonus"],
          values=["local_autonomy"]),
    Value("maintenance_over_force_limit", "Maintenance increase over the force limit", "country",
          "multiplier = (force limit + units over the force limit x 2) / force limit: units above the limit cost double.",
          page="Force limit", section="Effect on maintenance", latex="Maintenance increase",
          defines=["NCountry.LAND_FORCELIMIT_EXTRA_COST_FACTOR", "NCountry.NAVAL_FORCELIMIT_EXTRA_COST_FACTOR"],
          values=["land_force_limit", "naval_force_limit"]),
    Value("army_maintenance", "Total army maintenance", "country",
          "average base maintenance x maintenance increase x number of units, then land maintenance modifiers.",
          page="Force limit", section="Total maintenance cost", latex="Maintenance increase} \\cdot",
          modifiers=["land_maintenance_modifier"], defines=["NEconomy.LAND_MAINTENANCE_FACTOR"],
          values=["maintenance_over_force_limit"]),
    # ------------------------------------------------------------ administration
    Value("coring_cost", "Coring cost", "province",
          "min(province development, 30) x (1 - core-creation cost reductions) x (1 - administrative efficiency), x 0.5 in territories.",
          page="Core", section="Modifiers", latex="Coring cost",
          modifiers=["core_creation", "local_core_creation", "administrative_efficiency"],
          properties=["baseTax", "baseProduction", "baseManpower"]),
    Value("development_cost", "Development cost", "province",
          "50 x (1 + development cost modifier + local development cost modifier) x max(0.1, 1 + development cost + local development cost).",
          page="Development", section="Development formula", latex="final cost",
          modifiers=["development_cost", "local_development_cost", "development_cost_modifier",
                     "local_development_cost_modifier"]),
    Value("technology_cost", "Technology cost", "country",
          "max(30, base cost x (100% + general technology cost modifiers + institution penalty)).",
          page="Technology", section="Cost", latex="technology cost",
          modifiers=["technology_cost", "adm_tech_cost_modifier", "dip_tech_cost_modifier", "mil_tech_cost_modifier"]),
    Value("aggressive_expansion", "Aggressive expansion", "country",
          "base = development x peace term modifier x (100% + AE impact) x (100% - administrative efficiency) x CB modifier x non-co-belligerent modifier; "
          "then scaled by religion, culture, HRE, and distance factors per observing country.",
          page="Relations", section="Causes", latex="base aggressive expansion",
          modifiers=["ae_impact", "administrative_efficiency"], properties=["baseTax", "baseProduction", "baseManpower"]),
    Value("lagging_tech_corruption", "Corruption from technology gaps", "country",
          "yearly = ((highest tech level - lowest tech level) - 2) x 0.1.",
          page="Corruption", section="Increased by", latex="tech_\\mathrm{highest}",
          modifiers=["yearly_corruption"], defines=["NCountry.LAGGINGTECH_CORRUPTION", "NCountry.LAGGINGTECH_CORRUPTION_MAX"]),
    # ------------------------------------------------------------ land combat
    Value("land_base_casualties", "Base casualties (land combat)", "battle",
          "15 + 5 x (dice roll + dice roll bonus + max(0, leader pips - enemy leader pips) + offensive unit pips - defensive unit pips - terrain penalty).",
          page="Land warfare", section="Base casualties", latex="BaseCasualties} =",
          defines=["NMilitary.COMBAT_DICE_SIDE"]),
    Value("land_casualty_multiplier", "Casualty multipliers (land combat)", "battle",
          "strength / 1000 x tech modifier / enemy military tactics x (1 + combat ability) x (1 + discipline) x (1 + battle length / 100).",
          page="Land warfare", section="Casualties multiplier", latex="Multipliers} =",
          modifiers=["discipline", "military_tactics"]),
    Value("land_strength_casualties", "Strength casualties (land combat)", "battle",
          "base casualties x multipliers x (1 + fire/shock damage) x (1 + enemy's fire/shock damage received).",
          page="Land warfare", section="Strength casualties", latex="Casualties} = \\text{BaseCasualties}",
          modifiers=["fire_damage", "shock_damage", "fire_damage_received", "shock_damage_received"],
          values=["land_base_casualties", "land_casualty_multiplier"]),
    Value("land_morale_casualties", "Morale casualties (land combat)", "battle",
          "base casualties x multipliers x (1 + damage modifier) x (1 + damage received) x max morale / 540 + passive morale damage.",
          page="Land warfare", section="Morale casualties (i.e. Morale damage)", latex="MaxMorale",
          modifiers=["morale_damage", "morale_damage_received", "land_morale"],
          defines=["NMilitary.BATTLE_DAILY_MORALE_DAMAGE"],
          values=["land_base_casualties", "land_casualty_multiplier"]),
    # ------------------------------------------------------------ naval combat
    Value("naval_hull_damage", "Hull damage (naval combat)", "battle",
          "0.03 x base hull damage x ship strength x cannons / target hull x (1 + 0.05 x artillery fire modifier) "
          "x (1 + ship combat ability + admiral combat ability) / (1 + target ship durability).",
          page="Naval warfare", section="Hull damage", latex="Final Damage",
          modifiers=["ship_durability", "naval_morale"]),
    # ------------------------------------------------------------ rebels
    Value("rebel_regiments", "Rebel army size", "province",
          "round[(5 + 0.1 x total development) x (1 + 0.03 x technology level) x rebellion size].",
          page="Rebellion", section="Rebel spawn strength", latex="number of regiments",
          properties=["baseTax", "baseProduction", "baseManpower"]),
]


def _sections(text: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group(2).strip()) for m in re.finditer(r"^(=+)\s*([^=\n]+?)\s*\1\s*$", text, re.M)]


def _version_before(text: str, pos: int) -> str | None:
    found = None
    for m in re.finditer(r"\{\{\s*[Vv]ersion\s*\|\s*([0-9.]+)", text):
        if m.start() < pos:
            found = m.group(1)
        else:
            break
    return found


class FormulaExtractor:
    def __init__(self, ctx: Context, wiki_file: Path | None) -> None:
        self.ctx = ctx
        self.wiki_file = wiki_file
        self.formulas: dict[tuple[str, str], list[tuple[str, str]]] = {}  # (page, section) -> [(latex, iri)]
        self.page_rev: dict[str, tuple[int, str]] = {}

    def load_wiki(self) -> int:
        if not self.wiki_file or not self.wiki_file.is_file():
            self.ctx.warn("no wiki mechanics file: formulas.ttl has derived values but no wiki formulas; "
                          "save the API response as wiki-mechanics.json (see README)")
            return 0
        raw = self.wiki_file.read_bytes().decode("utf-8", errors="replace").lstrip("﻿").lstrip()
        if raw.startswith("<"):
            self.ctx.warn(f"{self.wiki_file} is an HTML page (probably the wiki's bot check), not the API's JSON")
            return 0
        data = json.loads(raw)
        ds, g = self.ctx.ds, G_FORM
        n = 0
        for page in data.get("query", {}).get("pages", {}).values():
            if "missing" in page or not page.get("revisions"):
                continue
            title = page["title"]
            rev = page["revisions"][0]
            text = rev.get("slots", {}).get("main", rev).get("*") or rev.get("slots", {}).get("main", {}).get("content", "")
            self.page_rev[title] = (rev.get("revid"), rev.get("timestamp"))
            secs = _sections(text)
            for i, m in enumerate(re.finditer(r"<math>(.*?)</math>", text, re.S)):
                latex = " ".join(m.group(1).split())
                if "=" not in latex and len(latex) < 30:
                    continue  # a variable name or a bare number shown inline
                section = ""
                for pos, name in secs:
                    if pos < m.start():
                        section = name
                section = re.sub(r"\{\{[^}]*\}\}\s*", "", section).strip()
                if section.lower().startswith("example"):
                    continue  # worked examples with numbers filled in
                fi = ident("wiki_formula", title.replace(" ", "_"), i)
                ds.type(fi, ont("WikiFormula"), g)
                ds.add(fi, ont("latex"), latex, g)
                ds.add(fi, ont("wikiPage"), title, g)
                if section:
                    ds.add(fi, ont("wikiSection"), section, g)
                ver = _version_before(text, m.start())
                if ver:
                    ds.add(fi, ont("checkedForVersion"), ver, g)
                url = f"{WIKI}index.php?oldid={rev.get('revid')}" + (f"#{quote(section.replace(' ', '_'))}" if section else "")
                ds.add(fi, ont("source"), Lit(url, "http://www.w3.org/2001/XMLSchema#anyURI"), g)
                self.formulas.setdefault((title, section), []).append((latex, fi))
                n += 1
        self.ctx.counts["wiki_formulas"] = n
        return n

    def _find(self, v: Value) -> str | None:
        if not v.latex:
            return None
        for (title, section), items in self.formulas.items():
            if title != v.page or (v.section is not None and section != v.section):
                continue
            for latex, iri in items:
                if v.latex in latex:
                    return iri
        return None

    def write_values(self) -> None:
        ds, g = self.ctx.ds, G_FORM
        prop_ok = {"baseTax", "baseProduction", "baseManpower", "basePrice", "tradeGood"}
        for v in VALUES:
            vi = ident("value", v.key)
            ds.type(vi, ont("DerivedValue"), g)
            ds.add(vi, ont("key"), v.key, g)
            ds.label(vi, v.label, g)
            ds.add(vi, ont("valueScope"), v.scope, g)
            ds.add(vi, ont("formulaText"), v.text, g)
            ds.add(vi, ont("curation"), "hand-curated from the EU4 wiki; only as current as the cited page", g)
            if v.page:
                rev = self.page_rev.get(v.page)
                url = f"{WIKI}index.php?oldid={rev[0]}" if rev else f"{WIKI}{v.page.replace(' ', '_')}"
                if v.section:
                    url += "#" + quote(v.section.replace(" ", "_"))
                ds.add(vi, ont("source"), Lit(url, "http://www.w3.org/2001/XMLSchema#anyURI"), g)
            fi = self._find(v)
            if fi:
                ds.link(vi, ont("formula"), fi, g)
            elif v.latex and self.formulas:
                self.ctx.warn(f"derived value {v.key}: no formula on wiki page '{v.page}' section '{v.section}' matched")
            for m in v.modifiers:
                if m not in self.ctx.known["modifier_key"]:
                    self.ctx.warn(f"derived value {v.key}: modifier key {m} is not in the catalogue")
                ds.link(vi, ont("dependsOn"), ident("modifier", m), g)
            for d in v.defines:
                if d not in self.ctx.known["define"]:
                    self.ctx.warn(f"derived value {v.key}: define {d} does not exist")
                ds.link(vi, ont("dependsOn"), ident("define", d), g)
            for other in v.values:
                ds.link(vi, ont("dependsOn"), ident("value", other), g)
            for p in v.properties:
                assert p in prop_ok, p
                ds.link(vi, ont("dependsOn"), ONT + p, g)
        self.ctx.counts["derived_values"] = len(VALUES)
