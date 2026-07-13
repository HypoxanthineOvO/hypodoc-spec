from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_public_conformance_runs_positive_and_negative_real_cases():
    executable = shutil.which("hypodoc")
    assert executable is not None, "M1 public CLI executable is unavailable"
    completed = subprocess.run(
        [executable, "conformance", "--manifest", str(ROOT / "fixtures" / "manifest.json"), "--format", "json"],
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    report = json.loads(completed.stdout)
    assert isinstance(report, dict)
    cases = report.get("cases", report.get("results"))
    manifest = json.loads((ROOT / "fixtures" / "manifest.json").read_text(encoding="utf-8"))
    declared_ids = {case["id"] for case in manifest["cases"]}
    assert isinstance(cases, list) and len(cases) == len(declared_ids)
    by_id = {case["id"]: case for case in cases}
    assert set(by_id) == declared_ids
    assert {
        "m1-canonical-question",
        "m1-compatibility-question-style-text",
        "m1-unknown-directive",
    } <= set(by_id)
    for case in by_id.values():
        assert case.get("passed") is True or case.get("status") in {"pass", "passed"}
