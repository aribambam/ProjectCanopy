#!/bin/zsh
# Installs two launchd jobs for this Mac user (no admin rights needed):
#   com.projectcanopy.refresh    notebooks/refresh.py every Sunday at 03:00 Malaysia time (the Mac's clock is +08:00)
#   com.projectcanopy.dashboard  the dashboard on http://127.0.0.1:8001, kept running, restarted after each refresh
# A Mac that is asleep at 03:00 runs the refresh when it wakes. Remove both with: scripts/install_schedule.sh --remove
set -e
REPO="${0:A:h:h}"
PY="${CANOPY_PYTHON:-$HOME/.venvs/canopy/bin/python}"
AGENTS="$HOME/Library/LaunchAgents"
LOGS="$REPO/data/refresh"
UIDN=$(id -u)
mkdir -p "$AGENTS" "$LOGS"

for job in refresh dashboard; do
  launchctl bootout "gui/$UIDN/com.projectcanopy.$job" 2>/dev/null || true
  rm -f "$AGENTS/com.projectcanopy.$job.plist"
done
if [[ "$1" == "--remove" ]]; then echo "removed both jobs"; exit 0; fi
[[ "$(date +%z)" == "+0800" ]] || echo "note: this Mac's clock is $(date +%Z), not Malaysia time; 03:00 is local time"

cat > "$AGENTS/com.projectcanopy.refresh.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.projectcanopy.refresh</string>
  <key>ProgramArguments</key><array><string>$PY</string><string>$REPO/notebooks/refresh.py</string></array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key><dict><key>PYTHONPATH</key><string>src</string></dict>
  <key>StartCalendarInterval</key><dict><key>Weekday</key><integer>0</integer><key>Hour</key><integer>3</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>$LOGS/launchd_refresh.log</string>
  <key>StandardErrorPath</key><string>$LOGS/launchd_refresh.log</string>
  <key>LowPriorityIO</key><true/>
  <key>Nice</key><integer>10</integer>
</dict></plist>
PLIST

cat > "$AGENTS/com.projectcanopy.dashboard.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.projectcanopy.dashboard</string>
  <key>ProgramArguments</key><array><string>$PY</string><string>$REPO/scripts/serve_dashboard.py</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$LOGS/launchd_dashboard.log</string>
  <key>StandardErrorPath</key><string>$LOGS/launchd_dashboard.log</string>
</dict></plist>
PLIST

for job in refresh dashboard; do launchctl bootstrap "gui/$UIDN" "$AGENTS/com.projectcanopy.$job.plist"; done
echo "installed: refresh on Sundays 03:00, dashboard on http://127.0.0.1:8001"
echo "run the refresh now:  launchctl kickstart gui/$UIDN/com.projectcanopy.refresh"
