from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import zipfile

import hypodoc
import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def built_candidate(tmp_path_factory):
    output = tmp_path_factory.mktemp("m6-build")
    completed = subprocess.run(
        ["uv", "build", "--out-dir", str(output)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "UV_NO_PROGRESS": "1"},
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout
    wheels = list(output.glob("hypodoc-0.2.0rc1-*.whl"))
    sdists = list(output.glob("hypodoc-0.2.0rc1.tar.gz"))
    assert len(wheels) == len(sdists) == 1
    return output, wheels[0], sdists[0]


def _one(name: str) -> Path:
    matches = [path for path in (ROOT / "dist").rglob(name) if path.is_file()]
    assert len(matches) == 1, f"expected one local candidate {name}, found {matches}"
    return matches[0]


def _canonical_digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return f"sha256:{hashlib.sha256(encoded).hexdigest()}"


def test_local_candidate_manifests_are_sanitized_and_keep_stable_blocked():
    release = json.loads(_one("release-manifest.json").read_text(encoding="utf-8"))
    report = json.loads(_one("conformance-report.json").read_text(encoding="utf-8"))
    handoff = json.loads(_one("hypolatex-follow-up.json").read_text(encoding="utf-8"))
    assert release["spec_version"] == "0.2.0-rc.1"
    assert release["distribution_version"] == "0.2.0rc1"
    assert release["python_distribution_version"] == "0.2.0rc1"
    assert release["ir_version"] == "hypodoc.ir/v1"
    assert release["pandoc_version"] == "3.10"
    assert release["pandoc_api_version"] == [1, 23, 1, 2]
    assert release["registry_digest"] == hypodoc.registry_digest()
    assert release["status"] == "local RC bundle ready for downstream evaluation"
    for artifact in (release, report, handoff):
        assert artifact["publication_completed"] is False
        assert artifact["hypolatex_runtime_consumed"] is False
        assert artifact["stable_blocked"] is True
    assert report["registry_digest"] == release["registry_digest"]
    assert handoff["registry_digest"] == release["registry_digest"]


def test_source_and_packaged_registry_start_the_digest_chain():
    source = json.loads((ROOT / "registry/features.json").read_text(encoding="utf-8"))
    bundled = json.loads(
        (ROOT / "src/hypodoc/resources/registry/features.json").read_text(encoding="utf-8")
    )
    assert source == bundled
    assert _canonical_digest(source) == hypodoc.registry_digest()
    result = hypodoc.validate_path(ROOT / "fixtures/m6/canonical/full-surface.md")
    assert result.valid and result.ir is not None
    assert result.ir["registry_digest"] == hypodoc.registry_digest()


def test_wheel_and_sdist_contain_canonical_registry_schemas_and_manifest(built_candidate):
    _, wheel, sdist = built_candidate
    wheel_required = {
        "hypodoc/resources/registry/features.json",
        "hypodoc/resources/schemas/capability-manifest.schema.json",
        "hypodoc/resources/schemas/diagnostics.schema.json",
        "hypodoc/resources/schemas/feature-registry.schema.json",
        "hypodoc/resources/schemas/fixture-manifest.schema.json",
        "hypodoc/resources/schemas/ir.schema.json",
        "hypodoc/resources/conformance/manifest.json",
        "hypodoc/resources/conformance/m6/canonical/full-surface.md",
        "hypodoc/resources/conformance/expected/m6/core-features.json",
    }
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        assert wheel_required <= names
        packaged_registry = json.loads(
            archive.read("hypodoc/resources/registry/features.json").decode("utf-8")
        )
    with tarfile.open(sdist, "r:gz") as archive:
        names = {name.split("/", 1)[1] for name in archive.getnames() if "/" in name}
        assert {
            "registry/features.json",
            "schemas/fixture-manifest.schema.json",
            "fixtures/manifest.json",
            "fixtures/m6/canonical/full-surface.md",
            "fixtures/expected/m6/core-features.json",
        } <= names
    assert _canonical_digest(packaged_registry) == hypodoc.registry_digest()


def test_clean_installed_wheel_uses_no_checkout_module_or_resource(built_candidate, tmp_path):
    _, wheel, _ = built_candidate
    venv = tmp_path / "venv"
    create = subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(venv)],
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "UV_NO_PROGRESS": "1"},
    )
    assert create.returncode == 0, create.stderr or create.stdout
    python = venv / "bin/python"
    install = subprocess.run(
        ["uv", "pip", "install", "--offline", "--python", str(python), str(wheel)],
        text=True,
        capture_output=True,
        check=False,
        env={**os.environ, "UV_NO_PROGRESS": "1"},
    )
    assert install.returncode == 0, install.stderr or install.stdout
    run_dir = tmp_path / "outside-checkout"
    run_dir.mkdir()
    source = run_dir / "candidate.md"
    source.write_text("::: {.note title=\"Candidate\"}\nBody.\n:::\n", encoding="utf-8")
    script = (
        "import importlib.resources,json,pathlib,hypodoc;"
        "r=hypodoc.validate_path('candidate.md');"
        "print(json.dumps({'module':str(pathlib.Path(hypodoc.__file__).resolve()),"
        "'resource':str(hypodoc.registry_resource()),'version':hypodoc.__version__,"
        "'digest':hypodoc.registry_digest(),'result':r.to_dict()},sort_keys=True))"
    )
    completed = subprocess.run(
        [str(python), "-c", script],
        cwd=run_dir,
        text=True,
        capture_output=True,
        check=False,
        env={
            **os.environ,
            "HYPODOC_PANDOC": str(ROOT / ".tools/pandoc/3.10/bin/pandoc"),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    )
    assert completed.returncode == 0, completed.stderr
    observed = json.loads(completed.stdout)
    assert observed["version"] == "0.2.0rc1"
    assert observed["result"]["valid"] is True
    assert observed["result"]["ir"]["spec_version"] == "0.2.0-rc.1"
    assert observed["digest"] == observed["result"]["ir"]["registry_digest"]
    for field in ("module", "resource"):
        resolved = Path(observed[field]).resolve()
        assert ROOT.resolve() not in resolved.parents
        assert venv.resolve() in resolved.parents
