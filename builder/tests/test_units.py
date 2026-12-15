"""Unit tests for history resolution, condition references, and the wiki table parser."""

from eu4graph import pdx
from eu4graph.geo import resolve
from eu4graph.wiki import parse_tables

START = (1444, 11, 11)


def test_history_dated_blocks_apply_up_to_start():
    root = pdx.parse("""
owner = FRA
base_tax = 6
add_core = FRA
1420.5.12 = { owner = ENG add_core = ENG }
1429.1.1 = { owner = FRA remove_core = ENG }
1444.11.11 = { base_tax = 7 }
1444.11.12 = { base_tax = 99 }
1500.1.1 = { owner = BUR }
1400.1.1 = { add_core = CHP }
""")
    sc, lists, _ = resolve(root, START)
    assert sc["owner"] == "FRA"          # ceded in 1420, retaken in 1429
    assert sc["base_tax"] == 7.0         # the start date counts, the day after does not
    assert lists["core"] == ["FRA", "CHP"]  # out-of-order blocks are sorted; ENG added then removed


def test_history_earlier_date_and_blocks():
    root = pdx.parse('1420.5.12 = { owner = ENG }\n1422.1.1 = { monarch = { name = "X" } }')
    sc, _, blocks = resolve(root, (1425, 1, 1))
    assert sc["owner"] == "ENG"
    assert blocks["monarch"][1] == (1422, 1, 1)


def test_wiki_table_parser():
    text = """
== Country modifiers ==
=== Military ===
{| class="wikitable sortable" width="100%"
! width="20%" | Modifier
! width="20%" | Example
! width="30%" | Description
! width="10%" | Effect type
! width="10%" | Version added
|-
|army_tradition
|<code>army_tradition = 1</code>
|Adds to the rate of [[army tradition]] gained each year.
|Additive
|1.1
|-
| discipline || <code>discipline = 0.05</code> || {{icon|discipline}} Modifies discipline. || Multiplicative || 1.1
|}
== Province modifiers ==
=== Economy ===
{| class="wikitable"
! Modifier !! Example !! Description !! Effect type !! Version added
|-
|local_tax_modifier
|<code>local_tax_modifier = 0.1</code>
|Tax.
|Multiplicative
|1.1
|}
"""
    rows = parse_tables(text)
    assert [(r.key, r.scope, r.category, r.effect_type) for r in rows] == [
        ("army_tradition", "country", "Military", "additive"),
        ("discipline", "country", "Military", "multiplicative"),
        ("local_tax_modifier", "province", "Economy", "multiplicative"),
    ]
    assert rows[0].description == "Adds to the rate of army tradition gained each year."
    assert rows[1].description == "Modifies discipline."
    assert rows[0].example == "army_tradition = 1"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
