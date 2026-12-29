#!/usr/bin/env bash
# Exercises the installed app with synthetic audio and a real TextEdit paste.
# No audio is played through speakers.
set -euo pipefail

APP="/Applications/Ground Control.app"
TEXT="${1:-This is a Ground Control paste test.}"
TEST_FILE="${TMPDIR:-/tmp}/ground-control-live-$$.txt"
[[ -d "$APP" ]] || { echo "Installed app not found: $APP" >&2; exit 1; }

cleanup() {
  launchctl unsetenv GROUNDCONTROL_ENABLE_SIMULATION >/dev/null 2>&1 || true
  osascript -e 'tell application "Ground Control" to quit' >/dev/null 2>&1 || true
  /usr/bin/python3 -c 'from pathlib import Path; import sys; Path(sys.argv[1]).unlink(missing_ok=True)' "$TEST_FILE"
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

: > "$TEST_FILE"
open -a TextEdit "$TEST_FILE"
sleep 0.5

/usr/bin/python3 - "$TEXT" >/tmp/ground-control-live-request.json <<'PY'
import json, sys
print(json.dumps({"text": sys.argv[1], "paste": True, "polish": True, "publish": True}))
PY
curl -fsS -X POST http://127.0.0.1:8741/api/system/simulate \
  -H 'Content-Type: application/json' \
  --data-binary @/tmp/ground-control-live-request.json >/tmp/ground-control-live-response.json
sleep 1

TEST_NAME="$(basename "$TEST_FILE")"
PASTED="$(osascript -e "tell application \"TextEdit\" to get text of document \"$TEST_NAME\"")"
osascript -e "tell application \"TextEdit\" to close document \"$TEST_NAME\" saving no" >/dev/null
PASTED="$PASTED" /usr/bin/python3 - "$PASTED" <<'PY'
import json
import sys
from pathlib import Path
response = json.loads(Path('/tmp/ground-control-live-response.json').read_text())
assert response.get('copied') is True, response
print(json.dumps({
    'transcript': response.get('text'),
    'total_ms': response.get('total_ms'),
    'stt_ms': response.get('stt_ms'),
    'polish_ms': response.get('polish_ms'),
    'pasted_into_textedit': bool(sys.argv[1].strip()),
}, indent=2))
PY
[[ -n "$PASTED" ]] || { echo "TextEdit remained empty after native paste" >&2; exit 1; }
echo "TextEdit: $PASTED"
