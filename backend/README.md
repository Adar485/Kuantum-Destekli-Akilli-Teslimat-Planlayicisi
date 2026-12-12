# QUANTUM backend

FastAPI API'si, SQLAlchemy ORM modelleri, Alembic migration'ları, PostgreSQL iş kuyruğu, PyVRP/QAOA çözücüleri ve SMTP outbox işçisi bu klasördedir.

## 1. PostgreSQL ve PostGIS

Hedef veritabanı pgAdmin'de oluşturulmuş olmalıdır. Database seçiliyken Query Tool'da `sql/postgis.sql` çalıştırın. PostGIS'in PostgreSQL ana sürümüyle uyumlu kurulmuş olması gerekir.

Önerilen yerel kurulumda iki PostgreSQL rolü kullanılır:

- `quantum_owner`: uygulama tablolarını oluşturur ve migration'ları uygular.
- `quantum_app`: API ve işçi için tablo/sequence erişimi kullanır; superuser değildir.

`sql/roles.sql` dosyasını hedef veritabanında yönetici olarak çalıştırın. pgAdmin > Login/Group Roles üzerinden her iki role parola atayın. Kurulumunuzda CONNECT yetkileri kısıtlıysa bu rollere hedef veritabanında CONNECT verin.

`roles.sql` mevcut veritabanını silmez, veritabanı oluşturmaz ve parola kaydetmez. Migration'lar için public şemasında CREATE yetkisi ve önceden etkinleştirilmiş PostGIS yeterlidir.

## 2. Python ve yapılandırma

Python 3.10 kurun. Proje ana klasöründen:

```powershell
.\backend\scripts\setup.ps1
```

Alternatif olarak backend klasöründe:

```powershell
py -3.10 -m pip install -r requirements.txt
Copy-Item .env.example .env
py -3.10 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Üretilen anahtarı `APP_SECRET` alanına yazın. `DATABASE_URL` uygulama rolünü, `MIGRATION_DATABASE_URL` şema rolünü kullanır. Adreslerde kendi veritabanı adınızı, portunuzu ve URL kodlanmış parolalarınızı kullanın.

```dotenv
APP_ENV=development
APP_SECRET=BURAYA_URETTIGINIZ_UZUN_RASTGELE_ANAHTAR
DATABASE_URL=postgresql+psycopg://quantum_app:URL_KODLANMIS_PAROLA@127.0.0.1:5432/VERITABANI_ADI
MIGRATION_DATABASE_URL=postgresql+psycopg://quantum_owner:URL_KODLANMIS_PAROLA@127.0.0.1:5432/VERITABANI_ADI
AUTO_MIGRATE=true
CORS_ORIGINS=["http://127.0.0.1:3000"]
FRONTEND_URL=http://127.0.0.1:3000
COOKIE_SECURE=false
```

Parolaları ve anahtarları kaynak koduna veya frontend değişkenlerine eklemeyin. `.env` Git tarafından dışlanır. Geliştirme komutları kurulu Python 3.10'yi kullanır; venv zorunluluğu yoktur.

## 3. Şema ve ilk yönetici

```powershell
py -3.10 -m app.cli migrate
py -3.10 -m app.cli init-admin
```

`init-admin` işletme, yönetici, e-posta ve şifreyi terminalden ister. Hazır hesap, depo, araç veya sipariş eklemez. Başlangıç ayarları yeni işletme için oluşturulur.

API başlangıcında `AUTO_MIGRATE=true` ise Alembic, PostgreSQL advisory lock altında en son şemaya geçer. Sıfır veritabanında tabloları ve ilişkileri kurar; tekrar başlatmada verileri korur. Tablo adlarına bakıp kontrolsüzce `create_all/drop_all` çalıştırmaz. Başka bir uygulamaya ait veya migration geçmişi olmayan mevcut tablolar otomatik olarak sahiplenilmez.

Üretimde ayrı migration adımı çalıştırın; `APP_ENV=production`, `AUTO_MIGRATE=false`, `COOKIE_SECURE=true` ve HTTPS kullanın.

## 4. Süreçleri çalıştırma

Proje ana klasöründe ayrı terminaller:

```powershell
.\backend\scripts\start-api.ps1
.\backend\scripts\start-worker.ps1
```

Doğrudan backend klasöründe eşdeğer komutlar:

```powershell
py -3.10 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
py -3.10 -m app.worker
```

İşçi bir seferde bir işi alır. Birden fazla işçi açılırsa `FOR UPDATE SKIP LOCKED` aynı işin iki kez alınmasını engeller. Heartbeat 60 saniye kesilirse iş başarısız işaretlenir; sessizce yeniden yürütülmez.

Frontend için proje kökünde `npm ci`, `npm run dev` çalıştırın. API adresi frontend `.env.local` dosyasında `http://127.0.0.1:8000/api/v1` olmalıdır.

