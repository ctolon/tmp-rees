# System prompt rehberi: ortak talimatlar nereye konmalı

`claude-opus-5-5-oneshot` yalnızca **system prompt'u** cache'ler. Ortak talimatlarınız (review kuralları, stil rehberi, çıktı biçimi) system prompt'a girerse her istekte ucuza okunur; kullanıcı mesajına girerse cache'lenmez ve her seferinde tam fiyattan faturalanır.

Sorun şu: her araçta "talimat verme" yolları farklı ve bazıları göründüğü gibi system prompt'a gitmiyor. Aşağıdaki tablolar, her yolun Vertex'e giden istekte fiilen nereye düştüğünü gösterir. Hepsi LiteLLM 1.102.4 üzerinden, benzersiz test ifadeleriyle ölçüldü.

## Özet

| Araç | System prompt'a giden yollar | Kullanıcı mesajına giden yollar |
|---|---|---|
| Claude Code | `--append-system-prompt`, `--append-system-prompt-file`, `--system-prompt` | `CLAUDE.md`, komut satırındaki prompt |
| Codex | `developer_instructions`, `model_instructions_file` | **`AGENTS.md`**, komut satırındaki prompt |
| pi | `AGENTS.md`, `APPEND_SYSTEM.md`, `--append-system-prompt`, `--system-prompt` | Komut satırındaki prompt |
| opencode | `AGENTS.md`, config'teki `instructions`, agent `prompt` alanı | Komut satırındaki prompt |

En önemli iki tuzak:
- **Codex'te `AGENTS.md` system prompt'a gitmez.** Kullanıcı mesajı olarak gider; `-oneshot` ile cache'lenmez.
- **Claude Code'da `CLAUDE.md` system prompt'a gitmez.** Kullanıcı mesajı olarak gider.

## Codex

| Yol | İstekte düştüğü yer | `-oneshot` ile cache'lenir mi |
|---|---|---|
| `developer_instructions` (config ya da `-c`) | System | Evet |
| `model_instructions_file` (config ya da `-c`) | System; Codex'in temel talimatının **yerine geçer** | Evet |
| `AGENTS.md` (proje klasörü) | Kullanıcı mesajı | **Hayır** |
| Komut satırındaki prompt | Kullanıcı mesajı | Hayır |

Toplu iş örneği: ortak kurallar `developer_instructions` ile, değişen içerik prompt'ta.

```bash
codex exec -m claude-opus-5-5-oneshot \
  -c developer_instructions="$(cat review-kurallari.md)" \
  "Şu diff'i incele: $(git diff main...dal-adi)"
```

Kalıcı yapmak için `~/.codex/config.toml`:

```toml
developer_instructions = """
Review kuralları buraya.
"""
```

Notlar:
- `model_instructions_file` Codex'in kendi temel talimatını tamamen değiştirir; tool kullanım davranışı bozulabilir. Eklemek için `developer_instructions` kullanın.
- `AGENTS.md` içeriğiniz büyükse ve toplu iş yapıyorsanız onu `developer_instructions`'a taşıyın.
- Etkileşimli kullanımda (`-chat`) bu ayrım önemsizdir: son mesaj da işaretlendiği için `AGENTS.md` dahil her şey cache'e girer.
- Çalışma klasörü Codex'in system kısmına girmiyor: farklı klasörlerde açılan iki oturumda system prompt'un %98'i cache'ten okundu.

## Claude Code

Claude Code cache'i kendisi yönetir ve model adındaki son ek ona uygulanmaz. Her istekte iki system bloğunu ve son mesajı işaretler. Yani ayrı çalıştırmalar arasında paylaşılan kısım system prompt'tur.

