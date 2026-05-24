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

if ! conda env list | awk '{print $1}' | grep -qx "RealRun"; then
  conda create -y -n RealRun python=3.11 pip
fi

conda activate RealRun
cd "$PROJECT_DIR"
python -m pip install -r requirements.txt
