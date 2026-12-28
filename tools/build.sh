#!/usr/bin/env bash
# Run on Linux x64 with PyInstaller installed. The build needs the glibc of the
# oldest system it should run on: a binary built on Ubuntu 24.04 needs glibc 2.39+.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m unittest discover -s tests -t .
version=${1:-}
if [[ -z "$version" ]]; then
  version="v$(python3 -c "import debloat; print(debloat.__version__)")"
fi
[[ "$version" == v* ]] || version="v$version"
name="DebloatKit-$version-linux-x86_64"
mkdir -p build
python3 -m PyInstaller --clean --noconfirm --onefile --noupx \
  --name "$name" --paths . --collect-data debloat --specpath build tools/launcher.py

app="$PWD/dist/$name"
# Self-test outside the checkout, so the bundle cannot borrow files from it.
(cd "${TMPDIR:-/tmp}" && timeout 60 "$app" --self-test) || {
  echo "Frozen application self-test failed" >&2
  exit 1
}
digest=$(sha256sum "$app" | cut -d' ' -f1)
printf '%s  %s\n' "$digest" "$name" > "$app.sha256"
echo "$app verified ($digest)"
