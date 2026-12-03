# pi request'lerini LiteLLM Logs'ta oturum bazlı gruplama

Durum: 2 Aralık 2026. Ölçümler LiteLLM 1.112.0 (`ghcr.io/berriai/litellm:main-stable`), pi 1.7.0,
Claude Code 2.1.332, Codex 0.172.0 ve opencode 2.4.3 ile, WSL'de podman üzerinde yapıldı.
Sağlayıcı tarafı sahte bir upstream'di; gerçek sağlayıcıya istek atılmadı.

## Sorun ve kök neden

LiteLLM, bir request'te oturum kimliği bulamazsa ona rastgele bir session id verir; Logs ekranında her
request ayrı bir session olur. Pi, LiteLLM gibi özel bir `baseUrl` için varsayılan ayarında LiteLLM'in
tanıdığı bir oturum kimliği göndermez:

- Chat completions ve Anthropic API'lerinde hiçbir oturum header'ı göndermez.
- Responses API'de `session-id` gönderir, ama LiteLLM bu header'ı yalnızca Codex user-agent'ından kabul eder.

Claude Code, Codex ve opencode gruplanır, çünkü LiteLLM onların gönderdiği alanları tanır.

## LiteLLM oturum kimliğini nereden okur (1.112.0)

Öncelik sırasıyla:

