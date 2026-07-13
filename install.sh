#!/bin/bash
# Install Quota Bar as a login-launched menu bar agent.
# 安装 Quota Bar 为登录自启的菜单栏工具。
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
LABEL="com.quotabar.menubar"
PY="$DIR/.venv/bin/python"
SCRIPT="$DIR/quota_bar.py"
LOG="$HOME/Library/Logs/quotabar.log"
PLIST_SRC="$DIR/$LABEL.plist"
PLIST_DST="$HOME/Library/LaunchAgents/$LABEL.plist"

# Create the venv on first run if it is missing.
if [ ! -x "$PY" ]; then
    echo "→ creating virtualenv…"
    PY312="$(command -v python3.12 || echo /opt/homebrew/opt/python@3.12/bin/python3.12)"
    "$PY312" -m venv "$DIR/.venv"
    "$PY" -m pip install --quiet --upgrade pip
    "$PY" -m pip install --quiet rumps
fi

mkdir -p "$HOME/Library/LaunchAgents"
sed -e "s#__PYTHON__#$PY#" -e "s#__SCRIPT__#$SCRIPT#" -e "s#__LOG__#$LOG#" \
    "$PLIST_SRC" > "$PLIST_DST"

# Stop any previous instance (ignore errors).
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
pkill -f "quota_bar.py" 2>/dev/null || true

launchctl bootstrap "gui/$(id -u)" "$PLIST_DST"
launchctl enable "gui/$(id -u)/$LABEL"
launchctl kickstart -k "gui/$(id -u)/$LABEL"

echo "✅ Installed & started. Look for  'C xx% · DS ¥x.xx'  in the menu bar."
echo "   Log:       $LOG"
echo "   Uninstall: ./uninstall.sh"
