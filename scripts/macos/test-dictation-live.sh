#!/usr/bin/env bash
# Exercises the installed app with synthetic audio and a real TextEdit paste.
# No audio is played through speakers.
set -euo pipefail

APP="/Applications/Ground Control.app"
TEXT="${1:-This is a Ground Control paste test.}"
TEXTEDIT_WAS_RUNNING=0
TEXT_DOC_OPEN=0
pgrep -x TextEdit >/dev/null 2>&1 && TEXTEDIT_WAS_RUNNING=1
[[ -d "$APP" ]] || { echo "Installed app not found: $APP" >&2; exit 1; }

cleanup() {
  launchctl unsetenv GROUNDCONTROL_ENABLE_SIMULATION >/dev/null 2>&1 || true
  osascript -e 'tell application "Ground Control" to quit' >/dev/null 2>&1 || true
  if [[ "$TEXT_DOC_OPEN" -eq 1 ]] && pgrep -x TextEdit >/dev/null 2>&1; then
    osascript -e 'tell application "TextEdit" to close front document saving no' >/dev/null 2>&1 || true
  fi
  if [[ "$TEXTEDIT_WAS_RUNNING" -eq 0 ]]; then
    # TextEdit can reopen a restored document and show a save prompt on AppleScript quit.
    # This process was started only for the test, so terminate it after closing our document.
    pkill -TERM -x TextEdit >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

if pgrep -f '/Applications/Ground Control.app/Contents/MacOS/groundcontrol' >/dev/null; then
  osascript -e 'tell application "Ground Control" to quit' >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do
    pgrep -f '/Applications/Ground Control.app/Contents/MacOS/groundcontrol' >/dev/null || break
    sleep 0.5
  done
fi

launchctl setenv GROUNDCONTROL_ENABLE_SIMULATION 1
open "$APP"

for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8741/api/health 2>/dev/null | grep -q '"status":"ok"'; then break; fi
  sleep 0.5
done
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8741/api/health 2>/dev/null | grep -q '"speech_model":"ready"'; then break; fi
  sleep 0.5
done
# The frontend opens its WebSocket just after the backend becomes healthy. Wait for
# the installed webview to subscribe before broadcasting the simulated result.
sleep 1.5

# Create a fresh target in front of any existing TextEdit documents. The native paste
# is delivered to the frontmost app, so a background-only document is not a valid test.
open -a TextEdit
sleep 0.8
osascript \
  -e 'tell application "TextEdit" to activate' \
  -e 'tell application "TextEdit" to make new document with properties {text:""}' >/dev/null
TEXT_DOC_OPEN=1
sleep 0.4
osascript -e 'tell application "TextEdit" to set text of front document to ""'
sleep 0.15
TARGET_TEXT="$(osascript -e 'tell application "TextEdit" to get text of front document')"
[[ -z "$TARGET_TEXT" ]] || {
  echo "TextEdit test document was not empty before paste" >&2
  exit 1
}

/usr/bin/python3 - "$TEXT" >/tmp/ground-control-live-request.json <<'PY'
import json, sys
print(json.dumps({"text": sys.argv[1], "paste": True, "polish": True, "publish": True}))
PY
curl -fsS -X POST http://127.0.0.1:8741/api/system/simulate \
  -H 'Content-Type: application/json' \
  --data-binary @/tmp/ground-control-live-request.json >/tmp/ground-control-live-response.json

# The native paste is dispatched asynchronously by the webview after the WebSocket event.
# Poll briefly so the first run after a cold TextEdit launch does not race the keystroke.
PASTED=""
for _ in $(seq 1 50); do
  PASTED="$(osascript -e 'tell application "TextEdit" to get text of front document')"
  [[ -n "$PASTED" ]] && break
  sleep 0.1
done
osascript -e 'tell application "TextEdit" to close front document saving no' >/dev/null
TEXT_DOC_OPEN=0
PASTED="$PASTED" /usr/bin/python3 - <<'PY'
import json
import os
import sys
from pathlib import Path
response = json.loads(Path('/tmp/ground-control-live-response.json').read_text())
assert response.get('copied') is True, response
expected_paste = response.get('text', '').rstrip() + ' '
assert os.environ['PASTED'] == expected_paste, {
    'expected': response.get('text'),
    'pasted': os.environ['PASTED'],
}
print(json.dumps({
    'transcript': response.get('text'),
    'total_ms': response.get('total_ms'),
    'stt_ms': response.get('stt_ms'),
    'polish_ms': response.get('polish_ms'),
    'pasted_into_textedit': True,
    'trailing_space_after_paste': True,
    'pasted_text': os.environ['PASTED'].strip(),
}, indent=2))
PY
echo "TextEdit: $PASTED"
