# LiteLLM üzerinden Claude: prompt cache ve araçlar

Bu klasör, Claude modellerini LiteLLM + Vertex AI üzerinden kullanan ekipler için hazırlandı. Amaç: hangi araçta hangi model adının seçileceğini ve prompt cache'in nasıl çalıştığını netleştirmek.

**Tek cümlelik kural:** Claude Code'da `claude-opus-5-5`, diğer tüm araçlarda `claude-opus-5-5-chat`.

## Dosyalar

| Dosya | İçerik | Kimin için |
|---|---|---|
| [duyuru.md](duyuru.md) | Ekibe duyurulacak özet | Herkes |
| [model-adlari.md](model-adlari.md) | `-chat`, `-session`, `-oneshot` son eklerinin açıklaması, ne zaman hangisi | Herkes |
| [arac-kurulumu.md](arac-kurulumu.md) | Claude Code, Codex, pi, opencode, agy'yi proxy'ye bağlama | Araç kullanıcıları |
| [system-prompt-rehberi.md](system-prompt-rehberi.md) | Ortak talimatları her araçta system prompt'a koyma; toplu iş örnekleri | Toplu iş yazanlar |
| [litellm-config.yaml](litellm-config.yaml) | Proxy config'i (dört alias) | Platform ekibi |
| [durum-tablolari.md](durum-tablolari.md) | Test sonuçları, config gerekçeleri, açık kalemler | Platform ekibi |

## Model adları, kısaca

| Model adı | Ne cache'lenir | Süre |
|---|---|---|
| `claude-opus-5-5` | LiteLLM hiçbir şey eklemez | — |
| `claude-opus-5-5-chat` | System prompt + son mesaj | 5 dk |
| `claude-opus-5-5-session` | System prompt + son mesaj | 1 saat |
| `claude-opus-5-5-oneshot` | Yalnızca system prompt | 5 dk |

## Bilinen sınırlar

- Testlerde Google'a gerçek istek gönderilmedi. Doğrulanan şey Vertex'e giden isteğin içeriğidir; Vertex'in cache'i fiilen yazdığı ve faturaya yansıması canlıda kontrol edilmelidir.
- agy (Antigravity CLI) ile Claude kullanıldığında cache oluşmuyor.
- Araç sürümleri değiştikçe davranış değişebilir. LiteLLM loglarında araç bazında cache okuma oranı sıfıra düşerse testler tekrarlanmalıdır.

Araştırmanın ayrıntıları, test düzeneği ve ham kayıtlar: Masaüstü `research-ant` klasörü.
