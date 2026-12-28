#!/usr/bin/env bash
# Build the Linux x64 or macOS Apple silicon app. Run on that system with PyInstaller installed.
# Linux: the app needs the glibc of the system that built it or newer; a build on Ubuntu 24.04 needs glibc 2.39+.
# macOS: the app is not signed or notarized, so Gatekeeper blocks it until the user allows it.
set -euo pipefail
cd "$(dirname "$0")/.."

case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) platform=linux-x86_64 ;;
  Darwin-arm64) platform=macos-arm64 ;;
  *) echo "Unsupported system: $(uname -s) $(uname -m)" >&2; exit 1 ;;
esac

python3 -m unittest discover -s tests -t .
version=${1:-}
if [[ -z "$version" ]]; then
  version="v$(python3 -c "import debloat; print(debloat.__version__)")"
fi
[[ "$version" == v* ]] || version="v$version"
name="DebloatKit-$version-$platform"
mkdir -p build
python3 -m PyInstaller --clean --noconfirm --onefile --noupx \
  --name "$name" --paths . --collect-data debloat --specpath build tools/launcher.py

app="$PWD/dist/$name"
# Self-test outside the checkout, so the bundle cannot borrow files from it.
# Python runs it because macOS has no timeout command.
python3 - "$app" <<'EOF' || { echo "Frozen application self-test failed" >&2; exit 1; }
import subprocess, sys, tempfile
sys.exit(subprocess.run([sys.argv[1], "--self-test"], cwd=tempfile.gettempdir(), timeout=60).returncode)
EOF
if command -v sha256sum >/dev/null; then
  digest=$(sha256sum "$app" | cut -d' ' -f1)
else
  digest=$(shasum -a 256 "$app" | cut -d' ' -f1)
fi
printf '%s  %s\n' "$digest" "$name" > "$app.sha256"
echo "$app verified ($digest)"
