"""The ontology (classes and properties) and SHACL shapes, defined once here and
written out as ontology.ttl and shapes.ttl."""

from __future__ import annotations

from .rdf import OWL, RDFS, SH, XSD, Dataset, IRI, Lit, graph, ont

G_ONT = graph("ontology")
G_SHAPES = graph("shapes")

# name: (label, parent, comment)
CLASSES: dict[str, tuple[str, str | None, str]] = {
    # --- modifiers -------------------------------------------------------
    "ModifierKey": ("Modifier key", None, "A kind of modifier the engine understands, such as discipline or global_tax_modifier."),
    "ModifierSource": ("Modifier source", None, "Anything defined in the game files that carries modifier blocks."),
    "ModifierBlock": ("Modifier block", None, "One block of modifier lines inside a source, with the script path it was found at and any conditions specific to it."),
    "ModifierGrant": ("Modifier grant", None, "One modifier line: a modifier key and a value, inside a modifier block."),
    "Condition": ("Condition", None, "A trigger block (potential, trigger, allow, limit, ...) kept as raw script, with the entities and triggers it references extracted as edges."),
    "Trigger": ("Trigger", None, "A built-in trigger keyword used in conditions, such as religion or has_idea_group."),
    "ScriptedTrigger": ("Scripted trigger", "Trigger", "A reusable trigger defined in common/scripted_triggers."),
    "IdeaGroup": ("Idea group", None, "A group of ideas (common/ideas); its ideas are modifier sources."),
    "ScriptObject": ("Script object", None, "Something in the game's script that can run effects: an event, event option, decision, mission, scripted effect, on-action, or a definition in common/."),
    "Event": ("Event", "ScriptObject", "An event from events/."),
    "EventOption": ("Event option", "ScriptObject", "One option of an event."),
    "Decision": ("Decision", "ScriptObject", "A decision from decisions/."),
    "MissionSeries": ("Mission series", "ScriptObject", "A mission tree branch from missions/."),
    "Mission": ("Mission", "ScriptObject", "One mission."),
    "ScriptedEffect": ("Scripted effect", "ScriptObject", "A reusable effect from common/scripted_effects."),
    "OnAction": ("On-action", "ScriptObject", "An engine hook from common/on_actions."),
    "ScriptedGrant": ("Scripted grant", None, "An effect such as add_country_modifier that applies a named modifier when some script runs."),
    "EventTrigger": ("Event trigger", None, "A place where script fires an event (country_event/province_event effects, on-action event lists), with its delay and guarding conditions."),
    "ValueEffect": ("Value effect", None, "A numeric effect such as add_prestige = 10 or add_stability = 1, and the script that applies it."),
    "Effect": ("Effect", None, "An effect keyword used in script, such as add_core or change_government."),
    "ConditionNode": ("Condition node", None, "A node in the logic tree of a condition (condition-trees.ttl)."),
    "And": ("All of", "ConditionNode", "True if all operands are true (also the implicit top level of a condition)."),
    "Or": ("Any of", "ConditionNode", "True if at least one operand is true."),
    "Not": ("None of", "ConditionNode", "Paradox's NOT: true if none of its operands are true."),
    "Nand": ("Not all of", "ConditionNode", ""),
    "AtLeastN": ("At least N of", "ConditionNode", "calc_true_if: true if at least ont:amount operands are true."),
    "ScopeChange": ("Scope change", "ConditionNode", "Evaluates its operands in another scope: a country, province, region, any_/every_ iterator, owner, ..."),
    "TriggerCall": ("Trigger call", "ConditionNode", "One trigger with its operator and argument."),
    "Snapshot": ("Snapshot", None, "The political state on one date; its triples are in the graph state-YYYY-MM-DD."),
    "WikiFormula": ("Wiki formula", None, "A formula from the EU4 wiki's mechanics pages, verbatim LaTeX (CC BY-SA)."),
    "DerivedValue": ("Derived value", None, "A value the engine computes (tax income, maximum manpower, coring cost, ...), hand-curated with what it depends on."),
    "MechanicDefinition": ("Mechanic definition", None, "A definition from a mechanics folder (units, casus belli, peace treaties, ...), stored generically."),
    "Bookmark": ("Bookmark", None, "A start date offered in the game's menu (common/bookmarks)."),
    "ProvinceName": ("Cultural province name", None, "A province's name for a particular culture or culture group (common/province_names)."),
    "Dlc": ("DLC", None, "A downloadable content pack named in has_dlc conditions."),
    "Define": ("Define", None, "A game constant from common/defines.lua, e.g. NCountry.BASE_TAX..."),
    "DefineOverride": ("Define override", None, "A difficulty-level override of a define (common/defines/*.lua)."),
    # --- geography ---------------------------------------------------------
    "Province": ("Province", None, "A map province (land, sea, lake, or wasteland)."),
    "Area": ("Area", None, "A state-sized group of provinces (map/area.txt)."),
    "Region": ("Region", None, "A group of areas (map/region.txt)."),
    "SuperRegion": ("Super-region", None, "A group of regions (map/superregion.txt)."),
    "Continent": ("Continent", None, "map/continent.txt."),
    "ColonialRegion": ("Colonial region", None, "common/colonial_regions."),
    "TradeNode": ("Trade node", None, "common/tradenodes."),
    "Terrain": ("Terrain", "ModifierSource", "A terrain category from map/terrain.txt."),
    "Climate": ("Climate", None, "A climate, winter, or monsoon class from map/climate.txt."),
    # --- people and politics ---------------------------------------------
    "Culture": ("Culture", None, ""),
    "CultureGroup": ("Culture group", None, ""),
    "Religion": ("Religion", "ModifierSource", ""),
    "ReligionGroup": ("Religion group", None, ""),
    "TechnologyGroup": ("Technology group", None, "common/technology.txt groups."),
    "GovernmentType": ("Government type", None, "common/governments."),
    "Country": ("Country", None, "A country tag."),
    "Monarch": ("Monarch", None, "A ruler or heir from country history."),
    "SubjectRelation": ("Subject relation", None, "An overlord-subject relation in force on the snapshot date."),
    "Alliance": ("Alliance", None, ""),
    "RoyalMarriage": ("Royal marriage", None, ""),
    "Guarantee": ("Guarantee", None, ""),
    "War": ("War", None, "A war in progress on the snapshot date (history/wars)."),
    "Dataset": ("Dataset", None, "Metadata about a generated file."),
}

