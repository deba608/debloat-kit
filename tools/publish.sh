#!/usr/bin/env bash
# Run on the Linux release runner after all four test jobs have passed.
set -euo pipefail
mode=${1:?Specify preview or publish}
[[ "$mode" == preview || "$mode" == publish ]] || exit 1
fail() { echo "::error::$*" >&2; exit 1; }

[[ "$(git rev-parse HEAD)" == "$GITHUB_SHA" ]] || fail "Unexpected checkout"
prepared=$(python3 tools/release.py "$BUMP" "$DAY" "$LATEST")
[[ "$prepared" == "$TAG" ]] || fail "Version mismatch"
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
git add README.md CHANGELOG.md debloat/__init__.py pyproject.toml docs/packaging.md
git diff --cached --check
git commit -m "chore: release $TAG"

exe="DebloatKit-$TAG.exe"
digest=$(sha256sum "dist/$exe" | cut -d' ' -f1)
expected="$digest  $exe"
[[ "$(tr -d '\r' < "dist/$exe.sha256")" == "$expected" ]] || fail "Checksum mismatch"
notes="$RUNNER_TEMP/notes.md"
# "What's new" is this version's CHANGELOG section, written for people rather than commit titles.
changes=$(awk -v head="## [${TAG#v}]" 'index($0, head) == 1 { found = 1; next } found && /^## \[/ { exit } found' CHANGELOG.md |
  grep -v '^See the \[release notes\]' | sed -e '/./,$!d' || true)
base="https://github.com/$GITHUB_REPOSITORY"
{
  if [[ -n "${changes//[[:space:]]/}" ]]; then
    printf "## What's new\n\n%s\n\n" "$changes"
  fi
  cat <<EOF
## Download

| File | What it is |
| --- | --- |
| [**$exe**]($base/releases/download/$TAG/$exe) | The app for Windows x64. Python is included; nothing to install. |
| [$exe.sha256]($base/releases/download/$TAG/$exe.sha256) | Checksum to confirm the download is intact. |

**SHA-256** \`$digest\`

Check it in PowerShell before opening the app. The two values must match:

\`\`\`powershell
(Get-FileHash .\\$exe -Algorithm SHA256).Hash.ToLower()
\`\`\`

## Before you start

- The app is not code-signed yet, so Windows SmartScreen may warn. Choose **More info**, then **Run anyway**, only if the checksum matches.
- Run it as your normal user, not as administrator.
- Back up personal data first. Removed apps and changed ad settings can be put back from **History** and **Block ads**.
- Automated tests use simulated phones and PCs; removal and restore are not tested on real devices in CI.

[Windows guide]($base/blob/$TAG/docs/packaging.md) · [Android guide]($base/blob/$TAG/docs/android.md#android-in-the-browser) · [Changelog]($base/blob/$TAG/CHANGELOG.md)
EOF
} > "$notes"

if [[ "$mode" == preview ]]; then
  git tag "$TAG"
  echo "Preview of $TAG. No remote changes." >> "$GITHUB_STEP_SUMMARY"
  cat "$notes" >> "$GITHUB_STEP_SUMMARY"
  exit 0
fi

[[ "$GITHUB_EVENT_NAME" == workflow_dispatch && "$GITHUB_REF" == refs/heads/main ]] || fail "Dispatch from main only"
git fetch origin main --tags
remote=$(git rev-parse origin/main)
if git show-ref --quiet --verify "refs/tags/$TAG"; then
  # A previous attempt may have pushed both refs but lost its network connection.
  [[ "$(git rev-parse "$TAG^{commit}")" == "$remote" &&
     "$(git rev-parse "$remote^")" == "$GITHUB_SHA" &&
     "$(git rev-parse "$remote^{tree}")" == "$(git rev-parse HEAD^{tree})" ]] ||
     fail "Existing tag does not match this release"
else
  [[ "$remote" == "$GITHUB_SHA" ]] || fail "main changed. Start a fresh workflow."
  [[ "$(gh api "repos/$GITHUB_REPOSITORY/releases/latest" --jq .tag_name)" == "$LATEST" ]] || fail "Latest release changed"
  git tag -a "$TAG" -m "Debloat Kit $TAG"
  git push --atomic origin HEAD:refs/heads/main "refs/tags/$TAG"
fi

# Only resume drafts belonging to this workflow run. Never overwrite published assets.
marker="<!-- release-run-$GITHUB_RUN_ID -->"
echo "$marker" >> "$notes"
if ! gh release view "$TAG" --json body,isDraft > "$RUNNER_TEMP/release.json" 2>/dev/null; then
  gh release create "$TAG" --verify-tag --draft --title "Debloat Kit $TAG" \
    --notes-file "$notes" --generate-notes --notes-start-tag "$LATEST"
  gh release view "$TAG" --json body,isDraft > "$RUNNER_TEMP/release.json"
fi
jq -e --arg marker "$marker" --arg digest "$digest" \
  '(.body | contains($marker)) and (.body | contains($digest))' "$RUNNER_TEMP/release.json" >/dev/null ||
  fail "Existing release belongs to another run or a different build"

verify_downloads() {
  local folder
  folder=$(mktemp -d)
  gh release download "$TAG" --dir "$folder" --pattern "$exe" --pattern "$exe.sha256"
  cmp "dist/$exe" "$folder/$exe"
  cmp "dist/$exe.sha256" "$folder/$exe.sha256"
}

if jq -e .isDraft "$RUNNER_TEMP/release.json" >/dev/null; then
  gh release upload "$TAG" "dist/$exe" "dist/$exe.sha256" --clobber
  verify_downloads
  gh release edit "$TAG" --draft=false --latest
fi
verify_downloads
echo "[Verified Debloat Kit $TAG](https://github.com/$GITHUB_REPOSITORY/releases/tag/$TAG)" >> "$GITHUB_STEP_SUMMARY"
