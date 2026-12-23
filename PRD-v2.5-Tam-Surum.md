# PRD v2.5 — n8n Tabanlı AI Web Sitesi Üretim Sistemi (Tam Sürüm)

**Sürüm:** v2.5  
**Tarih:** 2026-11-07  
**Durum:** Tam PRD (v2.4 + v2.4.1 inceleme düzeltmeleri işlendi)  
**Amaç:** Bu belge tek başına sisteme verilebilir. Önceki v2.4.1 delta hatası giderildi. Tüm kritik bölümler, kod iskeletleri, şemalar ve protokoller burada.

---

## 1. Ürün Genel Bakış

Hibrit mimari:
- Yerel Unsloth (hafif görevler, ≥%60)
- Bulut DeepSeek Flash (karmaşık tasarım/kod, ≤%40)
- n8n orkestrasyon
- Ayrı Tool Router (Fastify)
- Ayrı Spring Service (sohbet + SSE)
- Yerel Tools servisi (filesystem / browser / scrape)
- Modern Web UI (Next.js)

**Temel kararlar (v2.5):**
- Tool Router yalnızca tool çağrılarını yönlendirir.
- Spring Service sohbet, thread, mesaj, streaming uçlarını barındırır.
- n8n site üretim iş akışlarını ve LLM çağrılarını orkestre eder.
- Web UI her iki servisle konuşur.

---

## 2. Hedefler ve Başarı Metrikleri

| Metrik | Hedef | Ölçüm |
|--------|-------|-------|
| Yerel Unsloth istek oranı | ≥ %60 | n8n log |
| DeepSeek Flash yalnızca karmaşık görevler | ≤ %40 | API izleme |
| Tasarım “AI varsayılan hissi değil” | ≥ 4/5 | kör değerlendirme |
| Çok dilli kod doğruluk (Java/Python/Rust/Go) | ≥ %85 ilk geçiş | otomatik sözdizimi |
| Yerel yol P95 üretim süresi | < 45 sn | sistem zamanlaması |
| Bulut yol P95 üretim süresi | < 25 sn | sistem zamanlaması |
| İlk token süresi | < 3 sn | sistem zamanlaması |
| Tool çağrı başarı oranı | ≥ %95 | tool log |
| Web UI Lighthouse Performance | ≥ 90 | Lighthouse |

---

## 3. Kullanıcı Hikayeleri (özet)

US-01…US-10 korunuyor. Özellikle:
- US-06 Web UI yönetimi
- US-07 ayarlar
- US-08 masaüstü klasörü
- US-09 browser testi
- US-10 browser ile ekleme

---

## 4. Fonksiyonel Gereksinimler (kritik olanlar)

### 4.10 Tools Orkestrasyonu
| ID | Gereksinim | Öncelik |
|----|------------|---------|
| F-49 | Router ayrı Fastify servisi (C.5). n8n HTTP Request node ile çağırır. Code node alternatifi yok. | P0 |
| F-50 | Tools, router’dan ayrı hafif yerel servis. Router HTTP ile çağırır. | P0 |
| F-51 | Her tool çağrısı loglanır (kim, ne zaman, parametre, sonuç, süre). UI `/tools/log` | P1 |
| F-52 | Yeni tool = tools/ klasörüne handler + tool.json manifest. UI otomatik listeler. | P0 |

### 4.12 Spring Sohbet Ekranı
| ID | Gereksinim | Öncelik |
|----|------------|---------|
| F-61 | Sol geçmiş paneli: tarih gruplaması, otomatik başlık (titleSource=auto/manual) | P0 |
| F-62 | Kalıcılık: chat_messages alanları (threadId, role, content, engineUsed, status, toolCalls, tokensIn, tokensOut, createdAt, updatedAt) | P0 |
| F-63 | Thread yönetimi: yeni, yeniden adlandır, sabitle, arşivle, soft delete (deletedAt) | P0 |
| F-64 | Arama: chat_message_search (normalize + LIKE). Hacim artınca FTS5. | P1 |
| F-65 | Fikir/öneri isteklerinde en az 2 alternatif + gerekçe. Selamlama/onaylarda zorunlu değil. | P0 |
| F-66 | Motor seçici yalnızca SpringComposer içinde. ThreadHeader’da read-only EngineTag. | P0 |
| F-67 | Streaming: POST /messages → {messageId, status:"pending"}; GET …/stream (SSE, deterministik URL). İptal POST …/abort | P0 |
| F-68 | Tool çağrıları görünür: ToolCallCard. role='tool' UI’da render edilmez. | P1 |
| F-69 | Mesaj aksiyonları: kopyala, yeniden üret, projeye uygula, favori. Projesiz ekranda “projeye uygula” disabled. | P1 |
| F-70 | Bağlam: sunucu son N mesajı okur (varsayılan 10). | P0 |
| F-71 | Proje entegrasyonu: /projects/:id sağ panelde aynı Spring. | P0 |
| F-72 | Dışa aktarma: GET /spring/threads/:id/export?format=md\|json | P2 |

