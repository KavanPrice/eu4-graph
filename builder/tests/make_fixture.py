"""Generate a tiny SYNTHETIC game directory in EU4's file layout and syntax.

The values are made up to exercise the builder; they are not EU4's numbers.
"""

import sys
from pathlib import Path

from PIL import Image

FILES = {
    "launcher-settings.json": '{"rawVersion": "fixture-1.0"}',
    # ---------------------------------------------------------------- modifiers
    "common/ideas/00_basic_ideas.txt": """
economic_ideas = {
\tcategory = ADM
\tstart = { global_tax_modifier = 0.1 }
\tbonus = { production_efficiency = 0.1 }
\tbureaucracy = { global_tax_modifier = 0.05 stability_cost_modifier = -0.1 }
\tai_will_do = { factor = 1 modifier = { factor = 2 stability = 2 } }
}
}  # stray closing brace, as found in some real files
""",
    "common/ideas/00_country_ideas.txt": """
FRA_ideas = {
\tstart = { land_morale = 0.1 may_recruit_female_generals = yes }
\tbonus = { discipline = 0.05 }
\ttrigger = { tag = FRA }
\tfree = yes
\tfra_army = { discipline = 0.05 land_morale = 0.1 }
}
""",
    "common/policies/00_adm.txt": """
the_economic_policy = {
\tmonarch_power = ADM
\tallow = { full_idea_group = economic_ideas NOT = { religion = catholic } }
\tglobal_tax_modifier = 0.05
\teffect = { }
\tai_will_do = { factor = 1 }
}
""",
    "common/technologies/adm.txt": """
monarch_power = ADM
ahead_of_time = { adm_tech_cost_modifier = -0.1 }
technology = { year = 1400 expects_institution = { feudalism = 0.5 } }
technology = { year = 1430 enable = temple global_tax_modifier = 0.05 }
""",
    "common/estate_privileges/00_privileges.txt": """
estate_nobles_land_rights = {
\tland_share = 5
\tcan_select = { always = yes }
\tbenefits = { governing_capacity = 100 }
\tconditional_modifier = {
\t\ttrigger = { has_idea_group = economic_ideas }
\t\tmodifier = { global_tax_modifier = 0.02 secret_new_modifier = 1 }
\t}
\ton_granted = { add_country_modifier = { name = renaissance_patron duration = 365 } }
}
""",
    "common/buildings/00_buildings.txt": """
temple = {
\tcost = 100
\ttime = 12
\tmodifier = { local_tax_modifier = 0.4 }
}
""",
    "common/event_modifiers/00_event_modifiers.txt": """
renaissance_patron = {
\tpicture = "patron"
\tglobal_tax_modifier = 0.05
\tprestige = 1
}
""",
    "common/static_modifiers/00_static_modifiers.txt": "war_exhaustion = { land_morale = -0.02 }\n",
    "common/religions/00_religion.txt": """
christian = {
\tcenter_of_religion = 3
\tcatholic = {
\t\tcolor = { 204 204 0 }
\t\ticon = 1
\t\tcountry = { tolerance_own = 1 }
\t}
}
""",
    "common/tradegoods/00_tradegoods.txt": "cloth = { modifier = { trade_efficiency = 0.1 } province = { local_production_efficiency = 0.1 } }\n",
    "common/scripted_triggers/00_triggers.txt": "is_big_country = { num_of_cities = 10 }\n",
    "common/scripted_effects/00_effects.txt": "give_patron = { add_country_modifier = { name = renaissance_patron duration = 3650 } }\n",
    # ---------------------------------------------------------------- script
    "events/test.txt": """
namespace = test
country_event = {
\tid = test.1
\ttitle = test.1.t
\ttrigger = { tag = FRA is_big_country = yes }
\toption = {
\t\tname = test.1.a
\t\tif = { limit = { NOT = { religion = catholic } } add_country_modifier = { name = renaissance_patron duration = 730 } }
\t\tevery_owned_province = { add_province_modifier = { name = missing_modifier duration = -1 } }
\t}
\toption = { name = test.1.b give_patron = yes country_event = { id = test.2 days = 30 random = 10 } add_prestige = 10 }
}
country_event = {
\tid = test.2
\ttitle = test.2.t
\tis_triggered_only = yes
\ttrigger = { OR = { tag = FRA tag = ENG } NOT = { stability = 2 } calc_true_if = { amount = 2 adm_tech = 3 dip_tech = 3 mil_tech = 3 } }
\toption = { name = test.2.a add_stability = 1 }
}
""",
    "common/on_actions/00_on_actions.txt": "on_startup = { events = { test.1 } random_events = { 100 = test.2 0 = 0 } }\n",
    "decisions/test.txt": """
country_decisions = {
\tbecome_patron = {
\t\tpotential = { tag = FRA has_dlc = "Art of War" }
\t\tallow = { adm_tech = 1 }
\t\teffect = { add_country_modifier = { name = renaissance_patron duration = -1 } }
\t}
}
""",
    "missions/test.txt": """
fra_missions = {
\tslot = 1
\tgeneric = no
\tpotential = { tag = FRA }
\tfra_first = { icon = x required_missions = { } trigger = { stability = 1 } effect = { add_country_modifier = { name = renaissance_patron duration = 9125 } } }
\tfra_second = { icon = x required_missions = { fra_first } trigger = { } effect = { } }
}
""",
    # ---------------------------------------------------------------- defines and mechanics
    "common/defines.lua": """NDefines = {

NCountry = {
\tLAND_FORCELIMIT_EXTRA_COST_FACTOR = 1,\t-- extra expense for being above forcelimit
\tNAVAL_FORCELIMIT_EXTRA_COST_FACTOR = 1,
\t-- the yearly corruption per tech level behind
\tLAGGINGTECH_CORRUPTION = 0.1,
\tLAGGINGTECH_CORRUPTION_MAX = 2.0,
\tADVISOR_COST_INCREASE_PER_YEAR = 0.005,
},

NEconomy = {
\tADVISOR_COST = 1.0,\t-- Advisor cost modifier
\tCAPITAL_MAX_AUTONOMY = 0,
\tCOLONIAL_MAINTENANCE_FACTOR = 1,
\tLAND_MAINTENANCE_FACTOR = 0.2,
},

NMilitary = {
\tCOMBAT_DICE_SIDE = 10,
\tBATTLE_DAILY_MORALE_DAMAGE = 0.01,
},

}
""",
    "common/defines/difficulty_hard.lua": "NDefines.NEconomy.ADVISOR_COST = 1.5\n",
    "common/cb_types/00_cb.txt": "cb_core = { valid_for_subject = no prerequisites = { is_core = FROM } war_goal = take_core }\n",
    "common/wargoal_types/00_wargoal.txt": "take_core = { type = take_province badboy_factor = 0.75 allowed_provinces = { is_core = ROOT } }\n",
    "common/peace_treaties/00_peace.txt": "po_annex = { power_projection = humiliated_rival is_visible = { always = yes } }\n",
    "common/prices/00_prices.txt": "cloth = { base_price = 3 }\n",
    "common/units/western_medieval_infantry.txt": "type = infantry\nunit_type = western\nmaneuver = 1\noffensive_morale = 0\n",
    "common/bookmarks/test.txt": 'bookmark = { name = "TEST_1444" date = 1444.11.11 center = 1 country = FRA easy_country = ENG }\n',
    "common/bookmarks/test2.txt": 'bookmark = { name = "TEST_1453" date = 1453.5.29 center = 2 country = FRA }\n',
    "map/positions.txt": "1={\n\tposition={\n\t\t3085.000 1723.000 3086.000 1730.000\n\t}\n}\n",
    "common/province_names/breton.txt": '3 = "Breizh"\n',
    # ---------------------------------------------------------------- map & history
    "common/country_tags/00_countries.txt": 'FRA = "countries/France.txt"\nENG = "countries/England.txt"\nBRI = "countries/Brittany.txt"\nBUR = "countries/Burgundy.txt"\n',
    "common/countries/France.txt": "color = { 20 50 210 }\n",
    "common/countries/England.txt": "color = { 193 26 14 }\n",
    "common/countries/Brittany.txt": "color = { 0 0 0 }\n",
    "common/countries/Burgundy.txt": "color = { 120 80 30 }\n",
    "common/cultures/00_cultures.txt": "french = { male_names = { Jean } cosmopolitan_french = { primary = FRA male_names = { Louis } } breton = { } }\n",
    "common/technology.txt": "groups = { western = { start_level = 3 } }\n",
    "common/governments/00_governments.txt": "monarchy = { } republic = { }\n",
    "common/tradenodes/00_tradenodes.txt": "paris_node = { location = 1 members = { 1 2 3 } outgoing = { name = channel_node } }\nchannel_node = { location = 6 members = { 4 5 6 } end = yes }\n",
    "common/colonial_regions/00_colonial_regions.txt": "",
    "history/countries/FRA - France.txt": """
government = monarchy
add_government_reform = feudal_monarchy
technology_group = western
primary_culture = cosmopolitan_french
add_accepted_culture = breton
religion = catholic
capital = 1
1380.9.16 = { monarch = { name = "Charles VI" dynasty = "de Valois" adm = 1 dip = 1 mil = 1 } }
1403.2.22 = { heir = { name = "Charles" monarch_name = "Charles VII" dynasty = "de Valois" } }
1422.10.21 = { monarch = { name = "Charles VII" dynasty = "de Valois" birth_date = 1403.2.22 adm = 2 dip = 3 mil = 2 } }
1423.7.3 = { heir = { name = "Louis" monarch_name = "Louis XI" dynasty = "de Valois" } }
1450.1.1 = { capital = 2 }
""",
    "history/countries/ENG - England.txt": "government = monarchy\ncapital = 5\n",
    "history/provinces/1 - Paris.txt": "owner = FRA\ncontroller = FRA\nadd_core = FRA\nbase_tax = 6\nbase_production = 5\nbase_manpower = 4\ntrade_goods = cloth\nculture = cosmopolitan_french\nreligion = catholic\ndiscovered_by = western\ntemple = yes\n1420.1.1 = { controller = ENG }\n1437.1.1 = { controller = FRA }\n1500.1.1 = { base_tax = 8 }\n",
    "history/provinces/2 - Normandie.txt": "owner = FRA\nadd_core = FRA\nbase_tax = 4\n1420.1.1 = { owner = ENG add_core = ENG }\n1450.8.12 = { owner = FRA remove_core = ENG }\n",
    "history/provinces/3-Bretagne.txt": "owner = BRI\nadd_core = BRI\nbase_tax = 3\n",
    "history/provinces/4 - Flandre.txt": "owner = FRA\nbase_tax = 5\n1477.1.5 = { owner = HAB }\n1384.1.30 = { owner = BUR base_tax = 4 }\n",
    "history/provinces/5 - Kent.txt": "owner = ENG\nbase_tax = 3\n",
    "history/diplomacy/test.txt": """
vassal = { first = FRA second = BRI start_date = 1400.1.1 end_date = 1500.1.1 }
alliance = { first = ENG second = BUR start_date = 1420.1.1 end_date = 1435.9.21 }
alliance = { first = FRA second = BRI start_date = 1440.1.1 end_date = 1460.1.1 }
1437.12.9 = { emperor = BUR }
1452.1.1 = { emperor = FRA }
""",
    "history/wars/test.txt": 'name = "Test War"\n1444.1.1 = { add_attacker = ENG add_defender = FRA }\n',
    "map/default.map": "max_provinces = 7\nsea_starts = { 6 }\nlakes = { }\n",
    "map/area.txt": "ile_de_france_area = { 1 2 }\nbrittany_area = { color = { 1 2 3 } 3 }\nlow_countries_area = { 4 }\nhome_counties_area = { 5 }\n",
    "map/region.txt": "france_region = { areas = { ile_de_france_area brittany_area } }\nlow_countries_region = { areas = { low_countries_area } }\nbritish_isles_region = { areas = { home_counties_area } }\n",
    "map/superregion.txt": "europe_superregion = { france_region low_countries_region british_isles_region restrict_charter }\n",
    "map/continent.txt": "europe = { 1 2 3 4 5 }\n",
    "map/climate.txt": "mild_winter = { 1 2 }\nimpassable = { }\n",
    "map/terrain.txt": "categories = { farmlands = { movement_cost = 1.1 local_development_cost = -0.05 terrain_override = { 1 2 } } }\n",
    "map/adjacencies.csv": "From;To;Type;Through;start_x;start_y;stop_x;stop_y;adjacency_rule_name;Comment\n5;4;sea;6;-1;-1;-1;-1;;Dover strait\n-1;-1;;-1;-1;-1;-1;-1;-1;\n",
}

