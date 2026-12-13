#!/usr/bin/env bash
# One command: installs uv if missing, installs dependencies, opens the setup window, and (when you finish it)
# installs OpenJames as a background service that starts by itself after every restart.
set -e
cd "$(dirname "$0")"
if ! command -v uv >/dev/null 2>&1; then
  export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
  command -v uv >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv sync
exec uv run openjames init
