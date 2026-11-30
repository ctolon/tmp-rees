# Araçları LiteLLM'e bağlama

Aşağıdaki ayarlar testlerde kullanılan ve çalıştığı doğrulanan ayarlardır. `<LITELLM_URL>` yerine proxy adresini (ör. `https://litellm.sirket.internal`), `<LITELLM_KEY>` yerine size verilen anahtarı yazın.

Hangi model adını seçeceğiniz: [model-adlari.md](model-adlari.md).

| Araç | Bağlantı türü | Önerilen model adı |
|---|---|---|
| Claude Code | Anthropic | `claude-opus-5-5` |
| Codex | Responses | `claude-opus-5-5-chat` |
| pi | OpenAI uyumlu | `claude-opus-5-5-chat` |
| opencode | OpenAI uyumlu | `claude-opus-5-5-chat` |
| agy | Gemini protokolü | Claude için önerilmez (cache yok) |

## Claude Code

Ortam değişkenleriyle bağlanır; cache'i kendisi yönetir.

```bash
export ANTHROPIC_BASE_URL=<LITELLM_URL>
export ANTHROPIC_AUTH_TOKEN=<LITELLM_KEY>
claude --model claude-opus-5-5
```

- Her istekte kendi üç cache işaretini gönderir (iki system bloğu + son mesaj, 5 dakika). LiteLLM bunlara dokunmaz.
- `-chat`, `-session`, `-oneshot` adları Claude Code'da bir şey değiştirmez.
- 1 saatlik cache için Claude Code tarafında `ENABLE_PROMPT_CACHING_1H` ortam değişkeni var. Cache'i kapatmak için `DISABLE_PROMPT_CACHING`. Bu iki değişkenin adları programın içinde görüldü, davranışları test edilmedi.

## Codex

`~/.codex/config.toml`:

```toml
model = "claude-opus-5-5-chat"
model_provider = "litellm"

[model_providers.litellm]
name = "LiteLLM"
base_url = "<LITELLM_URL>/v1"
env_key = "LITELLM_KEY"
wire_api = "responses"
```

```bash
export LITELLM_KEY=<LITELLM_KEY>
codex                      # etkileşimli
codex exec "görev"         # tek seferlik
```

- Codex yalnızca Responses API'sini konuşur ve cache işareti göndermez. Cache'i model adı belirler.
- System prompt'unu `developer` rolüyle gönderir; proxy config'i bunu kapsar.
- `claude-opus-5-5` (son eksiz) ile kullanmayın: cache oluşmaz.

## pi

`~/.pi/agent/models.json`:

```json
{
  "providers": {
    "litellm": {
      "baseUrl": "<LITELLM_URL>/v1",
      "api": "openai-completions",
      "apiKey": "$LITELLM_KEY",
      "models": [
        { "id": "claude-opus-5-5-chat" },
        { "id": "claude-opus-5-5-session" },
        { "id": "claude-opus-5-5-oneshot" }
      ]
    }
  }
}
```

```bash
export LITELLM_KEY=<LITELLM_KEY>
pi --provider litellm --model claude-opus-5-5-chat
```

- `"api": "openai-completions"` ile pi cache işareti göndermez; cache'i model adı belirler.
- `"api": "anthropic-messages"` ile de bağlanabilir (bu durumda `baseUrl` sonunda `/v1` olmaz). O zaman pi kendi üç işaretini gönderir ve model adındaki son ek etkisiz kalır.
- pi `store` parametresi gönderir; proxy bunu sessizce atar.
- Anahtarın `$LITELLM_KEY` biçiminde ortam değişkeninden okunması pi dokümanında yazıyor; testlerde anahtar dosyaya doğrudan yazılmıştı.

## opencode

Proje klasöründe ya da genel config'te `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "litellm": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "LiteLLM",
      "options": {
        "baseURL": "<LITELLM_URL>/v1",
        "apiKey": "<LITELLM_KEY>"
      },
      "models": {
        "claude-opus-5-5-chat": {},
        "claude-opus-5-5-session": {},
        "claude-opus-5-5-oneshot": {}
      }
    }
  }
}
```

```bash
opencode run -m litellm/claude-opus-5-5-chat "görev"
```

- `@ai-sdk/openai-compatible` ile opencode cache işareti göndermez; cache'i model adı belirler.
- `"npm": "@ai-sdk/anthropic"` ile bağlanırsa kendi dört işaretini gönderir (tool'lar, iki system bloğu, son mesaj) ve son ek etkisiz kalır.
- Her oturumun başında tool'suz küçük bir ek istek atar; cache'i etkilemez.

## agy (Antigravity CLI)

agy, proxy'ye yalnızca Gemini protokolüyle bağlanabiliyor:

```bash
export GEMINI_API_KEY=<LITELLM_KEY>
export GOOGLE_GEMINI_BASE_URL=<LITELLM_URL>
agy --settings '{"modelProvider":"gemini"}' --model 'gemini-api://claude-opus-5-5-chat'
```

Bağlantı çalışıyor, ama **bu yolda LiteLLM hiçbir model adında cache işareti eklemiyor** (1.102.4 ve 1.109.5'te denendi). agy ile Claude kullanımı her zaman tam fiyattan faturalanır. Claude için yukarıdaki diğer araçlardan birini kullanın.

## Kendi kodunuz ve betikleriniz

Proxy'ye doğrudan istek atıyorsanız (OpenAI ya da Anthropic SDK'sı ile):

- Cache işaretini kendiniz koymayın; uygun model adını seçmeniz yeterli.
- Ortak, değişmeyen içeriği `system` mesajına, isteğe özel içeriği `user` mesajına koyun.
- İstekte kendi `cache_control` alanınız varsa LiteLLM geri çekilir ve yalnızca sizin işaretleriniz geçerli olur.
- Aynı öneki paylaşan çok sayıda isteği paralel gönderecekseniz önce bir tanesini başlatın, ilk token geldikten sonra kalanını gönderin. Aksi halde hepsi yazma ücreti öder, hiçbiri okumaz.

## Cache'in çalıştığını kontrol etme

Bir oturumda birkaç tur çalıştıktan sonra LiteLLM arayüzündeki istek loglarına bakın: ikinci turdan itibaren "cache read" token'ları sıfırdan büyük olmalı. Sıfırsa model adını ve bağlantı türünü yukarıdaki tabloyla karşılaştırın.

## Hata alırsanız

- **400 `UnsupportedParamsError`:** Aracınız Vertex'in desteklemediği bir parametre gönderiyor. Proxy yalnızca `store` parametresini atar; diğerleri için platform ekibine parametrenin adını bildirin.
