#!/usr/bin/env bash
# Disposable CI emulator only. Never seed or inspect a user's device.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && $(adb shell getprop ro.kernel.qemu | tr -d '\r') == 1 ]]
pkg=io.github.deba608.debloatkit
home="/data/user/0/$pkg"
adb install old.apk
adb root
adb wait-for-device
uid=$(adb shell stat -c %u "$home" | tr -d '\r')
[[ "$uid" =~ ^[0-9]+$ ]]
adb shell "mkdir -p $home/files/backups"
echo '{"version":1,"devices":{"android:TEST":{"removed":[{"id":"example.test"}]}}}' > state.json
echo '{"platform":"android","device_id":"TEST","created_at":"2027-01-01","actions":[]}' > backup.json
adb push state.json "$home/files/state.json"
adb push backup.json "$home/files/backups/test.json"
adb shell "chown -R $uid:$uid $home/files && restorecon -R $home/files"
adb install -r new.apk
adb shell am start -W -n "$pkg/.SetupActivity" | grep 'Status: ok'
adb shell "stat -c %u $home" | tr -d '\r' | grep -Fx "$uid"
adb exec-out cat "$home/files/state.json" | cmp state.json -
adb exec-out cat "$home/files/backups/test.json" | cmp backup.json -
adb shell dumpsys package "$pkg" | grep -E 'versionName=|versionCode='
echo 'In-place installation preserved both fixture files and the Android UID.'
