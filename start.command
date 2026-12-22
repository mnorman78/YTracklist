#!/bin/bash
# Double-click to start YTracklist. The first run installs what it needs.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! .venv/bin/python -c 'import ytmusicapi' 2>/dev/null; then
  echo "Setting up (first run only)..."
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "YTracklist needs Python 3.10 or newer: https://www.python.org/downloads/"; exit 1; }
  python3 -m venv --clear .venv && .venv/bin/python -m pip install -q -r requirements.txt || exit 1
fi
exec .venv/bin/python app.py "$@"
