from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXPECTED = json.loads((ROOT / "fixtures" / "m1" / "expected" / "surface-inventory.json").read_text(encoding="utf-8"))


def _load_ledger():
    path = ROOT / "compatibility" / "surface-ledger.json"
    if not path.is_file():
        return {"baselines": {}, "surfaces": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _surface_rows(ledger):
    for key in ("surfaces", "rows", "entries"):
        rows = ledger.get(key)
        if isinstance(rows, list):
            return rows
    return []


def _tokens(value):
    for text in _strings(value):
        yield from re.findall(r"[A-Za-z_][A-Za-z0-9_-]*", text)


def test_surface_ledger_pins_both_confirmed_baselines_and_traceable_rows():
    ledger = _load_ledger()
    baseline_strings = set(_strings(ledger.get("baselines", {})))
    assert EXPECTED["spec_baseline"] in baseline_strings
    assert EXPECTED["implementation_baseline"] in baseline_strings
    rows = _surface_rows(ledger)
    assert rows, "surface ledger has no classified public surface rows"
    for row in rows:
        assert isinstance(row.get("id"), str) and row["id"]
        assert isinstance(row.get("owner"), str) and row["owner"]
        assert isinstance(row.get("status"), str) and row["status"]
        assert isinstance(row.get("migration_class"), str) and row["migration_class"]
        evidence = row.get("evidence")
        assert evidence
        row_strings = set(_strings(row))
        assert any(
            value in row_strings
            for value in (EXPECTED["spec_baseline"], EXPECTED["implementation_baseline"], "S0", "L0")
        )
        evidence_strings = set(_strings(evidence))
        assert any("/" in value or value.endswith((".md", ".py", ".lua")) for value in evidence_strings)


def test_surface_ledger_covers_every_frozen_public_surface():
    rows = _surface_rows(_load_ledger())
    observed = set(_tokens(rows))
    required = {name for names in EXPECTED["surfaces"].values() for name in names}
    missing = sorted(required - observed)
    assert not missing, f"surface ledger is missing frozen S0/L0 rows: {missing}"
