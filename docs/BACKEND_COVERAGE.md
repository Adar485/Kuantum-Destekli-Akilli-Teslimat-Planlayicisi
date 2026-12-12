# PDF ile backend uygulamasının eşleştirmesi

Esas alınan belge: **Quantum_SmartDelivery_Planner_Proje_Dokumani.pdf**, sürüm 2.0, 142 sayfa; masaüstündeki Dersler / Dijital Dönüşümün Temelleri klasöründeki PDF. Depodaki daha eski Word tasarımıyla çelişen yerlerde güncel PDF ve sonraki kullanıcı kararları esas alınmıştır.

## Tasarım kararları

| Konu | Uygulama |
|---|---|
| PDF: Windows, Python 3.12, yerel PostgreSQL/PostGIS | Sonraki kullanıcı tercihiyle Python 3.10; uyarlanmış PowerShell komutları, ORM ve Alembic |
| PDF: Redis/Celery yerine DB kuyruğu | app/worker.py, SKIP LOCKED, heartbeat ve kayıp işçi denetimi |
| PDF: mevcut veriyi koruyan kurulum | Advisory lock altında Alembic upgrade; otomatik veri silme yok |
| Sonraki kullanıcı kararı: mevcut frontend korunsun | Next.js/React frontend ve /api/v1 uyumluluk uçları |
| Son kullanıcı kararı: e-posta/şifre ve iki rol | ADMIN tüm operasyon/planlama/araştırma yetkileri; DRIVER kendi araç ve teslimatları; kayıt/davet/doğrulama |
| Kullanıcı kararı: hazır hesaplar kaldırılmış olsun | Uygulama seed verisi yok; ilk yönetici etkileşimli CLI ile |
| PDF: en fazla 16 kübit, p=1..3 | İstek doğrulaması, QUBO üretimi ve kuantum kayıtlarında sınır |

## Veritabanı, PDF s. 75–96

PDF'deki 16 çekirdek tablo SQLAlchemy modelinde bulunur. İşletme, oturum, e-posta ve araştırma izolasyonu için 11 destek tablo eklenmiştir. Tüm alanlar [DATABASE_FIELDS.md](DATABASE_FIELDS.md), ilişkiler ve kısıtlar [DATABASE.md](DATABASE.md) içindedir.

Migration kaynakları: [versions](../backend/app/database/migrations/versions). API başlamadan bekleyen migration'lar uygulanır. PostGIS paketinin Windows kurulumu ve hedef veritabanının oluşturulması operatör adımıdır.

## PDF'deki 39 temel HTTP işlemi

| İşlev grubu | Temel işlemler | Kod |
|---|---|---|
| Oturum: 3 | login, logout, me | app/api/auth.py |
| Kullanıcı: 3 | liste, oluştur, güncelle | app/api/users.py |
| Depo/ayar: 4 | GET/PUT depot ve settings | app/api/resources.py |
| Filo: 4 | liste, oluştur, güncelle, durumlar | app/api/resources.py |
| Sipariş: 5 | liste, oluştur, detay, güncelle, CSV import | app/api/operations.py |
| Plan: 5 | aktif, sürümler, detay, yayımla, reddet | app/api/plans.py |
| Olay: 2 | oluştur, liste | app/api/operations.py |
| Çalıştırma: 6 | oluştur, liste, detay, iptal, yamalar, kuantum kaydı | app/api/runs.py |
| Deney: 3 | oluştur, liste, detay | app/api/experiments.py |
| Sürücü: 3 | rota, teslim edildi, gecikme | app/api/driver.py |
| Sağlık: 1 | health | app/main.py |

Bu 39 işlem dışında güncel frontend'in csrf/session/register/reset/profile/invitation, frontend-state, planning-runs, SSE, veri kümesi ve araştırma uyum uçları vardır. Belgelenen toplam 76 HTTP işlemi [API.md](API.md) içinde otomatik listelenir.

## Kuantum ve rota kısıtları, PDF s. 127–133

| Gereksinim | Uygulama |
|---|---|
| Başlangıç planı: klasik veya doğrudan QAOA | optimization/routing.py; initial_qubo.py; QAOA; kuantum kipinde bütçeli bölümleme, yeniden yükleme ve fiziksel son seçim, bkz. INITIAL_QUANTUM.md |
| Yeni sipariş ve olay çevresinde aday rota yamaları | optimization/patches.py |
| Kapsama, onarım, çatışma ve değişiklik bütçesi QUBO'su | optimization/qubo.py |
| Doğru Ising dönüşümü ve bit sırası | qubo.py, qaoa.py; tam durum doğrulama testleri |
| Standart/warm-start QAOA, ideal/gürültülü Aer | optimization/qaoa.py |
| Exact, tavlama, eşleştirilmiş rastgele örnekleme | optimization/solvers.py |
| Aynı snapshot ve aday havuzuyla kontrollü deney | PatchPool + POST /experiments + worker |
| Gerçek shot, parametre, süre ve geçerlilik kaydı | quantum_executions, optimization_runs.metrics |
| Kilitli durak ve paket/araç mülkiyeti | optimization/validation.py |
| İptal ve kaynak değişikliğini doğru sonlandırma | RunStatus, worker, services/runs.py |
| Kullanıcı onayı olmadan aktif planı değiştirmeme | services/plans.py; sürüm ve revision denetimi |

## Dış kurulum ve açık sınırlar

Gerçek işletme veritabanına bağlanmak için yerel .env değerleri gerekir. SMTP ve IBM hizmetleri ayrı yapılandırılır. Gerçek IBM cihazı ve gerçek e-posta teslimi otomatik testlerde çalıştırılmaz.

İlk QAOA planları 16 kübite uygun alt problemlere ayrılabilir ve çoklu yükleme dalgaları oluşturabilir. Büyük operasyonel yeniden planlama sabit atamalar ve ek depo çıkışları politikasıyla hesaplanabilir; paylaşılan havuzlu araştırma işleri bu politikaya geçirilmez. Toplam süre/shot ve fiziksel kısıtlar devam eder. OSRM yedeği yaklaşık mesafe/süre modelidir. Araç konumu ve kilitli duraklar operasyon bildirimlerine dayanır; canlı GPS/traﬁk entegrasyonu kurulmuş değildir.

Araştırma veri kümelerinden isim/adres alanları kaldırılır ve kimlikler yeniden üretilir; korunmuş konum verisi tam anonimlik garantisi vermez. Sentetik veya paylaşım izni bulunan araştırma girdileri kullanılmalıdır.

Akademik performans ve özgünlük iddiaları henüz büyük deney kampanyasıyla kanıtlanmış sonuçlar değildir. Kod, bu deneyleri aynı aday havuzuyla yapacak mekanizmaları sağlar.

Son kullanıcı kararıyla kendi kaydını yapan kullanıcılar yeniden davet edilmez. E-posta doğrulaması ardından registration_requests üzerinden yönetici onay/red akışı uygulanır; 0005 migration ve /registration-requests uçları bu akışı karşılar.
