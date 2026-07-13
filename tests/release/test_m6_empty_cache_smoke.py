from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import hypodoc


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/smoke-wheel.py"
MANIFEST = ROOT / "fixtures/manifest.json"
WHEELHOUSE = ROOT / "dist/wheelhouse"
PANDOC = ROOT / ".tools/pandoc/3.10/bin/pandoc"


def _candidate_wheel() -> Path:
    wheels = sorted((ROOT / "dist").glob("hypodoc-0.2.0rc1-*.whl"))
    assert len(wheels) == 1, wheels
    return wheels[0]


def _offline_environment(cache: Path) -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("VIRTUAL_ENV", None)
    environment.update(
        {
            "HYPODOC_PANDOC": str(PANDOC),
            "PYTHONDONTWRITEBYTECODE": "1",
            "UV_CACHE_DIR": str(cache),
            "UV_NO_PROGRESS": "1",
            "UV_OFFLINE": "1",
        }
    )
    return environment


def test_standalone_wheel_smoke_runs_with_a_new_empty_uv_cache(tmp_path):
    assert SCRIPT.is_file(), "M6 requires the declared standalone scripts/smoke-wheel.py"
    assert WHEELHOUSE.is_dir(), "M6 requires an explicit local dependency wheelhouse"
    cache = tmp_path / "script-cache"
    cache.mkdir()
    assert not any(cache.iterdir())
    outside = tmp_path / "script-outside-checkout"
    outside.mkdir()

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--wheel",
            str(_candidate_wheel()),
            "--manifest",
            str(MANIFEST),
            "--wheelhouse",
            str(WHEELHOUSE),
        ],
        cwd=outside,
        text=True,
        capture_output=True,
        check=False,
        env=_offline_environment(cache),
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout


def test_candidate_installs_from_only_the_wheelhouse_with_an_empty_cache(tmp_path):
    assert WHEELHOUSE.is_dir(), "M6 requires an explicit local dependency wheelhouse"
    dependency_wheels = sorted(WHEELHOUSE.glob("*.whl"))
    assert dependency_wheels, "the local dependency wheelhouse must not be empty"
    cache = tmp_path / "install-cache"
    cache.mkdir()
    assert not any(cache.iterdir())
    environment = _offline_environment(cache)
    venv = tmp_path / "venv"

    create = subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(venv)],
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )
    assert create.returncode == 0, create.stderr or create.stdout
    python = venv / "bin/python"
    install = subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-index",
            "--find-links",
            str(WHEELHOUSE),
            "--python",
            str(python),
            str(_candidate_wheel()),
        ],
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )
    assert install.returncode == 0, install.stderr or install.stdout

    outside = tmp_path / "outside-checkout"
    outside.mkdir()
    probe = (
        "import json,pathlib,hypodoc;"
        "print(json.dumps({'module':str(pathlib.Path(hypodoc.__file__).resolve()),"
        "'registry':str(pathlib.Path(str(hypodoc.registry_resource())).resolve()),"
        "'manifest':str(pathlib.Path(str(hypodoc.conformance_manifest_resource())).resolve()),"
        "'version':hypodoc.__version__,'digest':hypodoc.registry_digest()},sort_keys=True))"
    )
    imported = subprocess.run(
        [str(python), "-c", probe],
        cwd=outside,
        text=True,
        capture_output=True,
        check=False,
        env=environment,
    )
    assert imported.returncode == 0, imported.stderr
    observed = json.loads(imported.stdout)
    assert observed["version"] == "0.2.0rc1"
    assert observed["digest"] == hypodoc.registry_digest()
    for field in ("module", "registry", "manifest"):
        resolved = Path(observed[field]).resolve()
        assert ROOT.resolve() not in resolved.parents
        assert venv.resolve() in resolved.parents

    report = tmp_path / "installed-conformance.json"
    conformance = subprocess.run(
        [
            str(venv / "bin/hypodoc"),
            "conformance",
            "--manifest",
            str(MANIFEST),
            "--report",
            str(report),
            "--format",
            "json",
        ],
        cwd=outside,
        capture_output=True,
        check=False,
        env=environment,
    )
    assert conformance.returncode == 0, conformance.stderr or conformance.stdout
    assert conformance.stdout == report.read_bytes()
    assert json.loads(conformance.stdout)["valid"] is True
