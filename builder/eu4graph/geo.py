"""The map: static geography in one graph, and the political state on each
snapshot date (every bookmark date by default) in a graph of its own.

geography           provinces, adjacency, areas/regions, terrain and climate, trade nodes,
                    culture and religion groups, country definitions (tag, colour, flag path)
state-YYYY-MM-DD    owners, controllers, cores, claims, province history values, rulers and heirs,
                    diplomacy and wars, resolved from the history files on that date

The same IRIs appear in several state graphs with different values (FRA's capital,
a province's owner), so query a state graph with GRAPH <…/graph/state-1444-11-11>
rather than the union of all graphs. Things that only exist in a state (a ruler, an
alliance) have IRIs that include the date the history files set them, so the same
alliance seen at two snapshots is one node.""" 

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict

from . import pdx
from .context import TAG_RE, Context, date_of, humanise, iso_date
from .rdf import XSD, Lit, graph, ident, num, ont

G_GEO = graph("geography")


def state_graph(date) -> str:
    return graph("state-" + iso_date(date))


def snapshot_iri(date) -> str:
    return ident("snapshot", iso_date(date))

# history keys that accumulate (add/remove) rather than overwrite
LIST_OPS = {
    "add_core": ("core", True), "remove_core": ("core", False),
    "add_claim": ("claim", True), "remove_claim": ("claim", False),
    "discovered_by": ("discovered_by", True),
    "add_accepted_culture": ("accepted_culture", True), "remove_accepted_culture": ("accepted_culture", False),
    "add_government_reform": ("reform", True), "remove_government_reform": ("reform", False),
}
CULTURE_GROUP_KEYS = {"dynasty_names", "male_names", "female_names", "country", "province", "graphical_culture",
                      "second_graphical_culture"}


def resolve(root: pdx.Block, start) -> tuple[dict, dict, dict]:
    """Resolve a history file to the snapshot date.

    Returns (scalars, lists, blocks): the last scalar value per key; the
    accumulated add/remove lists; and, per block key such as `monarch`, the last
    block and the date it was set (None for undated, top-level blocks).
    """
    scalars: dict = {}
    lists: dict[str, list] = defaultdict(list)
    blocks: dict[str, tuple] = {}
    mods: list[str] = []

    def apply(block: pdx.Block, when):
        for key, value in block.keyed():
            if key in LIST_OPS and not isinstance(value, pdx.Block):
                name, add = LIST_OPS[key]
                if add:
                    if value not in lists[name]:
                        lists[name].append(value)
                elif value in lists[name]:
                    lists[name].remove(value)
            elif key == "add_permanent_province_modifier" and isinstance(value, pdx.Block):
                n = value.get("name")
                if isinstance(n, str):
                    mods.append(n)
            elif isinstance(value, pdx.Block):
                blocks[key] = (value, when)
            else:
                scalars[key] = value

    dated = []
    top = pdx.Block()
    for e in root.entries:
        d = date_of(e.key) if e.key else None
        if d is not None:
            if isinstance(e.value, pdx.Block) and d <= start:
                dated.append((d, e.value))
        else:
            top.entries.append(e)
    apply(top, None)
    dated.sort(key=lambda x: x[0])
    for d, b in dated:
        apply(b, d)
    lists["modifier"] = mods
    return scalars, lists, blocks