DEFINITION = (
    "province;red;green;blue;x;x\n"
    "1;10;10;10;Île-de-France;x\n2;20;20;20;Normandie;x\n3;30;30;30;Bretagne;x\n"
    "4;40;40;40;Flandre;x\n5;50;50;50;Kent;x\n6;60;60;60;English Channel;x\n"
)

LOCALISATION = (
    "l_english:\n"
    ' economic_ideas:0 "Economic Ideas"\n FRA_ideas:0 "French Ideas"\n fra_army:0 "§YArmée§! Royale"\n'
    ' FRA:0 "France"\n ENG:0 "England"\n PROV1:0 "Paris"\n test.1.t:0 "A Test Event"\n test.1.a:0 "Patronise"\n'
    ' become_patron_desc:0 "Fund the arts."\n TEST_1453_DESC:0 "The fall of Constantinople."\n'
    ' MODIFIER_GLOBAL_TAX_MODIFIER:0 "National Tax Modifier"\n'
    ' DIPLOMATIC_REPUTATION:0 "A long tooltip sentence. It should not become the label."\n'
)

GRID = [
    [5, 5, 6, 6, 6, 6],
    [6, 6, 6, 2, 2, 4],
    [3, 3, 2, 1, 1, 4],
    [3, 3, 1, 1, 1, 4],
]


def main(out: Path) -> None:
    for rel, text in FILES.items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text.lstrip("\n"), encoding="cp1252")
    (out / "map/definition.csv").write_bytes(DEFINITION.encode("cp1252"))
    loc = out / "localisation/fixture_l_english.yml"
    loc.parent.mkdir(parents=True, exist_ok=True)
    loc.write_bytes(b"\xef\xbb\xbf" + LOCALISATION.encode("utf-8"))
    img = Image.new("RGB", (len(GRID[0]), len(GRID)))
    for y, row in enumerate(GRID):
        for x, pid in enumerate(row):
            img.putpixel((x, y), (pid * 10,) * 3)
    img.save(out / "map/provinces.bmp")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
