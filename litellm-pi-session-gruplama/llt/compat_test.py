"""pi compat matrisi: her (compat ayarı x API) için pi'nin gönderdiği header'ları ve
LiteLLM'in request'leri tek session'da toplayıp toplamadığını ölçer.

Kullanım: compat_test.py <etiket>   (etiket yalnızca çıktıda görünür: nohook | hook)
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
PROXY, FAKE = "http://127.0.0.1:4000", "http://127.0.0.1:9000"
T = Path(tempfile.mkdtemp())

CONFIGS = {
    "varsayilan": {},
    "send": {"sendSessionAffinityHeaders": True},
    "send+openai": {"sendSessionAffinityHeaders": True, "sessionAffinityFormat": "openai"},
    "send+openai-nosession": {"sendSessionAffinityHeaders": True, "sessionAffinityFormat": "openai-nosession"},
    "send+openrouter": {"sendSessionAffinityHeaders": True, "sessionAffinityFormat": "openrouter"},
    "yalniz-openrouter": {"sessionAffinityFormat": "openrouter"},
}
APIS = {  # ad: (pi api, model, proxy yolu eki, sahte upstream yolu eki)
    "chat": ("openai-completions", "mock-gpt", "/v1", "/v1"),
    "responses": ("openai-responses", "mock-gpt", "/v1", "/v1"),
    "anthropic": ("anthropic-messages", "mock-claude", "", ""),
}


def newkey(user):
    req = urllib.request.Request(
        PROXY + "/key/generate", json.dumps({"user_id": user}).encode(),
        {"Authorization": "Bearer sk-test-1234", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))["key"]


def run_pair(cfg, api, target):
    """Aynı pi oturumunda iki tur atar; çıktıdaki son satırları döndürür."""
    _, model, _, _ = APIS[api]
    cwd = T / f"w-{cfg}-{api}-{target}"
    cwd.mkdir()
    out = []
    for extra in ([], ["-c"]):
        p = subprocess.run(
            ["pi", "--agent-dir", str(T / cfg), "--provider", f"{target}-{api}", "--model", model,
             *extra, "-p", "say ok"],
            cwd=cwd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        out.append(f"exit={p.returncode} {(p.stdout + p.stderr).strip()[-120:]!r}")
    return (cfg, api, target), out


tasks = []
for cfg, compat in CONFIGS.items():
    providers = {}
    for api, (pi_api, model, proxy_sfx, fake_sfx) in APIS.items():
        common = {"api": pi_api, "models": [{"id": model}], "compat": compat}
        providers[f"direct-{api}"] = {**common, "baseUrl": FAKE + fake_sfx, "apiKey": "x",
                                      "headers": {"x-test-label": f"{cfg}|{api}"}}
        providers[f"proxy-{api}"] = {**common, "baseUrl": PROXY + proxy_sfx, "apiKey": newkey(f"{cfg}|{api}")}
        tasks += [(cfg, api, "direct"), (cfg, api, "proxy")]
    (T / cfg).mkdir()
    (T / cfg / "models.json").write_text(json.dumps({"providers": providers}))

with ThreadPoolExecutor(6) as ex:
    results = dict(ex.map(lambda t: run_pair(*t), tasks))
failed = {k: v for k, v in results.items() if any(not o.startswith("exit=0") for o in v)}
for k, v in failed.items():
    print("PI HATASI", k, v)

time.sleep(25)
captures = {}
logs = subprocess.run(["podman", "logs", "llt-fake"], capture_output=True, text=True)
for line in (logs.stdout + logs.stderr).splitlines():
    if line.startswith("CAPTURE "):
        c = json.loads(line[8:])
        captures.setdefault(c["label"], []).append(c)

sql = 'select "user", count(*), count(distinct session_id) from "LiteLLM_SpendLogs" group by 1'
rows = subprocess.run(
    ["podman", "exec", "llt-pg", "psql", "-U", "postgres", "-d", "litellm", "-At", "-F", "\t", "-c", sql],
    capture_output=True, text=True).stdout
spend = {u: (int(n), int(d)) for u, n, d in (r.split("\t") for r in rows.splitlines() if r.count("\t") == 2)}

print(f"\n=== compat matrisi (proxy modu: {MODE}) ===")
print("compat | api | pi'nin gönderdiği header'lar | iki turda aynı değer | prompt_cache_key | LiteLLM: request/session")
for cfg in CONFIGS:
    for api in APIS:
        caps = captures.get(f"{cfg}|{api}", [])
        names = sorted({k for c in caps for k in c["headers"] if k != "x-test-label"})
        stable = all(len({c["headers"].get(n) for c in caps}) == 1 for n in names) if names and len(caps) > 1 else "-"
        pck = "var" if any(c["prompt_cache_key"] for c in caps) else "yok"
        n, d = spend.get(f"{cfg}|{api}", (0, 0))
        verdict = "GRUPLANDI" if n >= 2 and d == 1 else "ayrı" if n >= 2 else f"eksik({n})"
        print(f"{cfg} | {api} | {', '.join(names) or '(yok)'} | {stable} | {pck} | {n}/{d} {verdict}")
subprocess.run(["rm", "-rf", str(T)])
