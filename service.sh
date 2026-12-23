#!/bin/bash
# Keep the shelf running from login on (macOS LaunchAgent).
#   ./service.sh             install or reinstall, and start; run it again after a change to the Python code or config.json
#   ./service.sh --lan       the same, and answer the home network too. There is no password: anyone on that network can use the shelf
#   ./service.sh uninstall
# Serves the library in BOOKLIB_HOME (~/.booklib by default). Log: ~/Library/Logs/booklib.log
set -euo pipefail
LABEL=local.booklib; PL="$HOME/Library/LaunchAgents/$LABEL.plist"; HERE="$(cd "$(dirname "$0")" && pwd)"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [[ "${1:-}" == uninstall ]]; then rm -f "$PL"; echo "removed $LABEL"; exit 0; fi
# macOS grants (Full Disk Access, Local Network) belong to the real binary, not the /usr/bin/python3 shim
PY="$(/usr/bin/python3 -c 'import sys; print(sys.base_prefix)')/Resources/Python.app/Contents/MacOS/Python"
[[ -x "$PY" ]] || PY=/usr/bin/python3
mkdir -p "$HOME/Library/LaunchAgents"
/usr/bin/python3 - "$PL" "$LABEL" "$PY" "$HERE/bl" "${BOOKLIB_HOME:-$HOME/.booklib}" "$HOME/Library/Logs/booklib.log" "${1:-}" <<'EOF'
import os, plistlib, sys
pl, label, py, bl, home, log, lan = sys.argv[1:]
with open(pl, "wb") as f:
    plistlib.dump({"Label": label, "ProgramArguments": [py, bl, "serve"] + (["--lan"] if lan == "--lan" else []), "EnvironmentVariables": {"BOOKLIB_HOME": os.path.abspath(home)},
                   "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30, "StandardOutPath": log, "StandardErrorPath": log}, f)
EOF
for _ in 1 2 3 4 5; do sleep 1; launchctl bootstrap "gui/$(id -u)" "$PL" 2>/dev/null && break; done
sleep 1; launchctl print "gui/$(id -u)/$LABEL" | grep -m1 "state ="
tail -1 "$HOME/Library/Logs/booklib.log" 2>/dev/null || true
