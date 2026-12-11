#!/usr/bin/env bash
# AI-ASSISTED: YES
# Tool: Claude Code (Claude Opus), prompted by Daniel Winnie
# Purpose: create the two local accounts used in the final demo video
#   (CS673_finaldemo_team1.mp4), so anyone on the team can record it.
#
# Run it with the app already running (code/start_project.sh), from Git Bash
# on Windows or Terminal on macOS/Linux:
#   bash setup_demo_accounts.sh          -> accounts jibek_demo and alex_demo
#   bash setup_demo_accounts.sh 2        -> accounts jibek_demo_2 and alex_demo_2
#
# Safe to run again before a new take: it resets account A (unfollows Alex,
# removes A's saved plans for the demo event, clears A's chatbot history,
# resets A's preferences). Private messages from an earlier take stay; use a
# new suffix (2, 3, ...) for a completely fresh pair. Local demo data only.
set -u

API="${API:-http://localhost:3000/api}"
SUFFIX="${1:+_$1}"
A_USER="jibek_demo$SUFFIX"; A_NAME="Jibek"
B_USER="alex_demo$SUFFIX";  B_NAME="Alex"
PASSWORD='BostonDemo2026!'
POTTERY="sample-33"   # Sunday afternoon pottery open house (Sun Dec 13, 1 PM, Charlestown)

JAR_A=$(mktemp); JAR_B=$(mktemp)
trap 'rm -f "$JAR_A" "$JAR_B"' EXIT

fail() { echo "ERROR: $*" >&2; exit 1; }

curl -fsS "$API/health" >/dev/null 2>&1 \
  || fail "The app is not reachable at $API. Start it with code/start_project.sh first."

register() {  # username display_name preferences_json
  local code
  code=$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$API/auth/register" \
    -H 'Content-Type: application/json' \
    -d "{\"username\":\"$1\",\"display_name\":\"$2\",\"email\":\"$1@example.com\",\"password\":\"$PASSWORD\",\"activity_preferences\":$3}")
  case "$code" in
    201) echo "Created account $1" ;;
    409) echo "Account $1 already exists, reusing it" ;;
    *)   fail "Creating $1 returned HTTP $code" ;;
  esac
}

login_id() {  # username cookie_jar -> prints the account id
  curl -fsS -c "$2" -X POST "$API/auth/login" -H 'Content-Type: application/json' \
    -d "{\"username\":\"$1\",\"password\":\"$PASSWORD\"}" \
    | sed -n 's/.*"id":\([0-9][0-9]*\).*/\1/p'
}

call() {  # cookie_jar method path [json]
  if [ $# -ge 4 ]; then
    curl -fsS -o /dev/null -b "$1" -X "$2" "$API$3" -H 'Content-Type: application/json' -d "$4"
  else
    curl -fsS -o /dev/null -b "$1" -X "$2" "$API$3"
  fi
}

register "$A_USER" "$A_NAME" '["Arts","Outdoors"]'
register "$B_USER" "$B_NAME" '["Music","Food"]'

A_ID=$(login_id "$A_USER" "$JAR_A")
B_ID=$(login_id "$B_USER" "$JAR_B")
[ -n "$A_ID" ] && [ -n "$B_ID" ] \
  || fail "Could not log in. If these accounts were made earlier with another password, run: bash setup_demo_accounts.sh 2"

# Reset account A so the video starts clean.
call "$JAR_A" DELETE "/following/$B_ID" || true
call "$JAR_A" DELETE "/plans/$POTTERY" || true
call "$JAR_A" DELETE "/chat/history" || true
call "$JAR_A" PATCH "/auth/me" "{\"display_name\":\"$A_NAME\",\"activity_preferences\":[\"Arts\",\"Outdoors\"]}" \
  || fail "Could not reset $A_USER's profile"

# Alex follows A (A follows back on camera) and is going to the pottery open house.
call "$JAR_B" PUT "/following/$A_ID" || fail "$B_USER could not follow $A_USER"
call "$JAR_B" PUT "/plans/$POTTERY" || fail "$B_USER could not save the pottery event"

call "$JAR_A" POST "/auth/logout" || true
call "$JAR_B" POST "/auth/logout" || true

echo
echo "Demo accounts ready (password for both: $PASSWORD)"
echo "  Window A (normal browser window):  $A_USER  ($A_NAME)"
echo "  Window B (Incognito/private window): $B_USER  ($B_NAME)"
echo "Alex follows $A_NAME and has the pottery open house saved."
