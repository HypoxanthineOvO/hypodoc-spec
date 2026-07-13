#!/usr/bin/env python3
"""Build and inspect the local HypoDoc RC bundle without remote publication."""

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
import tarfile
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SPEC_VERSION = "0.2.0-rc.1"
PYTHON_VERSION = "0.2.0rc1"
IR_VERSION = "hypodoc.ir/v1"
PANDOC_VERSION = "3.10"
PANDOC_API_VERSION = [1, 23, 1, 2]
STATUS = "local RC bundle ready for downstream evaluation"
LOCKED_RUNTIME = {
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
    LOCKED_RUNTIME["typing-extensions"] = "4.16.0"
WHEEL_RESOURCE_SUFFIXES = (
    "hypodoc/resources/registry/features.json",
    "hypodoc/resources/schemas/feature-registry.schema.json",
    "hypodoc/resources/schemas/fixture-manifest.schema.json",
    "hypodoc/resources/conformance/manifest.json",
)
SDIST_RESOURCE_SUFFIXES = (
    "src/hypodoc/resources/registry/features.json",
    "schemas/feature-registry.schema.json",
    "schemas/fixture-manifest.schema.json",
    "fixtures/manifest.json",
)


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest_bytes(value: bytes) -> str:
    return f"sha256:{hashlib.sha256(value).hexdigest()}"


def digest_file(path: Path) -> str:
    return digest_bytes(path.read_bytes())


def write_json(path: Path, value: object) -> None:
    path.write_text(f"{canonical_json(value)}\n", encoding="utf-8", newline="\n")


def run(
    *command: str,
    cwd: Path = ROOT,
    environment: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def normalized_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def wheel_identity(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as archive:
        metadata_names = [
            item for item in archive.namelist() if item.endswith(".dist-info/METADATA")
        ]
        if len(metadata_names) != 1:
            raise RuntimeError(f"wheel {path.name} has invalid METADATA cardinality")
        metadata = BytesParser(policy=default).parsebytes(archive.read(metadata_names[0]))
    name = metadata.get("Name")
    version = metadata.get("Version")
    if not name or not version:
        raise RuntimeError(f"wheel {path.name} has incomplete identity")
    return normalized_name(name), version


def build_wheelhouse() -> dict[str, dict[str, object]]:
    requirements = [f"{name}=={version}" for name, version in sorted(LOCKED_RUNTIME.items())]
    base_python = Path(sys.base_prefix) / "bin" / "python3"
    if not base_python.is_file():
        raise RuntimeError("base Python with pip is required to build the wheelhouse")
    with tempfile.TemporaryDirectory(prefix="hypodoc-wheelhouse-") as temporary:
        output = Path(temporary)
        run(
            str(base_python),
            "-m",
            "pip",
            "download",
            "--disable-pip-version-check",
            "--only-binary=:all:",
            "--no-deps",
            "--dest",
            str(output),
            *requirements,
        )
        downloaded: dict[str, tuple[str, Path]] = {}
        for wheel in sorted(output.glob("*.whl")):
            name, version = wheel_identity(wheel)
            if name in downloaded:
                raise RuntimeError(f"duplicate wheelhouse requirement {name}")
            downloaded[name] = (version, wheel)
        actual = {name: version for name, (version, _) in downloaded.items()}
        if actual != LOCKED_RUNTIME:
            raise RuntimeError("downloaded wheelhouse differs from locked runtime closure")
        destination = DIST / "wheelhouse"
        if destination.exists():
            shutil.rmtree(destination)
        destination.mkdir(parents=True)
        for _, wheel in downloaded.values():
            shutil.copy2(wheel, destination / wheel.name)

    inventory: dict[str, dict[str, object]] = {}
    for wheel in sorted((DIST / "wheelhouse").glob("*.whl")):
        name, version = wheel_identity(wheel)
        inventory[name] = {
            "filename": wheel.name,
            "sha256": digest_file(wheel),
            "size": wheel.stat().st_size,
            "version": version,
        }
    return inventory


def archive_members(path: Path) -> frozenset[str]:
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            return frozenset(archive.namelist())
    with tarfile.open(path, mode="r:gz") as archive:
        members = []
        for member in archive.getmembers():
            parts = member.name.split("/", 1)
            members.append(parts[1] if len(parts) == 2 else parts[0])
        return frozenset(members)


def inspect_archive(path: Path) -> dict[str, object]:
    members = archive_members(path)
    wheel = path.suffix == ".whl"
    required = WHEEL_RESOURCE_SUFFIXES if wheel else SDIST_RESOURCE_SUFFIXES
    missing = [
        suffix
        for suffix in required
        if not any(member.endswith(suffix) for member in members)
    ]
    input_marker = (
        "/resources/conformance/m6/" if wheel else "/fixtures/m6/"
    )
    expected_marker = (
        "/resources/conformance/expected/m6/"
        if wheel
        else "/fixtures/expected/m6/"
    )
    candidate_inputs = any(input_marker in f"/{member}" for member in members)
    candidate_expected = any(expected_marker in f"/{member}" for member in members)
    if missing or not candidate_inputs or not candidate_expected:
        raise RuntimeError(
            "candidate archive is missing required public package resources"
        )
    source_closure = {
        "fixtures": sorted(
            path.relative_to(ROOT / "fixtures").as_posix()
            for path in (ROOT / "fixtures").rglob("*")
            if path.is_file()
        ),
        "schemas": sorted(
            path.relative_to(ROOT / "schemas").as_posix()
            for path in (ROOT / "schemas").rglob("*")
            if path.is_file()
        ),
    }
    for category, relative_paths in source_closure.items():
        if wheel:
            prefix = (
                "hypodoc/resources/conformance"
                if category == "fixtures"
                else "hypodoc/resources/schemas"
            )
        else:
            prefix = category
        missing_closure = [
            relative
            for relative in relative_paths
            if f"{prefix}/{relative}" not in members
        ]
        if missing_closure:
            raise RuntimeError(
                f"candidate archive omits {category} closure path {missing_closure[0]}"
            )
    return {
        "filename": path.name,
        "sha256": digest_file(path),
        "size": path.stat().st_size,
        "required_resources_present": True,
        "source_closure_counts": {
            category: len(paths) for category, paths in source_closure.items()
        },
    }


def smoke_wheel(wheel: Path, wheelhouse: Path) -> dict[str, object]:
    probe = """
import json
from pathlib import Path
import hypodoc
from hypodoc import conformance_manifest_resource, registry_digest, registry_resource

module = Path(hypodoc.__file__).resolve()
registry = Path(str(registry_resource())).resolve()
manifest = Path(str(conformance_manifest_resource())).resolve()
print(json.dumps({
    "distribution_version": hypodoc.__version__,
    "module_path_suffix": "/".join(module.parts[-2:]),
    "registry_path_suffix": "/".join(registry.parts[-4:]),
    "conformance_manifest_path_suffix": "/".join(manifest.parts[-4:]),
    "registry_digest": registry_digest(),
    "candidate_inputs_present": manifest.parent.joinpath("m6").is_dir(),
    "candidate_expected_present": manifest.parent.joinpath("expected", "m6").is_dir(),
}, sort_keys=True, separators=(",", ":")))
"""
    with tempfile.TemporaryDirectory(prefix="hypodoc-rc-smoke-") as temporary:
        temporary_path = Path(temporary)
        cache = temporary_path / "empty-cache"
        cache.mkdir()
        environment = temporary_path / "venv"
        clean_environment = {
            key: value
            for key, value in os.environ.items()
            if key not in {"PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENV", "UV_CACHE_DIR"}
        }
        clean_environment["UV_CACHE_DIR"] = str(cache)
        run(
            "uv",
            "venv",
            "--python",
            sys.executable,
            str(environment),
            cwd=temporary_path,
            environment=clean_environment,
        )
        installed_python = environment / "bin" / "python"
        run(
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-index",
            "--find-links",
            str(wheelhouse),
            "--python",
            str(installed_python),
            str(wheel),
            cwd=temporary_path,
            environment=clean_environment,
        )
        completed = run(
            str(installed_python),
            "-c",
            probe,
            cwd=temporary_path,
            environment=clean_environment,
        )
    result = json.loads(completed.stdout)
    if (
        result.get("distribution_version") != PYTHON_VERSION
        or not result.get("candidate_inputs_present")
        or not result.get("candidate_expected_present")
    ):
        raise RuntimeError("clean-installed wheel candidate probe failed")
    return result


def candidate_core(registry_digest: str) -> dict[str, object]:
    return {
        "distribution_version": PYTHON_VERSION,
        "hypolatex_runtime_consumed": False,
        "ir_version": IR_VERSION,
        "pandoc_api_version": PANDOC_API_VERSION,
        "pandoc_version": PANDOC_VERSION,
        "publication_completed": False,
        "python_distribution_version": PYTHON_VERSION,
        "python_version": PYTHON_VERSION,
        "registry_digest": registry_digest,
        "spec_version": SPEC_VERSION,
        "stable_blocked": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--conformance-report",
        type=Path,
        help="Optional TEST-owned public conformance JSON to bind into the bundle.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        help="Optional public manifest for the standalone empty-cache wheel smoke.",
    )
    args = parser.parse_args()

    source_registry = ROOT / "registry" / "features.json"
    packaged_registry = ROOT / "src" / "hypodoc" / "resources" / "registry" / "features.json"
    if source_registry.read_bytes() != packaged_registry.read_bytes():
        raise RuntimeError("authoritative and packaged registries are not byte-identical")
    registry = json.loads(source_registry.read_text(encoding="utf-8"))
    registry_digest = digest_bytes(canonical_json(registry).encode("utf-8"))
    if registry["spec_version"] != SPEC_VERSION or registry["ir_version"] != IR_VERSION:
        raise RuntimeError("candidate registry versions do not match the build contract")

    with tempfile.TemporaryDirectory(prefix="hypodoc-rc-build-") as temporary:
        output = Path(temporary)
        run("uv", "build", "--offline", "--out-dir", str(output))
        wheels = sorted(output.glob("*.whl"))
        sdists = sorted(output.glob("*.tar.gz"))
        if len(wheels) != 1 or len(sdists) != 1:
            raise RuntimeError("candidate build must produce exactly one wheel and one sdist")
        DIST.mkdir(parents=True, exist_ok=True)
        for old in (*DIST.glob("hypodoc-*.whl"), *DIST.glob("hypodoc-*.tar.gz")):
            old.unlink()
        wheel = Path(shutil.copy2(wheels[0], DIST / wheels[0].name))
        sdist = Path(shutil.copy2(sdists[0], DIST / sdists[0].name))

    archives = {
        "sdist": inspect_archive(sdist),
        "wheel": inspect_archive(wheel),
    }
    wheelhouse = build_wheelhouse()
    installed = smoke_wheel(wheel, DIST / "wheelhouse")
    standalone_smoke: dict[str, object] | None = None
    if args.manifest is not None:
        completed = run(
            sys.executable,
            str(ROOT / "scripts" / "smoke-wheel.py"),
            "--wheel",
            str(wheel),
            "--manifest",
            str(args.manifest),
            "--wheelhouse",
            str(DIST / "wheelhouse"),
        )
        standalone_smoke = json.loads(completed.stdout)
    core = candidate_core(registry_digest)
    chain_input = {"archives": archives, "candidate": core, "wheelhouse": wheelhouse}
    candidate_digest = digest_bytes(canonical_json(chain_input).encode("utf-8"))

    if args.conformance_report is None:
        conformance = {
            "completed": False,
            "exit_code": None,
            "source_protocol": "hypodoc.conformance/v1",
            "valid": None,
        }
    else:
        source_report = json.loads(args.conformance_report.read_text(encoding="utf-8"))
        if source_report.get("protocol") != "hypodoc.conformance/v1":
            raise RuntimeError("unexpected conformance report protocol")
        if source_report.get("registry_digest") != registry_digest:
            raise RuntimeError("conformance report registry digest mismatch")
        conformance = {
            "completed": True,
            "exit_code": source_report.get("exit_code"),
            "source_protocol": source_report["protocol"],
            "valid": source_report.get("valid"),
            "report_sha256": digest_file(args.conformance_report),
        }

    release_manifest = {
        **core,
        "protocol": "hypodoc.local-release-manifest/v1",
        "status": STATUS,
        "candidate_digest": candidate_digest,
        "archives": archives,
        "installed_wheel": installed,
        "standalone_smoke": standalone_smoke,
        "wheelhouse": wheelhouse,
    }
    conformance_manifest = {
        **core,
        "protocol": "hypodoc.candidate-conformance/v1",
        "candidate_digest": candidate_digest,
        "conformance": conformance,
    }
    follow_up = {
        **core,
        "protocol": "hypodoc.hypolatex-follow-up/v1",
        "candidate_digest": candidate_digest,
        "consumer_status": "not consumed",
        "required_actions": [
            "negotiate exact candidate capability contract",
            "run Hypo-LaTeX semantic integration",
            "record renderer, TeX, and PDF evidence downstream",
        ],
    }
    write_json(DIST / "release-manifest.json", release_manifest)
    write_json(DIST / "conformance-report.json", conformance_manifest)
    write_json(DIST / "hypolatex-follow-up.json", follow_up)
    print(canonical_json(release_manifest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
