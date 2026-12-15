#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:3804/api/v1}"
TS="$(date +%s)"
PASS="${PASS:-StrongPass123!}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@tybgolf.com}"
ADMIN_PASS="${ADMIN_PASS:-password}"
TODAY="$(date +%F)"
END_DATE="$(date -d "+30 days" +%F)"

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1"; exit 1; }
}

require_cmd curl
require_cmd jq

api() {
  local method="$1"
  local path="$2"
  local body="${3:-}"
  local token="${4:-}"
  local hdr=(-H "Content-Type: application/json")
  if [[ -n "$token" ]]; then
    hdr+=(-H "Authorization: Bearer $token")
  fi
  if [[ -n "$body" ]]; then
    curl -sS -X "$method" "${hdr[@]}" "$BASE_URL$path" -d "$body"
  else
    curl -sS -X "$method" "${hdr[@]}" "$BASE_URL$path"
  fi
}

expect_ok() {
  local resp="$1"
  local msg="$2"
  local has_err
  has_err="$(jq -r '.error? // empty' <<<"$resp")"
  if [[ -n "$has_err" && "$has_err" != "null" ]]; then
    echo "FAILED: $msg"
    echo "$resp" | jq .
    exit 1
  fi
}

must_non_2xx() {
  local method="$1"; shift
  local path="$1"; shift
  local body="$1"; shift
  local token="$1"; shift
  local code
  code="$(curl -sS -o /tmp/e2e_err.json -w "%{http_code}" -X "$method" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer $token" \
    "$BASE_URL$path" -d "$body")"
  if [[ "$code" -ge 200 && "$code" -lt 300 ]]; then
    echo "FAILED: expected non-2xx for $path, got $code"
    cat /tmp/e2e_err.json
    exit 1
  fi
}

register_and_login() {
  local i="$1"
  local email="e2e_golf_${TS}_${i}@example.com"
  local first="E2E${i}"
  local last="Player"
  local reg
  reg="$(api POST "/auth/register/" "{\"email\":\"$email\",\"password\":\"$PASS\",\"first_name\":\"$first\",\"last_name\":\"$last\"}")"
  expect_ok "$reg" "register $email"
  local token account_id
  token="$(jq -r '.data.access_token // .data.accessToken' <<<"$reg")"
  account_id="$(jq -r '.data.account.id' <<<"$reg")"
  if [[ -z "$token" || "$token" == "null" || -z "$account_id" || "$account_id" == "null" ]]; then
    echo "FAILED: invalid register payload for $email"
    echo "$reg" | jq .
    exit 1
  fi
  echo "$email|$token|$account_id"
}

admin_login() {
  local login
  login="$(api POST "/auth/login/" "{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASS\"}")"
  expect_ok "$login" "admin login"
  local token
  token="$(jq -r '.data.access_token // .data.accessToken' <<<"$login")"
  if [[ -z "$token" || "$token" == "null" ]]; then
    echo "FAILED: admin token missing"
    echo "$login" | jq .
    exit 1
  fi
  echo "$token"
}

echo "== Registering 3 players =="
P1="$(register_and_login 1)"
P2="$(register_and_login 2)"
P3="$(register_and_login 3)"
P4="$(register_and_login 4)"

TOKEN1="$(cut -d'|' -f2 <<<"$P1")"; A1="$(cut -d'|' -f3 <<<"$P1")"
TOKEN2="$(cut -d'|' -f2 <<<"$P2")"; A2="$(cut -d'|' -f3 <<<"$P2")"
TOKEN3="$(cut -d'|' -f2 <<<"$P3")"; A3="$(cut -d'|' -f3 <<<"$P3")"
TOKEN4="$(cut -d'|' -f2 <<<"$P4")"; A4="$(cut -d'|' -f3 <<<"$P4")"
ADMIN_TOKEN="$(admin_login)"

GF_RESP="$(api GET "/game_formats/" "" "$TOKEN1")"
expect_ok "$GF_RESP" "fetch game formats"
GAME_FORMAT_ID="$(jq -r '.data[0].id' <<<"$GF_RESP")"
[[ -n "$GAME_FORMAT_ID" && "$GAME_FORMAT_ID" != "null" ]] || { echo "FAILED: no game_format found"; echo "$GF_RESP" | jq .; exit 1; }

MP="$(api GET "/membership_plans/" "" "$TOKEN1")"
expect_ok "$MP" "fetch membership plans"
PLAN_ID="$(jq -r '.data[0].id' <<<"$MP")"
[[ -n "$PLAN_ID" && "$PLAN_ID" != "null" ]] || { echo "FAILED: missing membership plan id"; echo "$MP" | jq .; exit 1; }

