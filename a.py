"""
LiteLLM proxy hook: fills empty tool-call arguments in requests coming from Codex.

Problem:
    Codex's tool-call history can contain `arguments: ""`. Vertex AI DeepSeek
    rejects this with "expected function arguments in a assistant message to be
    populated".

Fix:
    Only for requests from Codex, empty arguments are replaced with "{}".
    All other clients pass through unchanged.

Setup (config.yaml):
    litellm_settings:
      callbacks: codex_empty_args_fix.proxy_handler_instance

Delete this file once LiteLLM fixes the issue itself.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from litellm._logging import verbose_proxy_logger
from litellm.integrations.custom_logger import CustomLogger

# Values Codex sends in the `originator` header or the User-Agent
# (e.g. "codex_cli_rs/0.x.y", "codex_vscode"). Add to this list if a new client appears.
CODEX_CLIENT_MARKERS: tuple[str, ...] = ("codex_",)

EMPTY_ARGUMENTS = "{}"


# --------------------------------------------------------------------------- #
# Client detection
# --------------------------------------------------------------------------- #
def _request_headers(data: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return the original HTTP request headers that reached the proxy."""
    proxy_request = data.get("proxy_server_request") or {}
    headers = proxy_request.get("headers")
    if not headers:
        headers = (data.get("metadata") or {}).get("headers") or {}
    return {str(k).lower(): v for k, v in headers.items()}


def is_codex_request(data: Mapping[str, Any]) -> bool:
    headers = _request_headers(data)
    client_ids = (
        str(headers.get("originator", "")).lower(),
        str(headers.get("user-agent", "")).lower(),
    )
    return any(
        marker in client_id
        for client_id in client_ids
        for marker in CODEX_CLIENT_MARKERS
    )


# --------------------------------------------------------------------------- #
# Fixing arguments
# --------------------------------------------------------------------------- #
def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _fix_responses_input(items: Iterable[Any]) -> int:
    """Responses API: function_call items in input[]."""
    fixed = 0
    for item in items:
        if (
            isinstance(item, dict)
            and item.get("type") == "function_call"
            and _is_blank(item.get("arguments"))
        ):
            item["arguments"] = EMPTY_ARGUMENTS
            fixed += 1
    return fixed


def _fix_chat_messages(messages: Iterable[Any]) -> int:
    """Chat Completions: messages[].tool_calls[].function.arguments."""
    fixed = 0
    for message in messages:
        if not isinstance(message, dict):
            continue
        for tool_call in message.get("tool_calls") or []:
            function = tool_call.get("function") if isinstance(tool_call, dict) else None
            if isinstance(function, dict) and _is_blank(function.get("arguments")):
                function["arguments"] = EMPTY_ARGUMENTS
                fixed += 1
    return fixed


def fill_empty_tool_arguments(data: dict) -> int:
    """Fix the request in place; return the number of tool calls fixed."""
    fixed = 0
    if isinstance(data.get("input"), list):
        fixed += _fix_responses_input(data["input"])
    if isinstance(data.get("messages"), list):
        fixed += _fix_chat_messages(data["messages"])
    return fixed


# --------------------------------------------------------------------------- #
# LiteLLM hook
# --------------------------------------------------------------------------- #
class CodexEmptyArgsFix(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data: dict, call_type):
        if not is_codex_request(data):
            return data

        fixed = fill_empty_tool_arguments(data)
        if fixed:
            verbose_proxy_logger.debug(
                "CodexEmptyArgsFix: %d tool calls got empty arguments filled (model=%s)",
                fixed,
                data.get("model"),
            )
        return data


proxy_handler_instance = CodexEmptyArgsFix()
