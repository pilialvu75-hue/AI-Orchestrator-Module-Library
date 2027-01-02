"""Opt-in local Android RAM snapshot; no service, dependencies, permissions or network."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
PROFILE = ROOT / "profiles/android-ram-snapshot"
PIN = "ffa6a03d2fff82152a6b96ce177130524b12e9b1"
SOURCE_PREFIX = "app/src/main/kotlin/com/aivexus/ramsentinel/"
BLOBS = {
    "RamReading.kt": "472d347c330463aebd48a0848b9479e8efe20bf8",
    "RamSnapshotProbe.kt": "d2630be40ce7f97218705ff29014ed258af695c7",
}
REPOSITORY = "https://github.com/pilialvu75-hue/AIVEXUS-RAM-Sentinel-"


def load_ram_core(checkout):
    """Read only two immutable, hash-verified Git blobs; never import a worktree."""
    checkout = Path(checkout).resolve()
    sources = {}
    try:
        for name, expected_blob in BLOBS.items():
            raw = subprocess.check_output(
                ["git", "-C", str(checkout), "cat-file", "blob", PIN + ":" + SOURCE_PREFIX + name]
            )
            # Git object identity, not merely a hash of working-directory bytes.
            object_id = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
            if object_id != expected_blob:
                raise ValueError(f"Unexpected RAM Sentinel source: {name}")
            sources[name] = raw
    except subprocess.CalledProcessError as error:
        raise ValueError("Local RAM Sentinel checkout lacks the pinned source commit") from error
    return sources


def install_ram_snapshot(output, name, sources):
    native = output / "android/app/src/main/kotlin/com/aivexus"
    destination = native / "ramsentinel"
    destination.mkdir(parents=True, exist_ok=True)
    for filename, raw in sources.items():
        (destination / filename).write_bytes(raw)
    activity = native / name / "MainActivity.kt"
    # If an SDK changes this scaffold, refuse instead of silently clobbering a new host.
    expected = f"package com.aivexus.{name}\n"
    if not activity.read_text(encoding="utf-8").startswith(expected):
        raise RuntimeError("Unexpected Flutter Android host package")
    activity.write_text(
        (PROFILE / "MainActivity.kt.template").read_text(encoding="utf-8").replace("__PROJECT_SLUG__", name),
        encoding="utf-8",
    )
    main = output / "lib/main.dart"
    original = main.read_text(encoding="utf-8")
    old = "body: Center(child: Text(labels[language] ?? labels['en']!)),"
    if original.count(old) != 1:
        raise RuntimeError("Unexpected clean Starter Pack shell")
    updated = original.replace(old, "body: const Center(child: RamSnapshotPanel()),")
    updated = updated.replace("    final language = Localizations.localeOf(context).languageCode;\n", "")
    updated = updated.replace("import 'package:flutter_localizations/flutter_localizations.dart';\n",
                              "import 'package:flutter_localizations/flutter_localizations.dart';\nimport 'ram_snapshot.dart';\n")
    main.write_text(updated, encoding="utf-8")
    (output / "lib/ram_snapshot.dart").write_bytes((PROFILE / "ram_snapshot.dart").read_bytes())
    # Preserve the clean widget test by retaining the localized shell labels in the new panel.
    test = output / "test/ram_snapshot_test.dart"
    test.write_text((PROFILE / "ram_snapshot_test.dart").read_text(encoding="utf-8").replace(
        "__PROJECT_SLUG__", name), encoding="utf-8")
    provenance = {
        "repository": REPOSITORY, "commit": PIN,
        "files": {SOURCE_PREFIX + name: blob for name, blob in BLOBS.items()},
        "qualification": "candidate-source-only; standalone PR #2 not merged at creation",
    }
    (output / "RAM-SNAPSHOT-PROVENANCE.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
