#!/bin/bash
# UAT copy of the dashboard: start | save T1 | stop | status | pin. See scripts/uat.py.
exec "$HOME/.venvs/canopy/bin/python" "$(dirname "$0")/uat.py" "$@"
