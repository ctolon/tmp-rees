"""Langfuse'a giden trace/session yapısını ölçer: gerçek pi, aynı oturumda 3 tur,
varsayılan ayar ve compat (x-session-id) ayarıyla, üç API üzerinden.

Kullanım: langfuse_test.py <etiket>   (etiket yalnızca çıktıda görünür)
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODE = sys.argv[1] if len(sys.argv) > 1 else "?"
PROXY = "http://127.0.0.1:4000"
TURNS = 3
T = Path(tempfile.mkdtemp())
CONFIGS = {
    "lfdefault": {},
    "lfcompat": {"sendSessionAffinityHeaders": True, "sessionAffinityFormat": "openrouter"},
}
APIS = {"chat": ("openai-completions", "mock-gpt", "/v1"),
        "responses": ("openai-responses", "mock-gpt", "/v1"),
        "anthropic": ("anthropic-messages", "mock-claude", "")}


def newkey(user):
    req = urllib.request.Request(
        PROXY + "/key/generate", json.dumps({"user_id": user}).encode(),
        {"Authorization": "Bearer sk-test-1234", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))["key"]


def run_session(cfg, api):
    cwd = T / f"w-{cfg}-{api}"
    cwd.mkdir()
    for turn in range(TURNS):
        p = subprocess.run(
            ["pi", "--agent-dir", str(T / cfg), "--provider", api, "--model", APIS[api][1],
             *(["-c"] if turn else []), "-p", "say ok"],
            cwd=cwd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        if p.returncode:
            print("PI HATASI", cfg, api, (p.stdout + p.stderr)[-200:])


for cfg, compat in CONFIGS.items():
    providers = {
        api: {"api": pi_api, "models": [{"id": model}], "compat": compat,
              "baseUrl": PROXY + sfx, "apiKey": newkey(f"{cfg}-{api}")}
        for api, (pi_api, model, sfx) in APIS.items()
    }
    (T / cfg).mkdir()
    (T / cfg / "models.json").write_text(json.dumps({"providers": providers}))

with ThreadPoolExecutor(6) as ex:
    list(ex.map(lambda t: run_session(*t), [(c, a) for c in CONFIGS for a in APIS]))
time.sleep(30)

logs = subprocess.run(["podman", "logs", "llt-fake"], capture_output=True, text=True)
spans = [json.loads(l[9:]) for l in (logs.stdout + logs.stderr).splitlines() if l.startswith("LANGFUSE ")]
sql = 'select "user", count(*), count(distinct session_id), min(session_id) from "LiteLLM_SpendLogs" group by 1'
rows = subprocess.run(
    ["podman", "exec", "llt-pg", "psql", "-U", "postgres", "-d", "litellm", "-At", "-F", "\t", "-c", sql],
    capture_output=True, text=True).stdout
spend = {r.split("\t")[0]: r.split("\t")[1:] for r in rows.splitlines() if r.count("\t") == 3}

print(f"\n=== Langfuse ölçümü (proxy modu: {MODE}, oturum başına {TURNS} tur, toplam {len(spans)} span) ===")
print("pi ayarı | api | spend log: request/session | Langfuse: span / ayrı trace / session id'leri | spend session == Langfuse session")
for cfg in CONFIGS:
    for api in APIS:
        user = f"{cfg}-{api}"
        n, d, sid = spend.get(user, ("0", "0", ""))
        mine = [s for s in spans if user in s["labels"]]
        if not mine:  # etiket span'de yoksa spend log session'ı üzerinden eşleştir
            mine = [s for s in spans if s["session"] and s["session"] == sid]
        traces = {s["trace_id"] for s in mine}
        sessions = {s["session"] for s in mine}
        same = sessions == {sid} if mine else "-"
        shown = ", ".join(str(s)[:13] for s in sessions) or "-"
        print(f"{cfg} | {api} | {n}/{d} | {len(mine)} / {len(traces)} / {shown} | {same}")
if spans:
    print("örnek span:", json.dumps(spans[0])[:300])
subprocess.run(["rm", "-rf", str(T)])
