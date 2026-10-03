#!/bin/zsh
set -euo pipefail

PROJECT_DIR="${0:A:h}"

if [[ -f "$HOME/miniconda3/etc/profile.d/conda.sh" ]]; then
  source "$HOME/miniconda3/etc/profile.d/conda.sh"
elif [[ -f "$HOME/anaconda3/etc/profile.d/conda.sh" ]]; then
  source "$HOME/anaconda3/etc/profile.d/conda.sh"
elif [[ -f "/opt/miniconda3/etc/profile.d/conda.sh" ]]; then
  source "/opt/miniconda3/etc/profile.d/conda.sh"
elif [[ -f "/opt/anaconda3/etc/profile.d/conda.sh" ]]; then
  source "/opt/anaconda3/etc/profile.d/conda.sh"
else
  echo "conda.sh not found. Install Miniconda or Anaconda first."
  exit 1
fi

conda activate RealRun
cd "$PROJECT_DIR"
BUILD_TMP="$(mktemp -d "${TMPDIR:-/tmp}/fakelocation-build.XXXXXX")"
trap 'rm -rf "$BUILD_TMP"' EXIT
export PYINSTALLER_CONFIG_DIR="$BUILD_TMP/pyinstaller"
export PYTHONPYCACHEPREFIX="$BUILD_TMP/pycache"
python -m PyInstaller --clean --noconfirm \
  --workpath "$BUILD_TMP/work" --distpath "$BUILD_TMP/dist" FakeLocation-macos.spec
codesign --verify --deep --strict "$BUILD_TMP/dist/FakeLocation.app"
mkdir -p "$PROJECT_DIR/dist"
rm -rf "$PROJECT_DIR/dist/FakeLocation.app"
ditto "$BUILD_TMP/dist/FakeLocation.app" "$PROJECT_DIR/dist/FakeLocation.app"
echo "Build completed: $PROJECT_DIR/dist/FakeLocation.app"