| Yol | İstekte düştüğü yer | Ayrı çalıştırmalar arasında paylaşılır mı |
|---|---|---|
| `--append-system-prompt "metin"` | System | Evet |
| `--append-system-prompt-file dosya` | System | Evet |
| `--system-prompt "metin"` | System; varsayılan system prompt'un **yerine geçer** | Evet |
| `CLAUDE.md` | Kullanıcı mesajı | Hayır (prompt'la birlikte her seferinde yeniden yazılır) |
| Komut satırındaki prompt | Kullanıcı mesajı | Hayır |

Toplu iş örneği:

```bash
claude -p "Şu diff'i incele: $(git diff main...dal-adi)" \
  --model claude-opus-5-5 \
  --append-system-prompt-file review-kurallari.md
```

Notlar:
- Tek bir oturum içinde `CLAUDE.md` de cache'e girer, çünkü Claude Code son mesajı da işaretler. Ayrım yalnızca birbirinden bağımsız çok sayıda çalıştırmada önemlidir.
- "Paylaşılır mı" sütunu, yakalanan isteklerdeki işaret yerlerinden çıkarıldı; farklı prompt'larla ayrı çalıştırmalar arası okuma oranı ayrıca ölçülmedi.
- Claude Code varsayılan olarak system prompt'a çalışma klasörü ve ortam bilgisi koyar; farklı klasörlerden çalıştırılan işler aynı öneki paylaşmayabilir. Yardım çıktısında bunları system prompt'tan çıkaran `--exclude-dynamic-system-prompt-sections` seçeneği var; test edilmedi.

## pi

| Yol | İstekte düştüğü yer | `-oneshot` ile cache'lenir mi |
|---|---|---|
| `AGENTS.md` (proje klasörü) | System | Evet |
| `<agent-dir>/APPEND_SYSTEM.md` ya da `.pi/APPEND_SYSTEM.md` | System | Evet |
| `--append-system-prompt "metin ya da dosya"` | System | Evet |
| `--system-prompt "metin"` ya da `SYSTEM.md` | System; varsayılanın **yerine geçer** | Evet |
| Komut satırındaki prompt | Kullanıcı mesajı | Hayır |

Toplu iş örneği:

```bash
pi -p --provider litellm --model claude-opus-5-5-oneshot --no-session \
  --append-system-prompt review-kurallari.md \
  "Şu diff'i incele: $(git diff main...dal-adi)"
```

Notlar:
- pi'de tüm talimat yolları system prompt'a gider; `AGENTS.md` yeterlidir.
- `--append-system-prompt` bayrağı verildiğinde `APPEND_SYSTEM.md` dosyası isteğe girmedi; bayrak dosyanın yerine geçiyor görünüyor. İkisini birlikte kullanmayın.
- `.pi/` altındaki proje dosyaları için pi "proje güveni" ister; `AGENTS.md` için istemez (pi dokümanı).

## opencode

| Yol | İstekte düştüğü yer | `-oneshot` ile cache'lenir mi |
|---|---|---|
| `AGENTS.md` (proje klasörü) | System | Evet |
| `opencode.json` içinde `"instructions": ["dosya.md"]` | System | Evet |
| `opencode.json` içinde `agent.<ad>.prompt` | System; o agent'ın varsayılan prompt'unun **yerine geçer** | Evet |
| Komut satırındaki prompt | Kullanıcı mesajı | Hayır |

Toplu iş örneği: kuralları `opencode.json` ile ekleyin.

```json
{
  "instructions": ["review-kurallari.md"]
}
```

```bash
opencode run -m litellm/claude-opus-5-5-oneshot "Şu diff'i incele: $(git diff main...dal-adi)"
```

Not: opencode'da da tüm talimat yolları system prompt'a gider; `AGENTS.md` yeterlidir.

## agy

agy ile Claude kullanıldığında hiçbir model adında cache oluşmaz; talimatı nereye koyduğunuz maliyeti değiştirmez.

## Kendi kodunuz

```python
client.chat.completions.create(
    model="claude-opus-5-5-oneshot",
    messages=[
        {"role": "system", "content": ORTAK_KURALLAR},        # cache'lenir
        {"role": "user", "content": f"Şu diff'i incele:\n{diff}"},  # cache'lenmez
    ],
)
```

## Toplu işlerde genel kurallar

- **Ortak içerik en az 512 token olmalı.** Daha kısa system prompt cache'lenmez.
- **System prompt'a değişen değer koymayın.** Tarih, dosya adı, iş numarası kullanıcı mesajına gitsin.
- **İstekler 5 dakikadan sık gelsin.** Daha seyrekse cache düşer; saatte birkaç kez çalışan işler için platform ekibinden `-oneshot`'ın 1 saatlik sürümünü isteyin.
- **Paralel başlatmayın.** Önce bir istek gönderin, ilk yanıt gelmeye başlayınca kalanları gönderin; aksi halde hepsi yazma ücreti öder.
- **Çok turlu işte `-oneshot` kullanmayın.** Konuşma geçmişi cache'lenmez; `-chat` kullanın.
