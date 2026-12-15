"""Validate neo4j/*.csv against the neo4j-admin header rules we rely on, without Neo4j:
column counts, typed values, unique IDs, and that every relationship endpoint exists."""

import csv
import re
import sys
from pathlib import Path

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def check_value(t: str, v: str) -> bool:
    if v == "":
        return True
    base, arr = (t[:-2], True) if t.endswith("[]") else (t, False)
    for part in (v.split("|") if arr else [v]):
        if base == "long" and not re.fullmatch(r"-?\d+", part):
            return False
        if base == "double":
            try:
                float(part)
            except ValueError:
                return False
        if base == "boolean" and part not in ("true", "false"):
            return False
        if base == "date" and not DATE.match(part):
            return False
    return True


def main(folder: Path) -> int:
    errors = 0
    ids = set()
    with open(folder / "nodes.csv", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        header = next(r)
        types = [h.split(":", 1)[1] if ":" in h else "string" for h in header]
        for n, row in enumerate(r, 2):
            if len(row) != len(header):
                print(f"nodes.csv:{n}: {len(row)} columns, expected {len(header)}")
                errors += 1
                continue
            if row[0] in ids:
                print(f"nodes.csv:{n}: duplicate id {row[0]}")
                errors += 1
            ids.add(row[0])
            for h, t, v in zip(header[3:], types[3:], row[3:]):
                if not check_value(t, v):
                    print(f"nodes.csv:{n}: {h} = {v!r}")
                    errors += 1
    rel_types = set()
    with open(folder / "relationships.csv", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        header = next(r)
        types = [h.split(":", 1)[1] if ":" in h else "string" for h in header]
        for n, row in enumerate(r, 2):
            if len(row) != len(header):
                print(f"relationships.csv:{n}: {len(row)} columns")
                errors += 1
                continue
            for end in row[:2]:
                if end not in ids:
                    print(f"relationships.csv:{n}: unknown node {end}")
                    errors += 1
            rel_types.add(row[2])
            for h, t, v in zip(header[3:], types[3:], row[3:]):
                if not check_value(t, v):
                    print(f"relationships.csv:{n}: {h} = {v!r}")
                    errors += 1
            if errors > 20:
                break
    print(f"{len(ids)} nodes, {len(rel_types)} relationship types, {errors} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
