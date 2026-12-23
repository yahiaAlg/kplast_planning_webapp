#!/usr/bin/env bash
# Linux and macOS. The steps are in build.py.
set -o errexit
cd "$(dirname "$0")"
if [ -z "${PYTHON:-}" ]; then
  PYTHON=$(command -v python || command -v python3)
fi
exec "$PYTHON" build.py
