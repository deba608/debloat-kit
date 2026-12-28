"""Write the pinned UAD-ng list into a folder, for builds that must not download it at run time.

    python -m tools.bundle_uad OUTPUT_FOLDER

The Android app build bundles the list as debloat/data/uad_lists.json. The file is written only
when its SHA-256 matches the pin in debloat/android/policy.py.
"""

import hashlib
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from debloat.android import policy


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: python -m tools.bundle_uad OUTPUT_FOLDER", file=sys.stderr)
        return 2
    request = Request(policy.URL, headers={"User-Agent": "debloat-kit-build"})
    with urlopen(request, timeout=30) as response:
        raw = response.read(12_000_000)
    if hashlib.sha256(raw).hexdigest() != policy.UAD_SHA256:
        print("The UAD-ng list does not match the pinned SHA-256.", file=sys.stderr)
        return 1
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    (out / "uad_lists.json").write_bytes(raw)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
