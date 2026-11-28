# Kullanıcı rolleri ve hesap akışları

## Güncel giriş tasarımı

Hazır hesap seçimi ve tarayıcıda tutulan kullanıcı oturumları kaldırılmıştır. Frontend yalnız API ile çalışır. E-posta ve şifreyle giriş, rol talebiyle kayıt, şifre sıfırlama isteği ve bağlantı üzerinden yeni şifre belirleme ekranları bulunur. Parola, erişim belirteci ve sıfırlama belirteci localStorage veya sessionStorage'a yazılmaz.

Bu değişiklik, Word raporundaki sağlayıcıya yönlendiren OIDC giriş ekranından farklı bir frontend sözleşmesidir. Doğrudan e-posta/şifre formları kullanıcı isteği doğrultusunda eklenmiştir. Backend; bu sözleşmeyi kendi kimlik servisi veya uyumlu sağlayıcı adaptörü ile uygulamalıdır. Henüz çalışan kimlik sunucusu veya e-posta servisi yoktur.

## Sayfalar

| Yol                        | İşlem                                                                          |
| -------------------------- | ------------------------------------------------------------------------------ |
| `/giris`                   | E-posta, şifre ve Giriş yap düğmesi; Kaydol ve Şifreni mi unuttun bağlantıları |
| `/kaydol`                  | Ad soyad, e-posta, rol seçimi, şifre ve tekrar                                 |
| `/sifremi-unuttum`         | E-posta ile bağlantı isteme; hesabın varlığını açıklamayan sonuç               |
| `/sifre-sifirla?token=...` | Sunucunun gönderdiği tek kullanımlık bağlantıyla yeni şifre                    |
| `/hesap-destegi`           | Şifremi unuttum ekranına eski bağlantılar için uyumluluk                       |
| `/profil`                  | Kendi profil adı, erişim kapsamı, oturum sonu, yenileme ve çıkış               |

Kayıt ekranında dört rol de seçilebilir. İstek `requested_role` alanıyla iletilir; seçim doğrudan yetki vermez. İşletme eşleştirmesi, e-posta doğrulaması, davet/üyelik ve rol onayı sunucunun sorumluluğudur. Yönetici rolü seçen bir kullanıcı istemci tarafından yönetici oturumuna geçirilmez.

## Roller

| Rol                | Erişim kapsamı                                                                         |
| ------------------ | -------------------------------------------------------------------------------------- |
| İşletme yöneticisi | İşletmenin operasyonu, filosu, deposu, kullanıcıları ve ayarları                       |
| Planlama sorumlusu | Siparişler, filo okuma, planlama, yeniden planlama, iş takibi ve yayımlama             |
| Sürücü             | Yalnız atanmış aracın rotası ve teslimat/yola çıkış/gecikme bildirimleri               |
| Araştırmacı        | Anonim veri kümeleriyle deneyler; canlı plan inceleme/yayımlama ayrıca yetkilendirilir |

Menü, doğrudan sayfa erişimi ve istemci işlemleri rol politikasını kullanır. API işletme ve kaynak denetimlerini ayrıca uygulamalıdır. Son aktif yönetici kapatılamaz; e-posta ve sürücü araç ataması çakışmaları denetlenir.

## API sözleşmesi

Temel adres `NEXT_PUBLIC_API_BASE_URL` ile ayarlanır; varsayılan `http://127.0.0.1:8000/api/v1` değeridir. Tüm istekler `credentials: include` kullanır.

| Uç nokta                     | İstek / yanıt                                                                               |
| ---------------------------- | ------------------------------------------------------------------------------------------- |
| `GET /auth/csrf`             | Genel formlar için cookie ile ilişkili `{ csrfToken }` döndürür                             |
| `POST /auth/login`           | `{ email, password }` → etkin kullanıcı için aşağıdaki oturum nesnesi                       |
| `POST /auth/register`        | `{ name, email, password, requested_role }` → 2xx kabul; kayıt/doğrulama/rol onayı sunucuda |
| `POST /auth/forgot-password` | `{ email }` → hesap bulunup bulunmadığını açıklamayan 2xx yanıt                             |
| `POST /auth/reset-password`  | `{ token, new_password }` → başarıda 2xx; geçersiz/süresi dolmuş bağlantıda 4xx             |
| `GET /auth/session`          | Geçerli oturum nesnesi; oturum yoksa 401                                                    |
| `POST /auth/refresh`         | Oturum yenileme; ardından istemci güncel oturumu okur                                       |
| `POST /auth/logout`          | Sunucu oturumunu ve çerezini geçersizleştirir                                               |
| `PATCH /auth/profile`        | Yalnız kendi görünen adı için `{ name }`                                                    |
| `GET /users`                 | Yalnız kendi işletmesindeki kullanıcılar; yönetici yetkisi gerekir                          |
| `POST /users/invitations`    | Yetkili yönetici tarafından kullanıcı daveti                                                |
| `PATCH /users/{id}`          | Yetkili yönetici tarafından durum/rol/araç ataması                                          |

Oturum yanıtı:

```json
{
  "user": {
    "id": "user-id",
    "name": "Kullanıcı adı",
    "email": "kullanici@isletme.com",
    "role": "planner",
    "status": "active",
    "orgId": "organization-id",
    "orgName": "İşletme adı",
    "publishPermission": true
  },
  "expiresAt": "2026-12-01T12:00:00Z",
  "csrfToken": "server-issued-token"
}
```

Rol değerleri `admin`, `planner`, `driver`, `researcher`; durumlar `active`, `invited`, `disabled` şeklindedir. Sürücü için `vehicleId` sunucudan gelir. CSRF değeri bellekte tutulur ve durum değiştiren isteklerde `X-CSRF-Token` başlığıyla gönderilir. Genel formlar önce `/auth/csrf` çağırır; eksik tokenla POST yapılmaz.

Backend; parola saklama/doğrulama, e-posta teslimi, tek kullanımlık ve süreli sıfırlama bağlantıları, deneme sınırları, rol/işletme yetkisi, güvenli oturum çerezi ve Origin/CSRF kontrollerini uygulamalıdır. Frontend bunları yapmış gibi başarılı sonuç üretmez; ağ ve sunucu hatalarını gösterir. Sıfırlama sayfası belirteci sunucuya POST gövdesinde gönderir; başarıda token içeren URL giriş sayfasıyla değiştirilir. Sayfaların referrer politikası `no-referrer` değerindedir.

## Operasyon ve deney ayrımı

`GET /frontend-state` yalnız kullanıcının görebileceği kaynakları döndürmelidir. Sürücüye bütün filoyu göndermek yeterli değildir. Araştırmacı yalnız anonim veri kümelerine erişmelidir.

`RunConfig.purpose` operasyon için `planning`, araştırma için `experiment` değerini alır. Araştırmada veri kümesi kimliği kullanıcı tarafından belirtilir; istemci hazır örnek veri yüklemez. Deneyler `/experiments/runs`, operasyon işleri `/planning-runs` üzerinden yürür. Deney sonucu canlı plan taslağına yazılmaz.

İşlem öncesi sürüm, yayımlama ve manuel durak taşıma sunucuda atomik doğrulanmalıdır. `PATCH /plan-versions/{id}/route-stops` isteği `If-Match` başlığı ve `{ vehicle_id, from_index, to_index }` gövdesiyle iletilir; sunucu sıralamayı, kilitleri ve özgün kısıtları yeniden doğrular.
