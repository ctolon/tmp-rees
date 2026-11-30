"""End-to-end check on litellm 1.102.4: real Router -> real transforms, HTTP captured at httpx and aborted."""
import asyncio, copy, json, os, sys, yaml

os.environ.update(VERTEX_PROJECT="test-project", OPENAI_API_KEY="sk-test", ANTHROPIC_API_KEY="sk-ant-test",
                  GEMINI_API_KEY="g-test", LITELLM_LOG="ERROR")
import httpx, litellm
from litellm import Router
from litellm.llms.vertex_ai.vertex_llm_base import VertexBase

litellm.suppress_debug_info = True
CAPTURED = []


class Stop(Exception):
    pass


def _capture(request):
    try:
        body = json.loads(request.content.decode() or "{}")
    except Exception:
        body = {"_raw": request.content[:200].decode(errors="replace")}
    CAPTURED.append((str(request.url), body))
    raise Stop("captured")


async def _asend(self, request, **kw):
    _capture(request)


def _send(self, request, **kw):
    _capture(request)


httpx.AsyncClient.send = _asend
httpx.Client.send = _send
VertexBase._ensure_access_token = lambda self, *a, **k: ("tok", "test-project")


async def _tok(self, *a, **k):
    return ("tok", "test-project")


VertexBase._ensure_access_token_async = _tok


def marks(obj, path=""):
    """Every cache_control / cachePoint / cachedContent occurrence in a wire body."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if k in ("cache_control", "cachedContent", "cached_content", "prompt_cache_breakpoint"):
                out.append((path or "<top>", k, v))
            else:
                out += marks(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += marks(v, f"{path}[{i}]")
    return out


BIG = "You are a careful code reviewer. Follow the house rules. " * 400  # ~4k tokens
MSGS = [
    {"role": "system", "content": BIG},
    {"role": "user", "content": "first question"},
    {"role": "assistant", "content": "first answer"},
    {"role": "user", "content": [{"type": "text", "text": "part a"}, {"type": "text", "text": "part b"}]},
]


async def call(router, alias, messages=None, label=None, kind="chat"):
    CAPTURED.clear()
    err = None
    try:
        if kind == "chat":
            await router.acompletion(model=alias, messages=copy.deepcopy(messages or MSGS), max_tokens=64, num_retries=0)
        else:
            m = copy.deepcopy(messages or MSGS)
            await router.aanthropic_messages(model=alias, system=m[0]["content"], messages=m[1:], max_tokens=64, num_retries=0)
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {str(e)[:110]}"
    print(f"\n[{label or alias}] ({kind})")
    if not CAPTURED:
        print("   NO HTTP REQUEST CAPTURED ->", err)
        return
    for url, body in CAPTURED:
        print("   URL:", url.split("?")[0][:120])
        ms = marks(body)
        for where, key, val in ms:
            print(f"      {where}: {key}={json.dumps(val)[:80]}")
        if not ms:
            print("      (no cache marker in body)")


async def main():
    cfg = yaml.safe_load(open(sys.argv[1]))
    flagged = sum(1 for m in cfg["model_list"] if m["litellm_params"].get("use_in_pass_through"))
    print(f"litellm {__import__('importlib.metadata').metadata.version('litellm')}; aliases={len(cfg['model_list'])}; use_in_pass_through on {flagged}")

    print("\n===== A. Your 4 aliases, /chat/completions path =====")
    r = Router(model_list=copy.deepcopy(cfg["model_list"]), num_retries=0)
    for m in cfg["model_list"]:
        await call(r, m["model_name"])

    print("\n===== B. Same aliases, /v1/messages path =====")
    for m in cfg["model_list"]:
        await call(r, m["model_name"], kind="messages")

    print("\n===== C. Client already sends its own cache_control (chat alias) =====")
    own = copy.deepcopy(MSGS)
    own[0] = {"role": "system", "content": [{"type": "text", "text": BIG, "cache_control": {"type": "ephemeral", "ttl": "1h"}}]}
    await call(r, "claude-opus-5-5-chat", messages=own, label="chat alias + client 1h mark on system")

    print("\n===== D. prompt_caching pre-call check with single deployments =====")
    r2 = Router(model_list=copy.deepcopy(cfg["model_list"]), num_retries=0, optional_pre_call_checks=["prompt_caching"])
    await call(r2, "claude-opus-5-5-chat", label="chat alias + optional_pre_call_checks")

    print("\n===== E. GLOBAL injection via default_litellm_params on other providers =====")
    others = [
        {"model_name": "gemini-vertex", "litellm_params": {"model": "vertex_ai/gemini-2.5-pro", "vertex_project": "test-project", "vertex_location": "us-central1"}},
        {"model_name": "openai-real", "litellm_params": {"model": "openai/gpt-4o", "api_key": "sk-test"}},
        {"model_name": "onprem-openai-prefix", "litellm_params": {"model": "openai/my-local-model", "api_base": "http://onprem.internal:8000/v1", "api_key": "x"}},
        {"model_name": "onprem-hosted-vllm", "litellm_params": {"model": "hosted_vllm/my-local-model", "api_base": "http://onprem.internal:8000/v1"}},
        {"model_name": "onprem-ollama", "litellm_params": {"model": "ollama_chat/llama3", "api_base": "http://onprem.internal:11434"}},
    ]
    points = [{"location": "message", "role": "system"}, {"location": "message", "index": -1}]
    r3 = Router(model_list=others, num_retries=0, default_litellm_params={"cache_control_injection_points": points})
    for m in others:
        await call(r3, m["model_name"])

    print("\n===== F. Same other providers WITHOUT global injection (control) =====")
    r4 = Router(model_list=copy.deepcopy(others), num_retries=0)
    await call(r4, "gemini-vertex")

    print("\n===== G. Global flag enable_anthropic_prompt_caching=True, no injection points =====")
    litellm.enable_anthropic_prompt_caching = True
    flag_models = [
        {"model_name": "vertex-claude-plain", "litellm_params": {"model": "vertex_ai/claude-opus-5-5", "vertex_project": "test-project", "vertex_location": "global"}},
        {"model_name": "anthropic-claude-plain", "litellm_params": {"model": "anthropic/claude-opus-5-5", "api_key": "sk-ant-test"}},
    ]
    r5 = Router(model_list=flag_models, num_retries=0)
    for m in flag_models:
        await call(r5, m["model_name"])
    litellm.enable_anthropic_prompt_caching = False


asyncio.run(main())
