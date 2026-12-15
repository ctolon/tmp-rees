"""Cost tracking for Vertex AI pass-through routes that LiteLLM 1.103.2 does not price.

LiteLLM's Vertex pass-through only prices ``:method`` routes (``:rawPredict``,
``:generateContent``, ...). These OpenAI-compatible routes are logged with cost 0:

    POST .../publishers/meta/v1/responses              Meta Muse
    POST .../endpoints/openapi/chat/completions        gpt-oss, DeepSeek, Qwen, GLM, Kimi, Grok, ...
    POST .../endpoints/openapi/responses               Grok

``async_logging_hook`` runs after LiteLLM has computed its own cost and before any success
callback (including the spend-log writer) reads ``standard_logging_object``. This callback
reads the token usage from the upstream response and has LiteLLM price it with
``litellm.cost_per_token``, so cache-read rates and ``_above_<N>k_tokens`` tiers work exactly
as everywhere else in LiteLLM. Prices come from the request's ``model_list`` deployment
(the Router registers its prices in ``litellm.model_cost`` under the deployment id; one in
the request's Vertex location wins), then from LiteLLM's cost map.

Every other request (Claude, Gemini, regular proxy calls) leaves after one check. Once a
newer LiteLLM prices these routes itself, their cost is no longer 0 and nothing is touched;
a one-time log line per route then says this callback can be removed.

config.yaml:
    model_list:
      - model_name: muse-ember-1.1
        litellm_params:
          model: vertex_ai/meta/muse-ember-1.1
          vertex_project: "PROJECT_ID"
          vertex_location: "global"
          use_in_pass_through: true
        model_info:                      # not in LiteLLM 1.103.2's bundled cost map
          input_cost_per_token: 0.00000007
          cache_read_input_token_cost: 0.000000002
          output_cost_per_token: 0.00000035

    litellm_settings:
      callbacks: vertex_passthrough_cost_callback.proxy_handler_instance
"""

import json
import re
from typing import Any
from urllib.parse import urlparse

import litellm
from litellm._logging import verbose_proxy_logger as logger
from litellm.integrations.custom_logger import CustomLogger
from litellm.types.utils import PromptTokensDetailsWrapper, Usage

LOG_PREFIX = "VertexPassthroughCost:"

# Unpriced route -> publisher prefix the URL implies (Muse requests send just "muse-...").
ROUTES = {
    "publishers/meta/v1/responses": "meta/",
    "endpoints/openapi/chat/completions": "",
    "endpoints/openapi/responses": "",
}
_ROUTE = re.compile(r"/locations/(?P<location>[^/]+)/(?P<route>" + "|".join(map(re.escape, ROUTES)) + r")/?$")
_COLON = re.compile(r"\s*:\s*")
_JSON = json.JSONDecoder()


class VertexPassthroughCostCallback(CustomLogger):
    def __init__(self) -> None:
        super().__init__()
        self._priced_by_litellm: set[str] = set()

    async def async_logging_hook(self, kwargs: dict, result: Any, call_type: str) -> tuple[dict, Any]:
        try:
            self.apply(kwargs, result)
        except Exception:  # noqa: BLE001 - cost tracking must never break or drop a request log
            logger.exception("%s failed to compute cost", LOG_PREFIX)
        return kwargs, result

    def apply(self, kwargs: dict, result: Any) -> float | None:
        """Write the cost of an unpriced Vertex pass-through call. Returns the cost written."""
        payload = kwargs.get("passthrough_logging_payload")
        if not isinstance(payload, dict) or str(payload.get("request_method") or "POST").upper() != "POST":
            return None  # not a pass-through call, or a GET/DELETE of a stored response
        found = _ROUTE.search(urlparse(str(payload.get("url") or "")).path)
        if found is None:
            return None  # Claude, Gemini and every other route LiteLLM prices itself
        route, location = found["route"], found["location"]

        standard = kwargs.get("standard_logging_object")
        standard = standard if isinstance(standard, dict) else {}
        if standard.get("response_cost") or kwargs.get("response_cost"):
            if route not in self._priced_by_litellm:
                self._priced_by_litellm.add(route)
                logger.info("%s LiteLLM now prices %s itself; this callback is not needed for it", LOG_PREFIX, route)
            return None

        request_body = payload.get("request_body")
        requested = str(request_body.get("model") or "") if isinstance(request_body, dict) else ""
        usage = find_usage(payload.get("response_body"), result)
        if not requested or usage is None:
            logger.warning("%s no model or usage for %s; cost left at 0", LOG_PREFIX, route)
            return None

        model = "vertex_ai/" + _with_prefix(requested.removeprefix("vertex_ai/"), ROUTES[route])
        cost_key = find_cost_key(model, location)
        if cost_key is None:
            logger.warning("%s no price for %s in config.yaml or the cost map; cost left at 0", LOG_PREFIX, model)
            return None

        prompt_cost, completion_cost = litellm.cost_per_token(
            model=cost_key, custom_llm_provider="vertex_ai", usage_object=usage, vertex_location=location
        )  # vertex_location: LiteLLM's regional_endpoint_uplift_multiplier, if the model has one
        cost = prompt_cost + completion_cost
        kwargs["response_cost"] = cost
        standard.update(
            response_cost=cost,
            model=model,
            custom_llm_provider="vertex_ai",
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
        )
        return cost


