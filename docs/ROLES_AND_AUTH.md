# Kullanıcı rolleri ve hesap akışları

Hesaplar backend'de doğrulanır. Parolalar Argon2 özetiyle, oturumlar iptal edilebilir JWT ve veritabanı kaydıyla tutulur. Kimlik veya parola tarayıcı depolamasına yazılmaz.

Yeni girişlerde oturum ve CSRF çerezleri Max-Age/Expires içermeyen tarayıcı oturumu çerezleridir. Oturumun sabit bir dakika sınırı yoktur. Kullanıcı çıkış yaptığında veya hesabın erişimi kaldırıldığında sunucudaki oturum iptal edilir. Tarayıcıların oturum geri yükleme özelliği bu çerezleri yeniden açılışta koruyabilir. Bu değişiklik için 0008_browser_sessions migration'ı uygulanır. Önceki süreli oturumlar yeni girişe kadar kendi bitiş zamanlarıyla doğrulanır.

## Roller

| Rol | Erişim |
|---|---|
| ADMIN | İşletme, kullanıcı, depo, filo, sipariş, başlangıç planı, yeniden planlama, yayımlama, veri kümesi ve kuantum/klasik deney yönetimi |
| DRIVER | Yalnız atanmış araç, yayımlanmış rota ve teslimat/yola çıkış/gecikme bildirimi |

Rol ve işletme kapsamı her API isteğinde memberships üzerinden yeniden kontrol edilir. İstemcinin rol alanına veya JWT içindeki rol iddiasına tek başına güvenilmez. Sürücü araç ataması bileşik yabancı anahtar ve rol tetikleyicisiyle de denetlenir.

Son aktif yönetici kapatılamaz veya farklı role taşınamaz. Parola, rol veya hesap etkinliği değişikliğinde ilgili oturumlar iptal edilir.

## Hesap açma

İlk yönetici `py -3.10 -m app.cli init-admin` ile işletme kurulumunda oluşturulur. Hazır hesap bulunmaz.

Kaydol formundaki yönetici ve sürücü seçenekleri bir taleptir. Kayıt, pasif kullanıcı ve e-posta doğrulama bağlantısı üretir; işletme üyeliği veya yönetici yetkisi vermez. E-posta doğrulandıktan sonra işletmeye bağlı kayıt başvurusu yöneticinin Kayıt başvuruları listesine düşer. Yönetici rolü belirleyip Onayla veya Reddet işlemini yapar. Onay üyeliği etkinleştirir; kullanıcı kaydolurken belirlediği şifreyle giriş yapar. Yeniden davet veya şifre belirleme gerekmez.

## Sayfalar

| Yol | İşlem |
|---|---|
| /giris | E-posta/şifre ile giriş |
| /kaydol | Kayıt ve rol talebi |
| /eposta-dogrula?token=… | Tek kullanımlık e-posta doğrulaması |
| /sifremi-unuttum | Hesap varlığını açıklamadan sıfırlama isteği |
| /sifre-sifirla?token=… | Şifre yenileme veya davet kabulü |
| /profil | Profil adı, oturum yenileme ve çıkış |
| /kullanicilar | Kayıt başvurularını onaylama/reddetme ve kullanıcı/rol işlemleri |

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

## İki role geçiş

`0004_two_roles` migration'ı mevcut PLANNER ve RESEARCHER kullanıcı/üyelik rollerini ADMIN yapar. Kullanıcı kimlikleri, parola özetleri, onay/etkinlik durumları, işletmeler, siparişler ve plan geçmişi korunur. Pasif hesaplar bu işlemle etkinleşmez; davet bekleyen hesaplar onay beklemeye devam eder.

Yetkisi değişen kullanıcıların mevcut oturumları iptal edilir; tekrar giriş gerekir. Rolü dönüşmeyen sürücü hesaplarının oturumları ve araç atamaları korunur. Dönüşen üyelikler için ROLES_CONSOLIDATED audit kaydı üretilir.

Yayımlama artık yalnız ADMIN rolünün yetkisidir. Bağımsız publish_permission/publishPermission alanları veritabanından ve API sözleşmelerinden kaldırılmıştır. Kayıt, davet, kullanıcı düzenleme ve sorgu filtreleri yalnız ADMIN/DRIVER rollerini kabul eder; eski rol değerleri ve kaldırılan alanlar 422 döndürür.

SSE iş takibi her yenilemede oturum ve ADMIN üyeliğini yeniden doğrular. Sürücüye rol dışı deney, kullanıcı yönetimi veya planlama erişimi verilmez. İşletmeler arası kapsam kontrolleri iki rol için de devam eder.

Migration'ın downgrade işlemi önceki şema biçimini geri getirir; birleştirilmiş hesapların eski görev ayrımını otomatik olarak yeniden oluşturmaz.

## Kayıt başvuruları

Kayıtlar registration_requests tablosunda işletmeye bağlı tutulur. Akış pending_email → pending → approved/rejected şeklindedir. pending_email kayıtları yönetici listesinde görünmez ve karara bağlanamaz. E-posta doğrulaması tek başına hesabı etkinleştirmez.

- GET /auth/registration-organizations kayıt alınabilen işletmelerin ad/kimliklerini verir. Tek işletme varsa otomatik seçilir; birden fazlaysa kayıt ekranında seçim gerekir.
- GET /registration-requests?status=pending yalnız yöneticinin kendi işletmesindeki doğrulanmış başvuruları, sayfalı olarak listeler. approved ve rejected filtreleri karar geçmişini gösterir.
- POST /registration-requests/{id}/approve rolü ve isteğe bağlı sürücü aracını kabul eder. Rolün son kararını yönetici verir. Mevcut parola özeti değişmez; üyelik ve hesap etkinleşir.
- POST /registration-requests/{id}/reject isteğe bağlı ret gerekçesi alır. O işletmedeki bekleyen davetler geçersizleştirilir. Başka işletmenin etkin üyeliği devre dışı bırakılmaz.

Tekrarlanan kararlar 409; çapraz işletme kayıtları 404; sürücü inceleme girişimleri 403 döndürür. Kararlar satır/işletme kilitleriyle korunur ve audit günlüğüne kaydedilir. Arayüz başvuruları 30 saniyede bir yeniler; Yenile düğmesi de bulunur.

0005_registration_requests eski üyeliği olmayan pasif kayıtları, yalnız tek uygun işletme varsa bu işletmeye taşır. Doğrulanmış hesap pending olur; şifreler ve etkinlik durumları korunur. Birden fazla uygun işletme varsa belirsiz eski kayıtlar hiçbir yöneticiye topluca açıklanmaz; hesap sahibi kayıt ekranında işletmesini seçerek mevcut şifresiyle başvuru oluşturabilir.

Doğrudan yönetici daveti ayrı bir seçenek olarak korunur; kendi kaydını yapan kullanıcıların normal akışı için zorunlu değildir.
