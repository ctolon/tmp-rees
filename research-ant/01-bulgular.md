# Bulgular

Konu: LiteLLM proxy üzerinden Vertex AI'daki Claude modellerinde prompt cache'in, farklı kodlama araçlarıyla (harness) nasıl davrandığı. Tarih: 30 Kasım 2026.

Her bulgunun yanında dayanağı yazıyor: **test** (araç gerçek proxy üzerinden çalıştırıldı, istek yakalandı), **kod** (kaynak okundu), **doküman**, ya da **çıkarım**.

## A. LiteLLM tarafı

### A1. Global bayrak Vertex Claude'u kapsamıyor
`litellm_settings.enable_anthropic_prompt_caching: true` yalnızca `anthropic/` ve `bedrock/` modellerine işaret ekler. `vertex_ai/claude-*` için `cache_control_injection_points` zorunlu.
- Dayanak: doküman (prompt caching tutorial), kod (1.102.4 hook: `if provider not in ("anthropic", "bedrock"): return []`), test (bayrak açıkken Vertex Claude'a işaret gitmedi, `anthropic/` modeline gitti).
- Not: LiteLLM `main` dalında `supports_anthropic_cache_control` listesinde `vertex_ai` da var; ileriki sürümlerde değişebilir. 1.109.5'te bayrak ayrıca test edilmedi.

### A2. `cache_control_injection_points` alanları
| Alan | Davranış |
|---|---|
| `location: message` | Mesajlara (ve `/v1/messages` yolunda system'e) işaret koyar |
| `location: tool_config` | Tool tanımlarına; bir slot ayırır. System işareti tools'u zaten kapsadığı için kullanılmadı |
| `role` | O roldeki tüm mesajları hedefler |
| `index` | Tek mesaj; negatif sondan sayar; `role` ile birlikteyse `index` kazanır |
| `control` | Yazılacak `cache_control`. Verilmezse `{"type":"ephemeral"}`. **Dokümanda yok, kodda var** |

- İşaret, mesajın son içerik bloğuna konur (`thinking` blokları atlanır).
- En fazla 4 işaret; noktalar config sırasıyla uygulanır, limit dolunca durur.
- Dayanak: kod + test.

### A3. İstemci kendi işaretini gönderirse LiteLLM tamamen geri çekilir
İstekte (mesajlar, system, tools ya da üst düzey) herhangi bir `cache_control` varsa, config'teki injection noktalarının hiçbiri uygulanmaz.
- Dayanak: kod (`_should_stand_down` / `_request_has_cache_control`), test (Claude Code, pi-anthropic, opencode-anthropic ile dört alias'ta da yalnızca aracın işaretleri gitti).
- **Düzeltme:** Araştırmanın başında "LiteLLM üstüne ekler, 4'lük limiti harcar" denmişti; bu yanlıştı.

### A4. TTL (`ttl: "1h"`) Vertex yolunda korunuyor
`control: {type: ephemeral, ttl: "1h"}` istek gövdesine aynen yazılıyor. Vertex `/v1/messages` yolunda yalnızca `scope` alanı siliniyor. `ttl`'i silen `normalize_cache_control_in_anthropic_payload` yalnızca `openai_like` ve Snowflake için çağrılıyor.
- Dayanak: kod + test (üç yolda da gövdede görüldü: `/chat/completions`, `/v1/messages`, `/v1/responses`).
- `litellm_settings.anthropic_prompt_caching_ttl` yalnızca global bayrağa bağlı; Vertex'te etkisiz.

### A5. Global injection diğer sağlayıcılara zarar veriyor
`router_settings.default_litellm_params.cache_control_injection_points` tüm modellere uygulanır.
| Model | Sonuç |
|---|---|
| Vertex Gemini | İstek `cachedContents` adresine gidiyor: açık context cache (ücretli depolama, ücretsiz otomatik cache devre dışı) |
| Gerçek OpenAI | İşaret siliniyor |
| `openai/` + özel `api_base` (on-prem) | İşaret **silinmeden** sunucuya gidiyor |
| `hosted_vllm/`, `ollama_chat/` | İşaret siliniyor |
- Dayanak: test (hepsi), doküman (Gemini uyarısı), kod (`_should_preserve_cache_control_for_endpoint`).
- Sonuç: injection model bazında tanımlanmalı.

### A6. `/v1/responses` yolunda injection çalışıyor
`instructions` alanı system'e dönüşüyor ve `role: system` noktası onu işaretliyor.
- Dayanak: test (elle hazırlanmış istek).
- Ama Codex `instructions` göndermiyor (bkz. B2).

### A7. Gemini protokolü yolunda injection yok
`/v1beta/models/<alias>:streamGenerateContent` üzerinden gelen istek Claude'a yönleniyor ama hiçbir alias'ta işaret eklenmiyor.
- Dayanak: test (agy ile, 1.102.4 ve 1.109.5).
- Kod: injection yalnızca `litellm_logging.py`, `utils.py` ve Bedrock converse dönüşümünde bağlı.

### A8. `drop_params`
- Global `drop_params: true` olmadan pi'nin gönderdiği `store` parametresi Vertex yolunda 400 (`UnsupportedParamsError`) üretiyor.
- `additional_drop_params: ["store"]` (model bazında) yalnızca o parametreyi atıyor; başka desteklenmeyen parametre (`logit_bias` ile denendi) yine 400 dönüyor.
- Dayanak: test.

### A9. `optional_pre_call_checks: ["prompt_caching"]`
Aynı `model_name` altında birden fazla hedef varsa, cache yazan hedefe geri yönlendirir. Eşleştirme router'ın `DualCache`'inde tutulur: Redis verilmezse yalnızca o pod'un belleğinde.
- Alias başına tek hedef olduğunda etkisiz (test).
- Çok pod + çok hedef durumunda Redis gerekir (kod; çalıştırılarak denenmedi).

### A10. `use_in_pass_through`
Yalnızca Vertex kimlik bilgisini pass-through ucu için kaydeder; normal yönlendirmeyi etkilemez. Pass-through kodunda injection'a referans yok.
- Dayanak: test (bayrak açıkken normal yollar aynı), kod.

### A11. 9 pod sorun değil
Prompt cache Vertex tarafında, GCP projesi ve endpoint'e bağlı. Pod'ların hepsi aynı proje + `global` hedefine gittiği sürece aynı cache'i okur.
- Dayanak: çıkarım (Anthropic dokümanı: cache Google Cloud'da organizasyon bazında izole).

## B. Araç tarafı

### B1. Claude Code (2.1.332)
- `/v1/messages` kullanır; her istekte kendi üç işaretini gönderir: iki system bloğu + son mesaj, 5 dakika.
- Alias ayarları uygulanmaz (A3).
- Süre ve cache için kendi ortam değişkenleri var: `ENABLE_PROMPT_CACHING_1H`, `FORCE_PROMPT_CACHING_5M`, `DISABLE_PROMPT_CACHING` (+ model bazlı türevler). Adlar ikili dosyada görüldü; davranışları test edilmedi.
- LiteLLM'den geçerken system blok sayısı 3'ten 2'ye iniyor (doğrudan yakalamada 3, proxy sonrası 2). Nedeni incelenmedi; cache oranını etkilemedi.
- LiteLLM dokümanı "Claude Code işaret göndermez" diyor; bu yanlış ya da eski. Kod yorumu ve test tersini gösteriyor.

### B2. Codex (0.172.0)
- Yalnızca `/v1/responses` konuşur (kodda `WireApi` enum'unda tek seçenek).
- `cache_control` göndermez; yalnızca OpenAI'nin `prompt_cache_key` alanını gönderir.
- **`instructions` alanı göndermiyor.** System prompt `developer` rolündeki iki mesajda (yaklaşık 17K + 2,5K karakter). `role: system` noktası bunlara uymuyor.
- Düzeltme: `role: developer` injection noktası. Onunla system işaretleniyor ve yeni bir oturum ilk isteğinde %98 okuyor.
- `AGENTS.md` kullanıcı mesajı olarak gidiyor (system değil).
- Çalışma klasörü system kısmında değil: farklı klasörlerdeki oturumlar system önekini paylaştı.

### B3. pi (1.7.0)
- `api: "openai-completions"`: işaret göndermez (model ayarında `cacheControlFormat: "anthropic"` yoksa). `store` parametresi gönderir.
- `api: "anthropic-messages"`: kendi üç işaretini gönderir (system, son tool, son mesaj).
- Tüm talimat yolları (`AGENTS.md`, `APPEND_SYSTEM.md`, `--append-system-prompt`, `--system-prompt`) system prompt'a gidiyor.
- `--append-system-prompt` bayrağı verilince `APPEND_SYSTEM.md` isteğe girmedi.

### B4. opencode (2.4.3)
- `@ai-sdk/openai-compatible`: işaret göndermez. Kaynakta otomatik cache politikası yalnızca Anthropic türü protokollerde çalışıyor.
- `@ai-sdk/anthropic`: kendi dört işaretini gönderir (son tool, iki system bloğu, son mesaj).
- Her oturum başında tool'suz küçük bir ek istek atıyor.
- Tüm talimat yolları (`AGENTS.md`, `instructions`, agent `prompt`) system prompt'a gidiyor.

### B5. agy / Antigravity CLI (1.5.20)
- Varsayılan olarak Google oturumu ve Google'ın arka ucu (`cloudcode-pa.googleapis.com`).
- `modelProvider: "gemini"` + `GEMINI_API_KEY` + `GOOGLE_GEMINI_BASE_URL` ile özel uç noktaya bağlanabiliyor; model adı `gemini-api://<ad>` biçiminde.
- Bu yolla LiteLLM'deki Claude alias'larına ulaşıyor, ama cache yok (A7).

## C. Maliyet

- Fiyatlar (Opus 5.5, 1M token, Vertex Global): girdi 4 $, çıktı 20 $, yazma 5 $ (5 dk) / 8 $ (1 saat), okuma 0,20 $. Üç kaynakta aynı.
- Kullanıcının verdiği hacim (325M girdi, 2,9M çıktı) cache'siz 1.358 $. Tahmini tasarruf, cache'ten okuma oranına göre: %90 okuma → ~1.085 $, %70 → ~800 $, %40 → ~365 $. Hiç okunmayan içeriğe yazma yapılırsa 325 $ zarar. Bunlar varsayımsal oranlarla hesaplandı.
- Tek seferlik büyük istekte son mesajı işaretlemek %25 ek maliyet; bu yüzden `-oneshot` yalnızca system'i işaretliyor.
- 5–60 dakika boşluklu oturumda 5 dakikalık cache, cache'siz halden pahalı (her dönüşte 5 $'dan yeniden yazma).

## D. Süreçte düzeltilen yanlışlar

| Önce söylenen | Doğrusu | Nasıl ortaya çıktı |
|---|---|---|
| İstemci işaret gönderirse LiteLLM üstüne ekler | Tamamen geri çekilir | Kod + test |
| `role: system` Codex'in system prompt'unu kapsar | Kapsamaz; Codex `developer` rolü kullanır | Codex'in kendisiyle test |
| `drop_params` gereksiz | pi için bir çözüm şart; dar olanı `additional_drop_params` | pi'nin kendisiyle test |
| Claude Code'u cache'siz alias'a yönlendirmek gerekir | Fark etmez; hangi alias olursa olsun kendi işaretleri gider | Test |
| `control`/`ttl` "kaynakta var, denenmedi" | Gövdede doğrulandı | Test |

Ders: LiteLLM yollarını elle hazırlanmış isteklerle test etmek yeterli olmadı. İki hata (B2, A8) ancak araçların kendisi çalıştırılınca görüldü.
