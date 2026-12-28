"""Move the pinned UAD-ng list to its newest commit.

    python tools/update_uad_pin.py          # rewrite debloat/android/policy.py
    python tools/update_uad_pin.py --check  # only print what would change

Downloads the list from the new commit, checks it parses like load_uad expects,
and writes the commit and its SHA-256 into policy.py. Review the diff, run the
tests, and mention the update in CHANGELOG.md.
"""

import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

REPO = "Universal-Debloater-Alliance/universal-android-debloater-next-generation"
LIST = "resources/assets/uad_lists.json"
POLICY = Path(__file__).resolve().parents[1] / "debloat" / "android" / "policy.py"


def _get(url: str, limit: int) -> bytes:
    request = Request(url, headers={"User-Agent": "debloat-kit-pin-updater"})
    with urlopen(request, timeout=30) as response:
        return response.read(limit)


def latest_commit() -> tuple[str, str]:
    """(commit SHA, ISO date) of the newest commit that touched the list."""
    data = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits?path={LIST}&per_page=1", 1_000_000))
    return data[0]["sha"], data[0]["commit"]["committer"]["date"]


def check_list(raw: bytes) -> int:
    """Number of packages; raises ValueError if load_uad would reject the file."""
    data = json.loads(raw)
    if not isinstance(data, dict) or not data:
        raise ValueError("UAD-ng list is empty or not an object")
    for name, item in data.items():
        if not isinstance(item.get("description"), str) or not isinstance(item.get("removal"), str):
            raise ValueError(f"UAD-ng entry {name} lacks description or removal")
        for key in ("neededBy", "dependencies"):
            if not isinstance(item.get(key), list) or not all(isinstance(x, str) for x in item[key]):
                raise ValueError(f"UAD-ng entry {name} has a bad {key}")
    return len(data)


def rewrite(source: str, commit: str, digest: str, day: str) -> str:
    """policy.py source with the pin moved to ``commit``/``digest``."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Expected a 40-character commit and a 64-character SHA-256")
    source, commits = re.subn(r'^UAD_COMMIT = "[0-9a-f]{40}"(?:  # [^\r\n]*)?(?=\r?$)',
                              f'UAD_COMMIT = "{commit}"  # {day}', source, count=1, flags=re.M)
    source, digests = re.subn(r'^UAD_SHA256 = "[0-9a-f]{64}"(?=\r?$)', f'UAD_SHA256 = "{digest}"', source, count=1, flags=re.M)
    if commits != 1 or digests != 1:
        raise ValueError("Could not find UAD_COMMIT and UAD_SHA256 in policy.py")
    return source


def main(argv: list[str]) -> int:
    check_only = argv == ["--check"]
    if argv and not check_only:
        print(__doc__.strip())
        return 2
    commit, when = latest_commit()
    raw = _get(f"https://raw.githubusercontent.com/{REPO}/{commit}/{LIST}", 12_000_000)
    count = check_list(raw)
    digest = hashlib.sha256(raw).hexdigest()
    old = POLICY.read_bytes().decode("utf-8")
    new = rewrite(old, commit, digest, when[:10])
    print(f"Newest list: {commit} ({when[:10]}), {count} packages, sha256 {digest}")
    if new == old:
        print("Already pinned to this commit.")
    elif check_only:
        print("Run without --check to update debloat/android/policy.py.")
    else:
        POLICY.write_bytes(new.encode("utf-8"))
        print("Updated debloat/android/policy.py. Review the diff and run the tests.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
