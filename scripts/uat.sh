#!/bin/bash
exec "$HOME/.venvs/canopy/bin/python" "$(dirname "$0")/uat.py" "$@"
