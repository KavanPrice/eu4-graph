# EU4 graph

*An unofficial, fan-made project: not affiliated with or endorsed by Paradox Interactive.*

Ground-truth RDF for Europa Universalis IV, built from the game files:

- **Modifiers:** every modifier key, every definition in the game files that grants modifiers, the conditions under which it applies, and every piece of script (events, decisions, missions, ...) that applies a named modifier.
- **How values combine:** game constants from `defines.lua`, every formula on the wiki's mechanics pages, and a hand-curated layer of 34 derived values (tax income, maximum manpower, coring cost, land casualties, ...) linked to the modifier keys, defines, and province values they are computed from.
- **Script flow:** which events each event, decision, mission, and on-action fires (with delays and weights), and every numeric effect (`add_prestige = 10`, `change_adm = 1`, ...).
- **Condition logic:** every condition as a full tree (AND/OR/NOT/NOR, `calc_true_if`, scope changes, trigger calls with their comparison), as well as the flat references.
- **Mechanics:** units, casus belli, war goals, peace treaties, rebels, diplomatic actions, opinion modifiers, estate agendas, incidents, natives, religious conversions, government names, trade good prices, and bookmarks.
- **The map:** provinces, areas, regions, super-regions, continents, colonial regions, terrain, climate, trade nodes, culture and religion groups, city positions, and cultural province names; then the political state (owners, cores, rulers, diplomacy, wars) on each of the game's 12 bookmark dates.
- **Text:** descriptions from English localisation, kept in their own file.

