# QUANTUM Smart Delivery Planner

**Kuantum Destekli Akıllı Teslimat Planlayıcısı**

QUANTUM; siparişleri, araç kapasitesini, teslimat zaman aralıklarını ve gün içindeki değişiklikleri tek çalışma alanında yöneten bir web uygulamasıdır. Bir işletmenin günlük araç–sipariş–rota planını oluşturur; yeni sipariş, iptal veya gecikme geldiğinde mevcut taahhütleri ve fiziksel paket konumunu koruyarak yeniden planlama yapar.

Başlangıç planı seçime göre **PyVRP** veya doğrudan **QAOA / warm-start QAOA** ile hazırlanır. QAOA ilk planda klasik rota çözümü gerektirmez; araç–durak sırası QUBO’sunu çözer; büyük girdileri ortak süre/atış bütçesi altında alt problemlere ayırabilir ve depoda yeniden yükleme turları oluşturabilir. Yeniden planlamada uygulanabilir rota yamaları üretilir; hangi yamaların birlikte seçileceği **QUBO** olarak modellenir ve **QAOA / warm-start QAOA**, tam sayım, tavlama veya rastgele örnekleme ile çözülür. Sonuçlar bağımsız doğrulamadan geçer ve yönetici yayımlayana kadar taslak olarak kalır.

## Proje yapısı

```text
frontend/                   Next.js, React ve TypeScript arayüzü
backend/
  app/api/                  Giriş, sipariş, filo, plan, olay, deney ve sürücü API'leri
  app/auth/                 Argon2 parola, JWT oturumu, CSRF ve roller
  app/database/             SQLAlchemy modelleri, ilişkiler ve Alembic migrations
  app/optimization/         PyVRP, QUBO, Ising, QAOA ve bağımsız doğrulama
  app/services/             İş kuralları, mesafe matrisi, plan yayımlama
  app/worker.py             PostgreSQL kuyruğunu işleyen ayrı süreç
  app/mailer.py             SMTP e-posta kuyruğu
  scripts/                  Windows kurulum ve başlatma komutları
  sql/                      PostGIS ve veritabanı rol hazırlığı
  tests/                    PostgreSQL, API, rota ve kuantum testleri
docs/                       API sözleşmesi, veri modeli ve uygulama kapsamı
```

Otomatik oluşturulan hesap veya operasyon verisi bulunmaz. İlk işletme yöneticisi kurulum komutuyla oluşturulur; diğer kullanıcılar kaydolup e-postalarını doğrular. Başvuruları yöneticinin önüne düşer; yönetici onayladığında kayıt şifreleriyle giriş yaparlar.


## Kurulum ve çalıştırma

Kurulum tamamlandıktan sonra proje ana klasöründeki **`baslat.bat`** dosyasına
çift tıklayabilirsiniz. Backend API (8000), optimizasyon işçisi ve frontend (3000)
ayrı terminal pencerelerinde başlar. Python 3.10 kullanılır; sanal ortam gerekmez.
PostgreSQL servisi çalışıyor olmalıdır, pgAdmin'in açık olması gerekmez.
Servisler hazır olduğunda http://127.0.0.1:3000/giris adresini açın.
Durdurmak için açılan her terminalde Ctrl+C kullanın. Dosyayı yeniden çalıştırmadan
önce mevcut servisleri durdurun; başlatıcı mevcut süreçleri kapatmaz veya paket kurmaz.

Gerekenler: **Python 3.10**, **PostgreSQL + aynı ana sürümle uyumlu PostGIS**, **Node.js 20.9+** ve npm. PostgreSQL/PostGIS veritabanını önceden oluşturun. Yerel kurulum Docker, Redis veya Celery gerektirmez.

1. pgAdmin'de hedef veritabanında [PostGIS hazırlığını](backend/sql/postgis.sql) çalıştırın. Ayrı migration ve uygulama rolleri için [roles.sql](backend/sql/roles.sql) dosyasını kullanın ve parolaları pgAdmin üzerinden belirleyin.
2. Proje ana klasöründen backend paketlerini kurun:

```powershell
.\backend\scripts\setup.ps1
```

3. Oluşan `backend/.env` dosyasında `DATABASE_URL`, `MIGRATION_DATABASE_URL` ve rastgele en az 32 karakterlik `APP_SECRET` değerlerini doldurun. Veritabanı adı ve portunu kendi kurulumunuza göre yazın. Parolalarda URL'ye özel karakterler varsa URL kodlaması kullanın.
4. Backend klasöründe ilk yöneticiyi oluşturun:

```powershell
cd backend
py -3.10 -m app.cli init-admin
```

