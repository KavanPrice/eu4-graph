from eu4graph import pdx


def test_basic_and_repeated_keys():
    b = pdx.parse('a = 1\nb = { c = yes d = -0.25 }\na = "two words" # comment\n')
    assert b.get_all("a") == [1.0, "two words"]
    inner = b.get("b")
    assert inner.get("c") is True and inner.get("d") == -0.25


def test_bare_lists_dates_and_operators():
    b = pdx.parse("x = { 1 2 3 }\n1444.11.11 = { owner = FRA }\nt = { tax > 0.5 dev >= 10 }")
    assert b.get("x").bare() == [1.0, 2.0, 3.0]
    assert b.get("1444.11.11").get("owner") == "FRA"
    ops = [(e.key, e.op) for e in b.get("t")]
    assert ops == [("tax", ">"), ("dev", ">=")]


def test_stray_brace_and_bom():
    b = pdx.parse("﻿a = { b = 1 }\n}\nc = 2")
    assert b.get("c") == 2.0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
