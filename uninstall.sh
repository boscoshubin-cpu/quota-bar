#!/bin/bash
# Uninstall Quota Bar. 卸载 Quota Bar。
LABEL="com.quotabar.menubar"
PLIST_DST="$HOME/Library/LaunchAgents/$LABEL.plist"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
pkill -f "quota_bar.py" 2>/dev/null || true
rm -f "$PLIST_DST"
echo "✅ Uninstalled & stopped."
