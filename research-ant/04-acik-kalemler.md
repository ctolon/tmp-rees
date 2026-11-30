# Açık kalemler ve sonraki adımlar

## Doğrulanamayanlar

| # | Kalem | Neden açık | Nasıl kapatılır |
|---|---|---|---|
| 1 | Vertex'in cache'i fiilen yazıp okuması | Testlerde Google'a istek gitmedi | Canlıda her araçla 3–4 tur çalışıp LiteLLM logunda cache okuma token'larına bakmak |
| 2 | Faturaya yansıyan tasarruf | Aynı | Birkaç günlük kullanım sonrası GCP faturası ile LiteLLM harcama raporunu karşılaştırmak |
| 3 | Vertex'in `ttl: "1h"` alanını kabul etmesi | İstek gövdesinde doğrulandı, Vertex'in cevabı görülmedi | `-session` ile bir istek atıp usage'da 1 saatlik yazma (`ephemeral_1h_input_tokens`) görmek |
| 4 | Tool çağrılı uzun döngüler | Sahte Vertex yalnızca düz metin dönüyor | Canlıda uzun bir agent oturumunu izlemek; ya da düzeneğe tool çağrısı üreten sahte cevap eklemek |
| 5 | 5 dk / 1 saat sürelerinin dolması | Simülasyon süre saymıyor | Canlıda 6 ve 61 dakika bekleyip tekrar istek atmak |
| 6 | Codex'te konuşma ortasında ek `developer` mesajları | 4 turluk düz oturumda gözlenmedi | Tool kullanan uzun bir Codex oturumunda system blok sayısını izlemek |
| 7 | Claude Code'un farklı prompt'larla ayrı çalıştırmalar arasında system önekini paylaşması | İşaret yerlerinden çıkarıldı, ölçülmedi | Aynı klasörde iki farklı `claude -p` çalıştırıp ikincinin okuma oranına bakmak |
| 8 | Claude Code ortam değişkenleri (`ENABLE_PROMPT_CACHING_1H` vb.) | Adlar ikili dosyada görüldü, davranış denenmedi | Değişkeni açıp yakalanan istekte `ttl` alanına bakmak |
| 9 | `--exclude-dynamic-system-prompt-sections` (Claude Code) | Yardım çıktısında görüldü, denenmedi | Farklı klasörlerden çalıştırıp system önekini karşılaştırmak |
| 10 | Bölgesel endpoint fiyatları | Google sayfasında yalnızca Global sekmesi okundu | Sayfadaki bölge sekmeleri |
| 11 | Çok pod + çok hedefte `prompt_caching` yönlendirmesi | Kod okundu, çalıştırılmadı | Yalnızca aynı `model_name` altına ikinci proje/bölge eklenirse gerekli |
| 12 | 1.109.5'te global bayrağın Vertex'i kapsayıp kapsamadığı | `main` kodunda `vertex_ai` listede; denenmedi | Bayrağı açıp injection noktasız bir Vertex Claude alias'ı çağırmak |
| 13 | LiteLLM'in Claude Code isteğinde system blok sayısını 3'ten 2'ye indirmesi | Gözlendi, nedeni incelenmedi | Hangi bloğun atıldığını ham ve proxy sonrası gövdeyi karşılaştırarak bulmak |

1, 2 ve 3 tek bir canlı denemeyle birlikte kapanır ve fiyatlandırma açısından en önemlileridir.

## Bilinen riskler

- **Araç sürümleri.** Davranışlar belirli sürümlerde ölçüldü. Codex'in `developer` rolüne geçmesi gibi bir değişiklik cache'i sessizce kapatabilir: istekler başarılı döner, yalnızca fatura artar.
- **Sessiz bozulma.** Cache hatası hata mesajı üretmez. Tek gösterge LiteLLM loglarındaki cache okuma oranıdır.
- **Yanlış alias seçimi.** Codex/pi/opencode'un son eksiz adla kullanılması %0 cache demek; tek seferlik işte `-chat`, kısa işte `-session` zarar ettirir.
- **agy.** Claude ile kullanımı her zaman tam fiyat.
- **`additional_drop_params` listesi.** Bir araç ileride Vertex'in desteklemediği yeni bir parametre gönderirse 400 alınır; liste elle güncellenmelidir. Bu bilinçli bir tercih: sessiz yanlış davranış yerine görünür hata.
- **On-prem modeller.** `openai/` + özel `api_base` ile tanımlı bir modele yanlışlıkla injection eklenirse işaret sunucuya ulaşır.

## Önerilen sonraki adımlar

1. Config'i bir ön ortamda devreye alıp her araçla birer oturum çalıştırmak; LiteLLM logunda cache okuma/yazma token'larını doğrulamak (kalem 1 ve 3).
2. LiteLLM'de araç ya da anahtar bazında cache okuma oranını izleyen bir pano ya da uyarı kurmak; oran bir araçta sıfıra yaklaşırsa testleri tekrarlamak.
3. Ekibe `litellm works/duyuru.md` ile duyuru yapmak.
4. Bir hafta sonra GCP faturasını cache'siz dönemle karşılaştırmak (kalem 2).
5. Araçların ya da LiteLLM'in büyük sürüm güncellemelerinde `rig/` ile testleri yeniden çalıştırmak.
6. İhtiyaç olursa: Sonnet ve Haiku için aynı alias desenini eklemek (minimum cache uzunlukları modele göre değişir; ayrıca test edilmeli).

## Bu makinede kalan izler

- WSL'de `~/.claude/projects/` altında test oturumlarından kalan boş klasörler: `-tmp-ccprobe`, `-tmp-hprobe-*`. Silinebilir.
- agy, testler sırasında kendi konuşma kayıtlarına (`~/.gemini/antigravity-cli/conversations`) birkaç kısa test konuşması eklemiş olabilir.
- Codex, pi ve opencode ayrı geçici config klasörleriyle çalıştırıldı; gerçek ayarlarına dokunulmadı. opencode kendi veri klasörüne (`~/.local/share/opencode`) test oturumları yazmış olabilir.
- Windows'ta test ortamları geçici bir klasördeydi; oturum kapanınca silinir. Düzeneğin kopyası `rig/` altında.