class MapExtractor:
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.ds = ctx.ds
        self.provinces: set[int] = set()
        self.water: set[int] = set()
        self.owner: dict[int, str] = {}
        self.adjacent: set[tuple[int, int]] = set()
        self.g = G_GEO
        self.date = ctx.start
        self.history_files: dict[str, object] = {}
        self.tag_files: dict[str, str] = {}

    def ent(self, kind: str, key, cls: str, label: str | None = None) -> str:
        iri = ident(kind, key)
        self.ds.type(iri, ont(cls), self.g)
        self.ds.add(iri, ont("key"), str(key), self.g)
        self.ds.label(iri, label or self.ctx.name(str(key), fallback=humanise(str(key))), self.g)
        self.ctx.known[kind].add(str(key))
        return iri

    def link(self, s, p, o):
        self.ds.link(s, ont(p), o, self.g)

    def add(self, s, p, o):
        self.ds.add(s, ont(p), o, self.g)

    def _count(self, values: dict) -> None:
        """State counts go in the report for the default snapshot only."""
        if self.date == self.ctx.start:
            self.ctx.counts.update(values)

    @staticmethod
    def ids(block) -> list[int]:
        return [int(v) for v in block.bare() if isinstance(v, float)] if isinstance(block, pdx.Block) else []

    # ------------------------------------------------------------------ geography
    def load_provinces(self) -> dict[int, int]:
        colours = {}
        path = self.ctx.game / "map" / "definition.csv"
        for row in csv.reader(io.StringIO(pdx.read_text(path)), delimiter=";"):
            if len(row) < 4 or not row[0].strip().isdigit():
                continue
            try:
                pid, r, g, b = (int(x) for x in row[:4])
            except ValueError:
                continue
            colours[(r << 16) | (g << 8) | b] = pid
            pi = ident("province", pid)
            self.ds.type(pi, ont("Province"), self.g)
            self.add(pi, "provinceId", Lit(pid))
            self.add(pi, "colour", "#%02x%02x%02x" % (r, g, b))
            name = row[4] if len(row) > 4 else ""
            self.ds.label(pi, self.ctx.name(f"PROV{pid}", fallback=name or f"Province {pid}"), self.g)
            self.provinces.add(pid)
        dmap = self.ctx.parse(self.ctx.game / "map" / "default.map")
        lakes = set(self.ids(dmap.get("lakes")))
        self.water = set(self.ids(dmap.get("sea_starts"))) | lakes
        for pid in self.provinces:
            pi = ident("province", pid)
            self.add(pi, "isWater", Lit(pid in self.water))
            if pid in lakes:
                self.add(pi, "isLake", Lit(True))
        return colours

    def load_groups(self) -> None:
        g = self.ctx.game / "map"
        for akey, ab in self.ctx.parse(g / "area.txt").keyed():
            if isinstance(ab, pdx.Block):
                ai = self.ent("area", akey, "Area")
                for pid in self.ids(ab):
                    self.link(ident("province", pid), "inArea", ai)
        for rkey, rb in self.ctx.parse(g / "region.txt").keyed():
            if isinstance(rb, pdx.Block):
                ri = self.ent("region", rkey, "Region")
                areas = rb.get("areas")
                for a in (areas.bare() if isinstance(areas, pdx.Block) else []):
                    if isinstance(a, str):
                        self.link(ident("area", a), "inRegion", ri)
        for skey, sb in self.ctx.parse(g / "superregion.txt").keyed():
            if isinstance(sb, pdx.Block):
                si = self.ent("superregion", skey, "SuperRegion")
                for r in sb.bare():
                    if isinstance(r, str) and r.endswith("_region"):
                        self.link(ident("region", r), "inSuperRegion", si)
        for ckey, cb in self.ctx.parse(g / "continent.txt").keyed():
            if isinstance(cb, pdx.Block):
                ci = self.ent("continent", ckey, "Continent")
                for pid in self.ids(cb):
                    self.link(ident("province", pid), "inContinent", ci)
        for path in self.ctx.files("common/colonial_regions"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block):
                    ci = self.ent("colonial_region", key, "ColonialRegion")
                    for pid in self.ids(body.get("provinces")):
                        self.link(ident("province", pid), "inColonialRegion", ci)

    def load_climate_terrain(self) -> None:
        clim = self.ctx.parse(self.ctx.game / "map" / "climate.txt")
        prop_of = {"tropical": "climate", "arid": "climate", "arctic": "climate",
                   "mild_winter": "winter", "normal_winter": "winter", "severe_winter": "winter",
                   "mild_monsoon": "monsoon", "normal_monsoon": "monsoon", "severe_monsoon": "monsoon"}
        for key, body in clim.keyed():
            if key == "impassable":
                for pid in self.ids(body):
                    self.add(ident("province", pid), "isImpassable", Lit(True))
            elif key in prop_of:
                ci = self.ent("climate", key, "Climate", humanise(key))
                for pid in self.ids(body):
                    self.link(ident("province", pid), prop_of[key], ci)
        terrain = self.ctx.parse(self.ctx.game / "map" / "terrain.txt").get("categories")
        covered = set()
        assigned: dict[int, list] = {}
        if isinstance(terrain, pdx.Block):
            for key, body in terrain.keyed():
                if isinstance(body, pdx.Block):
                    ti = self.ent("terrain", key, "Terrain")
                    for pid in self.ids(body.get("terrain_override")):
                        self.link(ident("province", pid), "terrain", ti)
                        covered.add(pid)
                        assigned.setdefault(pid, []).append(key)
        clashes = {pid: ts for pid, ts in assigned.items() if len(set(ts)) > 1}
        if clashes:
            listing = ", ".join(f"{pid} ({'/'.join(ts)})" for pid, ts in sorted(clashes.items()))
            self.ctx.warn(f"{len(clashes)} provinces are listed under more than one terrain in terrain.txt and "
                          f"keep every terrain listed, since which one the engine uses is not known: {listing}")
        land = self.provinces - self.water
        missing = land - covered
        if missing:
            self.ctx.warn(f"{len(missing)} land provinces have no terrain_override entry and get no terrain: the engine derives theirs from the terrain bitmaps, which this builder does not replicate")

    def load_adjacency(self, colours: dict[int, int]) -> None:
        import numpy as np
        from PIL import Image

        bmp = self.ctx.game / "map" / "provinces.bmp"
        img = np.asarray(Image.open(bmp).convert("RGB"), dtype=np.uint32)
        packed = (img[..., 0] << 16) | (img[..., 1] << 8) | img[..., 2]
        pairs = set()
        for a, b in ((packed[:, :-1], packed[:, 1:]), (packed[:-1, :], packed[1:, :])):
            mask = a != b
            lo = np.minimum(a[mask], b[mask]).astype(np.uint64)
            hi = np.maximum(a[mask], b[mask]).astype(np.uint64)
            pairs |= set(np.unique((lo << 24) | hi).tolist())
        for p in pairs:
            pa, pb = colours.get(p >> 24), colours.get(p & 0xFFFFFF)
            if pa is not None and pb is not None:
                self.adjacent.add((min(pa, pb), max(pa, pb)))
        for a, b in self.adjacent:
            self.link(ident("province", a), "adjacentTo", ident("province", b))
            self.link(ident("province", b), "adjacentTo", ident("province", a))
        text = pdx.read_text(self.ctx.game / "map" / "adjacencies.csv")
        straits = 0
        for row in csv.reader(io.StringIO(text), delimiter=";"):
            if len(row) >= 3 and row[0].strip().lstrip("-").isdigit() and row[1].strip().lstrip("-").isdigit():
                a, b = int(row[0]), int(row[1])
                if a > 0 and b > 0:
                    self.link(ident("province", a), "straitTo", ident("province", b))
                    self.link(ident("province", b), "straitTo", ident("province", a))
                    straits += 1
        self.ctx.counts["adjacent_pairs"] = len(self.adjacent)
        self.ctx.counts["straits"] = straits

    def load_trade(self) -> None:
        for path in self.ctx.files("common/tradenodes"):
            for key, body in self.ctx.parse(path).keyed():
                if not isinstance(body, pdx.Block):
                    continue
                ti = self.ent("trade_node", key, "TradeNode")
                loc = body.get("location")
                if isinstance(loc, float):
                    self.link(ti, "location", ident("province", int(loc)))
                self.add(ti, "isInland", Lit(body.get("inland") is True))
                if body.get("end") is True:
                    self.add(ti, "isEndNode", Lit(True))
                col = body.get("color")
                if isinstance(col, pdx.Block):
                    rgb = [int(v) for v in col.bare() if isinstance(v, float)][:3]
                    if len(rgb) == 3:
                        self.add(ti, "colour", "#%02x%02x%02x" % tuple(rgb))
                for out in body.get_all("outgoing"):
                    if isinstance(out, pdx.Block) and isinstance(out.get("name"), str):
                        self.link(ti, "flowsTo", ident("trade_node", out.get("name")))
                for pid in self.ids(body.get("members")):
                    self.link(ident("province", pid), "inTradeNode", ti)

    # ------------------------------------------------------------------ people
    def load_cultures_religions(self) -> None:
        for path in self.ctx.files("common/cultures"):
            for gkey, gval in self.ctx.parse(path).keyed():
                if not isinstance(gval, pdx.Block):
                    continue
                gi = self.ent("culture_group", gkey, "CultureGroup")
                for ckey, cval in gval.keyed():
                    if isinstance(cval, pdx.Block) and ckey not in CULTURE_GROUP_KEYS:
                        ci = self.ent("culture", ckey, "Culture")
                        self.link(ci, "inCultureGroup", gi)
        for path in self.ctx.files("common/religions"):
            for gkey, gval in self.ctx.parse(path).keyed():
                if not isinstance(gval, pdx.Block):
                    continue
                gi = self.ent("religion_group", gkey, "ReligionGroup")
                for rkey, rval in gval.keyed():
                    if isinstance(rval, pdx.Block) and isinstance(rval.get("icon"), float):
                        ri = self.ent("religion", rkey, "Religion")
                        self.link(ri, "inReligionGroup", gi)
                        col = rval.get("color")
                        if isinstance(col, pdx.Block):
                            rgb = [int(v) for v in col.bare() if isinstance(v, float)][:3]
                            if len(rgb) == 3:
                                self.add(ri, "colour", "#%02x%02x%02x" % tuple(rgb))
        tech = self.ctx.parse(self.ctx.game / "common" / "technology.txt").get("groups")
        if isinstance(tech, pdx.Block):
            for key, body in tech.keyed():
                if isinstance(body, pdx.Block):
                    self.ent("technology_group", key, "TechnologyGroup")
        for path in self.ctx.files("common/governments"):
            for key, body in self.ctx.parse(path).keyed():
                if isinstance(body, pdx.Block) and key != "pre_dharma_mapping":
                    self.ent("government", key, "GovernmentType")

    def _monarch(self, ci: str, role: str, body: pdx.Block, when) -> None:
        mi = f"{ci}/{role}/{iso_date(when) if when else 'initial'}"
        self.ds.type(mi, ont("Monarch"), self.g)
        name = body.get("monarch_name") if role == "heir" and isinstance(body.get("monarch_name"), str) else body.get("name")
        if isinstance(name, str):
            self.ds.label(mi, name, self.g)
        if isinstance(body.get("dynasty"), str):
            self.add(mi, "dynasty", body.get("dynasty"))
        for k in ("adm", "dip", "mil"):
            v = body.get(k)
            if isinstance(v, float):
                self.add(mi, k, Lit(int(v)))
        bd = date_of(body.get("birth_date"))
        if bd:
            self.add(mi, "birthDate", Lit(iso_date(bd), XSD + "date"))
        self.link(ci, role, mi)

    def load_country_defs(self) -> None:
        for path in self.ctx.files("common/country_tags"):
            for tag, rel in self.ctx.parse(path).keyed():
                if not TAG_RE.match(tag) or not isinstance(rel, str):
                    continue
                self.tag_files[tag] = rel.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                ci = self.ent("country", tag, "Country", self.ctx.name(tag, fallback=tag))
                self.add(ci, "tag", tag)
                self.add(ci, "flagPath", f"gfx/flags/{tag}.tga")
                cfile = self.ctx.game / "common" / rel
                if cfile.is_file():
                    colour = self.ctx.parse(cfile).get("color")
                    if isinstance(colour, pdx.Block):
                        rgb = [int(v) for v in colour.bare() if isinstance(v, float)][:3]
                        if len(rgb) == 3:
                            self.add(ci, "colour", "#%02x%02x%02x" % tuple(rgb))
        by_tag: dict[str, list] = defaultdict(list)
        for path in self.ctx.files("history/countries"):
            if TAG_RE.match(path.name[:3]):
                by_tag[path.name[:3]].append(path)
        for tag, paths in sorted(by_tag.items()):
            path = paths[0]
            if len(paths) > 1:
                # pick the file named after the country file that common/country_tags points to
                stem = self.tag_files.get(tag, "")
                match = [p for p in paths if p.stem.split("-", 1)[-1].strip().lower() == stem.lower()]
                path = match[0] if match else paths[0]
                self.ctx.warn(f"{len(paths)} history files for tag {tag}; used {path.name}, ignored "
                              + ", ".join(p.name for p in paths if p != path))
            self.history_files[tag] = path

    def load_countries(self) -> None:
        for tag, path in sorted(self.history_files.items()):
            ci = ident("country", tag)
            sc, lists, blocks = resolve(self.ctx.parse(path), self.date)
            refs = {"government": ("government", "government"), "technology_group": ("technologyGroup", "technology_group"),
                    "primary_culture": ("primaryCulture", "culture"), "religion": ("religion", "religion")}
            for key, (prop, kind) in refs.items():
                v = sc.get(key)
                if isinstance(v, str):
                    self.link(ci, prop, ident(kind, v))
            if isinstance(sc.get("capital"), float):
                self.link(ci, "capital", ident("province", int(sc["capital"])))
            if isinstance(sc.get("government_rank"), float):
                self.add(ci, "governmentRank", Lit(int(sc["government_rank"])))
            if sc.get("elector") is True:
                self.add(ci, "isElector", Lit(True))
            for c in lists["accepted_culture"]:
                self.link(ci, "acceptedCulture", ident("culture", c))
            for r in lists["reform"]:
                self.link(ci, "hasReform", ident("reform", r))
            mon = blocks.get("monarch")
            if mon:
                self._monarch(ci, "ruler", mon[0], mon[1])
            heir = blocks.get("heir")
            # an heir set before the current monarch's accession has since succeeded or died
            if heir and (not mon or mon[1] is None or (heir[1] and heir[1] > mon[1])):
                self._monarch(ci, "heir", heir[0], heir[1])

    def load_province_history(self) -> None:
        building_names = set(self.ctx.known["building"])
        for path in self.ctx.files("history/provinces"):
            m = re.match(r"^\s*(\d+)", path.name)
            if not m:
                continue
            pid = int(m.group(1))
            pi = ident("province", pid)
            sc, lists, _ = resolve(self.ctx.parse(path), self.date)
            for key, prop in (("owner", "owner"), ("controller", "controller")):
                v = sc.get(key)
                if isinstance(v, str) and TAG_RE.match(v):
                    self.link(pi, prop, ident("country", v))
                    if key == "owner":
                        self.owner[pid] = v
            for c in lists["core"]:
                if isinstance(c, str) and TAG_RE.match(c):
                    self.link(pi, "core", ident("country", c))
            for c in lists["claim"]:
                if isinstance(c, str) and TAG_RE.match(c):
                    self.link(pi, "claim", ident("country", c))
            for tg in lists["discovered_by"]:
                if isinstance(tg, str):  # a technology group, or occasionally a country tag
                    self.link(pi, "discoveredBy", ident("country" if TAG_RE.match(tg) else "technology_group", tg))
            for name in lists["modifier"]:
                self.link(pi, "hasModifier", ident("event_modifier", name))
            for key, prop, kind in (("culture", "culture", "culture"), ("religion", "religion", "religion"),
                                    ("trade_goods", "tradeGood", "trade_good")):
                v = sc.get(key)
                if isinstance(v, str):
                    self.link(pi, prop, ident(kind, v))
            for key, prop in (("base_tax", "baseTax"), ("base_production", "baseProduction"),
                              ("base_manpower", "baseManpower"), ("center_of_trade", "centreOfTrade"),
                              ("native_size", "nativeSize")):
                v = sc.get(key)
                if isinstance(v, float):
                    self.add(pi, prop, Lit(int(v)))
            for key, prop in (("native_ferocity", "nativeFerocity"), ("native_hostileness", "nativeHostileness")):
                if isinstance(sc.get(key), float):
                    self.add(pi, prop, num(sc[key]))
            for key, prop in (("hre", "isHreMember"), ("is_city", "isCity")):
                if isinstance(sc.get(key), bool):
                    self.add(pi, prop, Lit(sc[key]))
            if isinstance(sc.get("capital"), str):
                self.add(pi, "cityName", sc["capital"])
            for key, value in sc.items():
                if key in building_names and value is True:
                    self.link(pi, "hasBuilding", ident("building", key))
        for tag in set(self.owner.values()):
            self.add(ident("country", tag), "existsAtSnapshot", Lit(True))

    # ------------------------------------------------------------------ diplomacy
    def load_diplomacy(self) -> None:
        start = self.date
        kinds = {"vassal": "vassal", "march": "march", "union": "personal_union"}
        n = defaultdict(int)
        latest: dict[str, tuple] = {}
        for path in self.ctx.files("history/diplomacy"):
            root = self.ctx.parse(path)
            for key, body in root.keyed():
                d = date_of(key)
                if d is not None and isinstance(body, pdx.Block):
                    if d > start:
                        continue
                    for k, v in body.keyed():  # e.g. 1437.12.9 = { emperor = HAB }
                        if k in ("emperor", "celestial_emperor") and isinstance(v, str):
                            if k not in latest or d >= latest[k][0]:
                                latest[k] = (d, v)
                    continue
                if not isinstance(body, pdx.Block):
                    continue
                s, e = date_of(body.get("start_date")), date_of(body.get("end_date"))
                if not s or s > start or (e and e <= start):
                    continue
                first, second = body.get("first"), body.get("second")
                if not (isinstance(first, str) and isinstance(second, str)):
                    continue
                a, b = ident("country", first), ident("country", second)
                n[key] += 1
                if key in kinds or key == "dependency":
                    stype = body.get("subject_type") if key == "dependency" else kinds[key]
                    ri = ident("subject_relation", f"{first}-{second}", iso_date(s))
                    self.ds.type(ri, ont("SubjectRelation"), self.g)
                    self.link(ri, "overlord", a)
                    self.link(ri, "subject", b)
                    if isinstance(stype, str):
                        self.link(ri, "subjectType", ident("subject_type", stype))
                    self.add(ri, "startDate", Lit(iso_date(s), XSD + "date"))
                    self.link(a, "overlordOf", b)
                elif key in ("alliance", "royal_marriage"):
                    cls, short = ("Alliance", "alliedWith") if key == "alliance" else ("RoyalMarriage", "royalMarriageWith")
                    ri = ident(key, f"{first}-{second}", iso_date(s))
                    self.ds.type(ri, ont(cls), self.g)
                    self.link(ri, "party", a)
                    self.link(ri, "party", b)
                    self.add(ri, "startDate", Lit(iso_date(s), XSD + "date"))
                    self.link(a, short, b)
                    self.link(b, short, a)
                elif key == "guarantee":
                    ri = ident("guarantee", f"{first}-{second}", iso_date(s))
                    self.ds.type(ri, ont("Guarantee"), self.g)
                    self.link(ri, "guarantor", a)
                    self.link(ri, "guaranteed", b)
        for k, prop in (("emperor", "isHreEmperor"), ("celestial_emperor", "isCelestialEmperor")):
            if k in latest:
                self.add(ident("country", latest[k][1]), prop, Lit(True))
        self._count({f"diplomacy_{k}": v for k, v in n.items()})

    def load_wars(self) -> None:
        start = self.date
        active = 0
        for path in self.ctx.files("history/wars"):
            root = self.ctx.parse(path)
            name = root.get("name")
            attackers: list[str] = []
            defenders: list[str] = []
            leader_a = leader_d = None
            first_date = None
            dated = sorted(((date_of(k), v) for k, v in root.keyed() if date_of(k) and isinstance(v, pdx.Block)), key=lambda x: x[0])
            for d, block in dated:
                if d > start:
                    break
                first_date = first_date or d
                for k, v in block.keyed():
                    if not isinstance(v, str):
                        continue
                    if k == "add_attacker" and v not in attackers:
                        attackers.append(v)
                        leader_a = leader_a or v
                    elif k == "add_defender" and v not in defenders:
                        defenders.append(v)
                        leader_d = leader_d or v
                    elif k == "rem_attacker" and v in attackers:
                        attackers.remove(v)
                    elif k == "rem_defender" and v in defenders:
                        defenders.remove(v)
            if attackers and defenders:
                wi = ident("war", path.stem)
                self.ds.type(wi, ont("War"), self.g)
                self.ds.label(wi, name if isinstance(name, str) else humanise(path.stem), self.g)
                self.add(wi, "definedIn", self.ctx.rel(path))
                self.add(wi, "startDate", Lit(iso_date(first_date), XSD + "date"))
                for t in attackers:
                    self.link(wi, "attacker", ident("country", t))
                for t in defenders:
                    self.link(wi, "defender", ident("country", t))
                for t in (leader_a, leader_d):
                    if t:
                        self.link(wi, "warLeader", ident("country", t))
                active += 1
        self._count({"wars_active": active})

    def borders(self) -> None:
        pairs = set()
        for a, b in self.adjacent:
            oa, ob = self.owner.get(a), self.owner.get(b)
            if oa and ob and oa != ob and a not in self.water and b not in self.water:
                pairs.add(tuple(sorted((oa, ob))))
        for a, b in pairs:
            self.link(ident("country", a), "bordersCountry", ident("country", b))
            self.link(ident("country", b), "bordersCountry", ident("country", a))
        self._count({"country_borders": len(pairs)})

    def run_geography(self) -> None:
        """Static geography; run first so conditions can recognise region names."""
        self.g = G_GEO
        colours = self.load_provinces()
        self.load_groups()
        self.load_climate_terrain()
        self.load_trade()
        self.load_cultures_religions()
        self.load_country_defs()
        self.load_names()
        self.load_positions()
        self.load_adjacency(colours)
        self.ctx.counts["provinces"] = len(self.provinces)

    def load_names(self) -> None:
        """Cultural province names (common/province_names); run after cultures are known."""
        self.g = G_GEO
        n = 0
        for path in self.ctx.files("common/province_names"):
            who = path.stem
            kind = ("country" if TAG_RE.match(who) else "culture_group" if who in self.ctx.known["culture_group"]
                    else "culture" if who in self.ctx.known["culture"] else None)
            if kind is None:
                self.ctx.warn(f"province names file {path.name} names no known culture, culture group, or tag")
                continue
            target = ident(kind, who)
            for key, value in self.ctx.parse(path).keyed():
                if not key.isdigit() or not isinstance(value, str):
                    continue
                ni = ident("province_name", key, who)
                self.ds.type(ni, ont("ProvinceName"), self.g)
                self.ds.label(ni, value, self.g)
                self.link(ni, "nameFor", target)
                self.link(ident("province", int(key)), "culturalName", ni)
                n += 1
        self.ctx.counts["cultural_province_names"] = n

    def load_positions(self) -> None:
        """City positions from map/positions.txt: the first pair of each position block."""
        path = self.ctx.game / "map" / "positions.txt"
        if not path.is_file():
            self.ctx.warn("map/positions.txt missing: provinces have no map coordinates")
            return
        n = 0
        for key, body in self.ctx.parse(path).keyed():
            if not key.isdigit() or not isinstance(body, pdx.Block):
                continue
            pos = body.get("position")
            xs = [v for v in pos.bare() if isinstance(v, float)] if isinstance(pos, pdx.Block) else []
            if len(xs) >= 2 and int(key) in self.provinces:
                pi = ident("province", int(key))
                self.add(pi, "mapX", num(round(xs[0], 3)))
                self.add(pi, "mapY", num(round(xs[1], 3)))
                n += 1
        self.ctx.counts["province_positions"] = n

    def run_state(self, date, bookmarks: list[str] = ()) -> dict:
        """The political state on one date; run after modifiers so building names are known."""
        self.date = date
        self.g = state_graph(date)
        self.owner = {}
        si = snapshot_iri(date)
        self.ds.type(si, ont("Snapshot"), self.g)
        self.ds.label(si, f"Political state on {iso_date(date)}", self.g)
        self.add(si, "snapshotDate", Lit(iso_date(date), XSD + "date"))
        for b in bookmarks:
            self.link(si, "bookmark", b)
        before = len(self.ds.graphs.get(self.g, ()))
        self.load_countries()
        self.load_province_history()
        self.load_diplomacy()
        self.load_wars()
        self.borders()
        self.g = G_GEO
        return {"owned_provinces": len(self.owner), "countries": len(set(self.owner.values())),
                "triples": len(self.ds.graphs.get(state_graph(date), ())) - before}