1. `x-litellm-trace-id`, `x-litellm-session-id` header'ları
2. Herhangi bir `x-<isim>-session-id` header'ı (ör. `x-claude-code-session-id`)
3. Codex user-agent'ı varsa `session-id`, `session_id`, `thread-id`, `conversation_id`
4. `x-session-id` (opencode ve pi'nin `openrouter` formatı)
5. Anthropic `metadata.user_id` içindeki `_session_<id>` (Claude Code)
6. Body'de `litellm_session_id` ya da `metadata.session_id`

Header değerleri en az 8 karakter olmalı ve yalnızca harf, rakam, `-`, `_` içermelidir.
`x-session-affinity` ve `x-client-request-id` okunmaz.

Sürüm notu: 4. madde LiteLLM 1.99.1'de yoktu ([litellm#40297](https://github.com/BerriAI/litellm/issues/40297)),
1.112.0'da var. Hangi sürümde eklendiğini doğrulamadım.

## Pi compat matrisi (ölçüldü)

Her satır, gerçek pi ile aynı oturumda atılan iki turdur. "Hook'suz" sütunu LiteLLM'in tek başına
grupladığını, "Hook'lu" sütunu `session_hook.py` yüklüyken sonucu gösterir.

| `compat` ayarı | API | Pi'nin gönderdiği header'lar | Hook'suz | Hook'lu |
|---|---|---|---|---|
| (varsayılan) | chat | yok | ayrı | gruplandı |
| (varsayılan) | responses | `session-id`, `x-client-request-id` | ayrı | gruplandı |
| (varsayılan) | anthropic | yok | ayrı | gruplandı |
| `send` | chat | `session_id`, `x-client-request-id`, `x-session-affinity` | ayrı | gruplandı |
| `send` | responses | `session-id`, `x-client-request-id` | ayrı | gruplandı |
| `send` | anthropic | `x-session-affinity` | ayrı | gruplandı |
| `send` + `openai-nosession` | chat | `x-client-request-id`, `x-session-affinity` | ayrı | gruplandı |
| `send` + `openai-nosession` | responses | `x-client-request-id` | ayrı | gruplandı |
| **`send` + `openrouter`** | chat | `x-session-id` | **gruplandı** | gruplandı |
| **`send` + `openrouter`** | responses | `x-session-id` | **gruplandı** | gruplandı |
| **`send` + `openrouter`** | anthropic | `x-session-id` | **gruplandı** | gruplandı |
| yalnız `openrouter` (`send` yok) | chat | yok | ayrı | gruplandı |
| yalnız `openrouter` (`send` yok) | responses | `x-session-id` | gruplandı | gruplandı |
| yalnız `openrouter` (`send` yok) | anthropic | yok | ayrı | gruplandı |

`send` = `sendSessionAffinityHeaders: true`. `send` + `openai` satırları `send` ile aynı sonucu verdi.
Gönderilen değer her durumda iki turda aynıydı (pi'nin oturum kimliği).

Sonuç: hook'suz gruplama için iki anahtar birlikte gerekir. `sessionAffinityFormat` tek başına chat ve
Anthropic API'lerinde hiçbir şey göndermez.

`openrouter` adı yalnızca header biçimini seçer (`x-session-id`); OpenRouter'a bağlanmakla ilgisi yoktur.
Pi kaynağında (`pi-ai/dist/api/*.js`) varsayılan, yalnızca `openrouter.ai` adreslerinde açıktır.

## Çözüm A: pi compat ayarı (istemci tarafı)

`~/.pi/agent/models.json` içinde LiteLLM sağlayıcısına eklenir:

```json
{
  "providers": {
    "litellm": {
      "baseUrl": "https://<proxy>/v1",
      "api": "openai-completions",
      "apiKey": "$LITELLM_API_KEY",
      "compat": {
        "sendSessionAffinityHeaders": true,
        "sessionAffinityFormat": "openrouter"
      },
      "models": [{ "id": "<model>" }]
    }
  }
}
```

LiteLLM'in kendi `lite pi` komutu da pi'ye aynı iki anahtarı yazar
([litellm#47700](https://github.com/BerriAI/litellm/pull/47700)).

- **Artısı:** pi'nin gerçek oturum kimliği kullanılır; compaction ya da aynı ilk mesaj sorun olmaz.
- **Gereksinim:** pi 0.80.7 ve üzeri (`sessionAffinityFormat`'ı ilk tanıyan sürüm) ve `x-session-id`'yi
  tanıyan bir LiteLLM sürümü.
- **Eksisi:** her kullanıcı kendi ayarını değiştirmelidir. Kimlik kullanıcıya göre ayrılmaz; pi'nin
  ürettiği kimlikler benzersiz olduğu için pratikte çakışma beklenmez.
- `pi --session-id` ile elle verilen kimlik 8 karakterden kısaysa LiteLLM onu yok sayar.

## Çözüm B: proxy hook'u (`session_hook.py`)

Kurulum: dosyayı `config.yaml` ile aynı klasöre koy ve şunu ekle:

```yaml
litellm_settings:
  callbacks: session_hook.proxy_handler_instance
```

Karar sırası:

1. Çağrı sohbet tipi değilse (embedding, image ...) hiçbir şey yapmaz.
2. LiteLLM ya da istemci zaten bir session belirlediyse dokunmaz.
3. `previous_response_id` varsa dokunmaz.
4. İstemci `x-session-id`, `session_id` ya da `session-id` gönderdiyse onu kullanır.
5. Göndermediyse system prompt ile ilk user mesajından kimlik türetir.

4 ve 5'te kimlik, kullanıcının `user_id`'si (yoksa key'i) ile birlikte hash'lenir; farklı kullanıcılar
aynı session'a düşmez. Hook üç alana yazar: `litellm_session_id`, proxy metadata'sındaki `session_id`
ve (Langfuse için) `trace_id`. İçindeki bir hata request'i düşürmez, loglanır.

Kararları görmek için proxy'yi `--detailed_debug` ile çalıştırıp `session_hook` ara.

### Doğrulama

Gerçek istemcilerle, her biri aynı oturumda en az iki tur:

| İstemci | Hook kararı | Sonuç |
|---|---|---|
| Claude Code | dokunmadı | kendi kimliğiyle tek session |
| Codex | dokunmadı | kendi kimliğiyle tek session |
| opencode | dokunmadı | kendi kimliğiyle tek session |
| pi (chat, Anthropic) | konuşma başlangıcından atadı | tek session |
| pi (Responses) | pi'nin header'ından atadı | tek session |
| pi + Çözüm A | dokunmadı | pi'nin kendi kimliğiyle tek session |

Sentetik testte (`test.py`, 12 kontrol) ayrıca: aynı oturum üç endpoint, üç sağlayıcı, stream ve
non-stream üzerinden tek session; farklı kullanıcı aynı konuşmayla ayrı session; açık
`litellm_session_id` korunuyor; embedding gruplanmıyor; resim bloğu ve `content: null` hata vermiyor.

### Trade-off'lar

- **Konuşma başlangıcından türetme sezgiseldir** (yalnızca pi chat ve Anthropic, Çözüm A yokken):
  - Compaction ilk mesajı değiştirirse yeni session başlar.
  - Aynı kullanıcı aynı system prompt ve birebir aynı ilk mesajla iki oturum açarsa ikisi birleşir.
  - System prompt oturum ortasında değişirse session bölünür.
- **Sahiplik `user_id`, yoksa key.** Aynı `user_id`'yi paylaşan kişiler yukarıdaki çakışmada birleşebilir.
- **`previous_response_id` zinciri gruplanmaz.** LiteLLM bunu hook olmadan da gruplamadı.
- **Pass-through yolları test edilmedi** (`/anthropic/...` gibi). Hook yalnızca `/v1/chat/completions`,
  `/v1/messages` ve `/v1/responses` üzerinde ölçüldü.

## Hook ve compat ayarı birlikte (ölçüldü)

Hook proxy'de yüklüyken, compat ayarı açık ve kapalı iki pi kurulumu aynı anda çalıştırıldı
(her biri üç API'de üç tur). Hook'un her request için verdiği karar proxy log'undan okundu:

| Pi ayarı | API | Hook kararı | Session id |
|---|---|---|---|
| compat açık | chat, responses, anthropic | `skip: session zaten belli` (9 request'in 9'u) | pi'nin kendi kimliği |
| compat kapalı | chat, anthropic | `set: konuşma başlangıcı` | hook'un türettiği UUID |
| compat kapalı | responses | `set: istemci header'ı` | hook'un türettiği UUID |

İkisi çakışmaz: compat ayarlı kullanıcıda LiteLLM kimliği hook'tan önce atar, hook dokunmadan çıkar.
Aynı proxy'de ayarı yapmış ve yapmamış kullanıcılar birlikte çalışabilir.

Uyarı: bu, `x-session-id`'yi tanıyan bir LiteLLM sürümünde geçerlidir (1.112.0'da ölçüldü). Tanımayan
eski bir sürümde hook devralır ve header'daki kimliği kullanıcıyla birlikte hash'ler; gruplama çalışır ama
session id pi'nin kimliği olmaz. Bu durum ölçülmedi.

## Langfuse (ölçüldü)

LiteLLM'in `langfuse` callback'i (imajdaki Langfuse SDK 4.15.2) sahte bir Langfuse OTLP endpoint'ine
yönlendirildi; gerçek pi ile aynı oturumda üç tur atıldı, üç API üzerinden.

| Yol | Langfuse session | Trace yapısı | Spend log ile aynı session id |
|---|---|---|---|
| Çözüm A (compat) | pi'nin gerçek oturum kimliği | 3 tur = 3 ayrı trace | evet |
| Çözüm B (hook) | hook'un türettiği UUID | 3 tur = 3 ayrı trace | evet |
| Hook, `trace_id` düzeltmesi olmadan | hook'un türettiği UUID | 3 tur = **tek trace** | evet |

- Hook, proxy metadata'sına `trace_id` olarak request'in call id'sini yazar. Bu olmadan Langfuse session
  id'yi trace id olarak kullanıyor ve oturumun tüm request'leri tek trace'e yığılıyordu.
- **Pi tarafındaki oturum kayıtlarıyla eşleştirme yalnızca Çözüm A ile mümkündür:** Langfuse'taki session
  id pi'nin kendi oturum kimliğidir. Hook'un kimliği hash'ten üretilir, pi bunu bilmez.
- Ölçülmeyenler: gerçek bir Langfuse sunucusu ve arayüzü, `langfuse_otel` callback'i.

## Toplulukta durum

- Aynı sorun başka pi türevlerinde de raporlanmış
  ([oh-my-pi#8836](https://github.com/can1357/oh-my-pi/issues/8836)).
- İstemci tarafı eklentiler var: `pi-session-header` (varsayılanı `x-pi-session-id`, LiteLLM'in
  `x-<isim>-session-id` kuralına uyar) ve `pi-litellm` (body'ye `litellm_session_id` ekler,
  `drop_params: true` ister). İkisi de her kullanıcıda kurulum gerektirir; denemedim.
- LiteLLM'e `x-session-affinity` okutma önerisi merge edilmeden kapanmış
  ([litellm#46829](https://github.com/BerriAI/litellm/pull/46829)).
- Proxy tarafında, konuşma içeriğinden kimlik türeten yayımlanmış bir hook'a rastlamadım.

## Kademeli geçiş önerisi

1. **Kendi LiteLLM sürümünle testi koş.** Sürüm 1.112.0'dan eskiyse bazı tanıma kuralları olmayabilir.
2. **Hook'u tek bir instance'ta ya da staging'de aç,** `--detailed_debug` ile kararları izle.
3. **Hook'u tüm proxy'ye yay.** İstemci değişikliği gerekmeden herkes gruplanır.
4. **Pi kullanıcılarını Çözüm A'ya geçir** (elle ya da `lite pi` ile). Ayarı yapan kullanıcıda hook
   kendiliğinden devreden çıkar ve sezgisel sınırlar ortadan kalkar. Geçiş anında açık olan oturum bir
   kez ikiye bölünür, çünkü kimliğin kaynağı değişir.
5. **Log'da `session_hook failed` satırını izle;** LiteLLM yükseltmelerinden sonra testi yeniden koş.

## Testi yeniden çalıştırma

WSL'de, podman ile. `LITELLM_IMAGE` verilmezse `main-stable` kullanılır.

```bash
LITELLM_IMAGE=ghcr.io/berriai/litellm:<sürüm> bash up.sh hook   # ya da: nohook
python3 test.py hook          # sentetik senaryolar, 12 kontrol
bash clients.sh               # gerçek Claude Code, Codex, opencode, pi
python3 compat_test.py hook   # pi compat matrisi
python3 langfuse_test.py hook # Langfuse trace/session yapısı
podman pod rm -f llt          # temizlik
```

| Dosya | İşlevi |
|---|---|
| `session_hook.py` | Proxy'ye konacak hook |
| `config.yaml` | Test proxy ayarı (sahte upstream'e bağlı modeller) |
| `fake_upstream.py` | Sahte OpenAI, Anthropic ve Langfuse; istemci header'larını ve Langfuse span'lerini kaydeder |
| `up.sh` | Postgres, sahte upstream ve proxy'yi podman pod'unda başlatır |
| `test.py`, `clients.sh`, `compat_test.py`, `langfuse_test.py` | Testler |