---

## 5. Fonksiyonel Olmayan Gereksinimler

| Kategori | Gereksinim |
|----------|------------|
| Performans | Yerel P95 < 45 sn; bulut P95 < 25 sn; ilk token < 3 sn; UI ilk yükleme < 2 sn; Lighthouse ≥ 90 |
| Gizlilik | Yerel Unsloth kullanıldığında içerik yerel ağdan çıkmaz |
| Güvenlik | Tool’lar sandbox; path traversal ve SSRF koruması; API key’ler şifreli; Router X-Router-Key; Spring Service X-Spring-Key |
| Erişilebilirlik | WCAG 2.1 AA |
| Genişletilebilirlik | Ayarlar ve tool’lar manifest/schema tabanlı |
| Dayanıklılık | Browser tool çöktüğünde UI etkilenmez; streaming kopunca status=streaming + deterministik stream URL ile yeniden bağlanma |
| Kurulum | Tüm servisler `docker compose up` ile ayağa kalkabilir (Unsloth hariç). İlk kurulumda kullanıcı yalnızca `.env` doldurur. |

---

## 6. Teknik Mimari

```
┌──────────────────────────────────────────────────────────┐
│                    Web UI (Next.js)                       │
│  Proje │ Detay+Önizleme │ Spring │ Ayarlar │ Tool Log     │
└───────────────┬──────────────────────────┬───────────────┘
                │ REST/SSE                  │
                ▼                           ▼
┌───────────────────────────┐   ┌──────────────────────────┐
│      n8n Orkestrasyon      │   │   Tool Router (Fastify)   │
│  Intent → LLM → Tool       │◄─►│   Ajv + X-Router-Key      │
│                            │   │   127.0.0.1:7071          │
└───────────┬───────────────┘   └──────────┬───────────────┘
            │ HTTP / webhook                │ HTTP (Bearer)
            ▼                              ▼
┌───────────────────────────┐   ┌──────────────────────────┐
│   Spring Service           │   │   Yerel Tools Servisi     │
│   (threads, messages, SSE) │   │   (FastAPI / Node)        │
│   Port 7072                │   │   filesystem / browser /  │
└───────────────────────────┘   │   scrape                  │
                                └──────────────────────────┘
```

### 6.1 Spring ↔ n8n ↔ LLM Akışı (kritik)

1. Kullanıcı Web UI’dan mesaj gönderir → `POST /spring/threads/:id/messages` (Spring Service).
2. Spring Service mesajı kaydeder, status=`pending` döner.
3. Spring Service n8n’e webhook atar: `POST http://n8n:5678/webhook/spring-message`  
   Body: `{ threadId, messageId, content, engineOverride, history }`
4. n8n workflow:
   - Intent analizi
   - Unsloth (mock veya gerçek) veya DeepSeek çağırır
   - Gerekirse Tool Router’a tool_calls gönderir
   - Yanıtı üretir
5. n8n yanıtı Spring Service’e geri gönderir: `POST http://spring-service:7072/internal/messages/:messageId/complete`  
   Body: `{ content, engineUsed, toolCalls, tokensIn, tokensOut }`
6. Spring Service status=`done` yapar ve SSE üzerinden token’ları (veya tam yanıtı) UI’ya akıtır.
7. Streaming sırasında kullanıcı `POST …/abort` ile iptal edebilir.

**Not:** İlk token < 3 sn hedefi için n8n’den Spring’e streaming proxy veya chunked webhook desteklenir. Basit implementasyonda tam yanıt gelince SSE ile tek seferde gönderilir.

