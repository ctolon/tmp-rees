"""Real LiteLLM 1.102.4 proxy with the 4-alias config. Only two things are replaced:
  - Vertex auth (returns a dummy token, no Google call)
  - the final HTTPS hop to *aiplatform.googleapis.com (captured to a log, answered with a canned Claude reply)
Everything in between (proxy endpoints, router, hooks, transforms) is the stock package code."""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "upstream.jsonl")
os.environ.update(VERTEX_PROJECT="test-project", LITELLM_LOCAL_MODEL_COST_MAP="True",
                  LITELLM_MASTER_KEY="sk-test-local", LITELLM_LOG="ERROR")

import httpx
from litellm.llms.vertex_ai.vertex_llm_base import VertexBase

VertexBase._ensure_access_token = lambda self, *a, **k: ("tok", "test-project")


async def _tok(self, *a, **k):
    return ("tok", "test-project")


VertexBase._ensure_access_token_async = _tok


def _marks(d):
    out = []
    if "cache_control" in d:
        out.append(["top-level", d["cache_control"]])
    s = d.get("system")
    for i, x in enumerate(s if isinstance(s, list) else []):
        if isinstance(x, dict) and "cache_control" in x:
            out.append([f"system[{i}]", x["cache_control"]])
    for i, t in enumerate(d.get("tools") or []):
        if isinstance(t, dict) and "cache_control" in t:
            out.append([f"tools[{i}]", t["cache_control"]])
    for i, m in enumerate(d.get("messages") or []):
        c = m.get("content")
        for j, x in enumerate(c if isinstance(c, list) else []):
            if isinstance(x, dict) and "cache_control" in x:
                out.append([f"messages[{i}].content[{j}] role={m.get('role')}", x["cache_control"]])
    return out


def _sse(events):
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()



# ---- prompt-cache simulator (prefix match at breakpoints, 20-block lookback, render order tools->system->messages)
import hashlib
_STORE = set()
RESET = os.path.join(HERE, "reset.flag")


def _strip(x):
    if isinstance(x, dict):
        return {k: _strip(v) for k, v in x.items() if k != "cache_control"}
    if isinstance(x, list):
        return [_strip(v) for v in x]
    return x


def _blocks(body):
    out = []
    for t in body.get("tools") or []:
        out.append((("tool", t), isinstance(t, dict) and "cache_control" in t))
    s = body.get("system")
    for b in ([{"type": "text", "text": s}] if isinstance(s, str) else (s or [])):
        out.append((("system", b), isinstance(b, dict) and "cache_control" in b))
    for m in body.get("messages") or []:
        c = m.get("content")
        for b in ([{"type": "text", "text": c}] if isinstance(c, str) else (c or [])):
            out.append(((m.get("role"), b), isinstance(b, dict) and "cache_control" in b))
    return out


def _simulate(body):
    if os.path.exists(RESET):
        _STORE.clear()
        os.remove(RESET)
    blocks = _blocks(body)
    h = hashlib.sha256(json.dumps([body.get("thinking"), body.get("tool_choice")], sort_keys=True).encode())
    hashes, toks, total = [], [], 0
    for (kind, b), _bp in blocks:
        raw = json.dumps([kind, _strip(b)], sort_keys=True, ensure_ascii=False).encode()
        h.update(raw)
        total += len(raw) // 4
        hashes.append(h.hexdigest())
        toks.append(total)
    bps = [i for i, (_b, bp) in enumerate(blocks) if bp]
    if "cache_control" in body and blocks:
        bps.append(len(blocks) - 1)
    read = 0
    for bp in bps:
        for j in range(bp, max(bp - 20, -1), -1):
            if hashes[j] in _STORE:
                read = max(read, toks[j])
                break
    for bp in bps:
        _STORE.add(hashes[bp])
    cached_upto = toks[max(bps)] if bps else 0
    write = max(cached_upto - read, 0)
    return {"total": total, "read": read, "write": write, "uncached": total - max(cached_upto, read)}


import re as _re


def _zz(body):
    """Where each ZZMARK_* test token lands, and whether that block is inside the cached prefix."""
    blocks = _blocks(body)
    bps = [i for i, (_b, bp) in enumerate(blocks) if bp]
    last_bp = max(bps) if bps else -1
    names, out, sysn, msgn = {}, [], 0, 0
    counters = {"tool": 0, "system": 0}
    mi = -1
    prev_role = None
    for i, ((kind, b), _bp) in enumerate(blocks):
        txt = json.dumps(b, ensure_ascii=False)
        if kind == "tool":
            loc = "tools"
        elif kind == "system":
            loc = f"system[{counters['system']}]"; counters["system"] += 1
        else:
            loc = f"messages role={kind}"
        for m in sorted(set(_re.findall(r"ZZMARK_[A-Z0-9_]+", txt))):
            out.append([m, loc, i <= last_bp])
    return out

USAGE = {"input_tokens": 12, "output_tokens": 3, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}


def _fake(request, body, sim):
    usage = {"input_tokens": sim["uncached"], "output_tokens": 3, "cache_creation_input_tokens": sim["write"], "cache_read_input_tokens": sim["read"]}
    msg = {"id": "msg_mock", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
           "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}
    if body.get("stream") or "streamRawPredict" in str(request.url):
        ev = [
            {"type": "message_start", "message": msg},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "ok"}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 3}},
            {"type": "message_stop"},
        ]
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=_sse(ev), request=request)
    msg.update(content=[{"type": "text", "text": "ok"}], stop_reason="end_turn")
    return httpx.Response(200, json=msg, request=request)


_orig_async, _orig_sync = httpx.AsyncClient.send, httpx.Client.send


def _intercept(request):
    if "aiplatform.googleapis.com" not in request.url.host:
        return None
    try:
        body = json.loads(request.content.decode() or "{}")
    except Exception:  # noqa: BLE001
        body = {}
    rec = {"t": time.strftime("%H:%M:%S"), "url": str(request.url).split("?")[0],
           "n_system": len(body["system"]) if isinstance(body.get("system"), list) else (1 if body.get("system") else 0),
           "n_tools": len(body.get("tools") or []), "n_messages": len(body.get("messages") or []),
           "max_tokens": body.get("max_tokens"), "marks": _marks(body)}
    sim = _simulate(body)
    rec["sim"] = sim
    rec["zz"] = _zz(body)
    rec["roles"] = [m.get("role") for m in body.get("messages") or []]
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return _fake(request, body, sim)


async def _asend(self, request, **kw):
    r = _intercept(request)
    return r if r is not None else await _orig_async(self, request, **kw)


def _send(self, request, **kw):
    r = _intercept(request)
    return r if r is not None else _orig_sync(self, request, **kw)


httpx.AsyncClient.send, httpx.Client.send = _asend, _send

# aiohttp transport is LiteLLM's default for async calls; force httpx so the hop above is the one used.
import litellm

litellm.disable_aiohttp_transport = True

if __name__ == "__main__":
    from litellm.proxy.proxy_cli import run_server

    sys.argv = ["litellm", "--config", os.path.join(HERE, "config.yaml"), "--host", "0.0.0.0", "--port", "4141"]
    run_server()
