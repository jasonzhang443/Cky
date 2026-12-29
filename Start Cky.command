#!/bin/bash
cd "$(dirname "$0")" || exit 1
module=cky
[ "$1" = check ] && module=cky.check
fail() { echo; echo "Setup did not finish. The lines above say why."; exit 1; }
if [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 14 ]; then
  echo "Cky needs macOS 14 or later."; exit 1
fi
uv=$(command -v uv || echo "$HOME/.local/bin/uv")
if [ ! -x "$uv" ]; then
  echo "Cky needs uv, a small tool that sets up Python for it. Installing it from astral.sh..."
  curl -LsSf https://astral.sh/uv/install.sh | sh || fail
fi
if [ ! -f .venv/ready-0.19.0 ]; then
  echo "First start: downloading what Cky needs. This can take a few minutes."
  "$uv" venv --quiet --allow-existing --python 3.12 .venv || fail
  "$uv" pip install --python .venv/bin/python -r requirements-mac.txt || fail
  touch .venv/ready-0.19.0
fi
echo "Keep this window open while you use Cky."
exec .venv/bin/python -m $module
