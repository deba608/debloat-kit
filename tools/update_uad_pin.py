"""Compare the pinned UAD-ng list with upstream before updating it.

    python tools/update_uad_pin.py --check [--json]
    python tools/update_uad_pin.py --reviewed FULL_COMMIT
"""

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from debloat.android.catalog import load_catalog
from debloat.android.planner import is_protected
from debloat.android.policy import KNOWN

REPO = "Universal-Debloater-Alliance/universal-android-debloater-next-generation"
LIST = "resources/assets/uad_lists.json"
POLICY = Path(__file__).resolve().parents[1] / "debloat" / "android" / "policy.py"
LEVELS = ("Recommended", "Advanced", "Expert", "Unsafe")


def _get(url: str, limit: int) -> bytes:
    request = Request(url, headers={"User-Agent": "debloat-kit-pin-updater"})
    with urlopen(request, timeout=30) as response:
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("Upstream response exceeds the size limit")
        return raw


def latest_commit() -> tuple[str, str]:
    """(commit SHA, ISO date) of the newest commit that touched the list."""
    data = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits?path={LIST}&per_page=1", 1_000_000))
    return data[0]["sha"], data[0]["commit"]["committer"]["date"]


def parse_list(raw: bytes) -> dict:
    data = json.loads(raw)
    if not isinstance(data, dict) or not data:
        raise ValueError("UAD-ng list is empty or not an object")
    for name, item in data.items():
        if not name.strip() or not isinstance(item, dict):
            raise ValueError("Invalid UAD-ng package entry")
        if not isinstance(item.get("description"), str) or item.get("removal") not in LEVELS:
            raise ValueError(f"Invalid description or rating for {name}")
        for key in ("neededBy", "dependencies"):
            if not isinstance(item.get(key), list) or not all(isinstance(x, str) for x in item[key]):
                raise ValueError(f"UAD-ng entry {name} has a bad {key}")
    return data


def check_list(raw: bytes) -> int:
    return len(parse_list(raw))


def rewrite(source: str, commit: str, digest: str, day: str) -> str:
    day = date.fromisoformat(day).isoformat()
    """policy.py source with the pin moved to ``commit``/``digest``."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Expected a 40-character commit and a 64-character SHA-256")
    source, commits = re.subn(r'^UAD_COMMIT = "[0-9a-f]{40}"(?:  # [^\r\n]*)?(?=\r?$)',
                              f'UAD_COMMIT = "{commit}"  # {day}', source, count=1, flags=re.M)
    source, digests = re.subn(r'^UAD_SHA256 = "[0-9a-f]{64}"(?=\r?$)', f'UAD_SHA256 = "{digest}"', source, count=1, flags=re.M)
    if commits != 1 or digests != 1:
        raise ValueError("Could not find UAD_COMMIT and UAD_SHA256 in policy.py")
    return source


def changes(old, new):
    local = {entry.package.lower(): entry.rating for entry in load_catalog()}
    for name in sorted(old.keys() | new.keys()):
        before, after = old.get(name, {}), new.get(name, {})
        if before == after:
            continue
        key = name.lower()
        row = {"package": name, "change": "added" if not before else "removed" if not after else "modified",
               "local_rating": local.get(key), "protected": is_protected(name) or key in KNOWN["keep"],
               "rules": sorted(rule for rule, names in KNOWN.items() if key in names)}
        previous, current = before.get("removal"), after.get("removal")
        if previous != current:
            row["rating"] = [previous, current]
        if previous and current and LEVELS.index(current) < LEVELS.index(previous):
            row["relaxed"] = True
        if current and ((current != "Unsafe" and (row["protected"] or local.get(key) in ("unsafe", "never")))
                        or (current == "Recommended" and local.get(key) == "advanced")
                        or (current in ("Expert", "Unsafe") and local.get(key) in ("safe", "advanced"))):
            row["conflict"] = True
        for field in ("dependencies", "neededBy"):
            a, b = set(before.get(field, [])), set(after.get(field, []))
            if a != b:
                row[field] = {"added": sorted(b - a), "removed": sorted(a - b)}
        if before and after and before["description"] != after["description"]:
            row["description_changed"] = True
        yield row


def fetch(commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Invalid upstream commit")
    return _get(f"https://raw.githubusercontent.com/{REPO}/{commit}/{LIST}", 12_000_000)


def compare(reviewed):
    source = POLICY.read_bytes().decode("utf-8")
    pin = re.search(r'^UAD_COMMIT = "([0-9a-f]{40})"', source, re.M)
    checksum = re.search(r'^UAD_SHA256 = "([0-9a-f]{64})"', source, re.M)
    if not pin or not checksum:
        raise ValueError("Cannot read the current pin")
    previous = pin[1]
    commit, when = latest_commit()
    if reviewed and reviewed != commit:
        raise ValueError("The reviewed commit differs from upstream. Run --check again.")
    baseline = fetch(previous)
    if hashlib.sha256(baseline).hexdigest() != checksum[1]:
        raise ValueError("The current list does not match its pinned SHA-256")
    old = parse_list(baseline)
    raw = fetch(commit) if previous != commit else baseline
    new = parse_list(raw)
    digest = hashlib.sha256(raw).hexdigest()
    updated = rewrite(source, commit, digest, when[:10])
    report = dict(status="unchanged" if previous == commit else "changed", previous=previous,
                  commit=commit, sha256=digest, old_count=len(old), new_count=len(new),
                  changes=list(changes(old, new)))
    if reviewed and previous != commit:
        if POLICY.read_bytes() != source.encode("utf-8"):
            raise ValueError("Local pin changed during review")
        temp = POLICY.with_suffix(".py.tmp")
        temp.write_bytes(updated.encode("utf-8"))
        temp.replace(POLICY)
        report["status"] = "updated"
    return report


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Compare without writing (default)")
    mode.add_argument("--reviewed", metavar="COMMIT", help="Apply this exact reviewed upstream revision")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = compare(args.reviewed)
    except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError) as exc:
        print(json.dumps(dict(status="error", error=str(exc))) if args.json else f"Check failed: {exc}")
        return 1
    if args.json:
        print(json.dumps(report))
    else:
        print(f"{report['status']}: {report['commit']} ({report['old_count']} -> {report['new_count']} packages)")
        print("SHA-256:", report["sha256"])
        for row in report["changes"]:
            print(json.dumps({k: v for k, v in row.items() if v}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
