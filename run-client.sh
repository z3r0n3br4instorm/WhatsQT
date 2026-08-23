#!/bin/bash
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR"

if [ ! -d "client/venv" ]; then
    echo "[WhatsQT] Initializing Python virtual environment..."
    python3 -m venv client/venv
    ./client/venv/bin/pip install -q PyQt6 requests websockets pillow
fi

export QT_LOGGING_RULES="qt.text.font.db=false"
exec ./client/venv/bin/python3 client/main.py "$@"
