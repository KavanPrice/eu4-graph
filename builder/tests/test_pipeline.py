"""End-to-end: build the synthetic fixture, then check facts with SPARQL (needs rdflib;
SHACL validation also runs if pySHACL is installed)."""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WIKI_TEXT = """== Country modifiers ==
=== Economy ===
{| class="wikitable"
! Modifier !! Example !! Description !! Effect type !! Version added
|-
|global_tax_modifier
|<code>global_tax_modifier = 0.1</code>
|Modifies national tax income.
|Multiplicative
|1.1
|-
|diplomatic_reputation
|<code>diplomatic_reputation = 1</code>
|Adds to diplomatic reputation.
|Additive
|1.1
|}
== Removed modifiers ==
{| class="wikitable"
! Modifier !! Example
|-
|old_thing
|<code>old_thing = 1</code>
|}
"""

PREFIX = """PREFIX ont: <https://eu4graph.local/ontology#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX id: <https://eu4graph.local/id/> PREFIX attr: <https://eu4graph.local/attr#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""


MECH_TEXT = """{{Version|1.37}}
== Provincial tax income ==
<math>\\text{provincial tax income} = \\frac{\\text{base tax} + \\text{local tax}}{12} \\cdot \\text{tax efficiency}</math>
Inline <math>x</math> is skipped.
=== Example ===
<math>\\text{provincial tax income} = 0.5 \\cdot 1.2</math>
"""

GRAPHS = ("ontology", "shapes", "modifiers", "scripted-grants", "geography", "state-1444-11-11", "defines",
          "condition-trees", "mechanics", "formulas", "text", "dataset")


def build(tmp: Path) -> Path:
    game, out = tmp / "game", tmp / "out"
    subprocess.run([sys.executable, str(HERE / "make_fixture.py"), str(game)], check=True)
    wiki = tmp / "wiki.json"
    wiki.write_text(json.dumps({"query": {"pages": {"1": {"title": "Modifier list", "revisions": [
        {"revid": 42, "timestamp": "2026-01-01T00:00:00Z", "slots": {"main": {"*": WIKI_TEXT}}}]}}}}))
    mech = tmp / "wiki-mechanics.json"
    mech.write_text(json.dumps({"query": {"pages": {"2": {"title": "Tax", "revisions": [
        {"revid": 77, "timestamp": "2026-01-01T00:00:00Z", "slots": {"main": {"*": MECH_TEXT}}}]}}}}))
    subprocess.run([sys.executable, "-m", "eu4graph", "--game", str(game), "--out", str(out),
                    "--wiki-file", str(wiki), "--wiki-mechanics-file", str(mech),
                    "--offline", "--nquads", "--neo4j"], check=True, cwd=HERE.parent)
    return out


def main() -> None:
    import rdflib

    with tempfile.TemporaryDirectory() as t:
        out = build(Path(t))
        g = rdflib.Dataset(default_union=True)
        for f in GRAPHS:
            g.graph(rdflib.URIRef(f"https://eu4graph.local/graph/{f}")).parse(out / f"{f}.ttl", format="turtle")
        later = rdflib.Graph().parse(out / "state-1453-05-29.ttl", format="turtle")
        nq = rdflib.Dataset()
        import gzip
        nq.parse(data=gzip.decompress((out / "eu4.nq.gz").read_bytes()).decode("utf-8"), format="nquads")
        for f in sorted(out.glob("*.ttl")):
            n_ttl = len(rdflib.Graph().parse(f, format="turtle"))
            n_nq = len(nq.graph(rdflib.URIRef("https://eu4graph.local/graph/" + f.stem)))
            assert n_ttl == n_nq, (f.name, n_ttl, n_nq)

        def expand(q):
            # id:kind/key is not a legal SPARQL prefixed name, so spell those IRIs out
            return re.sub(r"id:([A-Za-z_]+/[A-Za-z0-9_.\-]*[A-Za-z0-9_\-])", r"<https://eu4graph.local/id/\1>", q)

        def ask(q):
            return bool(g.query(PREFIX + "ASK { " + expand(q) + " }").askAnswer)

        def ask_later(q):
            return bool(later.query(PREFIX + "ASK { " + expand(q) + " }").askAnswer)

        def one(q):
            rows = list(g.query(PREFIX + expand(q)))
            return [str(x) for x in rows[0]] if rows else None

        checks = {
            # history resolved to 1444-11-11
            "FRA ruler is Charles VII": ask('id:country/FRA ont:ruler/rdfs:label "Charles VII"@en'),
            "FRA heir is Louis XI": ask('id:country/FRA ont:heir/rdfs:label "Louis XI"@en'),
            "FRA capital is still Paris": ask("id:country/FRA ont:capital id:province/1"),
            "Normandy English in 1444": ask("id:province/2 ont:owner id:country/ENG"),
            "Normandy cores FRA and ENG": ask("id:province/2 ont:core id:country/FRA, id:country/ENG"),
            "Flanders Burgundian": ask("id:province/4 ont:owner id:country/BUR ; ont:baseTax 4"),
            "Paris controller back to FRA": ask("id:province/1 ont:controller id:country/FRA"),
            "Paris has a temple": ask("id:province/1 ont:hasBuilding id:building/temple"),
            "Emperor is BUR, not FRA": ask("id:country/BUR ont:isHreEmperor true") and not ask("id:country/FRA ont:isHreEmperor true"),
            "FRA overlord of BRI": ask("id:country/FRA ont:overlordOf id:country/BRI"),
            "FRA allied with BRI": ask("id:country/FRA ont:alliedWith id:country/BRI"),
            "ENG-BUR alliance ended": not ask("id:country/ENG ont:alliedWith id:country/BUR"),
            "war in progress": ask("?w a ont:War ; ont:attacker id:country/ENG ; ont:defender id:country/FRA"),
            "FRA borders BUR and BRI": ask("id:country/FRA ont:bordersCountry id:country/BUR, id:country/BRI"),
            "terrain override": ask("id:province/1 ont:terrain id:terrain/farmlands"),
            "trade flow": ask("id:trade_node/paris_node ont:flowsTo id:trade_node/channel_node"),
            "culture group": ask("id:culture/breton ont:inCultureGroup id:culture_group/french"),
            # modifiers and conditions
            "national ideas condition names FRA": ask("id:idea_group/FRA_ideas ont:condition/ont:references id:country/FRA"),
            "idea grant": ask("id:idea/fra_army ont:grants ?g . ?g ont:modifier id:modifier/discipline ; ont:value 0.05"),
            "policy condition polarity": ask("id:policy/the_economic_policy ont:condition ?c . "
                                             "?c ont:references id:idea_group/economic_ideas ; ont:referencesNegated id:religion/catholic"),
            "AI weights ignored": not ask("?g ont:modifier id:modifier/stability"),
            "conditional privilege block": ask("?b ont:inSource id:privilege/estate_nobles_land_rights ; ont:condition/ont:references id:idea_group/economic_ideas . "
                                               "?g ont:inBlock ?b ; ont:modifier id:modifier/secret_new_modifier"),
            "unknown key flagged": ask("id:modifier/secret_new_modifier ont:inWikiCatalogue false"),
            "wiki metadata": ask('id:modifier/global_tax_modifier ont:effectType "multiplicative" ; ont:scope "country"'),
            "removed per wiki": ask("id:modifier/old_thing ont:removedPerWiki true"),
            "label not a tooltip": ask('id:modifier/diplomatic_reputation rdfs:label "Diplomatic reputation"@en'),
            "religion as source": ask("id:religion/catholic ont:affects id:modifier/tolerance_own ; ont:inReligionGroup id:religion_group/christian"),
            # scripted grants
            "event option grant with conditions": ask(
                "?sg ont:grantedBy <https://eu4graph.local/id/event/test.1/option/1> ; ont:appliesModifier id:event_modifier/renaissance_patron ; ont:duration 730 ; "
                "ont:condition ?c1, ?c2 . ?c1 ont:references id:country/FRA ; ont:usesTrigger id:scripted_trigger/is_big_country . ?c2 ont:referencesNegated id:religion/catholic"),
            "scope path recorded": ask('?sg ont:scopePath "every_owned_province" ; ont:target "province"'),
            "scripted effect call": ask("<https://eu4graph.local/id/event/test.1/option/2> ont:callsScriptedEffect id:scripted_effect/give_patron"),
            "scripted effect grant": ask("?sg ont:grantedBy id:scripted_effect/give_patron ; ont:duration 3650"),
            "decision grant": ask("?sg ont:grantedBy id:decision/become_patron ; ont:duration -1"),
            "mission grant": ask("?sg ont:grantedBy id:mission/fra_first ; ont:duration 9125"),
            "mission requires": ask("id:mission/fra_second ont:requiresMission id:mission/fra_first"),
            "privilege on_granted": ask("?sg ont:grantedBy id:privilege/estate_nobles_land_rights ; ont:effect \"add_country_modifier\""),
            "provenance": ask('?d ont:snapshotDate "1444-11-11"^^<http://www.w3.org/2001/XMLSchema#date> ; ont:isDefaultSnapshot true'),
            # script flow
            "event chain": ask("<https://eu4graph.local/id/event/test.1/option/2> ont:triggersEvent id:event/test.2 . "
                               "?t a ont:EventTrigger ; ont:event id:event/test.2 ; ont:delayDays 30 ; ont:randomDays 10"),
            "on_action events": ask("?t ont:triggeredBy id:on_action/on_startup ; ont:event id:event/test.2 ; ont:weight 100"),
            "value effect": ask('?v a ont:ValueEffect ; ont:appliedBy <https://eu4graph.local/id/event/test.1/option/2> ; '
                                'ont:effect "add_prestige" ; ont:amount 10'),
            # condition trees
            "tree: OR under AND": ask('id:event/test.2 ont:condition ?c . ?c ont:role "trigger" ; ont:root ?r . '
                                      '?r a ont:And ; ont:operand ?o . ?o a ont:Or ; ont:operand/ont:argumentRef id:country/ENG'),
            "tree: NOT and calc_true_if": ask('id:event/test.2 ont:condition/ont:root/ont:operand ?n, ?k . ?n a ont:Not . '
                                              '?k a ont:AtLeastN ; ont:amount 2'),
            "tree: numeric trigger is at least": ask('?t a ont:TriggerCall ; ont:trigger id:trigger/adm_tech ; ont:comparison "atLeast"'),
            # defines
            "define with comment": ask('id:define/NCountry.LAND_FORCELIMIT_EXTRA_COST_FACTOR ont:value 1 ; '
                                       'rdfs:comment "extra expense for being above forcelimit"@en'),
            "preceding comment": ask('id:define/NCountry.LAGGINGTECH_CORRUPTION rdfs:comment "the yearly corruption per tech level behind"@en'),
            "difficulty override": ask('?o ont:overrides id:define/NEconomy.ADVISOR_COST ; ont:value 1.5 ; ont:difficulty "hard"'),
            # mechanics
            "casus belli": ask("id:casus_belli/cb_core a ont:CasusBelli ; ont:refersTo id:war_goal/take_core ; "
                               'attr:war_goal "take_core" ; ont:condition/ont:role "prerequisites"'),
            "war goal attr": ask("id:war_goal/take_core attr:badboy_factor 0.75"),
            "unit per file": ask('id:unit/western_medieval_infantry a ont:Unit ; attr:maneuver 1'),
            "base price": ask("id:trade_good/cloth ont:basePrice 3"),
            "bookmark": ask('id:bookmark/TEST_1453 ont:startDate "1453-05-29"^^xsd:date ; ont:centre id:province/2'),
            # formulas
            "wiki formula": ask('id:value/provincial_tax_income ont:formula ?f . ?f ont:wikiPage "Tax" ; '
                                'ont:checkedForVersion "1.37" ; ont:latex ?l . FILTER(CONTAINS(?l, "base tax"))'),
            "examples skipped": not ask('?f a ont:WikiFormula ; ont:wikiSection "Example"'),
            "derived value depends on": ask("id:value/provincial_tax_income ont:dependsOn id:modifier/local_tax_modifier, "
                                            "id:value/local_autonomy, ont:baseTax"),
            "derived value depends on define": ask("id:value/maintenance_over_force_limit ont:dependsOn "
                                                   "id:define/NCountry.LAND_FORCELIMIT_EXTRA_COST_FACTOR"),
            # text, DLC, geography extras
            "description": ask('id:decision/become_patron ont:description "Fund the arts."@en'),
            "bookmark description": ask('id:bookmark/TEST_1453 ont:description ?d'),
            "dlc": ask('<https://eu4graph.local/id/dlc/Art%20of%20War> a ont:Dlc ; rdfs:label "Art of War"@en . '
                       '?c ont:references <https://eu4graph.local/id/dlc/Art%20of%20War>'),
            "position": ask("id:province/1 ont:mapX 3085 ; ont:mapY 1723"),
            "cultural name": ask('id:province/3 ont:culturalName ?n . ?n rdfs:label "Breizh"@en ; ont:nameFor id:culture/breton'),
            "flag path": ask('id:country/FRA ont:flagPath "gfx/flags/FRA.tga"'),
            # later snapshot
            "1453: Normandy French again": ask_later("id:province/2 ont:owner id:country/FRA"),
            "1453: FRA capital moved": ask_later("id:country/FRA ont:capital id:province/2"),
            "1453: emperor FRA": ask_later("id:country/FRA ont:isHreEmperor true"),
            "1453: snapshot has bookmark": ask_later("?s a ont:Snapshot ; ont:bookmark id:bookmark/TEST_1453"),
            "1444 graph separate": not ask("id:country/FRA ont:capital id:province/2"),
            "alliance node shared": ask("id:country/FRA ont:alliedWith id:country/BRI") and ask_later(
                "<https://eu4graph.local/id/alliance/FRA-BRI/1440-01-01> ont:party id:country/FRA"),
        }
        failed = [k for k, v in checks.items() if not v]
        for k, v in checks.items():
            print(("ok  " if v else "FAIL"), k)
        # Neo4j CSVs: well-formed, typed, and every relationship endpoint exists
        rc = subprocess.run([sys.executable, str(HERE / "check_neo4j_csv.py"), str(out / "neo4j")]).returncode
        print(("ok  " if rc == 0 else "FAIL"), "neo4j CSV")
        if rc:
            failed.append("neo4j CSV")
        import csv
        with open(out / "neo4j" / "relationships.csv", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        hdr = rows[0]
        shortcut = [r for r in rows[1:] if r[2] == "GRANTS_MODIFIER" and r[0].endswith("/idea/fra_army")
                    and r[1].endswith("/modifier/discipline")]
        ok = bool(shortcut) and shortcut[0][hdr.index("value:double")] == "0.05"
        print(("ok  " if ok else "FAIL"), "neo4j grant shortcut with value")
        if not ok:
            failed.append("neo4j shortcut")
        search = json.loads((out / "search.json").read_text(encoding="utf-8"))
        names = {(i[0], search["types"][i[2]]) for i in search["items"]}
        ok = ("country/FRA", "Country") in names and ("decision/become_patron", "Decision") in names \
            and not any(t == "ModifierGrant" for _, t in names)
        print(("ok  " if ok else "FAIL"), "search index")
        if not ok:
            failed.append("search index")
        report = (out / "build-report.md").read_text()
        assert "`secret_new_modifier`" in report and "missing_modifier" in report
        try:
            import pyshacl
        except ImportError:
            print("pyshacl not installed; skipping SHACL validation")
        else:
            data = rdflib.Graph()
            for f in ("modifiers", "scripted-grants", "geography", "state-1444-11-11", "defines", "formulas"):
                data.parse(out / f"{f}.ttl", format="turtle")
            conforms, _, text = pyshacl.validate(data, shacl_graph=rdflib.Graph().parse(out / "shapes.ttl"),
                                                 ont_graph=rdflib.Graph().parse(out / "ontology.ttl"))
            print(("ok  " if conforms else "FAIL"), "SHACL")
            if not conforms:
                print(text)
                failed.append("SHACL")
        assert not failed, failed


if __name__ == "__main__":
    main()