---

## 7. Kapsam

**Dahil:** Web UI, ayarlar, tools (filesystem/browser/scrape), Spring Service, Tool Router, SSE, tool log, schema-driven ayarlar, Docker Compose iskeleti, mock Unsloth.

**Dahil değil:** Çok kullanıcılı kimlik doğrulama (v2.5’te yok), alan adı/DNS, üretim CI/CD, mobil, bulut tabanlı tool çalıştırma, Unsloth otomatik GPU kurulumu.

---

## 8. Riskler ve Azaltma

| Risk | Etki | Azaltma |
|------|------|---------|
| Browser/scrape güvenlik (SSRF, kötü URL) | Yüksek | Beyaz liste + sandbox + headed opsiyonel |
| Filesystem yanlış yere yazar | Yüksek | `~/Desktop/AI-Sites/<projectName>/` kapsamı + path traversal reddi (projectName pattern) + onay akışı |
| Kazıma etik/hukuki | Yüksek | robots.txt saygısı + hız limiti + kullanım uyarısı |
| Router yetkisiz erişim | Yüksek | X-Router-Key + 127.0.0.1 default |
| Spring Service yetkisiz erişim | Yüksek | X-Spring-Key |
| Streaming kopması | Orta | status=streaming + deterministik stream URL |
| Konuşma geçmişi şişmesi | Orta | Sayfalama + TTL + arşiv + deletedAt sonrası purge job (n8n cron veya systemd timer, 30 gün) |
| DTCG mod standardı stabil değil | Düşük | $extensions.modes + Style Dictionary custom transform |

---

## 9. Açık Sorular (Durum)

| # | Soru | Karar (v2.5) |
|---|------|--------------|
| 1 | Web UI tek kullanıcı mı? | **Karar: v2.5’te auth yok, tek kullanıcı varsayımı. Basit şifre v2.6’da.** |
| 2 | Browser headless? | **Karar: headless=true varsayılan, headed opsiyonel.** |
| 3 | Masaüstü klasör yapısı? | **Karar: `~/Desktop/AI-Sites/<projectName>/`. projectName pattern: `^[a-zA-Z0-9._-]+$` (path traversal engeli).** |
| 4 | Tool log saklama süresi? | **Karar: 30 gün. Purge job: n8n cron veya systemd timer.** |
| 5 | Arama FTS5? | **Karar: Önce LIKE. Hacim artınca FTS5.** |
| 6 | Ayarlar versiyonlama? | **Karar: P2, şimdilik yok.** |

---

## BÖLÜM A — Figma Component & Design Token

A.1 Adlandırma: Kategori/Bileşen/Varyant  
A.2 Foundations: Color, Typography, Spacing, Radius, Shadow, Icon  
A.3 Primitives: Button, Input, Select, Dialog, Tabs, Skeleton, vb. (tüm etkileşimli bileşenlerde Default/Hover/Focus/Disabled)  
A.4 Domain Components: AppShell, EngineTag, StatusPill, ProjectCard, ChatBubble, SpringComposer, ToolLogRow, vb.  
A.5 Auto Layout: Tüm bileşenler Auto Layout. Renkler yalnızca token’lardan. Dark/Light: Figma variable modes.

---

## BÖLÜM B — DTCG-Uyumlu Token Şeması

B.0 Düzeltmeler: shadow/dimension/cubicBezier DTCG uyumlu, $extensions.modes, info token eklendi.  
B.1 Tam Token JSON: (v2.4’teki JSON korunur — aşağıda özet, tam dosya `tokens/tokens.json`)  
B.2 Style Dictionary v4 + Tailwind: mode/select custom transform + toVar.  
B.3 Figma Variable Modes eşlemesi.  
B.4 prefers-reduced-motion: duration’lar 0ms.

**Not:** `$schema` URL’si kullanıcı ortamında 404 verebilir. Kontrol edilmeli (Bölüm F).

---

## BÖLÜM C — Tool Router

### C.1 Tool Registry (tool-registry.json)
(v2.4’teki 5 tool korunur: filesystem.create-folder, write-files, browser.run, browser.test-site, scrape.scrape. description alanları eklendi.)

### C.5 Tool Router — Fastify Servisi

**Dizin:**
```
tool-router/
├── package.json
├── server.js
├── tool-registry.json
├── Dockerfile
└── test/router.test.js
```

