# İki rollü güncel proje mimarisi

Güncelleme: 10 Aralık 2026. Bu belge, önceki rapordaki dört rol ayrımının yerine geçer. Ayrıntılı veri modeli, API ve kuantum algoritması belgeleri bu karara göre güncellenmiştir.

## Uygulamanın amacı

QUANTUM Smart Delivery Planner; siparişleri araçlara dağıtan, kapasite ve teslimat saatlerini dikkate alarak rota hazırlayan, yeni sipariş/iptal/gecikme sonrasında mevcut planı güncelleyen bir web uygulamasıdır. Yönetici tüm operasyonu ve araştırma deneylerini yönetir. Sürücü kendisine atanmış teslimatları yürütür.

## Yetki matrisi

| İşlem | Yönetici — ADMIN | Sürücü — DRIVER |
|---|---|---|
| Kendi profili, oturum yenileme ve çıkış | Evet | Evet |
| İşletme, depo ve sistem ayarlarını değiştirme | Evet | Hayır |
| Araç ve sürücü atamalarını yönetme | Evet | Hayır |
| Sipariş ekleme, düzenleme ve CSV aktarımı | Evet | Hayır |
| Başlangıç planı ve yeniden planlama | Evet | Hayır |
| Taslağı inceleme, yayımlama veya reddetme | Evet | Hayır |
| İşleri, aday yamaları ve kuantum sonuçlarını inceleme | Evet | Hayır |
| Veri kümesi ve karşılaştırmalı deney yönetimi | Evet | Hayır |
| Kullanıcı daveti, rol ve hesap durumunu yönetme | Evet | Hayır |
| Sürücü rotası, yola çıkış, gecikme ve teslimat bildirimi | İşletme kapsamında | Yalnız kendi atanmış aracı/rotası |

Yönetici yetkileri de işletme kapsamıyla sınırlıdır; başka işletmenin verileri görülemez. Deney çalıştırmaları yönetici tarafından başlatılsa da canlı operasyon planı üretmez veya yayımlanamaz.

## Yazılım bileşenleri

```mermaid
flowchart TD
  A[Yönetici] --> F[Next.js / React frontend]
  D[Sürücü] --> F
  F --> AUTH[FastAPI: oturum, CSRF, işletme ve rol kontrolü]
  AUTH --> ADMIN[ADMIN: sipariş, filo, plan, deney ve kullanıcı API'leri]
  AUTH --> DRIVER[DRIVER: kendi araç ve teslimat API'leri]
  ADMIN --> DB[(PostgreSQL / PostGIS)]
  DRIVER --> DB
  DB --> W[PostgreSQL iş kuyruğu / Python worker]
  W --> CLASSIC[İsteğe bağlı klasik ilk plan: PyVRP]
  W --> INITIAL[İlk kuantum planı: araç ve durak kararları]
  W --> REPAIR[Yeniden planlama: aday rota değişiklikleri]
  INITIAL --> QUANTUM[QUBO / QAOA / warm-start / klasik kontroller]
  REPAIR --> QUANTUM
  CLASSIC --> VALIDATE
  QUANTUM --> VALIDATE[Bağımsız plan doğrulaması]
  VALIDATE --> DRAFT[Plan taslağı]
  DRAFT --> APPROVE[Yönetici onayı]
  APPROVE --> LIVE[Yayımlanmış plan]
  LIVE --> DRIVER
```

Frontend Next.js/React/TypeScript; backend Python 3.10/FastAPI; ORM SQLAlchemy; coğrafi veri PostgreSQL/PostGIS; şema yönetimi Alembic'tir. Uzun hesaplamalar ayrı worker'da yürütülür. E-posta gönderimi ayrı SMTP outbox sürecindedir. Bu güncelleme frontend renklerini, temasını veya 3B görseli değiştirmez.

## Frontend ekranları

Yönetici genel bakış, siparişler, filo, rotalar, yeniden planlama, işler, deneyler, ayarlar, kullanıcılar ve profil ekranlarını kullanır. Araştırma/deney işlevleri kaldırılmamıştır; artık yöneticinin çalışma alanındadır.

Sürücü girişten sonra `/surucu` ekranına yönlendirilir. Yalnız kendi araç ve teslimatları gösterilir; profil ekranını da kullanabilir. Yetkisiz sayfaya doğrudan adres yazarak girmek erişim sağlamaz. Aynı sınır backend'de ayrıca denetlenir.

Kayıt, davet ve kullanıcı düzenleme ekranlarında yalnız yönetici ve sürücü seçilebilir. Yeni kullanıcı formu varsayılan olarak sürücüyü seçer. Araştırmacıya özel yayımlama izni kutusu kaldırılmıştır.

## Backend ve API sözleşmesi

`Role` yalnız `ADMIN` ve `DRIVER` değerlerini içerir. Frontend uyum sözleşmesinde karşılıkları `admin` ve `driver` olur. Eski rol değerleri istek doğrulamasından geçmez.

Planlama, yayımlama, deney, kullanıcı yönetimi ve optimizasyon iş listeleri ADMIN gerektirir. Bir işin ayrıntısını okuma, iptal etme ve SSE ile izleme de yönetici yetkisine tabidir. SSE bağlantıları açıkken oturum ve rol tekrar kontrol edilir.

