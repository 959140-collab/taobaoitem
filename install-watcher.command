#!/bin/zsh
launchctl bootout gui/$(id -u)/com.sgnspirit.taobaoitem-watcher 2>/dev/null
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.sgnspirit.taobaoitem-watcher.plist
launchctl kickstart -k gui/$(id -u)/com.sgnspirit.taobaoitem-watcher
echo "taobaoitem watcher installed"