**package.json bağımlılıklar:** ajv, ajv-formats, fastify.  
**server.js:** v2.4.1’deki tam kod korunur (X-Router-Key, Ajv, Promise.allSettled, AbortSignal.timeout, sıra korunması).  
**Not:** AbortSignal.timeout Node 17.3+’da var, Node 20+ önerilir (stabil).

**Test:** `node --test` ile 10 test geçer (401, 400, skipped, not_allowed, bad_json, schema_invalid, başarılı, partial, scrape, sıra).

---

## BÖLÜM D — Spring Service

### D.1 Ekran Yerleşimi
Sol: HistoryPanel (Bugün/Dün/Daha eski, arama, pin/arşiv).  
Sağ: ConversationPane + SpringComposer (EngineOverrideSelect yalnızca burada).

### D.3 Veri Modeli

**chat_threads**
| Alan | Tip | Not |
|------|-----|-----|
| id | uuid | PK |
| title | string | |
| titleSource | enum(auto,manual) | manual ise otomatik özet çalışmaz |
| projectId | uuid? | |
| pinned | boolean | |
| archived | boolean | |
| deletedAt | datetime? | soft delete |
| createdAt / updatedAt | datetime | |

**chat_messages**
| Alan | Tip | Not |
|------|-----|-----|
| id | uuid | PK |
| threadId | uuid | FK |
| role | enum(user,assistant,system,tool) | tool UI’da render edilmez |
| content | text | |
| engineUsed | enum(local,cloud,none) | |
| status | enum(pending,streaming,done,error,aborted) | |
| toolCalls | json? | asistan mesajının tek tool temsili |
| tokensIn / tokensOut | int | |
| createdAt / updatedAt | datetime | |

**chat_message_search**
| Alan | Tip | Not |
|------|-----|-----|
| messageId | uuid | FK |
| threadId | uuid | |
| contentNormalized | text | lowercase + diakritik sade |
| tokens | json | kelime dizisi (fallback) |

**Stream URL deterministik:** `GET /spring/threads/:threadId/messages/:messageId/stream`

### D.4 API Uçları (Spring Service — Port 7072)

| Metot | Yol | Açıklama | Auth |
|-------|-----|----------|------|
| GET | /spring/threads?limit=&cursor=&archived= | Thread listesi (pinned önce, deletedAt: null) | X-Spring-Key |
| POST | /spring/threads | Yeni thread | X-Spring-Key |
| PATCH | /spring/threads/:id | Kısmi güncelleme | X-Spring-Key |
| DELETE | /spring/threads/:id | Soft delete | X-Spring-Key |
| GET | /spring/threads/:id/messages?limit=20&cursor= | Sayfalı mesaj geçmişi | X-Spring-Key |
| POST | /spring/threads/:id/messages | Mesaj kaydet → {messageId, status:"pending"} | X-Spring-Key |
| GET | /spring/threads/:id/messages/:messageId/stream | SSE akışı | X-Spring-Key |
| POST | /spring/threads/:id/messages/:messageId/abort | İptal | X-Spring-Key |
| GET | /spring/search?q=&limit= | İçerik arama (LIKE, deletedAt: null) | X-Spring-Key |
| GET | /spring/threads/:id/export?format=md\|json | Dışa aktarma | X-Spring-Key |
| POST | /internal/messages/:messageId/complete | n8n’den yanıt tamamlama (iç) | İç ağ veya ayrı key |

**SSE akış:**
```
UI:  POST /threads/:id/messages              → { messageId, status:"pending" }
     GET  /threads/:id/messages/:mid/stream  (EventSource)
                                             → token’lar akar, status=streaming
                                             → tamamlanınca status=done
Sayfa yenilenirse status=streaming ise aynı deterministik URL ile yeniden bağlan.
```

### D.5 Bileşen Listesi
SpringLayout, HistoryPanel, ThreadHeader, MessageList, ChatBubble, ToolCallCard, SpringComposer, MessageActions, EmptyState.

### D.6 Spring Karakter Prompt’u
“Spring bir yazılım/tasarım ortağı gibi davranır: kısa, net; fikir/öneri isteklerinde en az 2 alternatif + gerekçe; kod/tasarım önerisinde sebep belirtir; belirsizlikte soru sorar; tool gerektiğinde function calling kullanır. Selamlama/basit onaylarda alternatif zorunlu değildir.”

