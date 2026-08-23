#!/bin/bash
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR/server"

# Default configuration if not provided in environment
export PORT="${PORT:-3000}"
export HOST="${HOST:-0.0.0.0}"

echo "Starting WhatsQT WhatsApp Web Server on ${HOST}:${PORT}..."
exec node server.js
