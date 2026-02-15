#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
env -u LD_LIBRARY_PATH -u GTK_PATH python3 "$DIR/vpn-connect.py" "$@"