# Modifier source kinds: folder -> (class, label, comment). Each becomes a
# subclass of ModifierSource. Kept in sync with modifiers.SOURCE_SPECS.
SOURCE_CLASSES: dict[str, tuple[str, str]] = {}

# name: (kind, domain, range, label, comment); kind is "obj" or "data"
PROPERTIES: dict[str, tuple[str, str | None, str | None, str]] = {
    # modifier catalogue
    "key": ("data", None, XSD + "string", "The identifier used in the game's script."),
    "scope": ("data", "ModifierKey", XSD + "string", "country, province, or unique, from the wiki section the key is listed in."),
    "effectType": ("data", "ModifierKey", XSD + "string", "Additive, Multiplicative, or Constant, from the wiki."),
    "category": ("data", None, XSD + "string", "Wiki section (Military, Economy, ...) for modifier keys; monarch power or category for other things."),
    "versionAdded": ("data", "ModifierKey", XSD + "string", "Game version that introduced the modifier, from the wiki."),
    "exampleScript": ("data", "ModifierKey", XSD + "string", "Example line from the wiki."),
    "inWikiCatalogue": ("data", "ModifierKey", XSD + "boolean", "Whether the wiki's modifier list includes this key."),
    "removedPerWiki": ("data", "ModifierKey", XSD + "boolean", "Listed under the wiki's Removed modifiers section."),
    "inGameData": ("data", "ModifierKey", XSD + "boolean", "Whether any game file uses this key in a modifier block."),
    # sources, blocks, grants
    "sourceKind": ("data", None, XSD + "string", "The kind of definition, from the folder it came from (e.g. privilege, building)."),
    "definedIn": ("data", None, XSD + "string", "Path of the game file, relative to the install folder."),
    "partOf": ("obj", None, None, "Structural parent: idea to idea group, religion to group, mission to series, option to event, ..."),
    "hasBlock": ("obj", "ModifierSource", "ModifierBlock", ""),
    "inSource": ("obj", "ModifierBlock", "ModifierSource", ""),
    "path": ("data", None, XSD + "string", "Script path to the block or effect inside its definition, e.g. tier_2/province_modifiers."),
    "appliesTo": ("data", "ModifierBlock", XSD + "string", "Who the block applies to, inferred from its container key: country, province, area, overlord, subject, emperor, member, elector, ..."),
    "grants": ("obj", "ModifierSource", "ModifierGrant", "Shortcut from a source to each of its grants."),
    "inBlock": ("obj", "ModifierGrant", "ModifierBlock", ""),
    "modifier": ("obj", "ModifierGrant", "ModifierKey", ""),
    "value": ("data", "ModifierGrant", None, "Number (xsd:decimal or xsd:integer) or boolean."),
    "affects": ("obj", "ModifierSource", "ModifierKey", "Shortcut: the source has a grant of this key."),
    # conditions
    "condition": ("obj", None, "Condition", "A condition on a source, block, or scripted grant."),
    "role": ("data", "Condition", XSD + "string", "The script key: potential, trigger, allow, limit, ..."),
    "script": ("data", None, XSD + "string", "The condition block (or a trigger's block argument) as normalised script text."),
    "references": ("obj", "Condition", None, "An entity mentioned in the condition."),
    "referencesNegated": ("obj", "Condition", None, "An entity mentioned inside an odd number of NOT/NOR blocks."),
    "usesTrigger": ("obj", "Condition", "Trigger", ""),
    # scripted grants
    "grantedBy": ("obj", "ScriptedGrant", None, "The script object whose effect applies the modifier."),
    "appliesModifier": ("obj", "ScriptedGrant", "ModifierSource", "The named modifier (usually an event modifier) applied."),
    "effect": ("data", "ScriptedGrant", XSD + "string", "The effect used, e.g. add_country_modifier."),
    "duration": ("data", "ScriptedGrant", XSD + "integer", "Days; -1 means until removed."),
    "hidden": ("data", "ScriptedGrant", XSD + "boolean", ""),
    "scopePath": ("data", "ScriptedGrant", XSD + "string", "Scope changes between the script object and the effect, e.g. every_owned_province."),
    "callsScriptedEffect": ("obj", "ScriptObject", "ScriptedEffect", ""),
    "modifierNameTemplate": ("data", "ScriptedGrant", XSD + "string", "A parameterised modifier name such as $name$_level_1, inside a scripted effect."),
    "effectScript": ("data", "ScriptedGrant", XSD + "string", "The whole effect block as normalised script text."),
    "target": ("data", "ScriptedGrant", XSD + "string", "country, province, or ruler, from the effect used."),
    "requiresMission": ("obj", "Mission", "Mission", ""),
    "national": ("data", "IdeaGroup", XSD + "boolean", "National (free) idea group."),
    "ideaRole": ("data", "Idea", XSD + "string", "traditions, ambition, start, bonus, or idea."),
    "ideaIndex": ("data", "Idea", XSD + "integer", "Position of the idea in its group, 1-7."),
    "level": ("data", None, XSD + "integer", ""),
    "year": ("data", None, XSD + "integer", ""),
    "previous": ("obj", "Technology", "Technology", "The previous technology level."),
    "eventId": ("data", "Event", XSD + "string", ""),
    "bookmark": ("obj", "Snapshot", "Bookmark", "The bookmark that starts on this date, if any."),
    "isDefaultSnapshot": ("data", None, XSD + "boolean", ""),
    "latex": ("data", "WikiFormula", XSD + "string", "The formula as LaTeX, verbatim from the wiki page source."),
    "wikiPage": ("data", "WikiFormula", XSD + "string", ""),
    "wikiSection": ("data", "WikiFormula", XSD + "string", ""),
    "checkedForVersion": ("data", "WikiFormula", XSD + "string", "Game version the wiki section says it was last verified for."),
    "source": ("data", None, XSD + "anyURI", "URL of the wiki revision this came from."),
    "valueScope": ("data", "DerivedValue", XSD + "string", "province, country, trade node, or battle."),
    "formulaText": ("data", "DerivedValue", XSD + "string", "The formula in plain text."),
    "formula": ("obj", "DerivedValue", "WikiFormula", ""),
    "curation": ("data", "DerivedValue", XSD + "string", ""),
    "dependsOn": ("obj", "DerivedValue", None, "A modifier key, define, province or country property, or another derived value this value is computed from."),
    "refersTo": ("obj", "MechanicDefinition", None, "An entity a field of the definition names."),
    "basePrice": ("data", "TradeGood", XSD + "decimal", "Base price from common/prices."),
    "province": ("obj", None, "Province", ""),
    "centre": ("obj", "Bookmark", "Province", "Where the map is centred."),
    "featuredCountry": ("obj", "Bookmark", "Country", "A country the bookmark offers to play."),
    "description": ("data", None, "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString", "Description text from English localisation."),
    "descriptionKey": ("data", None, XSD + "string", "The localisation key the description came from."),
    "mapX": ("data", "Province", XSD + "decimal", "City position on the map (map/positions.txt), in pixels of provinces.bmp from the left."),
    "mapY": ("data", "Province", XSD + "decimal", "City position, in pixels from the bottom edge (EU4's map coordinates)."),
    "culturalName": ("obj", "Province", "ProvinceName", ""),
    "nameFor": ("obj", "ProvinceName", None, "The culture, culture group, or country tag the name applies to."),
    "flagPath": ("data", "Country", XSD + "string", "Where EU4 keeps the country's flag (gfx/flags/<TAG>.tga); the image is not included."),
    "existsAtSnapshot": ("data", "Country", XSD + "boolean", "Owns at least one province on the snapshot date."),
    "usesEffect": ("obj", None, "Effect", "An effect keyword the script object's effect blocks use."),
    "effectReferences": ("obj", None, None, "An entity named by one of the script object's effects (a province it cores, a religion it converts to, ...)."),
    "triggersEvent": ("obj", None, "Event", "Shortcut: the script object can fire this event."),
    "triggeredBy": ("obj", "EventTrigger", None, ""),
    "event": ("obj", "EventTrigger", "Event", ""),
    "delayDays": ("data", "EventTrigger", XSD + "integer", "Fixed delay before the event fires."),
    "randomDays": ("data", "EventTrigger", XSD + "integer", "Additional random delay, up to this many days."),
    "weight": ("data", "EventTrigger", XSD + "integer", "Weight in an on-action random_events list."),
    "appliedBy": ("obj", "ValueEffect", None, "The script object whose effect this is."),
    "amount": ("data", None, None, "The amount of a value effect, or N for an AtLeastN condition node."),
    "root": ("obj", "Condition", "ConditionNode", "Top of the condition's logic tree."),
    "operand": ("obj", "ConditionNode", "ConditionNode", ""),
    "position": ("data", "ConditionNode", XSD + "integer", "Order among its parent's operands."),
    "scopeKey": ("data", "ScopeChange", XSD + "string", "The scope keyword, e.g. any_owned_province, FRA, capital_scope."),
    "scopeTarget": ("obj", "ScopeChange", None, "The entity a scope change names, when it names one (a country tag, province, region, ...)."),
    "trigger": ("obj", "TriggerCall", "Trigger", ""),
    "operator": ("data", "TriggerCall", XSD + "string", "As written: =, <, >, <=, >=, !=."),
    "comparison": ("data", "TriggerCall", XSD + "string", "Inferred meaning: equals, atLeast (numeric =), lessThan, greaterThan, ..., or parameters for block arguments."),
    "argument": ("data", "TriggerCall", None, ""),
    "argumentRef": ("obj", "TriggerCall", None, "The entity the argument names, when it names one."),
    "defineGroup": ("data", "Define", XSD + "string", "NGame, NEconomy, NMilitary, ..."),
    "textValue": ("data", None, XSD + "string", "A non-numeric value, kept as text."),
    "overrides": ("obj", "DefineOverride", "Define", ""),
    "difficulty": ("data", "DefineOverride", XSD + "string", ""),
    "eventScope": ("data", "Event", XSD + "string", "country_event or province_event."),
    "optionIndex": ("data", "EventOption", XSD + "integer", ""),
    # geography
    "provinceId": ("data", "Province", XSD + "integer", ""),
    "colour": ("data", None, XSD + "string", "Hex colour from the game files."),
    "isWater": ("data", "Province", XSD + "boolean", "Sea or lake."),
    "isLake": ("data", "Province", XSD + "boolean", ""),
    "isImpassable": ("data", "Province", XSD + "boolean", "Wasteland (climate.txt impassable)."),
    "inArea": ("obj", "Province", "Area", ""),
    "inRegion": ("obj", "Area", "Region", ""),
    "inSuperRegion": ("obj", "Region", "SuperRegion", ""),
    "inContinent": ("obj", "Province", "Continent", ""),
    "inColonialRegion": ("obj", "Province", "ColonialRegion", ""),
    "inTradeNode": ("obj", "Province", "TradeNode", ""),
    "terrain": ("obj", "Province", "Terrain", ""),
    "climate": ("obj", "Province", "Climate", "tropical, arid, or arctic; absent means temperate."),
    "winter": ("obj", "Province", "Climate", ""),
    "monsoon": ("obj", "Province", "Climate", ""),
    "adjacentTo": ("obj", "Province", "Province", "Shares a border on provinces.bmp."),
    "straitTo": ("obj", "Province", "Province", "Connected by a strait (map/adjacencies.csv)."),
    "location": ("obj", "TradeNode", "Province", ""),
    "isInland": ("data", "TradeNode", XSD + "boolean", ""),
    "isEndNode": ("data", "TradeNode", XSD + "boolean", ""),
    "flowsTo": ("obj", "TradeNode", "TradeNode", "Downstream trade node."),
    "inCultureGroup": ("obj", "Culture", "CultureGroup", ""),
    "inReligionGroup": ("obj", "Religion", "ReligionGroup", ""),
    # 1444 province state
    "owner": ("obj", "Province", "Country", ""),
    "controller": ("obj", "Province", "Country", ""),
    "core": ("obj", "Province", "Country", ""),
    "claim": ("obj", "Province", "Country", ""),
    "culture": ("obj", None, "Culture", ""),
    "religion": ("obj", None, "Religion", ""),
    "baseTax": ("data", "Province", XSD + "integer", ""),
    "baseProduction": ("data", "Province", XSD + "integer", ""),
    "baseManpower": ("data", "Province", XSD + "integer", ""),
    "tradeGood": ("obj", "Province", None, ""),
    "isHreMember": ("data", "Province", XSD + "boolean", ""),
    "isCity": ("data", "Province", XSD + "boolean", ""),
    "cityName": ("data", "Province", XSD + "string", ""),
    "centreOfTrade": ("data", "Province", XSD + "integer", "Centre of trade level."),
    "nativeSize": ("data", "Province", XSD + "integer", ""),
    "nativeFerocity": ("data", "Province", None, ""),
    "nativeHostileness": ("data", "Province", None, ""),
    "discoveredBy": ("obj", "Province", None, "A technology group, or occasionally a country, that starts with the province discovered."),
    "hasBuilding": ("obj", "Province", None, ""),
    "hasModifier": ("obj", None, "ModifierSource", "A named modifier present on the snapshot date."),
    # 1444 country state
    "tag": ("data", "Country", XSD + "string", ""),
    "government": ("obj", "Country", "GovernmentType", ""),
    "governmentRank": ("data", "Country", XSD + "integer", "1 duchy, 2 kingdom, 3 empire."),
    "hasReform": ("obj", "Country", None, ""),
    "technologyGroup": ("obj", "Country", "TechnologyGroup", ""),
    "primaryCulture": ("obj", "Country", "Culture", ""),
    "acceptedCulture": ("obj", "Country", "Culture", ""),
    "capital": ("obj", "Country", "Province", ""),
    "isElector": ("data", "Country", XSD + "boolean", ""),
    "isHreEmperor": ("data", "Country", XSD + "boolean", ""),
    "isCelestialEmperor": ("data", "Country", XSD + "boolean", ""),
    "ruler": ("obj", "Country", "Monarch", ""),
    "heir": ("obj", "Country", "Monarch", ""),
    "dynasty": ("data", "Monarch", XSD + "string", ""),
    "adm": ("data", "Monarch", XSD + "integer", ""),
    "dip": ("data", "Monarch", XSD + "integer", ""),
    "mil": ("data", "Monarch", XSD + "integer", ""),
    "birthDate": ("data", "Monarch", XSD + "date", ""),
    "startDate": ("data", None, XSD + "date", ""),
    "endDate": ("data", None, XSD + "date", ""),
    # diplomacy
    "overlord": ("obj", "SubjectRelation", "Country", ""),
    "subject": ("obj", "SubjectRelation", "Country", ""),
    "subjectType": ("obj", "SubjectRelation", None, ""),
    "overlordOf": ("obj", "Country", "Country", "Shortcut for a SubjectRelation."),
    "bordersCountry": ("obj", "Country", "Country", "Shares a land border on the snapshot date (derived from adjacency and owners)."),
    "party": ("obj", None, "Country", "A participant in an alliance or royal marriage."),
    "alliedWith": ("obj", "Country", "Country", "Shortcut, symmetric."),
    "royalMarriageWith": ("obj", "Country", "Country", "Shortcut, symmetric."),
    "guarantor": ("obj", "Guarantee", "Country", ""),
    "guaranteed": ("obj", "Guarantee", "Country", ""),
    "attacker": ("obj", "War", "Country", ""),
    "defender": ("obj", "War", "Country", ""),
    "warLeader": ("obj", "War", "Country", "Original attacker or defender leader."),
    # dataset metadata
    "snapshotDate": ("data", None, XSD + "date", "The date history files were resolved to."),
    "gameVersion": ("data", "Dataset", XSD + "string", ""),
    "builderVersion": ("data", "Dataset", XSD + "string", ""),
}