Sürücü erişiminde araç–kullanıcı ve işletme ilişkileri doğrulanır. Sürücü başka bir aracın teslimatına müdahale edemez. İstek gövdesine rol veya ek yayımlama izni yazarak yetki alınamaz.

Bağımsız `publish_permission` / `publishPermission` alanları kaldırılmıştır. Yayımlama yetkisi doğrudan ADMIN rolünden gelir. Kanonik ve frontend uyum uçları aynı politikayı uygular. Güncel 76 HTTP işleminin şemaları [OpenAPI](openapi.json) ve [API listesinde](API.md) bulunur.

## Veritabanı geçişi

27 uygulama tablosu bulunur; 0005 ile kayıt başvuruları eklenmiştir. `users.role` ve `memberships.role`, yalnız ADMIN/DRIVER değerlerini kabul eden CHECK kısıtları ve VARCHAR(6) alanlarıyla tutulur. `memberships.publish_permission` sütunu kaldırılmıştır.

`0004_two_roles` migration'ı:

1. Eski planlama/araştırma yetkilerine bağlı kullanıcıların oturumlarını iptal eder.
2. Dönüşen üyelikler için önceki rolü de içeren audit kaydı oluşturur.
3. PLANNER ve RESEARCHER kullanıcı/üyelik rollerini ADMIN yapar.
4. Rol kısıtlarını daraltır ve artık kullanılmayan yayımlama izni sütununu kaldırır.

Kullanıcı kimlikleri, parola özetleri, hesap etkinliği, e-posta doğrulaması, üyelik durumu, siparişler, araçlar ve plan geçmişi korunur. Onay bekleyen hesaplar otomatik etkinleşmez. Rolü dönüşmeyen sürücü hesaplarının oturumları ve araç atamaları korunur.

İşletme kapsamındaki yabancı anahtarlar, sürücü ataması tetikleyicisi, son aktif yönetici koruması ve yayımlanmış planların değişmezliği devam eder. Önceki migration dosyaları değiştirilmemiştir; mevcut kurulumlara yeni migration uygulanır.

Downgrade önceki şemayı geri getirir; birleştirilmiş kullanıcıların geçmiş görevlerini otomatik yeniden oluşturmaz.

## Kayıt ve giriş akışı

Kayıtta yönetici seçmek doğrudan yönetici yetkisi vermez. Hesap pasif ve doğrulanmamış oluşturulur; işletme üyeliği kendiliğinden eklenmez. E-posta doğrulanınca başvuru yöneticiye sunulur; yönetici onaylarsa mevcut kayıt şifresiyle giriş açılır. Başvuru için yeniden davet gerekmez. İlk yönetici terminalde `py -3.10 -m app.cli init-admin` ile oluşturulur.

Giriş e-posta/şifreyle yapılır. Parolalar Argon2 ile özetlenir. HttpOnly oturum çerezi, CSRF doğrulaması ve iptal edilebilir veritabanı oturumu kullanılır. Rol/hesap durumu/parola değişikliği ilgili oturumları kapatır.

## Kuantum hesaplama akışı

Algoritmalar kullanıcı rolünden bağımsız çalışan sunucu bileşenleridir; çalıştırma yetkisi yöneticidedir. Başlangıç planını seçime göre PyVRP veya doğrudan QAOA üretir; QAOA ilk planda klasik bir temel plan gerektirmez. Değişiklikler için aday rota yamaları oluşturulur, seçim problemi QUBO'ya çevrilir ve QAOA/warm-start QAOA veya klasik karşılaştırma yöntemleriyle çözülür. Sonuç bağımsız doğrulamadan geçer.

En fazla 16 mantıksal kübit ve QAOA p=1..3 sınırı devam eder. Aer simülasyonları ve isteğe bağlı IBM cihaz adaptörü korunmuştur. Bu rol güncellemesi kuantum üstünlüğü veya akademik performans sonucu iddia etmez. Ayrıntılar [QUANTUM.md](QUANTUM.md) içindedir.

## Güncel sürümü çalıştırma

Backend klasöründe `py -3.10 -m app.cli migrate` bekleyen migration'ı uygular. AUTO_MIGRATE açıkken API başlangıcı da bunu yapar. Veritabanını silip yeniden oluşturmaya gerek yoktur.

Kod güncellemesinden sonra eski frontend, API ve worker süreçlerini durdurup ana klasördeki `baslat.bat` ile yeniden başlatın. Rolü değişen kullanıcılar tekrar giriş yapmalıdır. SMTP yapılandırması ve gerçek IBM cihazı bağlantısı ayrı kurulum adımları olarak kalır.

Kayıt başvuruları Kullanıcılar ve roller ekranının üst bölümündedir. Yönetici Onayla/Reddet düğmelerini kullanır; onayda verilecek rolü seçebilir. Talepler işletme kapsamında tutulur, doğrulanmamış adresler listelenmez ve onay/red geçmişi korunur. Ayrıntılar: [hesap akışları](ROLES_AND_AUTH.md).