`docker compose` loads the whole dataset into an Oxigraph SPARQL server and, from CSV, into Neo4j. The explorer page sends its queries to the SPARQL server, so everything is searchable and explorable, and draws results as graphs; a selector picks the snapshot date. Without a server, the page falls back to loading a subset of the files into Oxigraph running in the browser. The same server and page can be published (see [Publishing](#publishing)).

Time is modelled as snapshots, not as change: each bookmark date gets its own state graph, resolved independently from the history files. The builder is only the pipeline that produces the files; anything that reads RDF can load them without it.

## Build it

1. Copy `.env.example` to `.env` and set `EU4_PATH` to your install folder.
2. **Save the wiki's modifier list.** The EU4 wiki puts a bot check in front of automated requests, so the builder can't fetch the page itself. Open this link in a browser, then save the JSON it shows (Ctrl+S) as `wiki-modifier-list.json` in this folder:

   https://eu4.paradoxwikis.com/api.php?action=query&prop=revisions&titles=Modifier_list&rvprop=ids|timestamp|content&rvslots=main&format=json

   Without it, the build still works, but modifier keys have no descriptions, scopes, or additive/multiplicative types.

   Do the same for the mechanics pages, saved as `wiki-mechanics.json` (this is where the formulas come from; without it, `formulas.ttl` has the curated values but no wiki formulas):

   https://eu4.paradoxwikis.com/api.php?action=query&prop=revisions&redirects=1&titles=Absolutism|Advisors|Aggressive_expansion|Army_tradition|Attrition|Autonomy|Colonization|Coring|Corruption|Development|Discipline|Estates|Force_limit|Governing_capacity|Idea_groups|Inflation|Institutions|Land_units|Legitimacy|Manpower|Mercenaries|Monarch_power|Morale|Naval_warfare|Navy_tradition|Prestige|Production|Ruler|Sailors|Siege|Stability|Tax|Technology|Trade_power|Trust|Unrest|War_exhaustion|War_score&rvprop=ids|timestamp|content&rvslots=main&format=json
3. `docker compose up --build`. When it settles:
   - **Neo4j Browser:** http://localhost:7474 (user `neo4j`, password `NEO4J_PASSWORD` from `.env`, default `eu4graph-local`)
   - **The explorer:** http://localhost:8080
   - **The SPARQL endpoint:** http://localhost:7878 (Oxigraph's own query page, and `/query` for programs)

   To rebuild after a patch, run `docker compose down` first. The Neo4j import replaces the database and can't run while the server has it open.

The builder container mounts the install read-only and writes to `./output`. `oxigraph-clear` and `oxigraph-load` empty the SPARQL store and reload it from `output/eu4.nq.gz` (about a minute), and `oxigraph` serves it read-only. `neo4j-import` bulk-loads `output/neo4j/*.csv` into a fresh database, `neo4j` starts the server, and `neo4j-init` creates the indexes. Allow about 4 GB of disk for the images, the Neo4j CSVs and database, and the SPARQL store. Read `output/build-report.md` after each build: it lists counts, warnings, modifier keys the wiki doesn't know, and scripted grants that name modifiers that aren't defined anywhere.

Without Docker (Python 3.10+): `pip install pillow numpy`, then from `builder/`, run `python -m eu4graph --game "<EU4 folder>" --out ../output --wiki-file ../wiki-modifier-list.json --wiki-mechanics-file ../wiki-mechanics.json`. That takes about 1 minute, or about 2½ with `--neo4j`.

Add `--nquads` to also write `eu4.nq.gz`, everything in one file for loading into a SPARQL server; compose does this. The builder always writes `search.json`, the list of labelled things the explorer's search box uses when it talks to a server.

`--snapshots` picks the dates that get a state graph: `bookmarks` (the default: every bookmark date), `default` (only `--start-date`), or a list such as `1444.11.11,1600.1.1`. `--start-date` (default 1444.11.11) is the snapshot exported to Neo4j and shown first by the explorer.

## Output files

| File | Contents | Size |
|---|---|---|
| `ontology.ttl` | Classes and properties (OWL), with descriptions; `attr:` properties for raw mechanics fields | 0.2 MB |
| `shapes.ttl` | SHACL shapes | |
| `modifiers.ttl` | Modifier key catalogue; ideas, policies, techs, reforms, privileges, buildings, religions, trade goods, terrain, event and static modifiers, and ~45 other kinds of definitions; their modifier blocks, grants, and conditions | 24 MB |
| `scripted-grants.ttl` | Events, decisions, missions, scripted effects, and on-actions: `add_*_modifier` grants, event triggers (`triggersEvent`, with delays and weights), numeric value effects, the effects each uses, and their own conditions | 46 MB |
| `condition-trees.ttl` | The logic tree of every condition | 123 MB |
| `defines.ttl` | 2,429 constants from `common/defines.lua` (with the comments next to them) and the 22 difficulty overrides | 0.8 MB |
| `formulas.ttl` | Wiki formulas (verbatim LaTeX, CC BY-SA) and the curated derived values | 0.1 MB |
| `mechanics.ttl` | 2,379 mechanics definitions, prices, bookmarks, and DLC names | 3 MB |
| `geography.ttl` | Provinces, adjacency, groups, terrain, climate, trade, culture and religion groups, country definitions, city positions, cultural names | 4 MB |
| `state-YYYY-MM-DD.ttl` | The political state on one date (12 files) | 2.3 MB each |
| `text.ttl` | 30,000 descriptions from English localisation | 11 MB |
| `dataset.ttl` | Provenance (PROV-O, VoID): game version, wiki revisions, builder version, triple counts, which snapshot is the default | |
| `eu4.nq.gz` | Every graph in one gzipped N-Quads file (written with `--nquads`) | 32 MB |
| `search.json` | Every labelled entity and its class, for the explorer's search | 3.5 MB |
| `neo4j/nodes.csv`, `neo4j/relationships.csv` | The same data as a property graph, with only the default snapshot (written with `--neo4j`) | 650 MB |

Each file is deterministic, with sorted subjects and predicates, so you can diff the output of two builds (two game patches, say).

Figures from the current build (EU4 1.37.5, wiki revisions 175956 and the mechanics pages saved on 15 December 2026): 4.5 million triples; 812 modifier keys; 27,400 grants; 43,000 conditions; 2,429 defines; 83 wiki formulas; 34 derived values; 4,941 provinces; 665 countries owning land on 11 November 1444, falling to 350 by 21 September 1792.

## The model

```
ModifierSource ──hasBlock──▶ ModifierBlock ──condition──▶ Condition (role, script, references, referencesNegated, usesTrigger)
      │                           ▲
      ├──grants──▶ ModifierGrant ─┘ inBlock
      │               ├──modifier──▶ ModifierKey (scope, effectType, description, inWikiCatalogue)
      │               └──value
      ├──affects──▶ ModifierKey            (shortcut)
      └──condition──▶ Condition            (conditions on the whole source)

ScriptedGrant ──grantedBy──▶ EventOption / Event / Decision / Mission / ScriptedEffect / OnAction / a definition
      ├──appliesModifier──▶ EventModifier (a ModifierSource)
      ├──duration, target, scopePath, effectScript
      └──condition──▶ Condition            (event trigger, option trigger, if/limit, ...)

EventOption ──triggersEvent──▶ Event       (shortcut; the EventTrigger node has delayDays, randomDays, weight, conditions)
ValueEffect ──appliedBy──▶ EventOption / Decision / ...   (effect "add_prestige", amount 10)

Condition ──root──▶ And ──operand──▶ Or / Not / Nor / Nand / AtLeastN / ScopeChange / TriggerCall
                                                     TriggerCall: trigger, comparison ("atLeast", "equals", ...), argument, argumentRef

DerivedValue ──dependsOn──▶ ModifierKey / Define / DerivedValue / ont:baseTax ...
      ├──formula──▶ WikiFormula (latex, wikiPage, wikiSection, checkedForVersion, source)
      └──formulaText, source

Snapshot (snapshotDate, bookmark) — one per state graph
```

**Conditions** are stored three ways. Each keeps the normalised trigger script. Every entity it mentions (country, religion, idea group, province, region, ...) becomes an `ont:references` edge, or an `ont:referencesNegated` edge when it sits inside an odd number of `NOT`/`NOR` blocks, and every trigger it uses becomes an `ont:usesTrigger` edge. That flat view is in the same file as the thing the condition belongs to. The full tree is in `condition-trees.ttl`: `NOT` means "none of the enclosed conditions is true", following the wiki, and a numeric trigger written with `=` is recorded as `comparison "atLeast"`, since that is how most numeric triggers behave (`num_of_cities = 10` means 10 or more).

**Snapshots.** The same IRIs appear in several state graphs with different values (FRA's government, a province's owner), so query a state graph by name, e.g. `GRAPH <https://eu4graph.dev/graph/state-1792-09-21> { ... }`, or name the graphs a query sees with `default-graph-uri`, as the explorer does. Things that exist only in a state have IRIs that include the date the history set them (`.../country/FRA/ruler/1422-10-22`, `.../alliance/FRA-PRO/1431-01-25`), so a ruler or alliance seen at two snapshots is one node.

**Derived values are hand-curated.** Each one has a plain-text formula, the wiki formula it comes from (when the page has one), and `dependsOn` edges to the inputs. The builder warns when a referenced modifier key or define does not exist, or when the wiki formula can no longer be found on the page. They are only as current as the cited wiki revision, which can lag the game.

**Mechanics definitions** are stored generically: scalar fields to depth 3 become `attr:` properties named after their script path (`attr:war_goal`, `attr:badboy_factor`, `attr:attacker_peace_cost`), conditions become Conditions, and a value naming a known entity also gets an `ont:refersTo` edge.

**IRIs** use the project's domain and follow `https://eu4graph.dev/id/<kind>/<key>`, e.g. `.../id/country/FRA`, `.../id/modifier/discipline`, `.../id/province/183`. SPARQL doesn't accept `id:country/FRA`, so declare a prefix for each kind:

```sparql
PREFIX ont: <https://eu4graph.dev/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX country: <https://eu4graph.dev/id/country/>
PREFIX modifier: <https://eu4graph.dev/id/modifier/>

# Everything that grants discipline, with the kind of definition and any condition
SELECT ?source ?kind ?value ?condition WHERE {
  ?source ont:grants ?g ; ont:sourceKind ?kind .
  ?g ont:modifier modifier:discipline ; ont:value ?value ; ont:inBlock ?b .
  OPTIONAL { { ?b ont:condition/ont:script ?condition } UNION { ?source ont:condition/ont:script ?condition } }
} ORDER BY DESC(?value)

# France's neighbours on 11 November 1444, with their rulers
SELECT ?neighbour ?ruler WHERE {
  GRAPH <https://eu4graph.dev/graph/state-1444-11-11> {
    country:FRA ont:bordersCountry ?neighbour .
    OPTIONAL { ?neighbour ont:ruler ?r }
  }
  OPTIONAL { ?r rdfs:label ?ruler }
}

# Everything maximum manpower is computed from, with the wiki formula
SELECT ?input ?latex WHERE {
  <https://eu4graph.dev/id/value/maximum_manpower> ont:dependsOn+ ?input .
  OPTIONAL { <https://eu4graph.dev/id/value/maximum_manpower> ont:formula/ont:latex ?latex }
}
```

The page declares these prefixes for the common kinds (`country:`, `province:`, `modifier:`, `idea-group:`, `event-modifier:`, ...).

## Neo4j

The import maps the RDF onto a property graph as follows:

- **Nodes:** every IRI becomes a node with the label `:Resource` plus one label per class (`:Country`, `:Province`, `:ModifierKey`, `:Idea`, `:EventModifier`, ...). The `uri` property holds the IRI, and `dataset` names the file it came from. IRIs that something references but nothing defines (about 60, mostly event modifiers named by script but never defined) are labelled `:Unresolved`.
- **Snapshots:** only the default snapshot's state graph is exported, so the political relationships (`OWNER`, `RULER`, `ALLIED_WITH`, ...) describe one date. Export another with `--start-date`.
- **Properties:** literals become properties named after the predicate (`rdfs:label` becomes `name`, so Browser captions work; `rdfs:comment` becomes `description`). Keys that can repeat are arrays. For modifier grants, `value` holds numeric values and `boolValue` holds `yes` grants.
- **Relationships:** links become relationships in UPPER_SNAKE_CASE (`ont:adjacentTo` becomes `ADJACENT_TO`). Symmetric ones (`ADJACENT_TO`, `STRAIT_TO`, `BORDERS_COUNTRY`, `ALLIED_WITH`) are stored once, so match them without a direction.
- **Grant shortcut:** each modifier grant also becomes a direct `(source)-[:GRANTS_MODIFIER {value, path}]->(:ModifierKey)` relationship. The grant and block nodes stay as well, because conditions attach to blocks.

That comes to about 526,000 nodes and 1.36 million relationships.

```cypher
// Everything that grants discipline
MATCH (s)-[g:GRANTS_MODIFIER]->(:ModifierKey {key: 'discipline'})
RETURN s.name, [l IN labels(s) WHERE l <> 'Resource'] AS kind, g.value ORDER BY g.value DESC;

// France's neighbours on 11 November 1444, with their rulers
MATCH (:Country {tag: 'FRA'})-[:BORDERS_COUNTRY]-(n:Country)
OPTIONAL MATCH (n)-[:RULER]->(r)
RETURN n.name, r.name;

// What can apply the Thriving Arms Industry modifier, for how long, and under which conditions
MATCH (sg:ScriptedGrant)-[:APPLIES_MODIFIER]->(:EventModifier {key: 'thriving_arms_industry'}),
      (sg)-[:GRANTED_BY]->(src)
OPTIONAL MATCH (sg)-[:CONDITION]->(c)
RETURN src.name, sg.duration, collect(c.script) AS conditions;

// Draw France's provinces and the borders between them
MATCH (p:Province)-[:OWNER]->(fra:Country {tag: 'FRA'})
OPTIONAL MATCH (p)-[a:ADJACENT_TO]-(q:Province)-[:OWNER]->(fra)
RETURN p, a, q;
```

## How things are extracted, and the limits

- **Modifier detection is catalogue-driven.** A line counts as a modifier when its key is in the wiki's list or appears in the pure modifier files (event, static, and triggered modifiers). Inside explicit modifier blocks (`modifier`, `province_modifiers`, `benefits`, ...), any numeric or `yes` line counts, and keys missing from the wiki are flagged with `ont:inWikiCatalogue false` and listed in the build report. The builder never searches condition blocks, AI weights (`ai_will_do`, `chance`, `modifier = { factor = ... }`), or effect blocks for modifiers. The one exception is fervour, whose `effect` block holds modifiers.
- **Scripted grants cover `add_*_modifier` effects only:** country, province, permanent province, ruler, disaster, and province-triggered modifiers by name. Trade and estate influence/loyalty modifiers are recorded with their full `effectScript` but have no `appliesModifier`, because they don't name a defined modifier. Names built from scripted-effect parameters (`$name$_level_1`) are kept as `ont:modifierNameTemplate`. Removals (`remove_country_modifier`) are not recorded.
- **History is resolved to each snapshot date independently.** Top-level values come first, then every dated block up to and including the date, in date order. Cores, claims, accepted cultures, reforms, and "discovered by" accumulate through `add_*`/`remove_*`. A diplomatic relation is in force if `start_date ≤ snapshot < end_date`. An heir counts only if it was set after the current monarch's accession.
- **19 provinces are listed under two terrains** in `terrain.txt` (e.g. province 2, Östergötland: forest and woods). Both are kept, because which one the engine uses isn't known; the build report lists them.
- **Terrain is only known for 2,336 provinces.** Those come from the `terrain_override` lists in `map/terrain.txt`. The engine derives the remaining 1,851 land provinces' terrain from the terrain bitmaps, and a majority-pixel reading agreed with the overrides only 10% of the time. So those provinces have no `ont:terrain` rather than a guess.
- **No wars are in progress on 11 November 1444.** Replaying the war files leaves none active: the Crusade of Varna file removes the Ottomans and most of the crusaders in a block dated that day. Later snapshots have wars.
- **One data conflict is reported.** Two history files exist for tag SOF; the one matching `common/country_tags` (Sofala) is used.
- **Labels and descriptions** come from English localisation. Event titles and option names are resolved where the localisation key exists. Descriptions are matched by convention (`<key>_desc`, `desc_<key>`, `<KEY>_DESC`, and `<event id>.d`), so some entities whose description key is unconventional have none. They keep the game's formatting codes (`§Y...§!`, `$VARIABLE$`). Other languages need their localisation files in the input.
- **Province positions** are the city position from `map/positions.txt` in `provinces.bmp` pixels, with y measured from the bottom edge, as the game does.
- **Flags** are recorded as the path where the game keeps them (`gfx/flags/FRA.tga`); the images are not included.
- **DLC** nodes exist for every DLC named in a `has_dlc` condition, so "what needs Art of War?" is a query; which DLC a whole feature belongs to is not in the files.
- **Event triggers** whose id is built from a parameter (`$id$`) are skipped. Removals (`remove_country_modifier`) are not recorded.

## Publishing

The public site is one Fly.io app (`deploy/fly/`): nginx serves the explorer and passes `/sparql/` to a read-only Oxigraph server on the same machine, with the whole dataset built into the image. The page and the endpoint share one address, so there is nothing to configure in between.

1. Build the data with compose (it writes `output/eu4.nq.gz` and `output/search.json`).
2. Install `flyctl` and sign in. From the repository root, once: `fly launch --no-deploy --copy-config --config deploy/fly/fly.toml --name <your-app-name>`.
3. From the repository root, after every rebuild: `fly deploy --config deploy/fly/fly.toml --dockerfile deploy/fly/Dockerfile`. The root `.dockerignore` sends only the page, those two files, and the nginx and start-up files.

4. Custom domain (`eu4graph.dev`, registered with Cloudflare): run `fly certs add eu4graph.dev --config deploy/fly/fly.toml` and add the DNS records it prints in Cloudflare, with the proxy switched off ("DNS only", grey cloud) so Fly can issue and renew the certificate. `.dev` only works over HTTPS, so the site won't load until the certificate is issued; `fly certs show eu4graph.dev` reports progress.

Then the explorer is at `https://eu4graph.dev/` (and `https://<your-app-name>.fly.dev/`), the endpoint at `https://<your-app-name>.fly.dev/sparql/query`, and Oxigraph's own query page at `/sparql/`.

- **Machine:** 2 GB of memory plus 2 GB of swap. Ordinary queries take a few hundred MB, but a deliberately expensive one used 2.4 GB in testing before the 30-second timeout stopped it.
- **Cold starts:** the machine stops when idle and starts on the next request, so the first visitor after a quiet spell waits a few seconds for the page. Set `min_machines_running = 1` in `fly.toml` to keep it warm, at the cost of running all month.
- **Limits:** queries time out after 30 seconds; each visitor may send 10 queries a second, with bursts of 40 (enough for the explorer); the server is read-only.
- **Downloads:** put `eu4.nq.gz` and the gzipped `.ttl` files on a GitHub release rather than in the image.

Querying the endpoint from your own code: POST the query to `/sparql/query` (`Content-Type: application/sparql-query`, or a form with `query=`). Without `GRAPH`, a query sees every graph, all 12 snapshots included, so either use `GRAPH <https://eu4graph.dev/graph/state-1444-11-11> { ... }` for political facts or pass `default-graph-uri` parameters as the explorer does. `?endpoint=<url>` on the explorer's address points it at another server, and `?local` makes it load files into the browser instead.

## Licences

The code and the model in `model/` are MIT-licensed (`LICENSE`). The dataset the builder generates is not: it is derived from Paradox Interactive's game files, plus CC BY-SA content from the EU4 wiki (modifier descriptions and types, and the formulas). It isn't in this repository, and the hosted copy is published unofficially, for non-commercial reference, with attribution for the wiki-derived files and a quick response to takedown requests. `text.ttl` (localisation text) and the `script` literals are the most verbatim game content, so they are the parts to drop first if asked. See `NOTICE.md` for the details and the vendored Oxigraph (MIT/Apache-2.0) and Cytoscape.js (MIT) licences.

This is a fan project, not affiliated with or endorsed by Paradox Interactive.

## Tests

From `builder/`:

```
PYTHONPATH=. python tests/test_pdx.py
PYTHONPATH=. python tests/test_units.py
python tests/test_pipeline.py      # needs rdflib; runs SHACL too if pyshacl is installed
python tests/check_neo4j_csv.py ../output/neo4j
```

`test_pipeline.py` builds a synthetic fixture (`tests/make_fixture.py`) and checks 69 things: facts via SPARQL (history resolution at two snapshots, condition polarity and trees, scripted grants and event chains, defines, mechanics, formulas, descriptions, provenance), SHACL validity, and the Neo4j CSVs. `check_neo4j_csv.py` checks the CSVs the way `neo4j-admin` reads them: column counts, typed values, unique IDs, and that every relationship endpoint exists.
