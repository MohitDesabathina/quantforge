#!/bin/sh
set -eu
cd "$(dirname "$0")"
export QUANTFORGE_SUITE="${1:-fast}"
"${PYTHON:-python3.14}" -IB setup.py "$@"