SYMMETRIC = {"adjacentTo", "straitTo", "alliedWith", "royalMarriageWith", "bordersCountry"}

# SHACL: class -> list of (property, min, max, datatype-or-class)
SHAPES: dict[str, list[tuple[str, int | None, int | None, str | None]]] = {
    "ModifierKey": [("key", 1, 1, XSD + "string")],
    "ModifierGrant": [("modifier", 1, 1, "ModifierKey"), ("value", 1, 1, None), ("inBlock", 1, 1, "ModifierBlock")],
    "ModifierBlock": [("inSource", 1, 1, None), ("path", 1, 1, XSD + "string")],
    "Condition": [("role", 1, 1, XSD + "string"), ("script", 1, 1, XSD + "string"), ("root", 0, 1, "ConditionNode")],
    "TriggerCall": [("key", 1, 1, XSD + "string"), ("operator", 1, 1, XSD + "string"), ("position", 1, 1, XSD + "integer")],
    "ScriptedGrant": [("grantedBy", 1, 1, None), ("appliesModifier", 0, 1, None), ("effect", 1, 1, XSD + "string")],
    "EventTrigger": [("triggeredBy", 1, 1, None), ("event", 1, 1, "Event")],
    "ValueEffect": [("appliedBy", 1, 1, None), ("effect", 1, 1, XSD + "string"), ("amount", 1, 1, None)],
    "Define": [("key", 1, 1, XSD + "string"), ("defineGroup", 1, 1, XSD + "string")],
    "DerivedValue": [("formulaText", 1, 1, XSD + "string"), ("formula", 0, 1, "WikiFormula")],
    "WikiFormula": [("latex", 1, 1, XSD + "string"), ("wikiPage", 1, 1, XSD + "string")],
    "Province": [("provinceId", 1, 1, XSD + "integer"), ("owner", 0, 1, "Country"), ("controller", 0, 1, "Country"),
                 ("inArea", 0, 1, "Area"), ("baseTax", 0, 1, XSD + "integer")],
    "Country": [("tag", 1, 1, XSD + "string"), ("capital", 0, 1, "Province"), ("religion", 0, 1, "Religion"),
                ("primaryCulture", 0, 1, "Culture"), ("ruler", 0, 1, "Monarch")],
    "Area": [("inRegion", 0, 1, "Region")],
    "SubjectRelation": [("overlord", 1, 1, "Country"), ("subject", 1, 1, "Country")],
    "TradeNode": [("location", 0, 1, "Province")],
}


