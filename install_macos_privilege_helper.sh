#!/bin/zsh
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR_OVERRIDE:-${0:A:h}}"
HELPER_DIR="/usr/local/libexec/fake-location"
HELPER_PATH="$HELPER_DIR/privileged_runner"
SUDOERS_PATH="/etc/sudoers.d/fake-location-realrun"
if [[ "$(id -u)" -eq 0 ]]; then
  USER_NAME="$(stat -f %Su /dev/console)"
else
  USER_NAME="$(id -un)"
fi
USER_HOME="$(dscl . -read "/Users/$USER_NAME" NFSHomeDirectory | awk '{print $2}')"
APP_SUPPORT_PROJECT="$USER_HOME/Library/Application Support/FakeLocation/project"

if [[ -f "$USER_HOME/miniconda3/etc/profile.d/conda.sh" ]]; then
  source "$USER_HOME/miniconda3/etc/profile.d/conda.sh"
elif [[ -f "$USER_HOME/anaconda3/etc/profile.d/conda.sh" ]]; then
  source "$USER_HOME/anaconda3/etc/profile.d/conda.sh"
elif [[ -f "/opt/miniconda3/etc/profile.d/conda.sh" ]]; then
  source "/opt/miniconda3/etc/profile.d/conda.sh"
elif [[ -f "/opt/anaconda3/etc/profile.d/conda.sh" ]]; then
  source "/opt/anaconda3/etc/profile.d/conda.sh"
else
  echo "conda.sh not found. Install Miniconda or Anaconda first."
  exit 1
fi

conda activate RealRun
PYTHON_PATH="$(python -c 'import sys; print(sys.executable)')"

tmp_helper="$(mktemp)"
cat > "$tmp_helper" <<EOF
#!/bin/zsh
set -euo pipefail

PYTHON_PATH=${(qqq)PYTHON_PATH}
SOURCE_PROJECT=${(qqq)PROJECT_DIR}
APP_SUPPORT_PROJECT=${(qqq)APP_SUPPORT_PROJECT}

PROJECT_DIR=""
ENV_NAME=""
LOG_PATH=""
STOP_PATH=""

while [[ \$# -gt 0 ]]; do
  case "\$1" in
    --project-dir)
      PROJECT_DIR="\$2"
      shift 2
      ;;
    --env-name)
      ENV_NAME="\$2"
      shift 2
      ;;
    --log-path)
      LOG_PATH="\$2"
      shift 2
      ;;
    --stop-path)
      STOP_PATH="\$2"
      shift 2
      ;;
    *)
      echo "Unexpected argument: \$1" >&2
      exit 64
      ;;
  esac
done

if [[ "\$ENV_NAME" != "RealRun" ]]; then
  echo "Unexpected env name: \$ENV_NAME" >&2
  exit 64
fi

if [[ -z "\$PROJECT_DIR" || -z "\$LOG_PATH" || -z "\$STOP_PATH" ]]; then
  echo "Missing required arguments" >&2
  exit 64
fi

PROJECT_REAL="\$(cd "\$PROJECT_DIR" && pwd -P)"
SOURCE_REAL="\$(cd "\$SOURCE_PROJECT" && pwd -P)"

allowed=false
if [[ "\$PROJECT_REAL" == "\$SOURCE_REAL" ]]; then
  allowed=true
elif [[ -d "\$APP_SUPPORT_PROJECT" ]]; then
  APP_SUPPORT_REAL="\$(cd "\$APP_SUPPORT_PROJECT" && pwd -P)"
  if [[ "\$PROJECT_REAL" == "\$APP_SUPPORT_REAL" ]]; then
    allowed=true
  fi
fi

if [[ "\$allowed" != true ]]; then
  echo "Project path is not allowed: \$PROJECT_REAL" >&2
  exit 77
fi

case "\$LOG_PATH" in
  "\$PROJECT_REAL/.desktop_state/"*) ;;
  *)
    echo "Log path is not allowed: \$LOG_PATH" >&2
    exit 77
    ;;
esac

case "\$STOP_PATH" in
  "\$PROJECT_REAL/.desktop_state/"*) ;;
  *)
    echo "Stop path is not allowed: \$STOP_PATH" >&2
    exit 77
    ;;
esac

exec "\$PYTHON_PATH" "\$PROJECT_REAL/desktop_runner.py" \\
  --project-dir "\$PROJECT_REAL" \\
  --env-name "\$ENV_NAME" \\
  --log-path "\$LOG_PATH" \\
  --stop-path "\$STOP_PATH"
EOF

tmp_sudoers="$(mktemp)"
cat > "$tmp_sudoers" <<EOF
$USER_NAME ALL=(root) NOPASSWD: $HELPER_PATH *
EOF

sudo mkdir -p "$HELPER_DIR"
sudo install -o root -g wheel -m 0755 "$tmp_helper" "$HELPER_PATH"
sudo install -o root -g wheel -m 0440 "$tmp_sudoers" "$SUDOERS_PATH"
sudo visudo -cf "$SUDOERS_PATH"

rm -f "$tmp_helper" "$tmp_sudoers"

echo "Installed passwordless helper:"
echo "  $HELPER_PATH"
echo "Installed sudoers rule:"
echo "  $SUDOERS_PATH"
