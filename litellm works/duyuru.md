# Claude modellerinin harness'larda davranışı: prompt cache

**Özet:** Claude modellerini LiteLLM üzerinden Vertex AI'dan sunuyoruz. Prompt cache, tekrar gönderilen girdinin fiyatını 1M token başına 4 $'dan 0,20 $'a düşürüyor (Opus 5.5). Cache'in çalışıp çalışmadığı kullandığınız araca ve seçtiğiniz model adına bağlı.

**Kural:** Claude Code kullanıyorsanız `claude-opus-5-5`, diğer tüm araçlarda `claude-opus-5-5-chat` seçin.

## Hangi araçta hangi model adı

| Araç | Bağlantı türü | Cache'i kim yönetir | Kullanılacak model adı |
|---|---|---|---|
| Claude Code | Anthropic (`/v1/messages`) | Araç kendisi | `claude-opus-5-5` |
| Codex | Responses (`/v1/responses`) | LiteLLM | `claude-opus-5-5-chat` |
| pi | OpenAI uyumlu | LiteLLM | `claude-opus-5-5-chat` |
| pi | Anthropic | Araç kendisi | `claude-opus-5-5` |
| opencode | OpenAI uyumlu | LiteLLM | `claude-opus-5-5-chat` |
| opencode | Anthropic | Araç kendisi | `claude-opus-5-5` |
| agy (Antigravity CLI) | Gemini protokolü | **Kimse; cache yok** | Claude için önerilmez |

Emin değilseniz `-chat` seçin: cache'i kendi yöneten araçta zararsızdır, yönetmeyende cache'i açar.

## Model adları

| Model adı | Ne cache'lenir | Süre | Ne zaman |
|---|---|---|---|
| `claude-opus-5-5` | LiteLLM hiçbir şey eklemez | — | Claude Code; tekrar etmeyen tekil istekler |
| `claude-opus-5-5-chat` | System prompt + son mesaj | 5 dk | Sohbet ve agent kullanımı; turlar arası 5 dakikadan kısa |
| `claude-opus-5-5-session` | System prompt + son mesaj | 1 saat | 5–60 dakika arayla dönülen oturumlar |
| `claude-opus-5-5-oneshot` | Yalnızca system prompt | 5 dk | Aynı talimatlarla farklı içerik işleyen toplu işler (code review, belge analizi) |

## Bilinmesi gerekenler

- **Claude Code** kendi cache işaretlerini gönderir; LiteLLM bunlara dokunmaz. `-session` ya da `-oneshot` seçmek Claude Code'da bir şey değiştirmez. 1 saatlik cache için Claude Code tarafında `ENABLE_PROMPT_CACHING_1H` ortam değişkeni kullanılır.
- **Codex, pi ve opencode (OpenAI uyumlu)** cache işareti göndermez. `claude-opus-5-5` ile kullanılırsa hiç cache oluşmaz ve her tur tam fiyattan faturalanır.
- **agy** Claude'a yalnızca Gemini protokolüyle ulaşabiliyor. Bu yolda hiçbir model adında cache oluşmuyor; kullanım her zaman tam fiyattan faturalanır.
- **Konuşma içinde model adını değiştirmeyin.** Model adı, thinking ya da effort ayarı değişirse cache baştan yazılır.
- **Yanlış model adı zarar ettirebilir.** Tek seferlik işlerde `-chat` kullanmak, hiç okunmayacak içeriği %25 pahalıya yazdırır. 1–2 istekte biten işlerde `-session` da zarar ettirir.
- **`-oneshot` için ortak talimatlar system prompt'ta olmalı.** Her araçta yolu farklı: Codex'te `AGENTS.md` ve Claude Code'da `CLAUDE.md` system prompt'a gitmez. Ayrıntı: `system-prompt-rehberi.md`.
- **Desteklenmeyen parametreler hata döner.** Proxy yalnızca `store` parametresini sessizce atar. Aracınız Vertex'in desteklemediği başka bir parametre gönderirse 400 alırsınız; bu durumda platform ekibine bildirin.

## Fiyat etkisi (Opus 5.5, 1M token başına)

| Kalem | Fiyat |
|---|---|
| Normal girdi | 4,00 $ |
| Cache yazma (5 dk) | 5,00 $ |
| Cache yazma (1 saat) | 8,00 $ |
| Cache okuma | 0,20 $ |
| Çıktı | 20,00 $ |

Örnek (yaklaşık): 30K token'lık system prompt'la 20 turluk bir agent oturumunun girdi maliyeti cache'siz 4,08 $, `-chat` ile 0,54 $ civarındadır.

## Nasıl doğrulandı

Her araç, gerçek LiteLLM proxy'si (1.102.4 ve 1.109.5) üzerinden bu model adlarıyla 2–4 turluk oturumlarla çalıştırıldı ve Vertex'e gidecek istekler yakalanıp incelendi. Önerilen model adlarıyla ikinci turdan itibaren girdinin %97–99'u cache'ten okunabilir durumdaydı; yanlış model adıyla ve agy'de bu oran %0'dı. Fiyatlar Google'ın Partner Models fiyat sayfasındaki Global değerlerle aynıdır. Test edilen sürümler: Claude Code 2.1.332, Codex 0.172.0, pi 1.7.0, opencode 2.4.3, agy 1.5.20.

Sınırlar: testlerde Google'a gerçek istek gönderilmedi; cache isabeti, Vertex'e giden isteklerin içeriği üzerinden hesaplanan bir simülasyondur, Vertex faturası değildir. Tool çağrılı uzun döngüler denenmedi. Araç sürümleri değişirse davranış da değişebilir; kendi kullanımınızı LiteLLM loglarındaki cache okuma token'larından kontrol edebilirsiniz.

## Belgeler

- `model-adlari.md`: son eklerin ayrıntılı açıklaması
- `arac-kurulumu.md`: her aracı proxy'ye bağlama
- `system-prompt-rehberi.md`: ortak talimatları her araçta system prompt'a koyma
- `durum-tablolari.md`: test sonuçları ve config gerekçeleri
