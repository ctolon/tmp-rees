# Test düzeneği

Amaç: Google'a istek göndermeden, bir aracın LiteLLM üzerinden Vertex'e **tam olarak ne göndereceğini** görmek.

## Mimari

```
araç (WSL)  →  LiteLLM proxy (Windows, :4141)  →  [yakalama]  ✕  Vertex AI
Claude Code      gerçek paket kodu:                 istek kaydedilir,
Codex            uçlar, router, cache hook'u,       sahte Claude cevabı döner
pi, opencode     Vertex dönüştürmesi
agy
```

Değiştirilen yalnızca iki şey var ([rig/launch.py](rig/launch.py)):
1. **Vertex kimlik doğrulaması:** `VertexBase._ensure_access_token(_async)` sahte token döndürür.
2. **Son ağ adımı:** `httpx.AsyncClient.send` / `httpx.Client.send`, hedef `*aiplatform.googleapis.com` ise isteği `upstream.jsonl` dosyasına yazar ve sabit bir Claude cevabı ("ok") döndürür (akışlı ya da akışsız).

Bunların arasındaki her şey (proxy uçları, router, `AnthropicCacheControlHook`, Vertex Anthropic dönüştürmesi) paketin kendi kodudur. `litellm.disable_aiohttp_transport = True` ile son adımın httpx üzerinden gitmesi sağlandı.

## Cache simülasyonu

`launch.py` içindeki `_simulate`, her isteği Anthropic'in belgelenmiş cache kurallarına göre değerlendirir:
- Bloklar şu sırayla dizilir: tools → system → messages.
- Her blok için, baştan o bloğa kadar olan içeriğin özeti (hash) hesaplanır; `cache_control` alanları özetten çıkarılır.
- İşaretli her blok için, o konumdan 20 blok geriye kadar daha önce yazılmış bir özet aranır; bulunursa oraya kadar olan kısım "okundu" sayılır.
- İşaretli konumların özetleri yazılır.
- Token sayısı kabaca karakter/4.

Simülasyonun **yapmadıkları**: süre (5 dk / 1 saat) saymaz; minimum 512 token kuralını uygulamaz; paralel tool çağrılarını tek konum saymaz; gerçek tokenizer kullanmaz; Vertex'in gerçek davranışını garanti etmez. Yüzdeler "bu istekler gerçek API'ye gitseydi önek eşleşir miydi" sorusunun cevabıdır.

`reset.flag` dosyası oluşturulursa bir sonraki istekte simülasyon belleği sıfırlanır.

## İşaret takibi

`_zz`, istek gövdesinde `ZZMARK_*` ifadelerini arar ve her birinin hangi blokta (tools / system[i] / messages role=…) olduğunu ve son işaretten önce mi kaldığını kaydeder. System prompt yollarının testi bununla yapıldı.

## Dosyalar

| Dosya | Ne yapar |
|---|---|
| [rig/launch.py](rig/launch.py) | Proxy'yi başlatır; yakalama, simülasyon, işaret takibi |
| [rig/config.yaml](rig/config.yaml) | Test edilen son config |
| [rig/run.sh](rig/run.sh) | WSL'de bir aracı bir alias ile N tur çalıştırır |
| [rig/show.py](rig/show.py) | `upstream.jsonl` → işaret listesi |
| [rig/show2.py](rig/show2.py) | → istek başına okuma/yazma/cache'siz token |
| [rig/show3.py](rig/show3.py) | → `ZZMARK_*` konumları |
| [rig/e2e.py](rig/e2e.py) | Proxy'siz, Router düzeyinde ilk doğrulama (diğer sağlayıcılar, global bayrak) |
| [rig/dp.py](rig/dp.py) | `drop_params` / `additional_drop_params` karşılaştırması |
| [logs/](logs/) | Ham kayıtlar (`.jsonl`) ve okunur dökümler (`.txt`) |

## Yeniden kurma

Windows tarafı (proxy):

```powershell
python -m venv llv
```

```powershell
.\llv\Scripts\python -m pip install "litellm[proxy]==1.102.4" google-cloud-aiplatform pyyaml
```

```powershell
.\llv\Scripts\python rig\launch.py
```

Proxy `0.0.0.0:4141` üzerinde açılır; anahtar `sk-test-local` (yalnızca bu yerel test için).

