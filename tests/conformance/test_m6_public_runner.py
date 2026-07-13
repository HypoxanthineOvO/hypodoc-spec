from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import shutil
import subprocess

import hypodoc


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "fixtures/manifest.json"
SOURCE = ROOT / "fixtures/m6/canonical/full-surface.md"
INVALID = ROOT / "fixtures/m6/negative/note-unknown-attribute.md"


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    executable = shutil.which("hypodoc")
    assert executable is not None
    return subprocess.run(
        [executable, *args],
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "HYPODOC_PANDOC": str(ROOT / ".tools/pandoc/3.10/bin/pandoc")},
    )


def test_public_api_cli_and_conformance_preserve_exit_0_1_2_results():
    for source, mode, expected_exit in [
        (SOURCE, "canonical", 0),
        (INVALID, "canonical", 1),
        (SOURCE, "unsupported", 2),
    ]:
        api = hypodoc.validate_path(source, mode=mode).to_dict()
        cli = _cli("validate", str(source), "--mode", mode, "--format", "json")
        assert api["exit_code"] == cli.returncode == expected_exit
        assert json.loads(cli.stdout) == api


def test_conformance_writes_the_same_canonical_report_it_emits(tmp_path):
    report_path = tmp_path / "conformance-report.json"
    completed = _cli(
        "conformance", "--manifest", str(MANIFEST), "--report", str(report_path),
        "--format", "json",
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout
    emitted = json.loads(completed.stdout)
    written = json.loads(report_path.read_text(encoding="utf-8"))
    assert emitted == written
    assert emitted["registry_digest"] == hypodoc.registry_digest()
    assert [case["id"] for case in emitted["cases"]] == [
        case["id"] for case in json.loads(MANIFEST.read_text(encoding="utf-8"))["cases"]
    ]
    assert all(case["passed"] for case in emitted["cases"])


def test_two_independent_conformance_processes_are_byte_and_structure_equal():
    first = _cli("conformance", "--manifest", str(MANIFEST), "--format", "json")
    second = _cli("conformance", "--manifest", str(MANIFEST), "--format", "json")
    assert first.returncode == second.returncode == 0
    assert first.stderr == second.stderr == ""
    assert first.stdout == second.stdout
    left, right = json.loads(first.stdout), json.loads(second.stdout)
    assert left == right
    assert [case["id"] for case in left["cases"]] == [case["id"] for case in right["cases"]]
    for lcase, rcase in zip(left["cases"], right["cases"], strict=True):
        assert lcase["result"]["ir"] == rcase["result"]["ir"]
        assert lcase["result"]["diagnostics"] == rcase["result"]["diagnostics"]


def test_conformance_has_no_private_semantic_import_boundary():
    source = (ROOT / "src/hypodoc/conformance/__init__.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module)
    assert not any(
        name.startswith(("hypodoc.semantics", "hypodoc.compatibility", "hypodoc.frontend"))
        for name in imported
    )
    assert "validate_path" in source and "from hypodoc import" in source
