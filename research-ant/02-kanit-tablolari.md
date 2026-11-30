# Kanıt tabloları

Bu dosya `litellm works/durum-tablolari.md` ile aynı tabloları içerir. Her tablonun ham dayanağı `logs/` klasöründedir:

| Tablo | Okunur döküm | Ham kayıt |
|---|---|---|
| 1. Araç × model adı işaretleri | `logs/01-isaretler-5-arac-4-alias.txt` | `logs/final_run.jsonl` |
| 2. Çok turlu oturumlar (1.102.4) | `logs/02-cok-turlu-1.102.4.txt` | `logs/mt_part1.jsonl`, `mt_part2.jsonl`, `mt_part3.jsonl` |
| 2. Çok turlu oturumlar (1.109.5) | `logs/03-cok-turlu-1.109.5.txt` | `logs/mt_v1109.jsonl` |
| 3. System prompt yolları | `logs/04-system-prompt-yollari.txt` | `logs/sysprompt_run.jsonl` |
| 4–5. Config kalemleri, diğer sağlayıcılar | — | Router düzeyi testler (`rig/e2e.py`, `rig/dp.py`); ayrı kayıt saklanmadı |

Dökümlerdeki sütunlar: `sys` system blok sayısı, `tools` tool sayısı, `msgs` mesaj sayısı, `isaret` cache işareti sayısı, `okuma` / `yazma` / `cachesiz` simüle edilen token sayıları (karakter/4).

---


Son güncelleme: 30 Kasım 2026. Tüm satırlar gerçek LiteLLM proxy'si üzerinden, aracın kendisi çalıştırılarak elde edildi. Google'a gerçek istek gitmedi; "cache'ten okunan" sütunları, Vertex'e gidecek istekler üzerinde Anthropic'in cache kurallarını uygulayan bir simülasyondan gelir.

Sürümler: LiteLLM 1.102.4 (ana testler) ve 1.109.5 (tekrar), Claude Code 2.1.332, Codex 0.172.0, pi 1.7.0, opencode 2.4.3, agy 1.5.20.

## 1. Araç × model adı: Vertex'e giden istekteki cache işaretleri

| Araç | Bağlantı | `claude-opus-5-5` | `-chat` | `-session` | `-oneshot` | Önerilen |
|---|---|---|---|---|---|---|
| Claude Code | Anthropic | Kendi 3 işareti (5 dk) | Aynı | Aynı; 1 saat uygulanmaz | Aynı | `claude-opus-5-5` |
| Codex | Responses | Yok | 2 system + son mesaj | Aynısı, 1 saat | 2 system | `-chat` |
| pi | OpenAI uyumlu | Yok | system + son mesaj | Aynısı, 1 saat | system | `-chat` |
| pi | Anthropic | Kendi 3 işareti | Aynı; alias uygulanmaz | Aynı; 1 saat uygulanmaz | Aynı; alias uygulanmaz | `claude-opus-5-5` |
| opencode | OpenAI uyumlu | Yok | system + son mesaj | Aynısı, 1 saat | system | `-chat` |
| opencode | Anthropic | Kendi 4 işareti | Aynı; alias uygulanmaz | Aynı; 1 saat uygulanmaz | Aynı; alias uygulanmaz | `claude-opus-5-5` |
| agy | Gemini protokolü | Yok | Yok | Yok | Yok | Claude için önerilmez |

## 2. Çok turlu oturumlar: cache'ten okunan girdi oranı

| Araç | Bağlantı | Model adı | Tur | 2. turdan itibaren okunan |
|---|---|---|---|---|
| Claude Code | Anthropic | `claude-opus-5-5` | 4 | %99 |
| Claude Code | Anthropic | `-session` | 3 | %99 (5 dk; 1 saat uygulanmadı) |
| Codex | Responses | `-chat` | 4 | %99 |
| Codex | Responses | `-session` | 3 | %99 (1 saat) |
| Codex | Responses | `-oneshot` | 3 | %97–98 (yalnızca system) |
| Codex | Responses | `claude-opus-5-5` | 4 | **%0** |
| pi | OpenAI uyumlu | `-chat` | 4 | %97 |
| pi | OpenAI uyumlu | `claude-opus-5-5` | 3 | **%0** |
| pi | Anthropic | üç ad da | 2–3 | %97 |
| opencode | OpenAI uyumlu | `-chat` | 4 | %99 |
| opencode | OpenAI uyumlu | `claude-opus-5-5` | 3 | **%0** |
| opencode | Anthropic | `-chat`, `-oneshot` | 2–3 | %99 |
| agy | Gemini protokolü | `-chat`, `-session` | 2–3 | **%0** |

Ek: aynı model adıyla açılan ikinci, sıfırdan bir Codex oturumu (farklı klasörde) ilk isteğinde %98 okudu.

LiteLLM 1.109.5 ile tekrar: Claude Code, Codex, pi, opencode aynı sonucu verdi; agy yine %0.

## 3. System prompt yolları: istekte düştüğü yer