M1="E2EMEM${TS}1"; M2="E2EMEM${TS}2"; M3="E2EMEM${TS}3"
for entry in "$A1|$M1" "$A2|$M2" "$A3|$M3"; do
  ACC_ID="${entry%%|*}"
  MEM_NO="${entry##*|}"
  AM_CREATE="$(api POST "/account_memberships/" "$(jq -cn --arg aid "$ACC_ID" --arg pid "$PLAN_ID" --arg mn "$MEM_NO" --arg sd "$TODAY" --arg ed "$END_DATE" \
    '{account_id:$aid,membership_plan_id:$pid,membership_number:$mn,status:"active",start_date:$sd,end_date:$ed,auto_renewal:false}')" "$TOKEN1")"
  expect_ok "$AM_CREATE" "create active membership for $ACC_ID"
done

echo "== Create round (3 participants, anyone mode) =="
ROUND_CREATE="$(api POST "/rounds/" "$(jq -cn --arg d "$TODAY" --arg a2 "$A2" --arg a3 "$A3" \
  --arg gf "$GAME_FORMAT_ID" '{name:"E2E Round \($d)",game_format_id:$gf,hole_type:"full_18",start_date:$d,skip_invitations:true,participants:[$a2,$a3],round_settings:{score_entry_mode:"anyone"}}')" "$TOKEN1")"
expect_ok "$ROUND_CREATE" "create round"
ROUND_ID="$(jq -r '.data.id' <<<"$ROUND_CREATE")"
[[ -n "$ROUND_ID" && "$ROUND_ID" != "null" ]] || { echo "FAILED: round id missing"; echo "$ROUND_CREATE" | jq .; exit 1; }

ROUND_FULL="$(api GET "/rounds/$ROUND_ID/scores/" "" "$TOKEN1")"
expect_ok "$ROUND_FULL" "get round with scores"
PCOUNT="$(jq -r '.data.participants | length' <<<"$ROUND_FULL")"
UNIQ="$(jq -r '.data.participants | map(.account_id // .accountId) | unique | length' <<<"$ROUND_FULL")"
[[ "$PCOUNT" == "3" ]] || { echo "FAILED: expected 3 participants, got $PCOUNT"; echo "$ROUND_FULL" | jq .; exit 1; }
[[ "$UNIQ" == "3" ]] || { echo "FAILED: expected unique participants=3, got $UNIQ"; echo "$ROUND_FULL" | jq .; exit 1; }

echo "== Submit scores for 3 participants =="
SCORES_PAYLOAD="$(jq -cn --arg a1 "$A1" --arg a2 "$A2" --arg a3 "$A3" \
  '{scores:[{account_id:$a1,hole_number:1,strokes:4},{account_id:$a2,hole_number:1,strokes:5},{account_id:$a3,hole_number:1,strokes:3}]}' )"
SCORES_RES="$(api POST "/rounds/$ROUND_ID/scores/" "$SCORES_PAYLOAD" "$TOKEN1")"
expect_ok "$SCORES_RES" "submit scores"

echo "== Validate participant add idempotency =="
ADD_DUP="$(api POST "/rounds/$ROUND_ID/participants/" "$(jq -cn --arg a2 "$A2" '{participants:[$a2]}')" "$TOKEN1")"
expect_ok "$ADD_DUP" "add duplicate participant"
AFTER_DUP="$(api GET "/rounds/$ROUND_ID/scores/" "" "$TOKEN1")"
expect_ok "$AFTER_DUP" "fetch after duplicate add"
AFTER_DUP_COUNT="$(jq -r '.data.participants | length' <<<"$AFTER_DUP")"
AFTER_DUP_UNIQ="$(jq -r '.data.participants | map(.account_id // .accountId) | unique | length' <<<"$AFTER_DUP")"
[[ "$AFTER_DUP_COUNT" == "3" && "$AFTER_DUP_UNIQ" == "3" ]] || {
  echo "FAILED: duplicate participant add created extra rows"
  echo "$AFTER_DUP" | jq .
  exit 1
}

LB1="$(api GET "/rounds/$ROUND_ID/scores/" "" "$TOKEN1")"
expect_ok "$LB1" "leaderboard fetch"
LB_COUNT="$(jq -r '.data.participants | length' <<<"$LB1")"
LB_UNIQ="$(jq -r '.data.participants | map(.account_id // .accountId) | unique | length' <<<"$LB1")"
HAS_A1="$(jq -r --arg id "$A1" '.data.participants | map(select((.account_id // .accountId) == $id)) | length' <<<"$LB1")"
HAS_A2="$(jq -r --arg id "$A2" '.data.participants | map(select((.account_id // .accountId) == $id)) | length' <<<"$LB1")"
HAS_A3="$(jq -r --arg id "$A3" '.data.participants | map(select((.account_id // .accountId) == $id)) | length' <<<"$LB1")"
[[ "$LB_COUNT" == "3" && "$LB_UNIQ" == "3" && "$HAS_A1" == "1" && "$HAS_A2" == "1" && "$HAS_A3" == "1" ]] || {
  echo "FAILED: leaderboard participant integrity check failed"
  echo "$LB1" | jq .
  exit 1
}

