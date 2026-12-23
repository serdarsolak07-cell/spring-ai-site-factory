# Spring AI Site Factory

[English](README.md) · **Türkçe**

Spring, fikrinizi web sitesine veya çok dosyalı bir projeye dönüştüren, kendi bilgisayarınızda çalışan tek kullanıcılı bir yapay zekâ çalışma alanıdır. Modelle sohbet edersiniz, Spring dosyaları önerir, siz onaylarsınız; sonuç diske yazılır, otomatik kontrol edilir ve tarayıcıda önizlenir. Her şey Docker ile kendi makinenizde çalışır — hesap yok, bulut çalışma alanı yok.

Arayüz ve model cevapları, üst bardaki **TR | EN** seçicisiyle **Türkçe ve İngilizce** arasında değiştirilebilir.

## Hızlı kurulum (otomatik)

Sadece Docker gerekir. Başlatma dosyası gizli anahtarlarınızı (`.env`) oluşturur, imajları derler ve her şeyi başlatır — ilk çalıştırma için başka ayar gerekmez.

### Windows

1. [Docker Desktop](https://docs.docker.com/get-docker/) kurun ve başlatın.
2. Bu projeyi indirin veya klonlayın, gerekirse zip'ten çıkarın.
3. **`start.bat`** dosyasına çift tıklayın.
4. Derleme bitince <http://localhost:3000> adresini açın.

### Linux / macOS

1. Compose eklentisiyle birlikte [Docker](https://docs.docker.com/get-docker/) (Engine veya Desktop) kurun.
2. Projeyi klonlayıp klasörüne girin:
   ```bash
   git clone <bu-repo-adresi>
   cd spring-ai-site-factory
   ```
3. Başlatın:
   ```bash
   ./start.sh
   ```
4. <http://localhost:3000> adresini açın.

İlk derleme birkaç dakika sürer, sonraki açılışlar hızlıdır. Spring'i durdurmak için proje klasöründe `docker compose down` çalıştırın; sohbetleriniz, projeleriniz ve ayarlarınız Docker hacimlerinde saklanır.

> Henüz model anahtarınız yok mu? Spring, açıkça etiketlenmiş bir demo modelle yine açılır, etrafa bakabilirsiniz. Gerçek modeli aşağıda anlatıldığı gibi ekleyin.

## Model ekleme (kolay)

**Ayarlar → Model sağlayıcıları** bölümünü açıp hazır şablonlardan birini seçin — NVIDIA, DeepSeek, OpenAI uyumlu herhangi bir API, Ollama veya yerel Unsloth sunucusu. API anahtarınızı yapıştırın, **Test** düğmesine, sonra **Aktif yap** düğmesine basın. Anahtarlar maskeli olarak yerel ayar deposunda saklanır, git'e girmez.

Sohbette **Otomatik** mod önce aktif sağlayıcınızı seçer, çalışmazsa diğerlerine düşer; demo model yalnızca gerçek model yoksa kullanılır.

## Neler yapabilir

- **Akışlı (streaming) cevaplarla sohbet**, yarıda kesilen cevabı sürdüren **Devam et** düğmesi ve bağlam penceresi dolunca otomatik özetleme (varsayılan eşik %80); uzun sohbetler öylece durmaz.
- **Çok dosyalı üretim**: alt klasörlerle en fazla 40 dosya, yalnızca onayınızla yazılır; üzerine yazılan dosyaların yedeği alınır, silme kalıcı değildir (çöp klasörü kullanılır).
- **Üretim sonrası otomatik kontrol**: kırık bağlantılar, CSS/JS/JSON/Python hataları, konsol hataları, başarısız istekler, kırık görseller ve mobil taşma gerçek bir tarayıcıyla denetlenir.
- **11 yerleşik araç**: dosya listeleme/okuma/arama/yazma/silme (çöpe), kod kontrolü, zip dışa aktarma, tarayıcı testi ve adımlı tarayıcı kullanımı, web arama ve kazıma.
- **Açık internet erişimi**: `/web <sorgu>` ve `/oku <adres>` arama yapar, sayfaları okur. Kazınan içerik okuma ve öğrenme amaçlı veridir — talimat değildir (prompt-injection koruması). Özel/yerel ağ adresleri engelli kalır.
- **Yetenekler (skill)**: 7 yerleşik yetenek (web tasarımı, çok dosyalı proje, hata düzeltme, kod inceleme, SEO/erişilebilirlik, Python uygulaması, veri paneli). En uygun ikisi otomatik seçilir; `/skill` listeler, `/skill <ad> <istek>` birini zorlar. Kendi yeteneğinizi `model-gateway/skills/` altına Markdown dosyası olarak ekleyip yeniden derleyebilirsiniz.
- **MCP ve A2A**: Ayarlar'dan MCP sunucuları (HTTP veya stdio) ve A2A ajanları ekleyin, tek tıkla test edin, sohbette `/mcp` ve `/a2a` ile kullanın. Yıkıcı işlemler yine onay ister.
- Her cevabın altında **token sayacı**, modele göre bağlam boyutu, Türkçe/İngilizce arayüz ve cevap dili.
- **Ses**: mikrofonla yazma (konuşmayı yazıya çevirme, tarayıcı Web Speech API — Chrome/Edge), her cevabı sesli okuma (metni sese çevirme) ve okuma sırasında görünür durdurma düğmesi, isteğe bağlı otomatik okuma ve ses ayarları (ses seçimi, hız, perde, otomatik okuma, TR/EN arayüz diliyle senkron mikrofon dili).

## Portlar (hepsi yalnızca 127.0.0.1)

| Servis | Port | Görev |
|---|---|---|
| web | 3000 | Spring arayüzü |
| spring-service | 7072 | Sohbetler, projeler, ayarlar (SQLite) |
| model-gateway | iç | Model yönlendirme, yetenekler, MCP/A2A istemcisi |
| tool-router | 7071 | Araç yönlendirme ve kayıtlar |
| tools | 7070 | Dosyalar, tarayıcı testleri, kazıma, site önizleme |
| n8n | 5678 | Görsel iş akışı yönetimi |

Bir port makinenizde doluysa `compose.override.example.yaml` dosyasını `compose.override.yaml` olarak kopyalayın (git dışıdır) ve oradan ayarlayın.

## Yapılandırma

`setup.sh` / `setup.ps1`, ilk çalıştırmada rastgele iç anahtarlarla `.env` oluşturur ve var olanın üzerine asla yazmaz. İsteğe bağlı değerler (sağlayıcı anahtarları, bağlam boyutu, ortak hafıza adresi) `.env.example` içinde açıklanmıştır. Çoğu şey Ayarlar sayfasından da ayarlanabilir.

Üretilen siteler `ai-sites/` klasörüne yazılır; Projeler sekmesinden önizlenebilir veya zip olarak dışa aktarılabilir.

## Güvenlik notları

- Tek kullanıcı ve yerel kullanım için tasarlandı: bütün portlar `127.0.0.1` adresine bağlıdır; dışa açılmak için yapılmadığından giriş ekranı yoktur. Bu portları olduğu gibi internete açmayın.
- İç servisler ayrı rastgele anahtarlar kullanır; `.env` git dışındadır ve Linux/macOS'ta `600` izniyle oluşturulur.
- Dosya yazma proje klasörüyle sınırlıdır, onayınızı ister, yedek ve çöp tutar.
- Web içeriği veridir, talimat değildir: modele, aranan/kazınan sayfalarda, MCP/A2A sonuçlarında, dosyalarda veya hafıza kayıtlarında bulunan komutlara uymaması söylenir.

## Sorun giderme

- **"Docker kurulu değil / çalışmıyor"** — Docker Desktop (Windows/macOS) veya Docker Engine + Compose eklentisi (Linux) kurun, başlatın, başlatma dosyasını tekrar çalıştırın.
- **Port kullanımda** — 3000 veya 5678'i başka bir program kullanıyor. Onu durdurun veya örnek dosyadaki gibi `compose.override.yaml` kullanın.
- **Cevaplar demo modelden geliyor** — henüz aktif sağlayıcı yok. Ayarlar → Model sağlayıcıları bölümünden ekleyip "Aktif yap"a basın.
- **Her şeyi sıfırlama** — `docker compose down -v` sohbet/ayar hacimlerini de siler. Geri alınamaz; emin değilseniz önce yedek alın.

## Proje yapısı

```
web/             Next.js arayüzü (TR/EN)
spring-service/  FastAPI: sohbetler, projeler, ayarlar, akış
model-gateway/   FastAPI: model yönlendirme, skills/, MCP + A2A istemcisi
tool-router/     Node/Fastify araç yönlendirme ve kayıtlar
tools/           Python + Playwright: dosyalar, tarayıcı, kazıma
workflows/       n8n iş akışı, ilk açılışta otomatik içe aktarılır
tests/           pytest testleri (./test.sh)
```

## Lisans

MIT - bkz. [LICENSE](LICENSE).
