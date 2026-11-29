# Kullanıcı rolleri ve hesap akışları

Hesaplar backend'de doğrulanır. Parolalar Argon2 özetiyle, oturumlar iptal edilebilir JWT ve veritabanı kaydıyla tutulur. Kimlik veya parola tarayıcı depolamasına yazılmaz.

## Roller

| Rol | Erişim |
|---|---|
| ADMIN | İşletme, depo, filo, sipariş, plan, kullanıcı ve araştırma yönetimi |
| PLANNER | Sipariş, filo okuma, başlangıç/yeniden planlama, iş takibi, yayımlama |
| DRIVER | Yalnız atanmış araç, yayımlanmış rota ve teslimat/yola çıkış/gecikme bildirimi |
| RESEARCHER | Veri kümeleri ve deneyler; canlı plan okuma/yayımlama ayrı publish_permission gerektirir |

Rol ve işletme kapsamı her API isteğinde memberships üzerinden yeniden kontrol edilir. İstemcinin rol alanına veya JWT içindeki rol iddiasına tek başına güvenilmez. Sürücü araç ataması bileşik yabancı anahtar ve rol tetikleyicisiyle de denetlenir.

Son aktif yönetici kapatılamaz veya farklı role taşınamaz. Parola, rol veya hesap etkinliği değişikliğinde ilgili oturumlar iptal edilir.

## Hesap açma

İlk yönetici `python -m app.cli init-admin` ile işletme kurulumunda oluşturulur. Hazır hesap bulunmaz.

Kaydol formundaki dört rol seçeneği bir taleptir. Kayıt, pasif kullanıcı ve e-posta doğrulama bağlantısı üretir; işletme üyeliği veya yönetici yetkisi vermez. Yönetici kayıtlı e-posta adresini kendi işletmesine davet ederek rolünü belirler. Davet bağlantısı kabul edilince üyelik etkinleşir.

## Sayfalar

| Yol | İşlem |
|---|---|
| /giris | E-posta/şifre ile giriş |
| /kaydol | Kayıt ve rol talebi |
| /eposta-dogrula?token=… | Tek kullanımlık e-posta doğrulaması |
| /sifremi-unuttum | Hesap varlığını açıklamadan sıfırlama isteği |
| /sifre-sifirla?token=… | Şifre yenileme veya davet kabulü |
| /profil | Profil adı, oturum yenileme ve çıkış |
| /kullanicilar | İşletme yöneticisinin kullanıcı/rol işlemleri |

SMTP ayarları ve mailer süreci gereklidir. Yapılandırma yokken bağlantılar tarayıcıya döndürülmez veya gönderilmiş gibi sunulmaz.

## API oturumu

Temel adres `http://127.0.0.1:8000/api/v1`; tüm tarayıcı istekleri `credentials: include` kullanır.

1. GET /auth/csrf, imzalı token ve qsdp_csrf çerezi verir.
2. POST /auth/login, e-posta/şifreyi doğrular; qsdp_session HttpOnly çerezi ve yeni csrfToken döndürür.
3. GET /auth/session, frontend kullanıcı/üyelik/oturum bilgisini verir.
4. Değiştiren isteklerde X-CSRF-Token, qsdp_csrf çereziyle aynı olmalıdır ve oturum kaydına bağlıdır.
5. POST /auth/refresh oturumun token ve bitiş zamanını yeniler; eski JWT özeti geçersizleşir.
6. POST /auth/logout oturumu veritabanında iptal eder ve çerezleri kaldırır.

JWT HS256 imzası, iss/aud/iat/exp/sub/jti alanları, token özeti, kullanıcı etkinliği, e-posta doğrulaması ve üyelik durumu kontrol edilir. Güvenli üretim çerezi HTTPS gerektirir. CORS yalnız yapılandırılmış origin adreslerini kabul eder.

Kanonik POST /auth/login username/password biçimini de kabul eder ve UserOut döndürür. Frontend email/password biçiminde SessionOut alır. Kullanıcı listesi sayfalıdır; frontend tüm sayfaları alıp kanonik alanları kendi kullanıcı modeline dönüştürür.

Güncel istek/yanıt şemaları [OpenAPI](openapi.json) ve [API listesi](API.md) içindedir.
