# PRD v2.5 — İnceleme, düzeltmeler ve kararlar

İnceleme kaynağı: `PRD-v2.5-Tam-Surum.md` (kullanıcı dosyası; referans kopya paket kökünde).

| # | Belgede belirlenen sorun | Uygulanan çözüm |
|---|---|---|
| 1 | “Tam PRD” deniyor ama `v2.4` kodu, 5 tool manifest'i, token JSON ve Fastify kodu dosyada yok. | Bağımsız çalışan manifestler, token JSON, servis ve testler **yeniden oluşturuldu**; asıl v2.4 dosyalarıymış gibi sunulmuyor. |
| 2 | Next.js, n8n, Spring ve Router arasındaki görsel şema birbiriyle çelişiyor; UI doğrudan n8n mi Spring'e mi gidecek belirsiz. | UI → Next server-side proxy → Spring; Spring → n8n → model gateway → HTTP Tool Router → Spring iç callback. UI yalnızca Next proxy ile kimlik doğrular. |
| 3 | EventSource tarayıcı API'si özel X-Spring-Key başlığı gönderemez. | Next.js server-side SSE relay bu başlığı arka uçta enjekte eder. Anahtarlar asla tarayıcıya gönderilmez. |
| 4 | n8n 2.0 aktif/pasif yerine publish/unpublish sistemine geçti. | Compose girişinde workflow import + publish yapılır (ilk boot). Workflow dosyası ayrıca pakette bulunur. |
| 5 | “Streaming” ile “n8n tam cevabı gönderir” çelişiyor; <3 saniye ilk token ölçülemez. | SSE durum + tamamlama mesajı + bağlantı yenileme uygulandı; gerçek token streaming bilinçli olarak **kapsam dışı** bırakıldı; SLO garanti edilmiyor. |
| 6 | `^[a-zA-Z0-9._-]+$` ifadesi `..` ve `.` değerlerini kabul ediyor; traversal tehlikesi. | Slug regex başlangıçta harf/sayı zorunlu + `.`/`..` yasak + `Path.resolve/is_relative_to`; symlink kaçışları engelleniyor. |
| 7 | Docker içindeki `127.0.0.1` servisler arası erişimi engeller. | Servisler Docker DNS adları ile konuşur. Host portları yalnızca `127.0.0.1` dinler. |
| 8 | Gizlilik / auth: v2.5'te giriş yok ama servis portları tüm ağa açık gösterilmiş. | Tüm yayınlanan portlar localhost. Ayrı server-side credentials; rastgele anahtar oluşturan ilk kurulum betikleri. **İnternete açılmamalı.** |
| 9 | Unsloth otomatik kurulumu kapsam dışı ama oranı ≥%60, DeepSeek ≤%40 hedefi garantili gibi. | `auto/local/cloud` seçici + açık `mock` fallback; oranlar ölçülmeli, garanti değil. DeepSeek “Flash” için kesin model ID verilmediğinden `DEEPSEEK_MODEL=deepseek-chat` yapılandırılabilir varsayımı kullanıldı. |
| 10 | Preview Service adı geçiyor ama tanımlı değil. | Tools içinde `GET /preview/{slug}/index.html` statik önizleme; ayrı localhost portu 7070 + iframe sandbox. |
| 11 | Onay akışı teknik ayrıntısı yok. | Projede mesaj başına **Dosyaları projeye yaz** kullanıcı onayı gerektiriyor; onaysız model cevabı dosyaya uygulanmıyor. |
| 12 | Tool log 30 gün, arama ve purge şeması belirsiz. | Router JSONL 30 günlük silme, SQLite sohbet normalized LIKE, Spring soft-delete 30 gün temizleme planı; API'da pagination. |
| 13 | `Spring` servisinin Java/Spring Boot zorunlu olduğu açıkça yazmıyor. | “Spring” uygulama adı korunarak FastAPI + SQLite kullanıldı. Java Spring Boot gerekecekse bu farklı bir uygulama kararıdır. |
| 14 | Kaynak isteğinde performans ve Lighthouse başarıları veriliyor, ölçüm planı/sistem verisi yok. | Kabul kriterleri test dosyaları olarak verildi; çalışma ortamında Docker/Lighthouse ve canlı model testleri yapılmadan başarı ilan edilmez. |
| 15 | Browser scraping SSRF, robots.txt ve rate limiting belirsiz. | Tarama yalnızca önceden izin verilen HTTPS hostlarında, özel IP'ler engellenerek, redirect kapalı ve robots kontrolüyle yapılır; browser yalnızca yerel proje preview'larını açar. |

**Uygulanan kapsam:** Tek kullanıcılı yerel demo / geliştirme MVP'si. P0 ve kullanışlı P1 uçlar; P2 export dahil. Tam ürün kalite hedeflerinin doğrulanması, gerçek LLM GPU sunucusu, auth, CI/CD ve Figma otomasyonu dahil değil. Token şeması DTCG-benzeri bir örnektir; v2.4 kaynak tokenları yoktur.
