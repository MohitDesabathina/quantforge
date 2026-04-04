#!/bin/sh
set -eu
cd "$(dirname "$0")"
export QUANTFORGE_SUITE="${1:-fast}"
.venv/bin/python server.py