| Araç | Yol | Düştüğü yer | `-oneshot` ile cache'lenir mi |
|---|---|---|---|
| Claude Code | `--append-system-prompt`, `--append-system-prompt-file`, `--system-prompt` | System | Alias uygulanmaz; araç system'i kendisi işaretler |
| Claude Code | `CLAUDE.md` | Kullanıcı mesajı | Alias uygulanmaz; oturum içinde cache'e girer |
| Codex | `developer_instructions` | System | Evet |
| Codex | `model_instructions_file` | System (temel talimatın yerine) | Evet |
| Codex | `AGENTS.md` | Kullanıcı mesajı | **Hayır** |
| pi | `AGENTS.md`, `APPEND_SYSTEM.md`, `--append-system-prompt`, `--system-prompt` | System | Evet |
| opencode | `AGENTS.md`, `instructions`, `agent.<ad>.prompt` | System | Evet |
| Hepsi | Komut satırındaki prompt | Kullanıcı mesajı | Hayır |

## 4. Config kalemleri ve gerekçeleri

| Kalem | Değer | Neden | Durum |
|---|---|---|---|
| Model tanımı | `vertex_ai/claude-opus-5-5`, `vertex_location: global` | Tek proje ve tek endpoint; tüm proxy pod'ları aynı cache'i okur | Test edildi |
| `role: system` noktası | `-chat`, `-session`, `-oneshot` | pi ve opencode'un system prompt'u | Test edildi |
| `index: -1` noktası | `-chat`, `-session` | Büyüyen konuşma geçmişi | Test edildi |
| `role: developer` noktası | `-chat`, `-session`, `-oneshot`; listede sonda | Codex system prompt'u bu rolle gönderiyor | Test edildi |
| `control: ttl "1h"` | `-session`'ın üç noktasında | 5–60 dk boşluklu oturumlar | İstek gövdesinde doğrulandı |
| `additional_drop_params: ["store"]` | Dört alias'ta | pi `store` gönderiyor; yoksa 400 | Test edildi |
| Global `drop_params` | Yok | Tüm modellerde parametreleri sessizce silerdi | Kaldırıldı |
| `enable_anthropic_prompt_caching` | Yok | `vertex_ai/` modellerini kapsamıyor | Test edildi |
| `default_litellm_params` ile global injection | Yok | Gemini'de ücretli cache nesnesi açıyor; `openai/` + özel `api_base` on-prem'e işaret sızıyor | Test edildi |
| `optional_pre_call_checks: ["prompt_caching"]` | Yok | Alias başına tek hedef var, etkisiz | Test edildi |
| Redis / response cache | Yok | Prompt cache için gerekmiyor | — |
| `use_in_pass_through` | Yok | Yalnızca pass-through ucu kullanılıyorsa gerekir; cache'i etkilemez | Kod okunarak doğrulandı |

## 5. Global injection'ın diğer sağlayıcılara etkisi (neden model bazında tanımlandı)

| Model türü | Sonuç |
|---|---|
| Vertex Gemini | İstek `cachedContents` adresine gitti: ücretli açık cache nesnesi, ücretsiz otomatik cache devre dışı |
| Gerçek OpenAI | İşaret silindi, zararsız |
| On-prem, `openai/` + özel `api_base` | İşaret silinmeden sunucuya gitti; sunucu reddederse 400 |
| On-prem, `hosted_vllm/` | İşaret silindi, zararsız |
| On-prem, `ollama_chat/` | İşaret silindi, zararsız |

## 6. Fiyatlar (Opus 5.5, 1M token, Vertex Global)

| Kalem | Fiyat | Kaynak |
|---|---|---|
| Girdi | 4,00 $ | Google Partner Models fiyat sayfası, LiteLLM maliyet tablosu, Anthropic dokümanı |
| Çıktı | 20,00 $ | Aynı |
| Cache yazma, 5 dk | 5,00 $ | Aynı |
| Cache yazma, 1 saat | 8,00 $ | Aynı |
| Cache okuma | 0,20 $ | Aynı |
| Minimum cache uzunluğu | 512 token | LiteLLM maliyet tablosu, Anthropic dokümanı |

Bölgesel endpoint fiyatları okunmadı; config `global` kullanıyor.

## 7. Açık kalemler

| Kalem | Durum | Kapatmak için |
|---|---|---|
| Vertex'in cache'i fiilen yazıp okuması | Açık | Canlıda birkaç tur çalışıp LiteLLM logunda cache okuma token'larına bakmak |
| Faturaya yansıyan tasarruf | Açık | Birkaç günlük kullanım sonrası GCP faturası ile LiteLLM harcama raporunu karşılaştırmak |
| Tool çağrılı uzun döngüler | Test edilemedi | Canlıda uzun bir agent oturumunu izlemek |
| 5 dk / 1 saat sürelerinin fiilen dolması | Test edilemedi | Canlıda 6 dakika ve 61 dakika bekleyip tekrar istek atmak |
| Claude Code'da `ENABLE_PROMPT_CACHING_1H` davranışı | Test edilmedi | Değişkeni açıp istekteki `ttl` alanına bakmak |
| Bölgesel endpoint fiyatları | Okunmadı | Google fiyat sayfasındaki bölge sekmeleri |
| agy'de cache | Yok | LiteLLM'in Gemini uç noktasına injection desteği gelirse tekrar denemek |
