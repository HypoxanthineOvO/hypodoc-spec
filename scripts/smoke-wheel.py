#!/usr/bin/env python3
"""Run an empty-cache, non-checkout smoke test for one local HypoDoc wheel."""

from __future__ import annotations

import argparse
from email.parser import BytesParser
from email.policy import default
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = "0.2.0rc1"
EXPECTED_SPEC = "0.2.0-rc.1"
EXPECTED_DEPENDENCIES = {
    "annotated-doc": "0.0.4",
    "attrs": "26.1.0",
    "jsonschema": "4.26.0",
    "jsonschema-specifications": "2025.9.1",
    "markdown-it-py": "4.2.0",
    "mdurl": "0.1.2",
    "packaging": "26.2",
    "pygments": "2.20.0",
    "referencing": "0.37.0",
    "rich": "15.0.0",
    "rpds-py": "2026.6.3",
    "shellingham": "1.5.4",
    "typer": "0.26.8",
}
if sys.version_info < (3, 13):
    EXPECTED_DEPENDENCIES["typing-extensions"] = "4.16.0"


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256(path: Path) -> str:
    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def normalized_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def wheel_identity(path: Path) -> tuple[str, str]:
    try:
        with zipfile.ZipFile(path) as archive:
            metadata_names = [
                item for item in archive.namelist() if item.endswith(".dist-info/METADATA")
            ]
            if len(metadata_names) != 1:
                raise RuntimeError("wheel must contain exactly one METADATA file")
            metadata = BytesParser(policy=default).parsebytes(
                archive.read(metadata_names[0])
            )
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        raise RuntimeError(f"invalid wheel {path.name}: {exc}") from exc
    name = metadata.get("Name")
    version = metadata.get("Version")
    if not name or not version:
        raise RuntimeError(f"wheel {path.name} has incomplete identity metadata")
    return normalized_name(name), version


def wheelhouse_inventory(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_dir():
        raise RuntimeError("wheelhouse must be a directory")
    inventory: dict[str, dict[str, str]] = {}
    for wheel in sorted(path.glob("*.whl")):
        name, version = wheel_identity(wheel)
        if name in inventory:
            raise RuntimeError(f"wheelhouse contains duplicate requirement {name}")
        inventory[name] = {
            "filename": wheel.name,
            "sha256": sha256(wheel),
            "version": version,
        }
    actual = {name: item["version"] for name, item in inventory.items()}
    if actual != EXPECTED_DEPENDENCIES:
        missing = sorted(set(EXPECTED_DEPENDENCIES) - set(actual))
        unexpected = sorted(set(actual) - set(EXPECTED_DEPENDENCIES))
        mismatched = sorted(
            name
            for name in set(actual) & set(EXPECTED_DEPENDENCIES)
            if actual[name] != EXPECTED_DEPENDENCIES[name]
        )
        raise RuntimeError(
            "wheelhouse does not match locked runtime closure: "
            f"missing={missing}, unexpected={unexpected}, mismatched={mismatched}"
        )
    return inventory


def clean_environment(cache: Path, pandoc: Path) -> dict[str, str]:
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENV", "UV_CACHE_DIR"}
    }
    environment["UV_CACHE_DIR"] = str(cache)
    environment["HYPODOC_PANDOC"] = str(pandoc)
    return environment