- Swagger: http://127.0.0.1:8000/docs
- Sağlık: http://127.0.0.1:8000/api/v1/health
- Sözleşme: [../docs/openapi.json](../docs/openapi.json)

## 5. Hesap, davet ve e-posta

SMTP henüz kurulmamışsa, veritabanına erişimi olan operatör backend klasöründe
`py -3.10 -m app.cli reset-password` çalıştırabilir. Komut hesap e-postasını ve
yeni şifreyi iki kez ister; şifre terminalde görünmez. Şifre 12-128 karakter
olmalıdır. Eski oturumlar ve kullanılmamış hesap işlem bağlantıları iptal edilir.
Komut hesabı etkinleştirmez ve kullanıcı rollerini değiştirmez.

İlk yönetici CLI ile oluşturulur. Kendi kaydını yapan kullanıcı e-postasını doğrulayınca işletmeye bağlı başvurusu yöneticinin önüne düşer. Yönetici başvuruyu onaylayınca kullanıcı mevcut kayıt şifresiyle giriş yapar; reddedilirse erişim açılmaz. Rol seçimi tek başına yetki vermez. Doğrudan davet ayrı bir yönetici seçeneğidir.

SMTP ayarlarını `.env` içinde doldurun:

```dotenv
SMTP_HOST=SMTP_SUNUCUNUZ
SMTP_PORT=587
SMTP_USER=SMTP_KULLANICINIZ
SMTP_PASSWORD=SMTP_PAROLANIZ
SMTP_FROM=GONDERICI_ADRESINIZ
SMTP_STARTTLS=true
```

Sonra ayrı terminalde `py -3.10 -m app.mailer` veya kökten `.\backend\scripts\start-mailer.ps1` çalıştırın. `--once` bir kuyruk kaydını işler. Başarısız gönderimlerde artan aralıkla en fazla beş deneme yapılır.

Doğrulama ve sıfırlama bağlantıları tek kullanımlıdır; veri tabanında token özeti saklanır. Outbox işçisi imzalı bağlantıyı sunucu anahtarından oluşturur. Parolalar Argon2 ile özetlenir. Şifre yenileme mevcut oturumları iptal eder.

## 6. İş akışı

1. Ayarlardan işletme/depo konumunu girin.
2. Filo ve siparişleri oluşturun; depo ve teslimat noktalarını haritadan seçip onaylayın.
3. İlk plan için klasik veya QAOA kipini seçin. PyVRP depoda tekrar yükleme dalgalarını destekler. QAOA araç ve durak sırasını arar; büyük girdiler ortak bütçe altında alt problemlere ayrılır ve gerektiğinde yeniden yükleme dalgaları oluşturulur; klasik başlangıç planı zorunlu değildir. Ayrıntılar: [İlk kuantum planı](../docs/INITIAL_QUANTUM.md).
4. Doğrulanan taslağı yayımlayın.
5. Gün içindeki yeni sipariş, iptal ve gecikmeler için yeniden planlama başlatın.
6. QUBO adayları seçilir; sonuç bağımsız doğrulanır. Veriler değişmişse sonuç STALE olur.
7. Taslağı yetkili kullanıcı yayımlar; önceki sürüm SUPERSEDED olarak korunur.

İşçi dururken HTTP isteği kuyruğa alınabilir; sonucu üretmek için işçinin çalışması gerekir. Araştırma işleri `dataset_id` / `experiment_id` ile ayrılır ve canlı taslak üretmez.

## 7. Kuantum ve dış servisler

Qiskit/Aer standart kurulumun parçasıdır. İdeal durum vektörü, shot tabanlı ideal simülasyon ve açık depolarizasyon modeliyle gürültülü simülasyon uygulanır. Yerel sınır 16 mantıksal kübit, QAOA derinliği 1–3'tür.

İsteğe bağlı IBM cihaz adaptörü için:

```powershell
py -3.10 -m pip install -r requirements-ibm.txt
```

Sunucuda `ENABLE_QPU=true`, `IBM_QUANTUM_TOKEN`, `IBM_QUANTUM_INSTANCE` ve `IBM_QUANTUM_BACKEND` ayarlanmalıdır. Bunlar olmadan QPU isteği 503 döner. Testler gerçek IBM hesabına iş göndermez. Sağlayıcı kuyruğu süre bütçesine dahildir; süre aşımında bekleyen işin iptali istenir.

OSRM hedefi yönetici ayarından seçilir ve sunucunun `ALLOWED_OSRM_URLS` listesinde bulunmalıdır. Yol matrisi alınamazsa PostGIS `ST_Distance`, yol katsayısı ve ortalama hız kullanılır. Bu yaklaşık bir modeldir; canlı trafik tahmini değildir. Yol geometrisi yalnız OSRM'den gerçekten alınabildiğinde gönderilir.

## Testler

