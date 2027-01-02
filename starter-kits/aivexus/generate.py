"""Generate AIVEXUS Flutter applications; Android OTA profile available after owner approval."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
from android_profile import install_android_updater, validate_profile
from ram_profile import load_ram_core, install_ram_snapshot

ROOT = Path(__file__).resolve().parent
SLUG = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")


def dart_string(value):
    return json.dumps(value, ensure_ascii=False).replace("$", r"\$")


def generate(name, display, output, android_updater=False, github_owner=None, github_repo=None, tester=False,
             ram_sentinel_checkout=None):
    if not SLUG.fullmatch(name):
        raise ValueError("Use a lowercase Dart project slug, e.g. my_app")
    if not display.strip() or len(display) > 100 or any(ord(c) < 32 for c in display):
        raise ValueError("Display name must be 1–100 printable characters")
    validate_profile(android_updater, github_owner, github_repo, tester)
    if android_updater and ram_sentinel_checkout is not None:
        raise ValueError("RAM snapshot and updater profiles are separately qualified; choose one")
    ram_sources = load_ram_core(ram_sentinel_checkout) if ram_sentinel_checkout is not None else None
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError("Destination must not exist; refusing to overwrite")
    flutter = shutil.which("flutter")
    if flutter is None:
        raise RuntimeError("Install Flutter stable and add it to PATH")
    subprocess.run([flutter, "create", "--no-pub", "--platforms=android" if android_updater or ram_sources is not None else "--platforms=android,windows,linux,macos",
                    "--org", "com.aivexus", "--project-name", name, str(output)], check=True)
    for src in (ROOT / "template").rglob("*"):
        if src.is_file():
            target = output / src.relative_to(ROOT / "template")
            target.parent.mkdir(parents=True, exist_ok=True)
            content = src.read_text(encoding="utf-8")
            content = content.replace("__PROJECT_SLUG__", name)
            content = content.replace("__DISPLAY_NAME_DART__", dart_string(display))
            target.write_text(content, encoding="utf-8")
    if android_updater:
        install_android_updater(output, name, display, github_owner, github_repo, tester)
    if ram_sources is not None:
        install_ram_snapshot(output, name, ram_sources)
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--name", required=True)
    p.add_argument("--display-name", required=True)
    p.add_argument("--out", required=True)
    p.add_argument('--android-updater', action='store_true', help='Generate Android with the owner-approved original updater')
    p.add_argument('--github-owner')
    p.add_argument('--github-repo')
    p.add_argument('--tester', action='store_true')
    p.add_argument("--android-ram-snapshot", metavar="SENTINEL_CHECKOUT",
                   help="Enable only the pinned RAM Sentinel on-demand Android snapshot candidate")
    args = p.parse_args()
    print(generate(args.name, args.display_name, args.out, args.android_updater, args.github_owner, args.github_repo, args.tester, args.android_ram_snapshot))