def run(
    command: list[str], cwd: Path, environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def require_success(result: subprocess.CompletedProcess[str], action: str) -> None:
    if result.returncode != 0:
        raise RuntimeError(
            f"{action} failed with exit {result.returncode}: "
            f"stdout={result.stdout!r}, stderr={result.stderr!r}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    args = parser.parse_args()

    wheel = args.wheel.resolve()
    manifest = args.manifest.resolve()
    wheelhouse = args.wheelhouse.resolve()
    if not wheel.is_file() or not manifest.is_file():
        raise RuntimeError("wheel and manifest must be readable files")
    name, version = wheel_identity(wheel)
    if (name, version) != ("hypodoc", EXPECTED_VERSION):
        raise RuntimeError(f"unexpected candidate wheel identity: {name}=={version}")
    inventory = wheelhouse_inventory(wheelhouse)

    configured_pandoc = os.environ.get("HYPODOC_PANDOC")
    if not configured_pandoc or not Path(configured_pandoc).is_file():
        raise RuntimeError("HYPODOC_PANDOC must name the pinned local Pandoc binary")

    with tempfile.TemporaryDirectory(prefix="hypodoc-wheel-smoke-") as temporary:
        work = Path(temporary)
        cache = work / "empty-cache"
        cache.mkdir()
        environment_path = work / "venv"
        copied_pandoc = work / "bin" / "pandoc"
        copied_pandoc.parent.mkdir()
        shutil.copy2(configured_pandoc, copied_pandoc)
        copied_pandoc.chmod(0o755)
        environment = clean_environment(cache, copied_pandoc)

        created = run(
            ["uv", "venv", "--python", sys.executable, str(environment_path)],
            work,
            environment,
        )
        require_success(created, "venv creation")
        python = environment_path / "bin" / "python"
        installed = run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                str(python),
                "--offline",
                "--no-index",
                "--find-links",
                str(wheelhouse),
                str(wheel),
            ],
            work,
            environment,
        )
        require_success(installed, "empty-cache offline installation")

        probe_code = """
import json
from pathlib import Path
import sys
import hypodoc
module = Path(hypodoc.__file__).resolve()
registry = Path(str(hypodoc.registry_resource())).resolve()
manifest = Path(str(hypodoc.conformance_manifest_resource())).resolve()
prefix = Path(sys.prefix).resolve()
print(json.dumps({
    "module": str(module),
    "registry": str(registry),
    "manifest": str(manifest),
    "prefix": str(prefix),
    "version": hypodoc.__version__,
    "spec_version": hypodoc.load_registry()["spec_version"],
    "registry_digest": hypodoc.registry_digest(),
}, sort_keys=True, separators=(",", ":")))
"""
        probed = run([str(python), "-c", probe_code], work, environment)
        require_success(probed, "installed public API probe")
        probe = json.loads(probed.stdout)
        prefix = Path(probe["prefix"])
        checkout = ROOT.resolve()
        for key in ("module", "registry", "manifest"):
            resolved = Path(probe[key]).resolve()
            if prefix not in resolved.parents:
                raise RuntimeError(f"installed {key} does not resolve inside clean venv")
            if resolved == checkout or checkout in resolved.parents:
                raise RuntimeError(f"installed {key} resolves inside source checkout")
        if probe["version"] != EXPECTED_VERSION or probe["spec_version"] != EXPECTED_SPEC:
            raise RuntimeError("installed candidate versions do not match")
        installed_manifest = Path(probe["manifest"])
        if sha256(installed_manifest) != sha256(manifest):
            raise RuntimeError("installed conformance manifest differs from declared source")

        cli = environment_path / "bin" / "hypodoc"
        help_result = run([str(cli), "--help"], work, environment)
        require_success(help_result, "installed CLI probe")
        report = work / "conformance-report.json"
        conformance = run(
            [
                str(cli),
                "conformance",
                "--manifest",
                str(installed_manifest),
                "--select",
                "m6",
                "--report",
                str(report),
            ],
            work,
            environment,
        )
        require_success(conformance, "installed candidate conformance")
        if conformance.stderr or conformance.stdout.encode("utf-8") != report.read_bytes():
            raise RuntimeError("installed conformance stdout/report parity failed")
        conformance_report = json.loads(conformance.stdout)
        if (
            conformance_report.get("protocol") != "hypodoc.conformance/v1"
            or not conformance_report.get("valid")
            or conformance_report.get("registry_digest") != probe["registry_digest"]
        ):
            raise RuntimeError("installed conformance report contract failed")

    result = {
        "protocol": "hypodoc.wheel-smoke/v1",
        "valid": True,
        "distribution_version": EXPECTED_VERSION,
        "spec_version": EXPECTED_SPEC,
        "registry_digest": probe["registry_digest"],
        "wheel": {"filename": wheel.name, "sha256": sha256(wheel)},
        "manifest_sha256": sha256(manifest),
        "wheelhouse": inventory,
        "paths": {
            "module": "/".join(Path(probe["module"]).parts[-2:]),
            "registry": "/".join(Path(probe["registry"]).parts[-4:]),
            "manifest": "/".join(Path(probe["manifest"]).parts[-4:]),
        },
        "empty_cache_offline": True,
        "non_checkout": True,
        "conformance_exit_code": 0,
    }
    print(canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
