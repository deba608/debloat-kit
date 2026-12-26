"""Prepare versioned sources in a disposable checkout. No network or Git writes."""

import re
import sys
from datetime import date
from pathlib import Path

FILES = ("debloat/__init__.py", "pyproject.toml", "README.md", "docs/packaging.md", "CHANGELOG.md")


def bump_version(version: str, part: str) -> str:
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version):
        raise ValueError(f"Expected major.minor.patch, got {version}")
    index = ("major", "minor", "patch").index(part)
    numbers = list(map(int, version.split(".")))
    numbers[index] += 1
    numbers[index + 1:] = [0] * (2 - index)
    return ".".join(map(str, numbers))


def prepare(root: Path, part: str, day: str, latest: str) -> str:
    date.fromisoformat(day)
    if not latest.startswith("v"):
        raise ValueError("Expected a v-prefixed release tag")
    old = latest[1:]
    new = bump_version(old, part)
    files = {name: (root / name).read_text(encoding="utf-8") for name in FILES}
    for name, key in [("debloat/__init__.py", "__version__"), ("pyproject.toml", "version")]:
        before = f'{key} = "{old}"'
        if files[name].splitlines().count(before) != 1:
            raise ValueError(f"{name} does not match latest release {latest}")
        files[name] = files[name].replace(before, f'{key} = "{new}"')
    for name in ("README.md", "docs/packaging.md"):
        if f"/releases/tag/v{old}" not in files[name]:
            raise ValueError(f"Missing current download link in {name}")
        for prefix in ("/releases/tag/v", "badge/version-", "version ", "[v", "DebloatKit-v"):
            files[name] = files[name].replace(prefix + old, prefix + new)

    log = files["CHANGELOG.md"]
    marker = "## [Unreleased]\n\n"
    compare = "https://github.com/deba608/debloat-kit/compare/"
    link = f"[Unreleased]: {compare}v{old}...HEAD"
    if log.count(marker) != 1 or link not in log or f"## [{new}]" in log:
        raise ValueError("Check changelog headings and comparison links")
    body = log.split(marker, 1)[1]
    fallback = f"See the [release notes](https://github.com/deba608/debloat-kit/releases/tag/v{new}).\n\n"
    heading = f"## [{new}] - {day}\n\n"
    log = log.replace(marker, marker + heading + (fallback if body.startswith("## [") else ""))
    files["CHANGELOG.md"] = log.replace(
        link, f"[Unreleased]: {compare}v{new}...HEAD\n[{new}]: {compare}v{old}...v{new}"
    )
    for name, contents in files.items():
        (root / name).write_text(contents, encoding="utf-8")
    return new


if __name__ == "__main__":
    print("v" + prepare(Path.cwd(), *sys.argv[1:]))