Ayrı, silinebilir bir PostgreSQL/PostGIS test veritabanı hazırlayın. Adı `_test` ile bitmelidir. Testler bu veritabanının uygulama tablolarını temizler; gerçek işletme veritabanını kullanmayın.

```powershell
py -3.10 -m pip install -r requirements-dev.txt
$env:APP_ENV="test"
$env:DATABASE_URL="postgresql+psycopg://TEST_KULLANICI:PAROLA@127.0.0.1:5432/quantum_backend_test"
$env:TEST_DATABASE_URL=$env:DATABASE_URL
py -3.10 -m alembic upgrade head
py -3.10 -m pytest
py -3.10 -m ruff check app tests
```

Testler gerçek PostgreSQL/PostGIS, API/oturum, işletme kapsamı, idempotency, CSV atomikliği, işçi durumu, plan yayımlama, çoklu dalga, yük koruması, QUBO–Ising eşitliği ve gerçek Aer devre yürütmesini kapsar.

API ve tablo sözlüğünü yeniden üretmek için `py -3.10 scripts/export_contracts.py` çalıştırın. Detaylar: [API](../docs/API.md), [veritabanı](../docs/DATABASE.md), [kuantum](../docs/QUANTUM.md).

## Mevcut Python ortamında ortak paket uyumu

Sanal ortam zorunlu değildir. Kullanıcının mevcut TensorFlow 2.19, Gradio 6.1, google-genai 1.64 ve IBM SDK kısıtları için NumPy 2.1.3, Pydantic 2.12.4, Starlette 0.50.0, websockets 15.0.1 ve python-dateutil 2.9.0.post0 sabitlenmiştir. FastAPI 0.124.4 ve HTTPX 0.28.1 ile uygulama sözleşmesi korunur.

Proje ana klasöründe `py -3.10 -m pip install -r backend/requirements.txt` mevcut ortamı bu sürümlerle uzlaştırır. Ardından `py -3.10 -m pip check` ile bilgisayardaki diğer paketlerin kısıtları da kontrol edilebilir. Bu sürüm kümesi çıktıda bildirilen çakışmaları hedefler; kurulu diğer bütün paketler test ortamında bulunmaz.

Mevcut qiskit-ibm-runtime 0.49.0 Pydantic >=2.13 istediğinden Gradio kısıtıyla çakışır. Ortak ortam için isteğe bağlı IBM bağımlılığı 0.48.1 sürümüne sabitlenmiştir; Pydantic 2.12.4 ile import ve bağımlılık denetimi doğrulanmıştır.

## İki rollü yetkilendirme

Yalnız ADMIN ve DRIVER kullanılır. Yönetici operasyon, planlama, yayımlama, kullanıcı ve araştırma/deney işlemlerinin tamamına sahiptir. Sürücü kendi aracının rota ve teslimat işlemleriyle sınırlıdır. Kayıt formunda yönetici seçmek tek başına yönetici erişimi vermez; doğrulama ve işletme onayı gerekir.

Mevcut kurulumda backend klasöründe `py -3.10 -m app.cli migrate` çalıştırılır veya AUTO_MIGRATE açıkken API yeniden başlatılır. `0004_two_roles` eski planlama/araştırma rollerini ADMIN yapar, hesap etkinlik durumlarını korur ve publish_permission alanını kaldırır. Veritabanını yeniden oluşturmayın. Kod güncellemesinden sonra API ve worker süreçlerini yeniden başlatın. Yetkisi değişen hesaplar yeniden giriş yapmalıdır. Ayrıntılar: [rol akışları](../docs/ROLES_AND_AUTH.md).

0005_registration_requests, başvuruları ve onay/red geçmişini saklayan 27. uygulama tablosunu ekler. Doğrulanmış mevcut pasif hesaplar, tek uygun işletme varsa bekleyen başvuruya taşınır; otomatik onaylanmaz.

## Harita ve adres arama

`GEOAPIFY_API_KEY` backend `.env` dosyasında tutulur. Anahtarı frontend’e veya Git’e eklemeyin. Adres arama ve ters adres arama uçları yönetici oturumu gerektirir. Harita seçimi mevcut PostGIS alanlarını kullanır; yeni migration gerekmez. Ayrıntılar: [harita seçimi](../docs/MAP_LOCATION_SELECTION.md).

## Harita yüklenirken QueuePool hatası

Harita ve adres araması kimlik doğrulamasından sonra DB bağlantısını serbest bırakır; Geoapify ağ beklemeleri bağlantı havuzunu işgal etmez. SSE olay akışı da veriyi göndermeden önce okuma oturumunu kapatır. Bu düzeltmeden sonra API yeniden başlatılmalıdır; .env değişikliği veya migration gerekmez. Tek bağlantılı havuzla eşzamanlı harita istekleri test_connection_lifecycle.py içinde doğrulanır.
