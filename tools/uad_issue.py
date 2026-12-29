"""Maintain a single monthly review issue per UAD-ng candidate in GitHub Actions."""

import json
import re
import subprocess
import sys

from tools.update_uad_pin import REPO


def gh(*args, body=None):
    return subprocess.run(["gh", *args], input=body, capture_output=False, stdout=subprocess.PIPE,
                          encoding="utf-8", check=True).stdout


def publish(report):
    if report["status"] == "unchanged":
        return
    sha = report["commit"]
    if report["status"] != "changed" or not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("Expected a validated candidate")
    marker = f"<!-- uad-review:{sha} -->"
    # Include closed issues so a maintainer's decision to decline is respected.
    query = ('.[] | select(.pull_request == null and .user.login == "github-actions[bot]" '
             f'and ((.body // "") | startswith("{marker}"))) | .number')
    existing = gh("api", "--paginate", "repos/{owner}/{repo}/issues?state=all&per_page=100", "--jq", query)
    rows = report["changes"]
    counts = {kind: sum(row["change"] == kind for row in rows) for kind in ("added", "removed", "modified")}
    lines = [
        marker, f"[Compare upstream revisions](https://github.com/{REPO}/compare/{report['previous']}...{sha})",
        f"Packages: {report['old_count']} → {report['new_count']}. "
        f"Added {counts['added']}, removed {counts['removed']}, modified {counts['modified']}.",
        f"SHA-256: `{report['sha256']}`",
        "Review local protections, rating changes and dependencies before updating. "
        "Run `python tools/update_uad_pin.py --check --json` for the full current comparison.",
    ]
    for row in sorted(rows, key=lambda r: not (r.get("relaxed") or r.get("conflict"))):
        # Only render package identifiers, never arbitrary upstream text.
        name = row["package"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,200}", name):
            name = "(see JSON)"
        flags = [k for k in ("conflict", "relaxed", "protected", "dependencies", "neededBy", "description_changed")
                 if row.get(k)]
        if row.get("local_rating"):
            flags.append("local " + row["local_rating"])
        if "rating" in row:
            flags.append(" → ".join(x or "absent" for x in row["rating"]))
        lines.append(f"- `{name}` {row['change']} " + ", ".join(flags))
        if len(lines) == 104 and len(rows) > 100:
            lines.append("Showing the first 100 changes. See the complete JSON comparison.")
            break
    body = "\n".join(lines)
    if existing.strip():
        gh("issue", "edit", existing.splitlines()[0], "--body-file", "-", body=body)
    else:
        gh("issue", "create", "--title", f"Review UAD-ng {sha[:12]}", "--body-file", "-", body=body)


if __name__ == "__main__":
    publish(json.load(sys.stdin))