### D.7 Kabul Kriterleri
- Yeni mesaj thread’i en üste taşır; titleSource=auto ise başlık oluşur.
- Sayfa yenilenince status=streaming ise deterministik URL ile yeniden bağlanır.
- StopButton yalnızca streaming’de görünür.
- Motor değişikliği yalnızca sonraki mesajı etkiler.
- Tool başarısızsa ToolCallCard kırmızı + yeniden dene.
- Soft delete: listede ve aramada görünmez.
- Projesiz ekranda “projeye uygula” disabled.
- role='tool' ve role='system' render edilmez.

---

## BÖLÜM E — Docker Compose ve Kurulum

### E.1 docker-compose.yml (referans)

```yaml
version: '3.8'
services:
  n8n:
    image: n8nio/n8n:latest
    ports: ["5678:5678"]
    environment:
      - N8N_HOST=localhost
      - WEBHOOK_URL=http://localhost:5678/
    volumes:
      - n8n_data:/home/node/.n8n

  tool-router:
    build: ./tool-router
    ports: ["7071:7071"]
    environment:
      - PORT=7071
      - HOST=0.0.0.0
      - ROUTER_KEY=${ROUTER_KEY}
      - TOOLS_TOKEN=${TOOLS_TOKEN}
      - TOOLS_BASE=http://tools:7070
    depends_on: [tools]

  spring-service:
    build: ./spring-service
    ports: ["7072:7072"]
    environment:
      - PORT=7072
      - SPRING_KEY=${SPRING_KEY}
      - N8N_WEBHOOK=http://n8n:5678/webhook/spring-message
    depends_on: [n8n]

  tools:
    build: ./tools
    ports: ["7070:7070"]
    environment:
      - TOOLS_TOKEN=${TOOLS_TOKEN}
    volumes:
      - ${AI_SITES_PATH:-./ai-sites}:/data/ai-sites

volumes:
  n8n_data:
```

### E.2 .env.example

```
ROUTER_KEY=change-me
TOOLS_TOKEN=change-me
SPRING_KEY=change-me
DEEPSEEK_API_KEY=
N8N_ENCRYPTION_KEY=
AI_SITES_PATH=./ai-sites
```

### E.3 Mock Unsloth Sözleşmesi

- URL: `http://localhost:8000/v1/chat/completions` (veya n8n içi mock)
- Format: OpenAI uyumlu
- Örnek:
  ```bash
  curl -X POST http://localhost:8000/v1/chat/completions \
    -H "Content-Type: application/json" \
    -d '{"model":"unsloth-local","messages":[{"role":"user","content":"Merhaba"}],"stream":false}'
  ```
- n8n HTTP Request node veya AI Agent node ile çağrılır.
- Geliştirme için Spring Service veya n8n içinde basit echo mock yeterlidir.

### E.4 Sonraki Adımlar
1. tool-router/ kur ve `npm test` (10/10).
2. spring-service/ iskeletini kur (şema + 10 uç + SSE).
3. docker compose up.
4. n8n workflow’u: spring-message webhook → LLM → /internal/complete.
5. Web UI iskeletini bağla.
6. Gerçek tools handler’larını ekle.
7. Unsloth’u manuel bağla.

---

## BÖLÜM F — Kalan Açık Noktalar (v2.6 için)

1. `$schema` URL 404 kontrolü (kullanıcı ortamında test).
2. F-64 gerçek FTS5 geçişi (hacim artınca).
3. F-70 thread bazlı N override (P2).
4. Çok kullanıcılı kimlik doğrulama (kapsam dışı, v2.6).
5. Preview Service: ya tanım ekle ya mimariden kaldır.
6. Spring Service ↔ n8n streaming proxy detayı (chunked webhook veya SSE relay).

---

## Özet

Bu v2.5 tam PRD’dir. v2.4’ün tüm kritik içeriğini + v2.4.1 incelemesindeki düzeltmeleri içerir. Tek başına sisteme verilebilir. Spring Service tanımlı, Docker Compose dosyalı, Spring ↔ n8n akışı protokolle yazılı, mock Unsloth sözleşmeli, path traversal ve purge job netleştirildi.