echo "== Validate score upsert idempotency =="
UPD_SCORE="$(api POST "/rounds/$ROUND_ID/scores/" "$(jq -cn --arg a1 "$A1" '{scores:[{account_id:$a1,hole_number:1,strokes:6}]}')" "$TOKEN1")"
expect_ok "$UPD_SCORE" "update existing score"
P1_SCORES="$(api GET "/rounds/$ROUND_ID/scores/$A1/" "" "$TOKEN1")"
expect_ok "$P1_SCORES" "fetch participant scores"
H1_COUNT="$(jq -r '.data.scores | map(select(.hole_number == 1 or .holeNumber == 1)) | length' <<<"$P1_SCORES")"
H1_STROKES="$(jq -r '.data.scores | map(select(.hole_number == 1 or .holeNumber == 1))[0].strokes' <<<"$P1_SCORES")"
[[ "$H1_COUNT" == "1" && "$H1_STROKES" == "6" ]] || {
  echo "FAILED: score upsert idempotency check failed"
  echo "$P1_SCORES" | jq .
  exit 1
}

echo "== Validate score_entry_mode self_only enforcement =="
ROUND_SELF="$(api POST "/rounds/" "$(jq -cn --arg d "$TODAY" --arg a2 "$A2" --arg a3 "$A3" \
  --arg gf "$GAME_FORMAT_ID" '{name:"E2E SelfOnly \($d)",game_format_id:$gf,hole_type:"full_18",start_date:$d,skip_invitations:true,participants:[$a2,$a3],round_settings:{score_entry_mode:"self_only"}}')" "$TOKEN1")"
expect_ok "$ROUND_SELF" "create self_only round"
ROUND_SELF_ID="$(jq -r '.data.id' <<<"$ROUND_SELF")"
must_non_2xx POST "/rounds/$ROUND_SELF_ID/scores/" "$(jq -cn --arg a2 "$A2" '{scores:[{account_id:$a2,hole_number:1,strokes:4}]}')" "$TOKEN1"

echo "== Validate score_entry_mode scattered enforcement =="
ROUND_SCAT="$(api POST "/rounds/" "$(jq -cn --arg d "$TODAY" --arg a2 "$A2" --arg a3 "$A3" \
  --arg gf "$GAME_FORMAT_ID" '{name:"E2E Scattered \($d)",game_format_id:$gf,hole_type:"full_18",start_date:$d,skip_invitations:true,participants:[$a2,$a3],round_settings:{score_entry_mode:"scattered"}}')" "$TOKEN1")"
expect_ok "$ROUND_SCAT" "create scattered round"
ROUND_SCAT_ID="$(jq -r '.data.id' <<<"$ROUND_SCAT")"
must_non_2xx POST "/rounds/$ROUND_SCAT_ID/scores/" "$(jq -cn --arg a1 "$A1" '{scores:[{account_id:$a1,hole_number:1,strokes:4}]}')" "$TOKEN1"
OK_SCAT="$(api POST "/rounds/$ROUND_SCAT_ID/scores/" "$(jq -cn --arg a2 "$A2" '{scores:[{account_id:$a2,hole_number:1,strokes:4}]}')" "$TOKEN1")"
expect_ok "$OK_SCAT" "scattered valid submission"

echo "== Tournament flow =="
T_CREATE="$(api POST "/tournaments/" "$(jq -cn --arg d "$TODAY" \
  '{name:"E2E Tournament \($d)",start_date:$d,end_date:$d,number_of_rounds:1,status:"open_registration",format:"individual",entry_fee:0}')" "$ADMIN_TOKEN")"
expect_ok "$T_CREATE" "create tournament"
T_ID="$(jq -r '.data.id' <<<"$T_CREATE")"

R1="$(api POST "/tournaments/$T_ID/register/" "{}" "$TOKEN1")"; expect_ok "$R1" "register p1"
R2="$(api POST "/tournaments/$T_ID/register/" "{}" "$TOKEN2")"; expect_ok "$R2" "register p2"
R3="$(api POST "/tournaments/$T_ID/register/" "{}" "$TOKEN3")"; expect_ok "$R3" "register p3"

ADMIN_CONFIRM_PARTICIPANTS="$(api POST "/tournaments/$T_ID/participants/" "$(jq -cn --arg a1 "$A1" --arg a2 "$A2" --arg a3 "$A3" '{approve:true,participants:[{account_id:$a1},{account_id:$a2},{account_id:$a3}]}' )" "$ADMIN_TOKEN")"
expect_ok "$ADMIN_CONFIRM_PARTICIPANTS" "admin confirm participants"