def find_usage(response_body: Any, result: Any) -> Usage | None:
    """Token usage from a JSON response, or from the end of a stream.

    JSON responses arrive parsed in ``response_body``. For streams on these routes LiteLLM
    1.103.2 only passes ``result["response"] = "cannot parse chunks ... Chunks=[<SSE lines>]"``.
    The final tally is the last ``"usage": {...}`` in that text (``response.completed`` in
    the Responses API, the last chunk in Chat Completions), so the text is searched from the
    end and only that object is decoded. Usage objects hold only keys and numbers, which the
    repr leaves as they are.
    """
    if isinstance(response_body, dict):
        return _to_usage(response_body.get("usage"))
    text = result.get("response") if isinstance(result, dict) else result
    if not isinstance(text, str):
        return None
    end = len(text)
    while (start := text.rfind('"usage"', 0, end)) != -1:
        end = start
        colon = _COLON.match(text, start + len('"usage"'))
        if colon is None or text[start - 1 : start] == "\\":  # not a key, or the word inside a string
            continue
        try:
            usage = _to_usage(_JSON.raw_decode(text, colon.end())[0])
        except ValueError:
            continue
        if usage is not None:
            return usage
    return None


def _to_usage(raw: Any) -> Usage | None:
    """Responses API (input_tokens, output_tokens) or Chat Completions (prompt_tokens, ...) usage."""
    if not isinstance(raw, dict):
        return None
    prompt = _tokens(raw.get("input_tokens", raw.get("prompt_tokens")))
    completion = _tokens(raw.get("output_tokens", raw.get("completion_tokens")))
    if prompt is None and completion is None:
        return None  # e.g. "usage": null in response.created, or a schema property named usage
    prompt, completion = prompt or 0, completion or 0
    details = raw.get("input_tokens_details") or raw.get("prompt_tokens_details")
    cached = _tokens(details.get("cached_tokens")) if isinstance(details, dict) else None
    return Usage(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=prompt + completion,
        prompt_tokens_details=PromptTokensDetailsWrapper(cached_tokens=min(cached or 0, prompt)),
    )


def _tokens(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _with_prefix(model: str, prefix: str) -> str:
    return model if model.startswith(prefix) else prefix + model


def find_cost_key(model: str, location: str) -> str | None:
    """``litellm.model_cost`` key to price ``model`` with: a config.yaml deployment, else the cost map."""
    deployments = [d for d in _deployments() if (d.get("litellm_params") or {}).get("model") == model]
    deployments.sort(key=lambda d: d["litellm_params"].get("vertex_location") != location)  # stable
    keys = [(d.get("model_info") or {}).get("id") for d in deployments] + [model]
    return next((key for key in keys if key and _has_price(litellm.model_cost.get(key))), None)


def _has_price(entry: Any) -> bool:
    return isinstance(entry, dict) and all(
        isinstance(entry.get(key), (int, float)) for key in ("input_cost_per_token", "output_cost_per_token")
    )


def _deployments() -> list[dict]:
    try:  # lazy: the proxy imports its callbacks before the router exists
        from litellm.proxy.proxy_server import llm_router
    except ImportError:
        return []
    if llm_router is None:
        return []
    if hasattr(llm_router, "registry"):  # LiteLLM >= 1.109; get_model_list() is deprecated there
        return llm_router.registry().deployments() or []
    return llm_router.get_model_list() or []


proxy_handler_instance = VertexPassthroughCostCallback()
