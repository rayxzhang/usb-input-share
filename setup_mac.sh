#!/bin/sh
set -eu
cd "$(dirname "$0")"
app="$HOME/Applications/USB Input Share.app"
helper="$HOME/Library/Application Support/USB Input Share/mac_cursor.py"
clipboard_dir="$(dirname "$helper")"
key="$HOME/.usb-input-share-key"
test -f "$key" || { echo "Copy the pairing key to $key first." >&2; exit 1; }
mkdir -p "$app/Contents/MacOS" "$(dirname "$helper")" "$HOME/Library/Logs"
swiftc -O MacReceiver.swift -o "$app/Contents/MacOS/USBInputShare"
cp mac_cursor.py "$helper"
swiftc -O MacClipboard.swift -o "$clipboard_dir/ViewsClipboard"
cp file_clipboard.py file_transfer.py mac_file_service.py peer_discovery.py "$clipboard_dir/"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>local.usb-input-share</string>
<key>CFBundleName</key><string>USB Input Share</string>
<key>CFBundleExecutable</key><string>USBInputShare</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
codesign --force --sign - "$app"
open -a "$app"
if ! lsof -t -nP -iUDP:45557 >/dev/null; then
    nohup python3 "$helper" </dev/null >"$HOME/Library/Logs/USBInputCursorHelper.log" 2>&1 &
fi
clipboard_pid=$(/usr/sbin/lsof -t -nP -iUDP:45558 || true)
if [ -n "$clipboard_pid" ] && ps -p "$clipboard_pid" -o command= | grep -Fq "$clipboard_dir/mac_file_service.py"; then
    kill "$clipboard_pid"
    for attempt in 1 2 3 4 5; do
        kill -0 "$clipboard_pid" 2>/dev/null || break
        sleep 0.2
    done
fi
if ! /usr/sbin/lsof -t -nP -iUDP:45558 >/dev/null; then
    nohup python3 "$clipboard_dir/mac_file_service.py" "$clipboard_dir/ViewsClipboard" +        </dev/null >"$HOME/Library/Logs/ViewsFileClipboard.log" 2>&1 &
fi
