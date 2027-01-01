"""Write winget and Scoop manifests for a published release. No network, no submission.

    python tools/channel_manifests.py v2.1.4 --sha256 <exe SHA-256> --out manifests

Without --sha256 the hash is read from dist/DebloatKit-<tag>.exe.sha256, as the
release workflow leaves it. Submitting the files is a manual step: see
docs/packaging.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

REPO = "https://github.com/deba608/debloat-kit"
PACKAGE = "deba608.DebloatKit"
COMMAND = "debloatkit"
MANIFEST_VERSION = "1.28.0"
DESCRIPTION = "Safely remove preinstalled bloatware from Android phones and Windows PCs."


def exe_url(tag: str) -> str:
    return f"{REPO}/releases/download/{tag}/DebloatKit-{tag}.exe"


def check(tag: str, sha256: str) -> tuple[str, str]:
    if not re.fullmatch(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", tag):
        raise ValueError(f"Expected a tag like v2.1.4, got {tag!r}")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha256):
        raise ValueError("Expected a 64-character SHA-256")
    return tag[1:], sha256.lower()


def _yaml(fields: dict) -> str:
    """Flat YAML. JSON strings and lists are valid YAML, so values are quoted that way."""
    lines = ["# yaml-language-server: $schema=https://aka.ms/winget-manifest."
             f"{fields['ManifestType']}.{MANIFEST_VERSION}.schema.json", ""]
    for key, value in fields.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            lines.append(f"{key}:")
            for item in value:
                for index, (name, inner) in enumerate(item.items()):
                    lines.append(f"{'- ' if index == 0 else '  '}{name}: {json.dumps(inner)}")
        else:
            lines.append(f"{key}: {json.dumps(value)}")
    return "\n".join(lines) + "\n"


def winget(tag: str, sha256: str, day: str) -> dict[str, str]:
    """The three files of a winget multi-file manifest, by path under winget-pkgs."""
    version, sha256 = check(tag, sha256)
    common = {"PackageIdentifier": PACKAGE, "PackageVersion": version}
    folder = f"manifests/d/deba608/DebloatKit/{version}"
    return {
        f"{folder}/{PACKAGE}.yaml": _yaml({
            **common, "DefaultLocale": "en-US", "ManifestType": "version", "ManifestVersion": MANIFEST_VERSION,
        }),
        f"{folder}/{PACKAGE}.installer.yaml": _yaml({
            **common,
            "InstallerType": "portable",
            "Commands": [COMMAND],
            "ReleaseDate": day,
            "Installers": [{
                "Architecture": "x64",
                "InstallerUrl": exe_url(tag),
                "InstallerSha256": sha256.upper(),
            }],
            "ManifestType": "installer",
            "ManifestVersion": MANIFEST_VERSION,
        }),
        f"{folder}/{PACKAGE}.locale.en-US.yaml": _yaml({
            **common,
            "PackageLocale": "en-US",
            "Publisher": "deba608",
            "PublisherUrl": "https://github.com/deba608",
            "PackageName": "Debloat Kit",
            "Moniker": COMMAND,  # lets people run: winget install debloatkit
            "PackageUrl": REPO,
            "License": "MIT",
            "LicenseUrl": f"{REPO}/blob/{tag}/LICENSE",
            "ShortDescription": DESCRIPTION,
            "Tags": ["debloat", "bloatware", "android", "adb", "privacy"],
            "ReleaseNotesUrl": f"{REPO}/releases/tag/{tag}",
            "ManifestType": "defaultLocale",
            "ManifestVersion": MANIFEST_VERSION,
        }),
    }


def scoop(tag: str, sha256: str) -> str:
    """A Scoop bucket manifest. checkver and autoupdate follow later GitHub releases."""
    version, sha256 = check(tag, sha256)
    manifest = {
        "version": version,
        "description": DESCRIPTION,
        "homepage": REPO,
        "license": "MIT",
        "architecture": {"64bit": {"url": f"{exe_url(tag)}#/{COMMAND}.exe", "hash": sha256}},
        "bin": f"{COMMAND}.exe",
        "shortcuts": [[f"{COMMAND}.exe", "Debloat Kit"]],
        "checkver": {"github": REPO},
        "autoupdate": {
            "architecture": {
                "64bit": {
                    "url": f"{REPO}/releases/download/v$version/DebloatKit-v$version.exe#/{COMMAND}.exe",
                    "hash": {
                        "url": f"{REPO}/releases/download/v$version/DebloatKit-v$version.exe.sha256",
                        "regex": "^([a-fA-F0-9]{64})",
                    },
                }
            }
        },
    }
    return json.dumps(manifest, indent=4) + "\n"


def _hash_file(tag: str) -> str:
    path = Path("dist") / f"DebloatKit-{tag}.exe.sha256"
    try:
        return path.read_text(encoding="utf-8").split()[0]
    except (OSError, IndexError) as exc:
        raise ValueError(f"Pass --sha256, or put {path} in place") from exc


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tag", help="release tag, for example v2.1.4")
    parser.add_argument("--sha256", help="SHA-256 of DebloatKit-<tag>.exe")
    parser.add_argument("--date", default=date.today().isoformat(), help="release date (YYYY-MM-DD)")
    parser.add_argument("--out", default="dist/manifests", help="output folder")
    args = parser.parse_args(argv)
    try:
        date.fromisoformat(args.date)
        sha256 = args.sha256 or _hash_file(args.tag)
        files = {f"winget/{path}": text for path, text in winget(args.tag, sha256, args.date).items()}
        files["scoop/debloat-kit.json"] = scoop(args.tag, sha256)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for name, text in files.items():
        path = Path(args.out) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
