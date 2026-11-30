# Kaynaklar

## LiteLLM dokümanları

- Auto-Inject Prompt Caching Checkpoints: https://docs.litellm.ai/docs/tutorials/prompt_caching
  - `cache_control_injection_points`, `enable_anthropic_prompt_caching` (1.94.0+), `anthropic_prompt_caching_ttl`, desteklenen sağlayıcılar, Gemini uyarısı
- Prompt Caching: https://docs.litellm.ai/docs/completion/prompt_caching
  - Usage alanları, minimum uzunluklar, Gemini açık cache uyarısı
- Proxy Caching (response cache): https://docs.litellm.ai/docs/proxy/caching
- Claude Code - Prompt Cache Routing: https://docs.litellm.ai/docs/tutorials/claude_code_prompt_cache_routing
- Save Claude Code costs with LiteLLM (blog): https://docs.litellm.ai/blog/save-claude-code-costs-with-litellm
- Vertex AI pass-through: https://docs.litellm.ai/docs/pass_through/vertex_ai
- Vertex partner modelleri: https://docs.litellm.ai/docs/providers/vertex_partner
- Config ayarları başvurusu: https://docs.litellm.ai/docs/proxy/config_settings

## LiteLLM kaynak kodu (`BerriAI/litellm`, etiket `v1.102.4`; karşılaştırma için `main`)

| Dosya | Ne için bakıldı |
|---|---|
| `litellm/integrations/anthropic_cache_control_hook.py` | Injection mantığı, `control`, 4 limit, `_should_stand_down`, global bayrağın sağlayıcı listesi |
| `litellm/llms/vertex_ai/vertex_ai_partner_models/anthropic/transformation.py` | Vertex Claude dönüşümü; `ttl` silinmiyor |
| `litellm/llms/anthropic/experimental_pass_through/messages/transformation.py` | `/v1/messages` yolunda yalnızca `scope` siliniyor |
| `litellm/llms/anthropic/common_utils.py` | `normalize_cache_control_in_anthropic_payload` (yalnızca `openai_like`, Snowflake) |
| `litellm/llms/openai/chat/gpt_transformation.py` | `_should_preserve_cache_control_for_endpoint`: `openai/` + özel `api_base` |
| `litellm/llms/vertex_ai/context_caching/` | Gemini açık cache |
| `litellm/router_utils/prompt_caching_cache.py`, `pre_call_checks/prompt_caching_deployment_check.py` | Yönlendirme eşleştirmesinin saklandığı yer |
| `litellm/router.py` | `use_in_pass_through`, `DualCache` |
| `model_prices_and_context_window.json` | `vertex_ai/claude-opus-5-5` fiyatları ve `prompt_cache_min_tokens` |

## Anthropic

- Prompt caching: https://platform.claude.com/docs/en/build-with-claude/prompt-caching
  - Fiyat tablosu, minimum uzunluklar, 5 dk / 1 saat süreler, önek eşleşmesi, 20 blok geriye bakma

## Google Cloud

- Partner Models fiyatları: https://cloud.google.com/model-garden/partner-models/pricing
  - Global sekmesi: Opus 5.5 girdi 4,00 $, çıktı 20,00 $, 5 dk yazma 5,00 $, 1 saat yazma 8,00 $, cache hit 0,20 $

## Araçların kaynakları

| Araç | Kaynak | Bakılan yer |
|---|---|---|
| Codex 0.172.0 | `openai/codex` | `codex-rs/model-provider-info/src/lib.rs` (`WireApi` yalnızca `Responses`); `cache_control` araması (yok); `prompt_cache_key` |
| pi 1.7.0 | `badlogic/pi-mono` | `packages/ai/src/api/openai-completions.ts`, `anthropic-messages.ts`, `providers/compat-schema.ts` (`cacheControlFormat`); kurulu sürümün `docs/` klasörü |
| opencode 2.4.3 | `sst/opencode` | `packages/ai/src/cache-policy.ts` (`RESPECTS_INLINE_HINTS` listesi) |
| Claude Code 2.1.332 | Kurulu ikili dosya (WSL) | `cache_control` kullanımı, ortam değişkeni adları, `--help` çıktısı; yakalanan gerçek istek |
| agy 1.5.20 | Kurulu ikili dosya (WSL) | Sürüm notları (`GEMINI_API_KEY`, `GOOGLE_GEMINI_BASE_URL`, `modelProvider`), özel model adresi biçimi |

## Güvenilirlik notu

- LiteLLM dokümanı ile kodu iki yerde çelişiyor: (1) doküman "Claude Code `cache_control` göndermez" diyor, kod yorumu ve test tersini gösteriyor; (2) `control` alanı dokümanda yok, kodda var ve çalışıyor.
- Fiyatlar üç bağımsız kaynakta aynı.
- Araç davranışları için asıl dayanak kaynak kodu değil, aracın kendisinin çalıştırılıp isteğinin yakalanmasıdır.
