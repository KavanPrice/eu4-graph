"""Build the EU4 RDF dataset.

Outputs (in --out):
  ontology.ttl         classes and properties
  shapes.ttl           SHACL shapes for validation
  modifiers.ttl        modifier key catalogue and every definition that grants modifiers
  scripted-grants.ttl  events, decisions, missions, ... that apply named modifiers
  geography.ttl        provinces, adjacency, regions, terrain, trade nodes, culture/religion groups, country definitions
  state-YYYY-MM-DD.ttl the political state on each snapshot date (every bookmark date by default)
  defines.ttl          game constants from common/defines.lua and difficulty overrides
  condition-trees.ttl  the full logic of every condition (and/or/not, scopes, trigger calls)
  mechanics.ttl        units, casus belli, war goals, peace treaties, rebels, diplomatic actions, ... (raw fields)
  text.ttl             descriptions from English localisation (the most copyright-exposed file)
  formulas.ttl         wiki formulas (CC BY-SA) and curated derived values with what they depend on
  dataset.ttl          provenance for the files above
  eu4.nq.gz            (with --nquads) everything above as gzipped N-Quads, one named graph per file:
                       the file to load into a SPARQL server (oxigraph load --file eu4.nq.gz)
  search.json          every labelled entity, for the explorer's search box
  neo4j/*.csv          (with --neo4j) nodes and relationships for neo4j-admin database import
  stats.json, build-report.md
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import neo4j_export, schema, search_index, text, wiki
from .context import Context, iso_date, parse_date
from .geo import G_GEO, MapExtractor, state_graph
from .conditions import G_TREES
from .defines import G_DEFINES, DefinesExtractor
from .derived import G_FORM, FormulaExtractor
from .mechanics import G_MECH, MechanicsExtractor
from .modifiers import G_MOD, ModifierExtractor
from .rdf import DCT, PROV, VOID, XSD, Lit, graph, ont
from .scripted import G_SCRIPT, ScriptedGrantExtractor

BUILDER_VERSION = "0.3.0"
G_META = graph("dataset")
DATASET = "https://eu4graph.local/dataset/"

FILES = [
    ("ontology.ttl", schema.G_ONT, "EU4 graph ontology"),
    ("shapes.ttl", schema.G_SHAPES, "SHACL shapes"),
    ("modifiers.ttl", G_MOD, "Modifier keys and modifier sources"),
    ("scripted-grants.ttl", G_SCRIPT, "Scripted modifier grants"),
    ("geography.ttl", G_GEO, "Geography and country definitions"),
    ("defines.ttl", G_DEFINES, "Game constants from defines.lua"),
    ("condition-trees.ttl", G_TREES, "Full logic trees of every condition"),
    ("mechanics.ttl", G_MECH, "Units, casus belli, peace treaties, diplomatic actions and other mechanics definitions"),
    ("formulas.ttl", G_FORM, "Wiki formulas and curated derived values"),
    ("text.ttl", text.G_TEXT, "Descriptions from English localisation"),
]


def provenance(ctx: Context, page, built_at: str, form=None) -> None:
    ds, g = ctx.ds, G_META
    act = DATASET + "build/" + built_at.replace(":", "").replace("-", "")
    ds.type(act, PROV + "Activity", g)
    ds.add(act, PROV + "endedAtTime", Lit(built_at, XSD + "dateTime"), g)
    ds.add(act, ont("builderVersion"), BUILDER_VERSION, g)
    game = DATASET + "source/eu4-" + ctx.version()
    ds.type(game, PROV + "Entity", g)
    ds.label(game, f"Europa Universalis IV game files {ctx.version()}", g)
    ds.add(game, ont("gameVersion"), ctx.version(), g)
    ds.link(act, PROV + "used", game, g)
    if page is not None:
        src = f"https://eu4.paradoxwikis.com/index.php?oldid={page.revid}" if page.revid else wiki.PAGE_URL
        ds.type(src, PROV + "Entity", g)
        ds.label(src, f"EU4 wiki, Modifier list (revision {page.revid}, {page.timestamp})", g)
        ds.add(src, DCT + "rights", "Wiki content is licensed CC BY-SA; see the wiki's licence notice.", g)
        ds.link(act, PROV + "used", src, g)
    for fname, gname, title in FILES:
        d = DATASET + fname.rsplit(".", 1)[0]
        ds.type(d, VOID + "Dataset", g)
        ds.type(d, ont("Dataset"), g)
        ds.add(d, DCT + "title", Lit(title, lang="en"), g)
        ds.link(d, PROV + "wasGeneratedBy", act, g)
        ds.link(d, PROV + "wasDerivedFrom", game, g)
        if fname == "formulas.ttl" and form.page_rev:
            ds.add(d, DCT + "rights", "Wiki formulas are CC BY-SA; see the EU4 wiki's licence notice.", g)
        if page is not None and fname == "modifiers.ttl":
            ds.link(d, PROV + "wasDerivedFrom", src, g)
        ds.add(d, VOID + "triples", Lit(len(ctx.ds.graphs.get(gname, ()))), g)
        ds.add(d, ont("gameVersion"), ctx.version(), g)
        ds.add(d, ont("builderVersion"), BUILDER_VERSION, g)
        if fname.startswith("state-"):
            ds.add(d, ont("snapshotDate"), Lit(fname[6:16], XSD + "date"), g)
            if fname[6:16] == iso_date(ctx.start):
                ds.add(d, ont("isDefaultSnapshot"), Lit(True), g)


def report(path: Path, ctx: Context, stats: dict, mods: ModifierExtractor, sg: ScriptedGrantExtractor) -> None:
    lines = [f"# Build report", "", f"Game version {ctx.version()}, snapshot {iso_date(ctx.start)}, builder {BUILDER_VERSION}", ""]
    lines += ["## Counts", ""] + [f"- {k}: {v}" for k, v in sorted(stats["counts"].items())] + [""]
    lines += ["## Modifier sources by folder", "", "| folder | definitions | grants |", "|---|---|---|"]
    for f, (d, gr) in sorted(stats["modifiers"]["folders"].items()):
        lines.append(f"| {f} | {d} | {gr} |")
    unrec = sorted(mods.cat.unrecognised.items(), key=lambda kv: (-kv[1], kv[0]))
    lines += ["", f"## Modifier keys not in the wiki catalogue ({len(unrec)})", "",
              "Found inside explicit modifier blocks, so recorded, but the wiki's list does not include them. "
              "Usually hidden or newer modifiers; occasionally a script field the builder should ignore.", ""]
    lines += [f"- `{k}` ({n})" for k, n in unrec]
    unres = sorted(sg.unresolved.items(), key=lambda kv: (-kv[1], kv[0]))
    lines += ["", f"## Scripted grants naming an undefined modifier ({len(unres)})", ""]
    lines += [f"- `{k}` ({n})" for k, n in unres]
    lines += ["", f"## Warnings ({len(ctx.warnings)})", ""] + [f"- {w}" for w in ctx.warnings]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the EU4 RDF dataset from the game files")
    ap.add_argument("--game", type=Path, required=True, help="EU4 install folder (or a copy of its script folders)")
    ap.add_argument("--out", type=Path, required=True, help="output folder")
    ap.add_argument("--start-date", type=parse_date, default=(1444, 11, 11),
                    help="default snapshot date, Y.M.D: the one exported to Neo4j and loaded first by the web page")
    ap.add_argument("--snapshots", default="bookmarks",
                    help="which dates get a state graph: 'bookmarks' (every bookmark date plus the default), "
                         "'default' (the default date only), or a comma-separated list of Y.M.D dates")
    ap.add_argument("--wiki-file", type=Path, help="use a saved wiki API response instead of fetching")
    ap.add_argument("--wiki-mechanics-file", type=Path, help="saved wiki API response with the mechanics pages (formulas)")
    ap.add_argument("--offline", action="store_true", help="do not fetch the wiki (use the cache if present)")
    ap.add_argument("--nquads", action="store_true", help="also write eu4.nq.gz with every graph, for loading into a SPARQL server")
    ap.add_argument("--neo4j", action="store_true", help="also write neo4j/nodes.csv and neo4j/relationships.csv for neo4j-admin import")
    args = ap.parse_args()

    if not (args.game / "common").is_dir():
        print(f"error: {args.game} does not look like an EU4 install (no common/ folder)", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    built_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    ctx = Context(args.game, args.start_date)
    ctx.log(f"game version {ctx.version()}; snapshot {iso_date(ctx.start)}")
    ctx.load_localisation()
    page = wiki.load(args.out / "cache", args.wiki_file, args.offline, ctx.log)
    if page is None:
        ctx.warn("no wiki data: the modifier catalogue comes from game files only (no descriptions or effect types)")
    elif len(page.modifiers) < 100:
        ctx.warn(f"only {len(page.modifiers)} rows parsed from the wiki page; its layout may have changed")

    for path in ctx.files("common/scripted_triggers"):
        for key, _ in ctx.parse(path).keyed():
            ctx.known["scripted_trigger"].add(key)

    DefinesExtractor(ctx).run()
    mech = MechanicsExtractor(ctx)
    mech.prime()
    geo = MapExtractor(ctx)
    geo.run_geography()
    mods = ModifierExtractor(ctx, page)
    mstats = mods.run()
    sg = ScriptedGrantExtractor(ctx)
    sstats = sg.run()
    mods.write_catalogue()
    mech_stats = mech.run()
    mech.define_attributes()
    form = FormulaExtractor(ctx, args.wiki_mechanics_file)
    form.load_wiki()
    form.write_values()
    mods.conds.define_triggers()
    if args.snapshots == "bookmarks":
        dates = sorted(set(mech.bookmarks) | {tuple(ctx.start)})
    elif args.snapshots == "default":
        dates = [tuple(ctx.start)]
    else:
        dates = sorted({tuple(parse_date(x.strip())) for x in args.snapshots.split(",") if x.strip()} | {tuple(ctx.start)})
    snapshot_stats = {}
    for d in dates:
        st = geo.run_state(d, mech.bookmarks.get(d, []))
        snapshot_stats[iso_date(d)] = st
        FILES.append((f"state-{iso_date(d)}.ttl", state_graph(d), f"Political state on {iso_date(d)}"))
        ctx.log(f"state {iso_date(d)}: {st['countries']} countries own {st['owned_provinces']} provinces ({st['triples']} triples)")
    ctx.counts["snapshots"] = len(dates)
    text.run(ctx)
    schema.emit(ctx.ds)
    schema.emit_shapes(ctx.ds)
    provenance(ctx, page, built_at, form)

    header = (f"Generated by eu4graph builder {BUILDER_VERSION} from Europa Universalis IV {ctx.version()}"
              f"{f' and EU4 wiki revision {page.revid}' if page else ''}.\n"
              "Derived from Paradox Interactive's game files; wiki content is CC BY-SA.")
    sizes = {}
    for fname, gname, _ in FILES + [("dataset.ttl", G_META, "")]:
        sizes[fname] = ctx.ds.write_turtle(gname, args.out / fname, header)
    n = len(ctx.ds)
    ctx.counts["search_entries"] = search_index.write(ctx.ds, args.out / "search.json")
    if args.nquads:
        import gzip, shutil
        nq = args.out / "eu4.nq"
        ctx.ds.write_nquads(nq)
        with open(nq, "rb") as src, gzip.open(args.out / "eu4.nq.gz", "wb", compresslevel=6) as dst:
            shutil.copyfileobj(src, dst)
        nq.unlink()
    other_states = {state_graph(d) for d in dates if tuple(d) != tuple(ctx.start)}
    neo = neo4j_export.export(ctx.ds, args.out / "neo4j", ctx.log, skip=other_states) if args.neo4j else None
    stats = {
        "gameVersion": ctx.version(), "builderVersion": BUILDER_VERSION, "snapshotDate": iso_date(ctx.start),
        "builtAt": built_at, "wikiRevision": page.revid if page else None,
        "wikiModifierRows": len(page.modifiers) if page else 0,
        "triples": n, "triplesPerFile": sizes,
        "modifierKeys": len(set(mods.cat.wiki) | mods.cat.used),
        "modifierKeysNotInWiki": len(mods.cat.unrecognised) if page else None,
        "modifiers": mstats, "scripted": sstats, "mechanics": mech_stats, "snapshots": snapshot_stats, "neo4j": neo,
        "counts": {k: v for k, v in ctx.counts.items() if not k.startswith("trigger:")},
        "warnings": ctx.warnings, "buildSeconds": round(time.time() - t0, 1),
    }
    (args.out / "stats.json").write_text(json.dumps(stats, indent=2, default=str), encoding="utf-8")
    report(args.out / "build-report.md", ctx, stats, mods, sg)
    ctx.log(f"wrote {n} triples to {args.out} in {stats['buildSeconds']}s")
    for f, s in sizes.items():
        ctx.log(f"  {f}: {s} triples")
    return 0


if __name__ == "__main__":
    sys.exit(main())
