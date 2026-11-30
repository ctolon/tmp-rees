#!/bin/bash
# WSL içinde çalışır. Bir aracı bir alias ile N tur çalıştırır; her turda oturuma devam eder.
# kullanım: run.sh <claude|codex|pi|pi-anth|opencode|opencode-anth|agy> <alias> <tur>
# Ön koşul: /tmp/hprobe altında codex/config.toml, pi/models.json, pi-anth/models.json, oc/opencode.json (bkz. 03-test-duzenegi.md)
T=$1; A=$2; N=${3:-4}
RIG=/mnt/c/PATH/TO/rig          # launch.py'nin bulunduğu klasör
H=http://WINDOWS_HOST_IP:4141   # WSL'den Windows'a: `ip route | head -1` çıktısındaki adres
W=/tmp/hprobe/w-$T-$A-$RANDOM; mkdir -p $W; cd $W
[ -z "$NORESET" ] && touch $RIG/reset.flag      # simülasyon cache'ini sıfırla
echo "{\"marker\":\"=== $T -> $A ($N tur)\"}" >> $RIG/upstream.jsonl
for i in $(seq 1 $N); do
  P="Reply with the single word ok. This is message number $i."
  case $T in
    claude)        C=""; [ $i -gt 1 ] && C="-c"; ANTHROPIC_BASE_URL=$H ANTHROPIC_AUTH_TOKEN=sk-test-local CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 timeout 70 claude $C -p "$P" --model $A </dev/null >/dev/null 2>&1;;
    codex)         if [ $i -eq 1 ]; then CODEX_HOME=/tmp/hprobe/codex LITELLM_KEY=sk-test-local timeout 90 codex exec --skip-git-repo-check -m $A "$P" </dev/null >/dev/null 2>&1; else CODEX_HOME=/tmp/hprobe/codex LITELLM_KEY=sk-test-local timeout 90 codex exec --skip-git-repo-check -m $A resume --last "$P" </dev/null >/dev/null 2>&1; fi;;
    pi|pi-anth)    C=""; [ $i -gt 1 ] && C="--continue"; timeout 90 pi --agent-dir /tmp/hprobe/$T --session-dir $W/sess --provider litellm --model $A $C -p "$P" </dev/null >/dev/null 2>&1;;
    opencode|opencode-anth) PR=litellm; [ $T = opencode-anth ] && PR=litellm-anth; C=""; [ $i -gt 1 ] && C="-c"; OPENCODE_CONFIG=/tmp/hprobe/oc/opencode.json timeout 120 opencode run $C -m $PR/$A "$P" </dev/null >/dev/null 2>&1;;
    agy)           C=""; [ $i -gt 1 ] && C="-c"; GEMINI_API_KEY=sk-test-local GOOGLE_GEMINI_BASE_URL=$H timeout 70 agy $C -p "$P" --model "gemini-api://$A" --settings "{\"modelProvider\":\"gemini\"}" --print-timeout 50s </dev/null >/dev/null 2>&1;;
  esac
  echo -n "$T/$A#$i:$? "
done; echo
