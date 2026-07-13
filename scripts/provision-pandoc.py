#!/usr/bin/env python3
"""Provision the pinned Pandoc binary after verifying its official checksum."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]


def _manifest(version: str) -> dict[str, object]:
    path = ROOT / "toolchains" / f"pandoc-{version}.json"
    if not path.is_file():
        raise RuntimeError(f"unsupported Pandoc version: {version}")
    return json.loads(path.read_text(encoding="utf-8"))


def _download(url: str, destination: Path) -> str:
    digest = hashlib.sha256()
    with urlopen(url) as response, destination.open("wb") as output:  # noqa: S310
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
            output.write(chunk)
    return digest.hexdigest()


def _safe_extract(archive: Path, destination: Path) -> None:
    with tarfile.open(archive, "r:gz") as bundle:
        root = destination.resolve()
        members: list[tarfile.TarInfo] = []
        for member in bundle.getmembers():
            target = (destination / member.name).resolve()
            if target != root and root not in target.parents:
                raise RuntimeError(f"unsafe archive member: {member.name}")
            # The release includes a pandoc-server convenience symlink. The
            # validator needs only real archive files, so links are omitted.
            if not member.issym() and not member.islnk():
                members.append(member)
        bundle.extractall(destination, members=members)


def provision(version: str, destination: Path) -> Path:
    manifest = _manifest(version)
    install = destination / version
    binary = install / str(manifest["binary"])
    if binary.is_file():
        output = subprocess.run(
            [str(binary), "--version"], capture_output=True, text=True, check=False
        )
        if output.returncode == 0 and output.stdout.splitlines()[0] == f"pandoc {version}":
            return binary

    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="hypodoc-pandoc-") as temporary:
        temporary_path = Path(temporary)
        archive = temporary_path / str(manifest["archive"])
        actual = _download(str(manifest["url"]), archive)
        expected = str(manifest["sha256"])
        if actual != expected:
            raise RuntimeError(
                f"Pandoc archive checksum mismatch: expected {expected}, got {actual}"
            )

        unpacked = temporary_path / "unpacked"
        unpacked.mkdir()
        _safe_extract(archive, unpacked)
        source = unpacked / f"pandoc-{version}"
        if not (source / str(manifest["binary"])).is_file():
            raise RuntimeError("Pandoc archive does not contain the declared binary")

        staged = destination / f".{version}.staged"
        if staged.exists():
            shutil.rmtree(staged)
        shutil.copytree(source, staged)
        if install.exists():
            shutil.rmtree(install)
        staged.replace(install)

    output = subprocess.run(
        [str(binary), "--version"], capture_output=True, text=True, check=False
    )
    if output.returncode != 0 or output.stdout.splitlines()[0] != f"pandoc {version}":
        raise RuntimeError("provisioned Pandoc failed its exact version check")
    return binary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--dest", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        binary = provision(arguments.version, arguments.dest)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"provision-pandoc: {exc}", file=sys.stderr)
        return 1
    print(binary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
