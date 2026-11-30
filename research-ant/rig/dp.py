import asyncio, e2e_lib as E
from litellm import Router
base = {"model": "vertex_ai/claude-opus-5-5", "vertex_project": "test-project", "vertex_location": "global"}
r = Router(num_retries=0, model_list=[
    {"model_name": "plain", "litellm_params": dict(base)},
    {"model_name": "narrow", "litellm_params": dict(base, additional_drop_params=["store"])},
    {"model_name": "permodel", "litellm_params": dict(base, drop_params=True)},
])
async def go(alias, **extra):
    E.CAPTURED.clear(); err = None
    try:
        await r.acompletion(model=alias, messages=[{"role": "user", "content": "hi"}], max_tokens=16, num_retries=0, **extra)
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:95]}"
    sent = E.CAPTURED[0][1] if E.CAPTURED else None
    print(f"{alias:9} extra={list(extra)} -> {'SENT to Vertex, body keys=' + str(sorted(sent)) if sent else 'REJECTED: ' + err}")
async def main():
    for a in ("plain", "narrow", "permodel"):
        await go(a, store=True)
    # a different unsupported param: narrow must still reject it, per-model drop silently drops it
    for a in ("narrow", "permodel"):
        await go(a, store=True, logit_bias={"1": 5})
asyncio.run(main())
