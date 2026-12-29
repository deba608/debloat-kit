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

# Every build must have used exactly the files this release commit (and its tag) holds.
tree=$(git rev-parse HEAD^{tree})
for build in windows linux macos android; do
  file="dist/source-tree-$build-$TAG.txt"
  [[ -f "$file" ]] || fail "Missing source tree record from the $build build"
  [[ "$(tr -d '\r\n' < "$file")" == "$tree" ]] || fail "The $build build used different sources than the release commit"
done
uad=$(sed -n 's/^UAD_SHA256 = "\([0-9a-f]*\)"$/\1/p' debloat/android/policy.py)
[[ -n "$uad" ]] || fail "Could not read the UAD-ng pin"
{
  echo "### Build inputs"
  echo
  echo "- Triggering commit: \`$GITHUB_SHA\`"
  echo "- Release commit: \`$(git rev-parse HEAD)\` (tree \`$tree\`, same for all four builds)"
  echo "- UAD-ng list SHA-256: \`$uad\`"
  echo
} >> "$GITHUB_STEP_SUMMARY"

exe="DebloatKit-$TAG.exe"
linux="DebloatKit-$TAG-linux-x86_64"
mac="DebloatKit-$TAG-macos-arm64"
apk="DebloatKit-$TAG-android.apk"
check_digest() {
  local digest
  digest=$(sha256sum "dist/$1" | cut -d' ' -f1)
  [[ "$(tr -d '\r' < "dist/$1.sha256")" == "$digest  $1" ]] || fail "Checksum mismatch for $1"
  echo "$digest"
}
digest=$(check_digest "$exe")
linux_digest=$(check_digest "$linux")
mac_digest=$(check_digest "$mac")
apk_digest=$(check_digest "$apk")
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
| [**$linux**]($base/releases/download/$TAG/$linux) | The app for Linux x64 (glibc 2.39 or newer). Android phones only. |
| [$linux.sha256]($base/releases/download/$TAG/$linux.sha256) | Checksum for the Linux app. |
| [**$mac**]($base/releases/download/$TAG/$mac) | The app for Macs with Apple silicon. Android phones only. |
| [$mac.sha256]($base/releases/download/$TAG/$mac.sha256) | Checksum for the macOS app. |
| [**$apk**]($base/releases/download/$TAG/$apk) | Android 11 or newer, with Shizuku. |
| [$apk.sha256]($base/releases/download/$TAG/$apk.sha256) | Checksum for the Android app. |

**SHA-256 (Android)** \`$apk_digest\`

**SHA-256 (Windows)** \`$digest\`

**SHA-256 (Linux)** \`$linux_digest\`

**SHA-256 (macOS)** \`$mac_digest\`

Check the Windows app in PowerShell before opening it. The two values must match:

\`\`\`powershell
(Get-FileHash .\\$exe -Algorithm SHA256).Hash.ToLower()
\`\`\`

On Linux, check and start the app from the download folder:

\`\`\`bash
sha256sum -c $linux.sha256 && chmod +x $linux && ./$linux
\`\`\`

On macOS, in Terminal in the download folder. The app is not signed by Apple, so the second command lets it run:

\`\`\`bash
shasum -a 256 -c $mac.sha256 && { xattr -d com.apple.quarantine $mac 2>/dev/null; chmod +x $mac && ./$mac; }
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
jq -e --arg marker "$marker" --arg digest "$digest" --arg linux_digest "$linux_digest" --arg mac_digest "$mac_digest" --arg apk_digest "$apk_digest" \
  '(.body | contains($marker)) and (.body | contains($digest)) and (.body | contains($linux_digest)) and (.body | contains($mac_digest)) and (.body | contains($apk_digest))' "$RUNNER_TEMP/release.json" >/dev/null ||
  fail "Existing release belongs to another run or a different build"

verify_downloads() {
  local folder
  folder=$(mktemp -d)
  gh release download "$TAG" --dir "$folder" --pattern "$exe" --pattern "$exe.sha256" \
    --pattern "$linux" --pattern "$linux.sha256" --pattern "$mac" --pattern "$mac.sha256" --pattern "$apk" --pattern "$apk.sha256"
  for file in "$exe" "$exe.sha256" "$linux" "$linux.sha256" "$mac" "$mac.sha256" "$apk" "$apk.sha256"; do
    cmp "dist/$file" "$folder/$file"
  done
  # Each app must carry an attestation from this repository's release workflow.
  for file in "$exe" "$linux" "$mac" "$apk"; do
    gh attestation verify "$folder/$file" --repo "$GITHUB_REPOSITORY" \
      --signer-workflow "$GITHUB_REPOSITORY/.github/workflows/release.yml" >/dev/null ||
      fail "Attestation check failed for $file"
  done
}

if jq -e .isDraft "$RUNNER_TEMP/release.json" >/dev/null; then
  gh release upload "$TAG" "dist/$exe" "dist/$exe.sha256" "dist/$linux" "dist/$linux.sha256" "dist/$mac" "dist/$mac.sha256" "dist/$apk" "dist/$apk.sha256" --clobber
  verify_downloads
  gh release edit "$TAG" --draft=false --latest
fi
verify_downloads
echo "[Verified Debloat Kit $TAG](https://github.com/$GITHUB_REPOSITORY/releases/tag/$TAG)" >> "$GITHUB_STEP_SUMMARY"