def register_source_class(name: str, label: str, comment: str) -> None:
    SOURCE_CLASSES[name] = (label, comment)


def emit(ds: Dataset) -> None:
    g = G_ONT
    oiri = ont("")[:-1]  # the ontology IRI without the trailing '#'
    ds.type(oiri, OWL + "Ontology", g)
    ds.add(oiri, RDFS + "label", Lit("EU4 graph ontology", lang="en"), g)
    ds.add(oiri, RDFS + "comment", Lit(
        "Classes and properties for the modifiers, script, mechanics, map, and political snapshots of Europa Universalis IV, "
        "as extracted from the game files and the EU4 wiki.", lang="en"), g)
    all_classes = dict(CLASSES)
    for name, (label, comment) in SOURCE_CLASSES.items():
        if name not in all_classes:
            all_classes[name] = (label, "ModifierSource", comment)
    for name, (label, parent, comment) in all_classes.items():
        c = ont(name)
        ds.type(c, OWL + "Class", g)
        ds.label(c, label, g)
        if comment:
            ds.add(c, RDFS + "comment", Lit(comment, lang="en"), g)
        if parent:
            ds.link(c, RDFS + "subClassOf", ont(parent), g)
        ds.link(c, RDFS + "isDefinedBy", oiri, g)
    for name, (kind, dom, rng, comment) in PROPERTIES.items():
        p = ont(name)
        ds.type(p, OWL + ("ObjectProperty" if kind == "obj" else "DatatypeProperty"), g)
        if name in SYMMETRIC:
            ds.type(p, OWL + "SymmetricProperty", g)
        label = "".join(" " + ch.lower() if ch.isupper() else ch for ch in name)
        ds.label(p, label, g)
        if comment:
            ds.add(p, RDFS + "comment", Lit(comment, lang="en"), g)
        if dom:
            ds.link(p, RDFS + "domain", ont(dom), g)
        if rng:
            ds.link(p, RDFS + "range", rng if rng.startswith("http") else ont(rng), g)
        ds.link(p, RDFS + "isDefinedBy", oiri, g)


def emit_shapes(ds: Dataset) -> None:
    g = G_SHAPES
    for cls, props in SHAPES.items():
        shape = ont(cls + "Shape")
        ds.type(shape, SH + "NodeShape", g)
        ds.link(shape, SH + "targetClass", ont(cls), g)
        for i, (prop, mn, mx, rng) in enumerate(props):
            ps = ont(f"{cls}Shape-{prop}")
            ds.link(shape, SH + "property", ps, g)
            ds.link(ps, SH + "path", ont(prop), g)
            if mn:
                ds.add(ps, SH + "minCount", Lit(mn), g)
            if mx is not None:
                ds.add(ps, SH + "maxCount", Lit(mx), g)
            if rng and rng.startswith(XSD):
                ds.link(ps, SH + "datatype", rng, g)
            elif rng:
                ds.link(ps, SH + "class", ont(rng), g)
