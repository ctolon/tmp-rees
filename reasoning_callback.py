"""LiteLLM proxy callback. Record requested controls, never prompts or reasoning text."""

from collections.abc import Iterator

from litellm.integrations.custom_logger import CustomLogger

_LEVELS = {
    "none",
    "off",
    "disabled",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
    "very_high",
    "max",
    "auto",
    "adaptive",
    "enabled",
    "on",
    "default",
    "unspecified",
    "thinking_level_unspecified",
}
_FIELDS = (
    "reasoning_level",
    "reasoning_source",
    "reasoning_budget_tokens",
    "reasoning_mode",
)


# Field order breaks ties when a request contains several provider formats.
_CONFIG_KEYS = (
    "generationConfig",
    "generation_config",
    "config",
    "inferenceConfig",
    "additionalModelRequestFields",
    "chat_template_kwargs",
)
_NESTED_KEYS = (
    "output_config",
    "outputConfig",
    "reasoning",
    "reasoning_effort",
    "thinking",
    "thinkingConfig",
    "thinking_config",
    "reasoningConfig",
)
_LEVEL_KEYS = ("reasoning_effort", "reasoningEffort", "thinking_level", "thinkingLevel")
_BUDGET_KEYS = (
    "thinking_budget",
    "thinkingBudget",
    "thinking_token_budget",
    "reasoning_budget",
    "reasoning_budget_tokens",
)
_TOGGLE_KEYS = ("enable_thinking", "enable_reasoning", "thinking", "reasoning")
_NESTED_FIELDS = {
    "level": ("effort", "thinkingLevel", "thinking_level", "level"),
    "budget": (
        "budget_tokens",
        "budgetTokens",
        "thinkingBudget",
        "thinking_budget",
        "max_tokens",
    ),
    "mode": ("type", "enabled"),
}

_PROVIDER_METADATA_CALLS = {
    "anthropic_messages",
    "aanthropic_messages",
    "responses",
    "aresponses",
}
_GENERATION_CALLS = _PROVIDER_METADATA_CALLS | {
    "completion",
    "acompletion",
    "text_completion",
    "atext_completion",
    "generate_content",
    "agenerate_content",
    "generate_content_stream",
    "agenerate_content_stream",
}


def _mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _configs(body: dict) -> Iterator[tuple[str, dict]]:
    """Visit known configuration objects only. Never descend into messages or tools."""
    for prefix, root in (("", body), ("extra_body.", _mapping(body.get("extra_body")))):
        yield prefix, root
        for key in _CONFIG_KEYS:
            if isinstance(root.get(key), dict):
                yield f"{prefix}{key}.", root[key]


def _controls(prefix: str, config: dict) -> Iterator[tuple[str, str, object]]:
    for key in _LEVEL_KEYS:
        if key in config:
            yield "level", prefix + key, config[key]

    for key in _NESTED_KEYS:
        settings = config.get(key)
        if not isinstance(settings, dict):
            continue
        for kind, fields in _NESTED_FIELDS.items():
            for field in fields:
                if field in settings:
                    yield kind, f"{prefix}{key}.{field}", settings[field]

    for key in _BUDGET_KEYS:
        if key in config:
            yield "budget", prefix + key, config[key]
    for key in _TOGGLE_KEYS:
        if isinstance(config.get(key), bool):
            yield "mode", prefix + key, config[key]


def _normalize(kind: str, value: object) -> str | int | None:
    if kind == "budget":
        # bool is an int subclass, but a toggle is never a token count.
        return value if type(value) is int and -1 <= value <= 2**31 - 1 else None
    if kind == "mode" and isinstance(value, bool):
        return "enabled" if value else "disabled"
    if not isinstance(value, str) or len(value) > 40:
        return None

    label = value.strip().lower()
    if label not in _LEVELS:
        return "unknown" if kind == "level" else None
    return {"on": "enabled", "off": "disabled"}.get(label, label)


def extract(body: dict) -> dict:
    """Prefer an explicit level, then a token budget, then the thinking mode."""
    values = {}
    sources = {}
    for prefix, config in _configs(body):
        for kind, path, raw in _controls(prefix, config):
            if kind in values:
                continue
            value = _normalize(kind, raw)
            if value is not None:
                values[kind] = value
                sources[kind] = path

    result = {}
    if "mode" in values:
        result["reasoning_mode"] = values["mode"]
    if "budget" in values:
        result["reasoning_budget_tokens"] = values["budget"]

    if "level" in values:
        level, source = values["level"], sources["level"]
    elif "budget" in values:
        level = {-1: "auto", 0: "disabled"}.get(values["budget"], "budget")
        source = sources["budget"]
    else:
        level = values.get("mode", "unspecified")
        source = sources.get("mode", "absent")
    return {**result, "reasoning_level": level, "reasoning_source": source}


def _replace_fields(metadata: dict, values: dict) -> None:
    for field in _FIELDS:
        metadata.pop(field, None)
    metadata.update(values)


def _request_metadata(data: dict, kind: str) -> dict:
    # Messages and Responses reserve metadata for the upstream API.
    reserved = kind in _PROVIDER_METADATA_CALLS or kind == "_aresponses_websocket"
    key = (
        "litellm_metadata"
        if reserved or isinstance(data.get("litellm_metadata"), dict)
        else "metadata"
    )
    if not isinstance(data.get(key), dict):
        data[key] = {}
    return data[key]


class ReasoningLogger(CustomLogger):
    async def async_pre_call_hook(
        self, user_api_key_dict, cache, data, call_type, **kwargs
    ):
        kind = getattr(call_type, "value", call_type)
        values = extract(data)
        if kind not in _GENERATION_CALLS and values["reasoning_source"] == "absent":
            return data

        # LiteLLM's logger may already hold a reference to this dictionary.
        metadata = _request_metadata(data, kind)
        _replace_fields(metadata, values)
        spend = _mapping(metadata.get("spend_logs_metadata")).copy()
        _replace_fields(spend, values)
        metadata["spend_logs_metadata"] = spend
        return data

    def logging_hook(self, kwargs, result, call_type):
        """Expose internal fields to Langfuse without changing provider metadata."""
        params = _mapping(kwargs.get("litellm_params"))
        internal = _mapping(params.get("litellm_metadata"))
        if "reasoning_level" not in internal or "reasoning_source" not in internal:
            return kwargs, result

        metadata = _mapping(params.get("metadata")).copy()
        values = {key: internal[key] for key in _FIELDS if key in internal}
        _replace_fields(metadata, values)
        logged_params = {**params, "metadata": metadata}
        return {**kwargs, "litellm_params": logged_params}, result

    async def async_logging_hook(self, kwargs, result, call_type):
        return self.logging_hook(kwargs, result, call_type)


reasoning_callback = ReasoningLogger()
