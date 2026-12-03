"""Session id göndermeyen istemcilerin (ör. pi) request'lerini LiteLLM Logs'ta oturum bazlı gruplar.

LiteLLM'in zaten tanıdığı istemcilere (Claude Code, Codex, opencode, `x-litellm-session-id`,
`litellm_session_id` ...) dokunmaz: onlarda session id bu hook çalışmadan önce atanmış olur.

Kurulum (config.yaml ile aynı klasöre koy):
    litellm_settings:
      callbacks: session_hook.proxy_handler_instance

Kararları görmek için proxy'yi `--detailed_debug` ile çalıştır ve "session_hook" ara.
"""
import uuid
from typing import Optional

from litellm._logging import verbose_proxy_logger
from litellm.integrations.custom_logger import CustomLogger

# Gruplanan çağrı tipleri ve her birinde proxy'nin kendi metadata sözlüğünün adı.
# /v1/messages ve /v1/responses'ta `metadata` sağlayıcıya giden alandır; proxy `litellm_metadata` kullanır.
PROXY_METADATA_KEY = {
    "acompletion": "metadata",
    "anthropic_messages": "litellm_metadata",
    "aresponses": "litellm_metadata",
}
# pi'nin oturum kimliği taşıyan header'ları. `x-session-id`'yi yeni LiteLLM sürümleri kendisi tanır
# (o durumda hook zaten devreye girmez); `session_id` / `session-id` yalnızca Codex'ten kabul edilir.
CLIENT_SESSION_HEADERS = ("x-session-id", "session_id", "session-id")
NAMESPACE = uuid.UUID("6f1b0c1e-0000-4000-8000-000000000001")


def _text(content) -> str:
    """Mesaj içeriğinin metni: düz string ya da blok listesi (metin olmayan bloklar atlanır)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text") or "" for b in content if isinstance(b, dict))
    return ""


def _conversation_start(data: dict) -> tuple[str, str]:
    """(system prompt, ilk user mesajı): bir oturumun tüm request'lerinde aynı kalan kısım."""
    system = _text(data.get("system") or data.get("instructions"))
    turns = data.get("messages") or data.get("input") or []
    if isinstance(turns, str):
        return system, turns
    first_by_role: dict = {}
    for turn in turns:
        if isinstance(turn, dict):
            first_by_role.setdefault(turn.get("role"), _text(turn.get("content")))
    system = system or first_by_role.get("system") or first_by_role.get("developer") or ""
    return system, first_by_role.get("user", "")


def resolve_session_id(owner: str, data: dict, metadata: dict, headers: dict) -> tuple[str, Optional[str]]:
    """(karar, session id) döndürür; session id None ise request'e dokunulmaz."""
    if data.get("litellm_session_id") or metadata.get("session_id"):
        return "skip: session zaten belli", None
    if data.get("previous_response_id"):
        return "skip: previous_response_id zinciri", None

    client_id = next((headers[h] for h in CLIENT_SESSION_HEADERS if headers.get(h)), None)
    if client_id:
        decision, parts = "set: istemci header'ı", (client_id,)
    else:
        system, first_user = _conversation_start(data)
        if not first_user:
            return "skip: user mesajı yok", None
        decision, parts = "set: konuşma başlangıcı", (system, first_user)

    # Sahibi de katılır: iki kullanıcı aynı değeri gönderse bile oturumları karışmaz.
    return decision, str(uuid.uuid5(NAMESPACE, "\x1f".join((owner, *parts))))


class SessionGrouper(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data: dict, call_type):
        metadata_key = PROXY_METADATA_KEY.get(call_type)
        if metadata_key is None:  # embedding, image, rerank ...
            return data
        try:  # gruplama kozmetiktir: buradaki bir hata request'i düşürmemeli
            metadata = data.get(metadata_key)
            metadata = metadata if isinstance(metadata, dict) else {}
            headers = (data.get("proxy_server_request") or {}).get("headers") or {}
            owner = user_api_key_dict.user_id or user_api_key_dict.token or ""

            decision, session_id = resolve_session_id(owner, data, metadata, headers)
            if session_id:
                # Belgelenen iki alan: /chat/completions kök alanı, diğerleri metadata'yı okur.
                data["litellm_session_id"] = session_id
                metadata["session_id"] = session_id
                # Trace id verilmezse Langfuse session id'yi trace id olarak kullanır ve oturumun
                # tüm request'leri tek trace'e yığılır. Her request kendi trace'i olsun.
                if data.get("litellm_call_id"):
                    metadata.setdefault("trace_id", data["litellm_call_id"])
            verbose_proxy_logger.debug(
                "session_hook decision=%r session_id=%s call_type=%s user_agent=%r",
                decision, session_id or data.get("litellm_session_id"), call_type, headers.get("user-agent"),
            )
        except Exception:
            verbose_proxy_logger.exception("session_hook failed; request left untouched")
        return data


proxy_handler_instance = SessionGrouper()