Bu komut migration'ları uygular ve girdiğiniz gerçek işletme/yönetici hesabını açar. Sonraki API başlangıçları yalnız uygulanmamış migration'ları çalıştırır; mevcut tabloları yeniden kurmaz.

5. Proje ana klasöründen iki ayrı terminalde API ve işçiyi başlatın:

```powershell
.\backend\scripts\start-api.ps1
```

```powershell
.\backend\scripts\start-worker.ps1
```

6. Frontend bağlantısını ayarlayıp çalıştırın:

```powershell
Copy-Item frontend/.env.example frontend/.env.local
npm ci
npm run dev
```

[Giriş ekranı](http://127.0.0.1:3000/giris), [Swagger](http://127.0.0.1:8000/docs) ve [sağlık kontrolü](http://127.0.0.1:8000/api/v1/health).

Frontend ve API için aynı host adını, örneğin **127.0.0.1** kullanın. Frontend adresi `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1` olmalıdır. Farklı port kullanırsanız backend `CORS_ORIGINS` ve `FRONTEND_URL` ayarlarını da güncelleyin.

E-posta doğrulama, davet ve şifre yenileme için `SMTP_*` ayarlarını doldurun ve üçüncü bir terminalde `.\backend\scripts\start-mailer.ps1` çalıştırın. SMTP ayarlanmamışken e-postalar kuyrukta bekler; gönderilmiş gibi gösterilmez. Ayrıntılı kurulum: [backend/README.md](backend/README.md).

## Teknolojiler

| Bileşen | Teknoloji |
|---|---|
| Web arayüzü | Next.js 16, React 19, TypeScript, CSS |
| Formlar ve harita | Zod, MapLibre GL JS, Papa Parse, Lucide |
| Giriş ekranındaki 3B görsel | React Three Fiber 9, Three.js, OrbitControls; sürükleyerek döndürme, tıklama etkileşimi ve azaltılmış hareket desteği |
| API ve sözleşmeler | FastAPI, Pydantic, OpenAPI |
| Kalıcı veri | PostgreSQL, PostGIS, SQLAlchemy 2, GeoAlchemy 2 |
| Şema sürümleri | Alembic; başlangıçta advisory lock altında migration |
| Kimlik ve yetki | Argon2id, iptal edilebilir JWT/HttpOnly oturumu, CSRF, işletme ve rol denetimi |
| İş kuyruğu | PostgreSQL FOR UPDATE SKIP LOCKED, ayrı Python işçisi |
| Klasik optimizasyon | PyVRP, NumPy, SciPy |
| Kuantum optimizasyon | Qiskit 2, Aer, QAOA ve warm-start QAOA |
| İsteğe bağlı cihaz | IBM Runtime SamplerV2 adaptörü |
| Kontroller | pytest, gerçek PostgreSQL/PostGIS, Ruff, ESLint, TypeScript, Node test runner, Playwright |

Backend'in yeniden kurulabilir sürümleri `backend/requirements.txt` içinde sabitlenmiştir.

## Mimari

```mermaid
flowchart TD
  U["Yönetici · Sürücü"] --> F["Next.js frontend"]
  F --> A["FastAPI · oturum · roller · API sözleşmesi"]
  A --> DB["PostgreSQL / PostGIS"]
  DB --> W["Ayrı Python işçisi"]
  W --> C["İsteğe bağlı klasik ilk plan: PyVRP"]
  W --> I["İlk kuantum planı: araç ve durak kararları"]
  W --> R["Yeniden planlama: uygulanabilir rota yamaları"]
  I --> Q["QUBO → Ising"]
  R --> Q
  C --> V
  Q --> S["QAOA / warm-start / klasik kontroller"]
  S --> V["Bağımsız rota ve sürüm doğrulaması"]
  V --> D["Plan taslağı"]
  D --> P["Yetkili kullanıcı yayımlar"]
  P --> DB
  DB --> E["E-posta işçisi → SMTP"]
```

İki rol bulunur: **yönetici (ADMIN)** ve **sürücü (DRIVER)**. Yönetici sipariş, filo, başlangıç/yeniden planlama, yayımlama, veri kümesi, kuantum deneyi ve kullanıcı yönetiminin tamamını yürütür. Sürücü yalnız kendi aracının rotasını görür ve teslimat/yola çıkış/gecikme bildirir. Deney çalıştırmaları canlı plan oluşturmaz veya yayımlanmaz. Yönetici, Kullanıcılar ve roller ekranında doğrulanmış kayıt başvurularını onaylar veya reddeder. [Rol ve hesap akışları](docs/ROLES_AND_AUTH.md). Güncel kapsam ve geçiş ayrıntıları: [iki rollü proje mimarisi](docs/TWO_ROLE_ARCHITECTURE.md).

## Yeniliklerimiz ve araştırma hedefi

Araştırma odağımız, dinamik araç rotalamada **açık değişiklik bütçesi altında, taahhütleri koruyan kuantum destekli rota onarımıdır**.

- İlk planlamada küçük araç–sipariş problemlerini doğrudan QAOA ile çözüyoruz; klasik başlangıç zorunluluğu yoktur.
- Yeniden planlamada doğrulanmış rota yamalarının birlikte seçimini kuantum modeline veriyoruz.
- Yeni siparişin açıkça ertelenmesini, araç çatışmalarını ve değişiklik bütçesini aynı QUBO'da modelliyoruz.
- Yüklenmiş paketleri başka araca aktarmayı ve kilitli/teslim edilmiş durakların bozulmasını engelliyoruz; yeni yük için depoya dönüş dalgası kullanıyoruz.
- Karşılaştırmalı deneylerde aynı snapshot ve aynı kalıcı aday havuzunu kullanıyoruz. Rastgele örnekleme ve tavlama kontrolleri, tamamlanan aynı tohumlu QAOA çalıştırmasının gerçek örnekleme sayısını referans alıyor.
- Başarıyı yalnız maliyetle ölçmüyoruz: geçerlilik, ertelenen sipariş, değişen atama, örnekleme maliyeti, devre derinliği ve kuyruk dahil süreyi kaydediyoruz.

Bunlar uygulanmış araştırma mekanizmalarıdır; akademik özgünlük ve performans üstünlüğü, literatür karşılaştırması ve çoklu veri kümesi/tohum deneyleriyle değerlendirilmelidir. Bir kuantum hızlanması sonucu iddia edilmez.

## Belgeler ve doğrulama

- [Sipariş, araç, iş geçmişi ve profil güncellemeleri](docs/OPERATIONS_UPDATES.md)
- [Yollar üzerinde rota gösterimi](docs/ROAD_ROUTES.md)
- [API uçları](docs/API.md) ve [OpenAPI JSON](docs/openapi.json)
- [Veritabanı ilişkileri](docs/DATABASE.md) ve [alan sözlüğü](docs/DATABASE_FIELDS.md)
- [Kuantum akışının ayrıntıları](docs/QUANTUM.md)
- [İlk planın doğrudan QAOA ile hesaplanması](docs/INITIAL_QUANTUM.md)
- [Kuantum ve harita güncellemesinin kapsamı](docs/QUANTUM_READYNESS.md)
- [PDF ile uygulama eşleştirmesi](docs/BACKEND_COVERAGE.md)
- [Testleri çalıştırma](backend/README.md#testler)
- [Doğrulama sonuçları ve dış servis sınırları](docs/VALIDATION.md)

```powershell
npm run typecheck
npm run lint
npm test
npm run build
```

Sipariş numaraları **tam 12 rakamdır**; il ve ilçe bağlı listelerden seçilir. Sipariş ve depo konumları **haritadan seçilir**; enlem ve boylam alanlarını elle doldurmak gerekmez. Açık adresi yazın, haritadan bina girişini seçip **Bu konumu kullan** ile onaylayın. Adres değişirse konumu yeniden seçin. Adres araması için backend `.env` dosyasında `GEOAPIFY_API_KEY` gerekir; haritadan elle seçim adres aramasından bağımsızdır. [Harita kurulumu ve kullanım ayrıntıları](docs/MAP_LOCATION_SELECTION.md).

Yerel simülasyon sınırı **16 mantıksal kübit**tir. İlk plan büyük girdileri otomatik alt problemlere ayırır. Büyük operasyonel QAOA yeniden planlamasında mevcut atamaları koruyan ek-tur politikası bulunur; araştırma QUBO’ları 16 kübit sınırı içinde kalır. Hiçbir sipariş sessizce düşürülmez; her bölüm ve toplam kaynak kullanımı kaydedilir. OSRM bulunamazsa PostGIS mesafesine dayalı yaklaşık matris kullanılır ve kaynağı sonuçta belirtilir. IBM cihazı için ayrı paket, hesap ve açık sunucu etkinleştirmesi gerekir.

Tasarım dayanağı: **Quantum_SmartDelivery_Planner_Proje_Dokumani.pdf**, sürüm 2.0, 142 sayfa. Mevcut Next.js frontend'i ve e-posta/şifre akışları korunmuştur. Son kullanıcı kararıyla roller ADMIN ve DRIVER olarak birleştirilmiştir; eski rapordaki rol ayrımları güncel uygulama için geçerli değildir.
