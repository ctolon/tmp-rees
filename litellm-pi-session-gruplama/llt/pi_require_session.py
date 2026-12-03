"""Oturum header'ı göndermeyen pi istemcilerini reddeder ve nasıl düzelteceklerini söyler.

pi, `models.json`'da compat ayarı yapılmadıkça LiteLLM'in tanıdığı bir oturum header'ı göndermez;
request'leri Logs'ta (ve Langfuse'ta) oturum bazlı gruplanmaz. Bu hook öyle request'leri 400 ile
geri çevirir. Başka istemcilere (Claude Code, Codex, opencode, SDK'lar ...) dokunmaz.

Kurulum (config.yaml ile aynı klasöre koy):
    litellm_settings:
      callbacks: pi_require_session.proxy_handler_instance

Önce yalnızca kimlerin etkileneceğini görmek için: PI_REQUIRE_SESSION_MODE=warn
(request geçer, proxy log'una "pi_require_session" uyarısı düşer).
"""
import os
import re

from fastapi import HTTPException
from litellm._logging import verbose_proxy_logger
from litellm.integrations.custom_logger import CustomLogger

# pi her API'de `pi/<sürüm> (<os>; node/<sürüm>; <arch>)` gönderir (pi 1.7.0'da ölçüldü).
PI_USER_AGENT = re.compile(r"^pi/\d")
# LiteLLM'in her user-agent'tan kabul ettiği oturum header'ları. pi'nin varsayılan olarak
# Responses API'de gönderdiği `session-id` burada yok: LiteLLM onu yalnızca Codex'ten kabul eder.
SESSION_HEADERS = ("x-session-id", "x-litellm-session-id", "x-litellm-trace-id")
CHECKED_CALL_TYPES = ("acompletion", "anthropic_messages", "aresponses")
WARN_ONLY = os.getenv("PI_REQUIRE_SESSION_MODE", "block").lower() == "warn"

MESSAGE = (
    "pi oturum header'ı göndermiyor, bu yüzden istek reddedildi. "
    "~/.pi/agent/models.json dosyasında bu proxy'yi gösteren provider'a şunu ekleyip pi'yi yeniden başlat: "
    '"compat": {"sendSessionAffinityHeaders": true, "sessionAffinityFormat": "openrouter"} '
    "(pi 0.80.7 veya üstü gerekir)."
)


def missing_pi_session(headers: dict) -> bool:
    """İstek pi'den geliyor ve tanınan bir oturum header'ı taşımıyorsa True."""
    if not PI_USER_AGENT.match(headers.get("user-agent") or ""):
        return False
    return not any(headers.get(h) for h in SESSION_HEADERS)


class PiRequireSession(CustomLogger):
    async def async_pre_call_hook(self, user_api_key_dict, cache, data: dict, call_type):
        if call_type not in CHECKED_CALL_TYPES:
            return data
        headers = (data.get("proxy_server_request") or {}).get("headers") or {}
        if not missing_pi_session(headers):
            return data
        verbose_proxy_logger.warning(
            "pi_require_session %s user=%s user_agent=%r call_type=%s",
            "warn" if WARN_ONLY else "block",
            user_api_key_dict.user_id or user_api_key_dict.key_alias,
            headers.get("user-agent"), call_type,
        )
        if WARN_ONLY:
            return data
        raise HTTPException(status_code=400, detail={"error": MESSAGE})


proxy_handler_instance = PiRequireSession()
