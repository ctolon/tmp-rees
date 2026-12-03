"""Kullanım: test.py [hook|nohook]"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

MODE = sys.argv[1] if len(sys.argv) > 1 else "hook"
BASE = "http://127.0.0.1:4000"
MASTER = "sk-test-1234"


def post(path, key, body, headers=None):
    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(BASE + path, json.dumps(body).encode(), h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def newkey(user):
    s, b = post("/key/generate", MASTER, {"user_id": user})
    assert s == 200, b
    return json.loads(b)["key"]


alice, bob = newkey("alice"), newkey("bob")

SYS = "You are pi, a coding agent. cwd=/home/alice/proj"
U1 = "refactor the parser module"
TURNS = [
    {"role": "user", "content": U1},
    {"role": "assistant", "content": "ok"},
    {"role": "user", "content": "now add tests"},
]


def chat(model, msgs, **extra):
    return {"model": model, "messages": [{"role": "system", "content": SYS}] + msgs, **extra}


def anth(model, msgs, **extra):
    return {"model": model, "max_tokens": 16, "system": SYS, "messages": msgs, **extra}


def resp(model, msgs, **extra):
    return {"model": model, "instructions": SYS, "input": msgs, **extra}


CC_SESSION = "22222222-2222-4222-8222-222222222222"
CC_UID = f"user_abc123_account_11111111-1111-4111-8111-111111111111_session_{CC_SESSION}"
NATIVE = "native-sess-0001"
one = lambda t: [{"role": "user", "content": t}]

SAME = [  # alice'in tek oturumu: hepsi aynı session'a düşmeli
    ("A1-chat-gpt-turn1", "/v1/chat/completions", alice, chat("mock-gpt", TURNS[:1]), {}),
    ("A2-chat-gpt-turn2", "/v1/chat/completions", alice, chat("mock-gpt", TURNS), {}),
    ("A3-chat-claude", "/v1/chat/completions", alice, chat("mock-claude", TURNS), {}),
    ("A4-chat-gemini", "/v1/chat/completions", alice, chat("mock-gemini", TURNS), {}),
    ("A5-messages-claude", "/v1/messages", alice, anth("mock-claude", TURNS), {}),
    ("A6-messages-blocks", "/v1/messages", alice,
     anth("mock-claude", [{"role": "user", "content": [{"type": "text", "text": U1}]}]), {}),
    ("A7-responses-gpt", "/v1/responses", alice, resp("mock-gpt", TURNS), {}),
    ("S1-chat-stream", "/v1/chat/completions", alice, chat("mock-gpt", TURNS, stream=True), {}),
    ("S2-messages-stream", "/v1/messages", alice, anth("mock-claude", TURNS, stream=True), {}),
    ("S3-responses-stream", "/v1/responses", alice, resp("mock-gpt", TURNS, stream=True), {}),
]
OTHER = [
    ("B1-bob-same-convo", "/v1/chat/completions", bob, chat("mock-gpt", TURNS), {}),
    ("B2-bob-messages", "/v1/messages", bob, anth("mock-claude", TURNS, stream=True), {}),
    ("C1-alice-other-convo", "/v1/chat/completions", alice, chat("mock-gpt", one("something else")), {}),
    # pi'nin Responses API'de gönderdiği header (LiteLLM yalnızca Codex user-agent'ından kabul eder)
    ("D1-hdr-alice", "/v1/chat/completions", alice, chat("mock-gpt", one("x1")), {"session_id": "pi-sess-0001"}),
    ("D2-hdr-alice-messages", "/v1/messages", alice, anth("mock-claude", one("x2")), {"session_id": "pi-sess-0001"}),
    ("D3-hdr-alice-responses", "/v1/responses", alice, resp("mock-gpt", one("x3")), {"session-id": "pi-sess-0001"}),
    ("D4-hdr-bob", "/v1/chat/completions", bob, chat("mock-gpt", one("x1")), {"session_id": "pi-sess-0001"}),
    ("E1-explicit-body", "/v1/chat/completions", alice,
     {**chat("mock-gpt", TURNS), "litellm_session_id": "explicit-session-1"}, {}),
    ("F1-claude-code-style", "/v1/messages", alice, anth("mock-claude", one("cc1"), metadata={"user_id": CC_UID}), {}),
    ("F2-claude-code-style", "/v1/messages", alice, anth("mock-claude", one("cc2"), metadata={"user_id": CC_UID}), {}),
    ("N1-native-header", "/v1/chat/completions", alice, chat("mock-gpt", one("n1")), {"x-session-id": NATIVE}),
    ("N2-native-header", "/v1/messages", alice, anth("mock-claude", one("n2")), {"x-session-id": NATIVE}),
    # Responses API zinciri: R2 yalnızca yeni mesajı + previous_response_id gönderir
    ("R1-chain-start", "/v1/responses", alice, resp("mock-gpt", one("chain start")), {}),
    ("R2-chain-next", "/v1/responses", alice, resp("mock-gpt", one("next turn")), {}),
    # Sohbet olmayan çağrı: gruplanmamalı
    ("X1-embedding", "/v1/embeddings", alice, {"model": "mock-embed", "input": "same text"}, {}),
    ("X2-embedding", "/v1/embeddings", alice, {"model": "mock-embed", "input": "same text"}, {}),
    # Tuhaf içerik: resim bloğu, content=None, rol içermeyen öğeler
    ("W1-weird-content", "/v1/chat/completions", alice, {"model": "mock-gpt", "messages": [
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
                                     {"type": "text", "text": "what is this"}]},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "f", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "r"},
    ]}, {}),
    ("W2-weird-responses", "/v1/responses", alice, {"model": "mock-gpt", "input": [
        {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "what is this"}]},
        {"type": "function_call", "call_id": "c1", "name": "f", "arguments": "{}"},
        {"type": "function_call_output", "call_id": "c1", "output": "r"},
    ]}, {}),
]
cases = SAME + OTHER

resp_ids = {}
for label, path, key, body, hdrs in cases:
    if label == "R2-chain-next":
        body = {**body, "previous_response_id": resp_ids.get("R1-chain-start")}
    s, b = post(path, key, body, {"x-litellm-tags": label, **hdrs})
    if s == 200 and not body.get("stream"):
        try:
            resp_ids[label] = json.loads(b).get("id")
        except Exception:
            pass
    print(f"{label:26s} HTTP {s} {'' if s == 200 else b[:300]}")

SQL = (
    'select request_tags::text, session_id, model, call_type, "user", status '
    'from "LiteLLM_SpendLogs" order by "startTime"'
)
rows = {}
for _ in range(30):
    out = subprocess.run(
        ["podman", "exec", "llt-pg", "psql", "-U", "postgres", "-d", "litellm", "-At", "-F", "|", "-c", SQL],
        capture_output=True, text=True,
    ).stdout
    rows = {}
    for line in out.splitlines():
        parts = line.split("|")
        for label, *_ in cases:
            if f'"{label}"' in parts[0]:
                rows[label] = parts[1:]
    if len(rows) == len(cases):
        break
    time.sleep(5)

print(f"\n--- spend logs (mode={MODE}) ---")
for label, *_ in cases:
    print(f"{label:26s} {rows.get(label)}")

sid = lambda l: rows[l][0] if l in rows else None
same_ids = {sid(l) for l, *_ in SAME}
a = sid("A1-chat-gpt-turn1")

if MODE == "nohook":
    print(f"\nhook YOK: alice'in tek oturumu {len(same_ids)} farkli session id'ye dagildi ({len(SAME)} request)")
    sys.exit(0)

checks = [
    (f"tum satirlar loglandi ({len(rows)}/{len(cases)})", len(rows) == len(cases)),
    ("ayni oturum: tur/model/provider/endpoint/stream farkli -> tek session", len(same_ids) == 1 and a),
    ("farkli kullanici, ayni konusma -> farkli session",
     sid("B1-bob-same-convo") not in (None, a) and sid("B1-bob-same-convo") == sid("B2-bob-messages")),
    ("ayni kullanici, farkli konusma -> farkli session", sid("C1-alice-other-convo") not in (None, a)),
    ("istemci header'i (hook): 3 endpoint tek session",
     sid("D1-hdr-alice") and len({sid("D1-hdr-alice"), sid("D2-hdr-alice-messages"), sid("D3-hdr-alice-responses")}) == 1),
    ("istemci header'i (hook): farkli kullanici -> farkli session", sid("D4-hdr-bob") not in (None, sid("D1-hdr-alice"))),
    ("acik litellm_session_id korunuyor", sid("E1-explicit-body") == "explicit-session-1"),
    ("Claude Code tarzi metadata: LiteLLM'in kendi id'si korunuyor",
     sid("F1-claude-code-style") == CC_SESSION and sid("F2-claude-code-style") == CC_SESSION),
    ("LiteLLM'in tanidigi header (x-session-id >=8 krk): dokunulmuyor",
     sid("N1-native-header") == NATIVE and sid("N2-native-header") == NATIVE),
    # LiteLLM bu zinciri hook yokken de gruplamıyor; hook yalnızca karışmadığını garanti eder
    ("previous_response_id: hook karismiyor (LiteLLM'in kendi davranisi)",
     sid("R1-chain-start") and sid("R2-chain-next") and sid("R1-chain-start") != sid("R2-chain-next")),
    ("embedding cagrilari gruplanmiyor", sid("X1-embedding") != sid("X2-embedding")),
    ("tuhaf icerik: hata yok, chat ve responses ayni session",
     sid("W1-weird-content") and sid("W1-weird-content") == sid("W2-weird-responses")),
]
print("\n--- checks ---")
ok = True
for name, passed in checks:
    ok &= bool(passed)
    print(("PASS " if passed else "FAIL ") + name)
sys.exit(0 if ok else 1)
