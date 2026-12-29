#!/usr/bin/env bash
# Record the Git tree of the prepared release sources, so publish can check
# that every build used the same files as the release tag.
# Uses a separate index; the checkout's own index is not changed.
set -euo pipefail
out=${1:?Specify the output file}
index="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/source-tree-index-$$"
trap 'rm -f "$index"' EXIT
export GIT_INDEX_FILE="$index"
git read-tree HEAD
git -c core.autocrlf=true add -A
mkdir -p "$(dirname "$out")"
git write-tree > "$out"
echo "Prepared source tree: $(cat "$out")"