T_ROUND="$(api POST "/tournaments/$T_ID/rounds/" "$(jq -cn --arg d "$TODAY" --arg gf "$GAME_FORMAT_ID" '{round_number:1,start_date:$d,hole_type:"full_18",game_format_id:$gf}')" "$ADMIN_TOKEN")"
expect_ok "$T_ROUND" "create tournament round"
TR_ID="$(jq -r '.data.id' <<<"$T_ROUND")"

TR_SCORES="$(api POST "/rounds/$TR_ID/scores/" "$SCORES_PAYLOAD" "$TOKEN1")"
expect_ok "$TR_SCORES" "tournament round scores"
T_LB="$(api GET "/tournaments/$T_ID/leaderboard/" "" "$TOKEN1")"
expect_ok "$T_LB" "tournament leaderboard"
PLAYERS_ON_TLB="$(jq -r '.data | length' <<<"$T_LB")"
[[ "$PLAYERS_ON_TLB" -ge 3 ]] || { echo "FAILED: expected >=3 leaderboard rows, got $PLAYERS_ON_TLB"; echo "$T_LB" | jq .; exit 1; }

echo "== Validate invited member has no green fee/payment required =="
INV_ROUND="$(api POST "/rounds/" "$(jq -cn --arg d "$TODAY" --arg a2 "$A2" --arg gf "$GAME_FORMAT_ID" \
  '{name:"E2E Member Invite \($d)",game_format_id:$gf,hole_type:"full_18",start_date:$d,participants:[$a2],round_settings:{score_entry_mode:"anyone"}}')" "$TOKEN1")"
expect_ok "$INV_ROUND" "create invite round for member"
INV_ROUND_ID="$(jq -r '.data.id' <<<"$INV_ROUND")"

INV_LIST="$(api GET "/rounds/invitations/" "" "$TOKEN2")"
expect_ok "$INV_LIST" "get invitations"
INV_FOUND="$(jq -r --arg rid "$INV_ROUND_ID" '.data | map(select((.round_id // .roundId) == $rid)) | length' <<<"$INV_LIST")"
[[ "$INV_FOUND" -ge 1 ]] || { echo "FAILED: expected invited round in invitation list"; echo "$INV_LIST" | jq .; exit 1; }

MEM_PAY="$(api GET "/rounds/$INV_ROUND_ID/guest-payment/" "" "$TOKEN2")"
expect_ok "$MEM_PAY" "member payment check"
PAY_REQ="$(jq -r 'if (.data | has("payment_required")) then .data.payment_required elif (.data | has("paymentRequired")) then .data.paymentRequired else "missing" end' <<<"$MEM_PAY")"
GF_AMT="$(jq -r '.data.green_fee_amount // .data.greenFeeAmount // -1' <<<"$MEM_PAY")"
[[ "$PAY_REQ" == "false" && "$GF_AMT" == "0" ]] || {
  echo "FAILED: member should not require green fee payment"
  echo "$MEM_PAY" | jq .
  exit 1
}

echo "== Validate unpaid non-member cannot accept invite =="
ENF_ROUND="$(api POST "/rounds/" "$(jq -cn --arg d "$TODAY" --arg a4 "$A4" --arg gf "$GAME_FORMAT_ID" \
  '{name:"E2E Enforce Fee \($d)",game_format_id:$gf,hole_type:"full_18",start_date:$d,participants:[$a4],round_settings:{score_entry_mode:"anyone"}}')" "$TOKEN1")"
expect_ok "$ENF_ROUND" "create enforce-fee round"
ENF_ROUND_ID="$(jq -r '.data.id' <<<"$ENF_ROUND")"
must_non_2xx POST "/rounds/$ENF_ROUND_ID/accept/" "{}" "$TOKEN4"

echo "== Validate guest invite idempotency =="
GUEST_EMAIL="guest_${TS}@example.com"
INV_G1="$(api POST "/rounds/$ENF_ROUND_ID/invite-guest/" "$(jq -cn --arg e "$GUEST_EMAIL" '{email:$e,green_fee_amount:10000}')" "$TOKEN1")"
expect_ok "$INV_G1" "first guest invite"
INV_G2="$(api POST "/rounds/$ENF_ROUND_ID/invite-guest/" "$(jq -cn --arg e "$GUEST_EMAIL" '{email:$e,green_fee_amount:10000}')" "$TOKEN1")"
expect_ok "$INV_G2" "second guest invite"
IS_IDEMP="$(jq -r '.data.idempotent // false' <<<"$INV_G2")"
[[ "$IS_IDEMP" == "true" ]] || {
  echo "FAILED: second guest invite should be idempotent"
  echo "$INV_G2" | jq .
  exit 1
}

echo "SUCCESS: round+tournament E2E checks passed."
