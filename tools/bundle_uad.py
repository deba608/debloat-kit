"""Write the pinned UAD-ng list into a folder, for builds that must not download it at run time.

    python -m tools.bundle_uad OUTPUT_FOLDER [LOCAL_LIST]

The Android app build bundles the list as debloat/data/uad_lists.json. The file is written only
when its SHA-256 matches the pin in debloat/android/policy.py.
"""

import hashlib
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from debloat.android import policy


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print("Usage: python -m tools.bundle_uad OUTPUT_FOLDER [LOCAL_LIST]", file=sys.stderr)
        return 2
    if len(argv) == 2:
        stream = Path(argv[1]).open("rb")
    else:
        request = Request(policy.URL, headers={"User-Agent": "debloat-kit-build"})
        stream = urlopen(request, timeout=30)
    with stream as response:
        raw = response.read(12_000_001)
    if hashlib.sha256(raw).hexdigest() != policy.UAD_SHA256:
        print("The UAD-ng list does not match the pinned SHA-256.", file=sys.stderr)
        return 1
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    (out / "uad_lists.json").write_bytes(raw)
    (out / "UAD-NOTICE.txt").write_text(
        "UAD-ng package list by Universal Debloater Alliance contributors.\n"
        "Distributed unchanged under GPL-3.0. See assets/UAD-LICENSE.txt in the APK.\n"
        f"Revision: {policy.UAD_COMMIT}\nSource: {policy.URL}\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
