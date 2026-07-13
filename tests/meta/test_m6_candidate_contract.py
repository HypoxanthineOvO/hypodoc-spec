from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[2]
REGISTRY = json.loads((ROOT / "registry/features.json").read_text(encoding="utf-8"))


def test_rc_version_mapping_is_exact_and_not_stable():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "0\.2\.0rc1"$', pyproject, re.MULTILINE)
    assert REGISTRY["spec_version"] == "0.2.0-rc.1"
    assert REGISTRY["ir_version"] == "hypodoc.ir/v1"


def test_public_registry_check_exactly_covers_candidate_docs():
    expected = [
        "spec/hypodoc-markdown.md",
        "spec/migration.md",
        "spec/ai-authoring.md",
        "spec/renderer-consumer-contract.md",
    ]
    executable = shutil.which("hypodoc")
    assert executable is not None
    completed = subprocess.run(
        [executable, "registry", "check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "HYPODOC_PANDOC": str(ROOT / ".tools/pandoc/3.10/bin/pandoc")},
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout
    report = json.loads(completed.stdout)
    assert report["protocol"] == "hypodoc.registry-check/v1"
    assert report["valid"] is True
    assert report["registry_digest"] == "sha256:" + hashlib.sha256(
        json.dumps(REGISTRY, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert report["documents"] == [
        {"path": relative, "status": "current"} for relative in expected
    ]