WSL tarafı (araçlar): Windows'un WSL'den görünen adresi `ip route | head -1` çıktısındaki adrestir (bu makinede `172.25.80.1`). Araç config'leri:

```toml
# /tmp/hprobe/codex/config.toml
model_provider = "litellm"
[model_providers.litellm]
name = "LiteLLM"
base_url = "http://172.25.80.1:4141/v1"
env_key = "LITELLM_KEY"
wire_api = "responses"
```

```json
// /tmp/hprobe/pi/models.json  (pi-anth için: "api":"anthropic-messages", baseUrl sonunda /v1 yok)
{"providers":{"litellm":{"baseUrl":"http://172.25.80.1:4141/v1","api":"openai-completions","apiKey":"sk-test-local",
 "models":[{"id":"claude-opus-5-5"},{"id":"claude-opus-5-5-chat"},{"id":"claude-opus-5-5-session"},{"id":"claude-opus-5-5-oneshot"}]}}}
```

```json
// /tmp/hprobe/oc/opencode.json  (OPENCODE_CONFIG ile verilir)
{"provider":{
 "litellm":{"npm":"@ai-sdk/openai-compatible","name":"LiteLLM","options":{"baseURL":"http://172.25.80.1:4141/v1","apiKey":"sk-test-local"},"models":{"claude-opus-5-5-chat":{}}},
 "litellm-anth":{"npm":"@ai-sdk/anthropic","name":"LiteLLM Anthropic","options":{"baseURL":"http://172.25.80.1:4141/v1","apiKey":"sk-test-local"},"models":{"claude-opus-5-5-chat":{}}}}}
```

Araç komutları `run.sh` içinde. Kullanıcının gerçek araç ayarlarına dokunmamak için her araç ayrı bir config klasörüyle çalıştırıldı (`CODEX_HOME`, `--agent-dir`, `OPENCODE_CONFIG`); Claude Code ve agy yalnızca ortam değişkenleriyle yönlendirildi.

## Yapılan çalıştırmalar

| Aşama | İçerik | Kayıt |
|---|---|---|
| Router düzeyi | Dört alias × üç yol; diğer sağlayıcılar; global bayrak; `drop_params` | Ayrı kayıt yok; sonuçlar 01-bulgular.md |
| Tek tur, beş araç × dört alias | 20 çalıştırma | `logs/final_run.jsonl`, `01-isaretler-5-arac-4-alias.txt` |
| Çok tur, 1.102.4 | 2–4 tur; araç × alias; pi/opencode Anthropic bağlantısı; ikinci Codex oturumu | `logs/mt_part1..3.jsonl`, `02-cok-turlu-1.102.4.txt` |
| Çok tur, 1.109.5 | Beş araç tekrar | `logs/mt_v1109.jsonl`, `03-cok-turlu-1.109.5.txt` |
| System prompt yolları | Dört araç, 9 senaryo | `logs/sysprompt_run.jsonl`, `04-system-prompt-yollari.txt` |

Not: `final_run.jsonl` global `drop_params: true` ile alındı; sonrasında config `additional_drop_params: ["store"]` olarak daraltıldı ve dört araç üç cache'li alias'ta tekrar çalıştırıldı (12 çalıştırma, hepsi başarılı; ayrı kayıt saklanmadı). Çok turlu kayıtların hepsi dar ayarla alındı.

## Ek doğrudan yakalamalar

- **Claude Code, proxy'siz:** `ANTHROPIC_BASE_URL` yerel bir sahte sunucuya verilerek ham isteği yakalandı (3 system bloğu, işaretler `system[1]`, `system[2]`, son mesaj).
- **Codex, proxy'siz:** ham `/v1/responses` gövdesi yakalandı: `instructions` yok, iki `developer` mesajı, iki `user` mesajı, `prompt_cache_key` var, `cache_control` yok.

## Ortam

- Windows 11, Python venv; WSL2 (NAT ağ modu).
- LiteLLM 1.102.4 ve 1.109.5 (PyPI).
- Kaynak okumaları: `BerriAI/litellm` `v1.102.4` etiketi ve `main`; `openai/codex`, `badlogic/pi-mono`, `sst/opencode` güncel dallar.
