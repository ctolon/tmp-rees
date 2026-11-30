# research-ant: LiteLLM + Vertex AI + Claude prompt cache araştırması

Tarih: 30 Kasım 2026.

**Soru:** Claude modellerini LiteLLM proxy üzerinden Vertex AI'dan sunarken prompt cache nasıl ayarlanmalı, ve Claude Code, Codex, pi, opencode, agy gibi araçlarda fiilen çalışıyor mu?

**Kısa cevap:** Çalışıyor, ama kimin işaretlediği araca göre değişiyor. Vertex Claude için LiteLLM'in global bayrağı yetmiyor; model bazında `cache_control_injection_points` gerekiyor. Dört alias'lı bir config hazırlandı ve beş araçla test edildi. Sonuç ekip belgeleri: Masaüstü `litellm works` klasörü.

## En önemli beş bulgu

1. **Claude Code cache'i kendisi yönetir.** İstekte hazır işaret görünce LiteLLM tamamen geri çekilir; alias ayarları ona uygulanmaz.
2. **Codex, pi ve opencode (OpenAI uyumlu) işaret göndermez.** Son eksiz model adıyla %0 cache; `-chat` ile ikinci turdan itibaren %97–99.
3. **Codex system prompt'u `developer` rolüyle gönderir.** `role: system` noktası onu kaçırıyordu; `role: developer` eklendi.
4. **agy ile Claude'da cache yok.** Gemini protokolü yolunda LiteLLM işaret eklemiyor (1.102.4 ve 1.109.5).
5. **Injection global tanımlanmamalı.** Gemini'de ücretli cache nesnesi açıyor, `openai/` + özel `api_base` ile tanımlı on-prem modele işaret sızdırıyor.

## Dosyalar

| Dosya | İçerik |
|---|---|
| [01-bulgular.md](01-bulgular.md) | Tüm bulgular, dayanaklarıyla; süreçte düzeltilen yanlışlar |
| [02-kanit-tablolari.md](02-kanit-tablolari.md) | Sonuç tabloları ve hangi kayda dayandıkları |
| [03-test-duzenegi.md](03-test-duzenegi.md) | Düzeneğin mimarisi, simülasyonun sınırları, yeniden kurma |
| [04-acik-kalemler.md](04-acik-kalemler.md) | Doğrulanamayanlar, riskler, sonraki adımlar |
| [05-kaynaklar.md](05-kaynaklar.md) | Dokümanlar, okunan kaynak dosyaları |
| [rig/](rig/) | Test düzeneği: proxy başlatıcı, config, çalıştırma ve döküm betikleri |
| [logs/](logs/) | Ham istek kayıtları (`.jsonl`) ve okunur dökümler (`.txt`) |

## Neyin doğrulandığı, neyin doğrulanmadığı

Doğrulanan: her aracın, gerçek LiteLLM proxy'si üzerinden Vertex'e **göndereceği isteğin içeriği** (cache işaretlerinin yeri ve süresi), ve bu isteklerin art arda geldiğinde önek olarak eşleşip eşleşmediği.

Doğrulanmayan: Vertex'in bu istekleri fiilen cache'leyip faturaya yansıtması. Testlerde Google'a hiçbir istek gönderilmedi; cache yüzdeleri bir simülasyondan geliyor. Bu, canlıda ilk kullanımda LiteLLM loglarından kontrol edilmelidir (bkz. [04-acik-kalemler.md](04-acik-kalemler.md), kalem 1–3).

## Test edilen sürümler

LiteLLM 1.102.4 ve 1.109.5, Claude Code 2.1.332, Codex 0.172.0, pi 1.7.0, opencode 2.4.3, agy 1.5.20. Model: `vertex_ai/claude-opus-5-5`, `vertex_location: global`.
