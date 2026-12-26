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

exe=DebloatKit.exe
digest=$(sha256sum "dist/$exe" | cut -d' ' -f1)
expected="$digest  $exe"
[[ "$(tr -d '\r' < "dist/$exe.sha256")" == "$expected" ]] || fail "Checksum mismatch"
notes="$RUNNER_TEMP/notes.md"
cat > "$notes" <<EOF
Download **DebloatKit.exe** and **DebloatKit.exe.sha256** for Windows x64. Python is included.
Compare the SHA-256 value with the checksum before opening the executable.

**SHA-256**  $digest

The build is unsigned. Windows SmartScreen may warn. Run as a standard user and back up personal data before removing apps.
Automated checks use simulated devices. They do not verify removal and restore on physical devices.

[Windows guide](https://github.com/$GITHUB_REPOSITORY/blob/$TAG/docs/packaging.md) · [Android setup](https://github.com/$GITHUB_REPOSITORY/blob/$TAG/docs/android.md#android-in-the-browser)
EOF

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
