#!/bin/bash
# Creator Studio — lets the dashboard start this computer's runner with one click.
# Registers the creatorstudio:// link with the system: Mac (a tiny hidden app in ~/Applications), Linux (xdg).
# Run by update.sh on every runner start; it only rebuilds when something changed. Safe to run any time.
DIR="$(cd "$(dirname "$0")/.." && pwd)"
WAKE="$DIR/local-runner/wake.sh"
chmod +x "$WAKE" 2>/dev/null
V="4|$DIR"
if [ "$(uname -s)" = Darwin ]; then
  APP="$HOME/Applications/Creator Studio Runner.app"
  [ "$(cat "$APP/Contents/Resources/studio.v" 2>/dev/null)" = "$V" ] && exit 0
  command -v osacompile >/dev/null 2>&1 || exit 0
  mkdir -p "$HOME/Applications"; rm -rf "$APP"
  ESC="$(printf '%s' "$WAKE" | sed 's/\\/\\\\/g; s/"/\\"/g')"
  osacompile -o "$APP" \
    -e 'on open location theURL' \
    -e "do shell script \"/bin/bash \" & quoted form of \"$ESC\" & \" \" & quoted form of theURL & \" >/dev/null 2>&1 &\"" \
    -e 'end open location' \
    -e 'on run' \
    -e "do shell script \"/bin/bash \" & quoted form of \"$ESC\" & \" start >/dev/null 2>&1 &\"" \
    -e 'end run' || exit 1
  P="$APP/Contents/Info.plist"; B=/usr/libexec/PlistBuddy
  $B -c "Delete :CFBundleURLTypes" "$P" >/dev/null 2>&1
  $B -c "Add :CFBundleURLTypes array" -c "Add :CFBundleURLTypes:0 dict" \
     -c "Add :CFBundleURLTypes:0:CFBundleURLName string com.creatorstudio.link" \
     -c "Add :CFBundleURLTypes:0:CFBundleURLSchemes array" -c "Add :CFBundleURLTypes:0:CFBundleURLSchemes:0 string creatorstudio" "$P"
  $B -c "Set :CFBundleIdentifier com.creatorstudio.link" "$P" >/dev/null 2>&1 || $B -c "Add :CFBundleIdentifier string com.creatorstudio.link" "$P"
  $B -c "Add :LSUIElement bool true" "$P" >/dev/null 2>&1 || $B -c "Set :LSUIElement true" "$P"
  printf '%s' "$V" > "$APP/Contents/Resources/studio.v"
  /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" >/dev/null 2>&1
  echo "✓ Start button link registered (creatorstudio://)"
elif command -v xdg-mime >/dev/null 2>&1; then
  D="$HOME/.local/share/applications"; F="$D/creatorstudio.desktop"; mkdir -p "$D"
  grep -qF "$WAKE" "$F" 2>/dev/null && exit 0
  printf '[Desktop Entry]\nType=Application\nName=Creator Studio runner\nExec=/bin/bash "%s" %%u\nNoDisplay=true\nMimeType=x-scheme-handler/creatorstudio;\n' "$WAKE" > "$F"
  xdg-mime default creatorstudio.desktop x-scheme-handler/creatorstudio 2>/dev/null
  update-desktop-database "$D" >/dev/null 2>&1
  echo "✓ Start button link registered (creatorstudio://)"
fi
exit 0
