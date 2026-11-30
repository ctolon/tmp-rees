# Model adları ve son ekler (suffix)

Dört model adı da aynı modele gider: Vertex AI üzerindeki `claude-opus-5-5`. Aralarındaki tek fark, LiteLLM'in isteğe **prompt cache işaretini** nereye ve hangi süreyle koyduğudur. Yanıt kalitesi, hız ve model davranışı aynıdır; değişen yalnızca faturadır.

## Prompt cache ne işe yarar

Her istekte model, o ana kadarki tüm metni (tool tanımları, system prompt, konuşma geçmişi) baştan okur. Cache ile daha önce gönderilmiş, değişmemiş baş kısım çok daha ucuza okunur.

| Kalem (Opus 5.5, 1M token) | Fiyat |
|---|---|
| Normal girdi | 4,00 $ |
| Cache'e yazma, 5 dakikalık | 5,00 $ |
| Cache'e yazma, 1 saatlik | 8,00 $ |
| Cache'ten okuma | 0,20 $ |
| Çıktı | 20,00 $ |

Üç kural:
- **Önek eşleşmesi:** Cache, metnin başından işaret noktasına kadar olan kısım birebir aynıysa okunur. Baş taraftaki tek karakterlik değişiklik sonrasını geçersiz kılar.
- **Süre:** Her okuma süreyi yeniler. 5 dakikalık cache, istekler 5 dakikadan sık geldiği sürece canlı kalır.
- **Minimum uzunluk:** Opus 5.5'te 512 token'dan kısa bir önek cache'lenmez; hata da vermez.

## Son ekler

| Model adı | LiteLLM neyi işaretler | Süre | Yazma fiyatı |
|---|---|---|---|
| `claude-opus-5-5` | Hiçbir şey | — | — |
| `claude-opus-5-5-chat` | System prompt + son mesaj | 5 dk | 5 $ |
| `claude-opus-5-5-session` | System prompt + son mesaj | 1 saat | 8 $ |
| `claude-opus-5-5-oneshot` | Yalnızca system prompt | 5 dk | 5 $ |

### Son eksiz: `claude-opus-5-5`

LiteLLM hiçbir işaret eklemez.

- **Kullanın:** Claude Code'da (cache'i kendisi yönetir); birbirine benzemeyen tekil, kısa isteklerde.
- **Kullanmayın:** Codex, pi (OpenAI uyumlu), opencode (OpenAI uyumlu) ile. Bu araçlar kendi işaretini göndermez; bu adla hiç cache oluşmaz ve her tur tam fiyattan faturalanır. Testte 3–4 turluk oturumlarda cache'ten okuma %0 çıktı.

### `-chat`

System prompt ve son mesaj 5 dakikalığına işaretlenir. Her istek önceki konuşmanın tamamını cache'ten okur, yalnızca yeni turu yazar.

- **Kullanın:** Etkileşimli sohbet, agent ve tool döngüleri; turlar arası 5 dakikadan kısa.
- **Kullanmayın:** Tek seferlik, tekrar etmeyen büyük isteklerde. Son mesaj da cache'e yazılır ve bir daha okunmaz; o kısım için %25 fazla ödersiniz.
- **Testte:** Codex, pi ve opencode ile 4 turluk oturumlarda ikinci turdan itibaren girdinin %97–99'u cache'ten okunabilir durumdaydı.

### `-session`

`-chat` ile aynı yerler, 1 saatlik süreyle.

- **Kullanın:** Kullanıcının 5–60 dakika arayla döndüğü oturumlar; tek adımı 5 dakikadan uzun süren agent işleri.
- **Kullanmayın:** Sürekli akan trafikte (5 dakikalık cache zaten canlı kalır, 1 saatlik yazma %60 daha pahalı); 1–2 istekte biten işlerde (üçüncü istekten önce kâra geçmez).
- **Neden var:** 5 dakikalık cache bu boşlukta düşer ve her dönüşte tüm bağlam yeniden 5 $'dan yazılır; bu cache'siz halden bile pahalıdır.

### `-oneshot`

Yalnızca system prompt işaretlenir; kullanıcı mesajı işaretlenmez.

- **Kullanın:** Aynı talimatlarla her seferinde farklı içerik işleyen işler: toplu code review, belge analizi, RAG.
- **Koşul:** Ortak talimatlar **system prompt'ta** olmalı. Araç bazında nasıl yapılacağı: [system-prompt-rehberi.md](system-prompt-rehberi.md).
- **Kullanmayın:** Çok turlu sohbette. Konuşma geçmişi cache'lenmez, yalnızca system kısmı okunur.
- **Kazanç:** System prompt'un toplam girdi içindeki payı kadar. 20K ortak talimat + 80K benzersiz içerikte yaklaşık %19.

## Hangisini seçmeli

| Durum | Model adı |
|---|---|
| Claude Code kullanıyorum | `claude-opus-5-5` |
| Codex, pi ya da opencode ile çalışıyorum | `claude-opus-5-5-chat` |
| Emin değilim | `claude-opus-5-5-chat` |
| Oturuma 5–60 dakika arayla dönüyorum | `claude-opus-5-5-session` |
| Aynı talimatla yüzlerce dosya/diff işliyorum | `claude-opus-5-5-oneshot` |
| Tek, tekrar etmeyecek bir soru soruyorum | `claude-opus-5-5` |

## Önemli notlar

- **Kendi işaretini gönderen araçlarda son ek etkisizdir.** İstekte araçtan gelen bir cache işareti varsa LiteLLM tamamen geri çekilir. Claude Code'da `-session` seçmek 1 saatlik cache vermez.
- **Konuşma içinde model adını değiştirmeyin.** Dört ad aynı cache havuzunu paylaşır, ama işaret yerleri ve süreler farklı olduğu için geçişte cache'in bir kısmı yeniden yazılır.
- **Thinking ve effort ayarını oturum içinde sabit tutun.** Değişirse konuşma cache'i baştan yazılır.
- **System prompt'a değişken içerik koymayın.** Tarih, saat, kullanıcı adı, rastgele kimlik gibi değerler her istekte öneki bozar.
- **Cache, proxy anahtarına göre değil GCP projesine göre paylaşılır.** Aynı projeyi kullanan herkes aynı öneki okuyabilir; bu bir maliyet avantajıdır.
- **agy (Antigravity CLI)** ile Claude kullanıldığında hiçbir model adında cache oluşmaz.
