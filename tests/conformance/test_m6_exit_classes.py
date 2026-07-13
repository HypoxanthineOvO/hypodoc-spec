from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SOURCE_MANIFEST = ROOT / "fixtures/manifest.json"
PANDOC = ROOT / ".tools/pandoc/3.10/bin/pandoc"


def _copy_contract(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "fixtures", tmp_path / "fixtures")
    shutil.copytree(ROOT / "schemas", tmp_path / "schemas")
    return tmp_path / "fixtures/manifest.json"


def _write_manifest(path: Path, manifest: dict) -> None:
    encoded = json.dumps(
        manifest,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    path.write_text(f"{encoded}\n", encoding="utf-8", newline="\n")


def _run(manifest: Path, report: Path) -> tuple[subprocess.CompletedProcess[bytes], dict]:
    executable = shutil.which("hypodoc")
    assert executable is not None
    completed = subprocess.run(
        [
            executable,
            "conformance",
            "--manifest",
            str(manifest),
            "--report",
            str(report),
            "--format",
            "json",
        ],
        capture_output=True,
        check=False,
        env={**os.environ, "HYPODOC_PANDOC": str(PANDOC)},
    )
    assert completed.stderr == b""
    assert report.is_file(), completed.stdout.decode("utf-8", errors="replace")
    assert completed.stdout == report.read_bytes()
    assert completed.stdout.endswith(b"\n")
    return completed, json.loads(completed.stdout)


def test_conformance_exit_0_is_a_complete_passing_report(tmp_path):
    manifest = _copy_contract(tmp_path)
    completed, report = _run(manifest, tmp_path / "exit-0.json")
    assert completed.returncode == 0
    assert report["protocol"] == "hypodoc.conformance/v1"
    assert report["valid"] is True and report["exit_code"] == 0
    assert report["cases"] and all(case["passed"] for case in report["cases"])


def test_conformance_exit_1_is_an_expected_result_mismatch(tmp_path):
    manifest_path = _copy_contract(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    target = next(
        case for case in manifest["cases"] if case["id"] == "m6-canonical-full-surface"
    )
    target["expected_result"] = "expected/m6/compatibility.json"
    _write_manifest(manifest_path, manifest)

    completed, report = _run(manifest_path, tmp_path / "exit-1.json")
    assert completed.returncode == 1
    assert report["protocol"] == "hypodoc.conformance/v1"
    assert report["valid"] is False and report["exit_code"] == 1
    failed = [case for case in report["cases"] if not case["passed"]]
    assert [case["id"] for case in failed] == ["m6-canonical-full-surface"]
    assert failed[0]["actual_exit_code"] == 0
    assert failed[0]["result"]["ir"] is not None


def test_conformance_exit_2_is_a_structured_contract_failure_without_ir(tmp_path):
    malformed = ROOT / "fixtures/m6/conformance/malformed-manifest.json"
    completed, result = _run(malformed, tmp_path / "exit-2.json")
    assert completed.returncode == 2
    assert result["protocol"] == "hypodoc.validation/v1"
    assert result["valid"] is False and result["exit_code"] == 2
    assert result["ir"] is None
    assert result["diagnostics"]
    assert all(diagnostic["severity"] == "error" for diagnostic in result["diagnostics"])
