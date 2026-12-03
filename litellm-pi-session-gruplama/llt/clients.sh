#!/usr/bin/env bash
# Gerçek istemcileri (Claude Code, Codex, opencode, pi) proxy'ye bağlar; her biri 2 tur atar.
# Hepsi geçici ayar klasörleriyle çalışır, kullanıcının kendi ayarlarına dokunulmaz.
set -uo pipefail
BASE=http://127.0.0.1:4000
T=$(mktemp -d)
echo "tmp=$T"

newkey() {
  curl -s $BASE/key/generate -H "Authorization: Bearer sk-test-1234" -H "Content-Type: application/json" \
    -d "{\"user_id\":\"$1\"}" | python3 -c "import sys,json;print(json.load(sys.stdin)['key'])"
}
run() { # label, dir, cmd...
  local label=$1 dir=$2; shift 2
  mkdir -p "$dir"
  ( cd "$dir" && timeout 150 bash -c '"$@"' _ "$@" </dev/null >"$T/$label.out" 2>&1 )
  echo "[$label] exit=$? $(tail -c 160 "$T/$label.out" | tr '\n' ' ')"
}

CC_KEY=$(newkey claude-code); CX_KEY=$(newkey codex); OC_KEY=$(newkey opencode)
PI_KEY=$(newkey pi); PI2_KEY=$(newkey pi-affinity)
export T BASE CC_KEY CX_KEY OC_KEY

# ---------- Claude Code ----------
cc() {
  env -u ANTHROPIC_API_KEY CLAUDE_CONFIG_DIR=$T/cc-home ANTHROPIC_BASE_URL=$BASE ANTHROPIC_AUTH_TOKEN=$CC_KEY \
    ANTHROPIC_MODEL=mock-claude ANTHROPIC_SMALL_FAST_MODEL=mock-claude ANTHROPIC_DEFAULT_HAIKU_MODEL=mock-claude \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 claude "$@"
}
export -f cc
run cc-turn1 $T/w-cc cc -p "say ok"
run cc-turn2 $T/w-cc cc -c -p "again"

# ---------- Codex ----------
mkdir -p $T/codex-home
cx() {
  env CODEX_HOME=$T/codex-home LLT_KEY=$CX_KEY codex exec --skip-git-repo-check \
    -c model_provider=llt \
    -c 'model_providers.llt={name="llt",base_url="http://127.0.0.1:4000/v1",env_key="LLT_KEY",wire_api="responses"}' \
    -m mock-gpt "$@"
}
export -f cx
run codex-turn1 $T/w-codex cx "say ok"
run codex-turn2 $T/w-codex cx resume --last "again"

# ---------- opencode ----------
cat > $T/opencode.json <<EOF
{"\$schema":"https://opencode.ai/config.json",
 "provider":{"llt":{"npm":"@ai-sdk/openai-compatible","name":"llt",
   "options":{"baseURL":"$BASE/v1","apiKey":"$OC_KEY"},
   "models":{"mock-gpt":{"name":"mock"}}}}}
EOF
oc() {
  env OPENCODE_CONFIG=$T/opencode.json XDG_DATA_HOME=$T/oc-data XDG_STATE_HOME=$T/oc-state opencode "$@"
}
export -f oc
run opencode-turn1 $T/w-oc oc run -m llt/mock-gpt "say ok"
run opencode-turn2 $T/w-oc oc run -c -m llt/mock-gpt "again"

# ---------- pi (varsayılan ayar: oturum header'ı yok) ----------
pimodels() { # dir, key, compat-json
  mkdir -p $1
  cat > $1/models.json <<EOF
{"providers":{
 "llt-chat":{"baseUrl":"$BASE/v1","api":"openai-completions","apiKey":"$2","models":[{"id":"mock-gpt"}]$3},
 "llt-resp":{"baseUrl":"$BASE/v1","api":"openai-responses","apiKey":"$2","models":[{"id":"mock-gpt"}]$3},
 "llt-anth":{"baseUrl":"$BASE","api":"anthropic-messages","apiKey":"$2","models":[{"id":"mock-claude"}]$3}
}}
EOF
}
pimodels $T/pi-home "$PI_KEY" ""
for p in chat:mock-gpt resp:mock-gpt anth:mock-claude; do
  api=${p%%:*}; model=${p##*:}
  run pi-$api-turn1 $T/w-pi-$api pi --agent-dir $T/pi-home --provider llt-$api --model $model -p "say ok"
  run pi-$api-turn2 $T/w-pi-$api pi --agent-dir $T/pi-home --provider llt-$api --model $model -c -p "again"
done

# ---------- pi (sendSessionAffinityHeaders açık: hook'suz yol) ----------
pimodels $T/pi2-home "$PI2_KEY" ',"compat":{"sendSessionAffinityHeaders":true,"sessionAffinityFormat":"openrouter"}'
for p in chat:mock-gpt resp:mock-gpt anth:mock-claude; do
  api=${p%%:*}; model=${p##*:}
  run pi2-$api-turn1 $T/w-pi2-$api pi --agent-dir $T/pi2-home --provider llt-$api --model $model -p "say ok"
  run pi2-$api-turn2 $T/w-pi2-$api pi --agent-dir $T/pi2-home --provider llt-$api --model $model -c -p "again"
done

sleep 20
echo
echo "=== hook kararları (istemci user-agent'ına göre) ==="
podman logs llt-proxy 2>&1 | grep 'session_hook decision' | grep -v 'Python-urllib' | python3 -c "
import re,sys,collections
c=collections.Counter()
for l in sys.stdin:
    m=re.search(r\"decision='([^']*)' session_id=(\S+) call_type=(\S+) user_agent='([^']*)'\",l.replace('\\\\\"','\"').replace('\"',\"'\"))
    if m: c[(m[4][:40],m[3],m[1],m[2][:13])]+=1
for k,n in sorted(c.items()): print(n,'x',*k,sep=' | ')
"
echo
echo "=== spend logs: kullanıcı | çağrı tipi | session_id | adet ==="
podman exec llt-pg psql -U postgres -d litellm -At -F ' | ' -c \
  'select "user", call_type, session_id, count(*) from "LiteLLM_SpendLogs" group by 1,2,3 order by 1,2,3'
echo "tmp=$T"
