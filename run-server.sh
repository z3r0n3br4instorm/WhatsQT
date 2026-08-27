#!/bin/bash
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR/server"

# Default configuration if not provided in environment
export PORT="${PORT:-3000}"
# Loopback by default so a bare-metal server is not exposed to the network.
# Override with HOST=0.0.0.0 (and set AUTH_TOKEN) to serve other machines.
export HOST="${HOST:-127.0.0.1}"

echo "Starting WhatsQT WhatsApp Web Server on ${HOST}:${PORT}..."
exec node server.js
