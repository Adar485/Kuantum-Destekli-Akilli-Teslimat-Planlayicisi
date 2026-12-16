# QUANTUM Smart Delivery Planner — Frontend

Next.js / React / TypeScript web istemcisi. Ekranlar API'ye bağlıdır; başlangıçta sipariş, araç, kullanıcı veya plan örneği yüklenmez. Test verileri yalnız `frontend/tests/fixtures` altında bulunur ve uygulama paketine alınmaz.

## Çalıştırma

Proje kökünde `npm ci`, ardından `npm run dev` çalıştırın. Arayüz `http://127.0.0.1:3000/giris` adresinde açılır. Üretim derlemesi için `npm run build` ve `npm start` kullanılır.

`frontend/.env.example` dosyasını aynı klasörde `.env.local` olarak kopyalayıp API adresini ayarlayın:

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

Backend uygulaması backend/ klasöründe tamamlanmıştır. Giriş, kayıt, operasyon ve optimizasyon uçları gerçek PostgreSQL verisiyle çalışır; e-posta gönderimi SMTP yapılandırması gerektirir. Kurulum için backend/README.md ve docs/API.md dosyalarına bakın. Bağlantı kesilince hazır hesaplara veya yerel verilere geçilmez.

## Ekranlar

| Yol                 | İçerik                                                    |
| ------------------- | --------------------------------------------------------- |
| `/giris`            | E-posta ve şifreyle giriş                                 |
| `/kaydol`           | Kullanıcı bilgileri, istenen rol ve şifre                 |
| `/sifremi-unuttum`  | Şifre sıfırlama bağlantısı isteme                         |
| `/sifre-sifirla`    | Bağlantı belirteciyle yeni şifre                          |
| `/`                 | Günlük operasyon, sayımlar, harita ve hareketler          |
| `/siparisler`       | Sipariş formu, filtreler, CSV ile içe aktarım             |
| `/filo`             | Araçlar ve kapasite yönetimi                              |
| `/rotalar`          | Rota, duraklar, taslak kontrolü ve yayımlama              |
| `/yeniden-planlama` | Değişiklik bütçesi, çözüm yöntemi ve plan karşılaştırması |
| `/isler`            | Sunucu iş aşamaları, iptal, sonuç ve rota raporu (PDF)    |
| `/deneyler`         | Anonim veri kümesi kimliğiyle deney ve karşılaştırma      |
| `/surucu`           | Atanmış rota, yola çıkış, gecikme ve teslimat             |
| `/ayarlar`          | İşletme, depo, tercihler ve veri dışa aktarma             |
| `/kullanicilar`     | Kullanıcı daveti, rol/durum ve araç ataması               |
| `/profil`           | Kendi profil bilgileri, oturum yenileme ve çıkış          |

Yalnız yönetici ve sürücü rolleri vardır. Yönetici bütün operasyon ve deney ekranlarını kullanır; sürücü yalnız kendi rotasına ve profil ekranına erişir. Kayıt/davet ve kullanıcı düzenleme listeleri yalnız bu iki rolü gösterir.

[Hesap ve rol sözleşmesi](ROLES_AND_AUTH.md), genel formların ve yetkilerin ayrıntılarını açıklar.

## Veri ve görev sözleşmesi

İstemci tipleri `src/lib/types.ts`, çalışma anı şemaları `src/lib/persistence.ts`, API adaptörü `src/lib/api.ts` içindedir. Boş başlangıç durumu `src/lib/initial-state.ts` ile oluşturulur. Kullanıcı ve operasyon verileri tarayıcı depolamasına yazılmaz.

| Uç nokta                                | Görev                                                            |
| --------------------------------------- | ---------------------------------------------------------------- |
| `GET /frontend-state`                   | İşletme/rol/kaynak açısından süzülmüş AppState                   |
| `POST/PATCH /orders[/{id}]`             | Sipariş ekleme/düzenleme                                         |
| `POST /order-imports`                   | Tüm satırları sunucuda atomik doğrulanacak CSV kaydı             |
| `POST/PATCH /vehicles[/{id}]`           | Araç yönetimi                                                    |
| `POST /planning-runs`                   | Operasyon planlama işi başlatma                                  |
| `POST /experiments/runs`                | Anonim veri kümesi kimliğiyle araştırma işi başlatma             |
| `GET /planning-runs/{id}[/events]`      | Durum / SSE olayları; deneyde aynı yapı experiments/runs altında |
| `POST /planning-runs/{id}/cancel`       | İptal isteği; deneyde experiments/runs altında                   |
| `POST /plan-versions/{id}/publish`      | If-Match sürüm kontrolüyle yayımlama                             |
| `PATCH /plan-versions/{id}/route-stops` | Sunucuda tekrar doğrulanacak durak taşıma                        |
| `POST /events`                          | İptal, teslimat, yola çıkış ve gecikme bildirimi                 |
| `PATCH /settings`                       | İşletme ve planlama tercihleri                                   |

SSE kesilirse aynı iş GET ile sorgulanır; yeni optimizasyon işi gönderilmez. QUBO, QAOA, rota optimizasyonu ve gerçek kuantum cihazı yürütmesi frontend'de yapılmaz. Sunucudan gerçek sonuç beklenir; otomatik olarak ilerleyen sahte iş aşamaları kaldırılmıştır.

## Tasarım

`globals.css` temel yerleşimi, `access.css` hesap ekranlarını, en son yüklenen `theme.css` sıcak kırık beyaz ve açık kum zeminini, yarı saydam cam yüzeyleri ve indigo/pembe vurguları tanımlar. Kartlar ve alanlar aynı renk değişkenlerini kullanır. Modal yüzeyi sıcak kırık beyaz ve yarı saydamdır; bulanıklık metnin okunabilirliğini korur. Modal odak hapsi, Escape ile kapanma ve odağı geri verme davranışı ortak UI bileşeninde bulunur.

SVG şema internetsiz kullanılabilir. MapLibre katmanı CARTO/OpenStreetMap döşemelerine bağlanır. Yol geometrisi yoksa çizgiler yalnız durak bağlantısıdır; optimizasyon veya gerçek yol hesabı anlamına gelmez. DM Sans fontu yereldir ve lisansı `public/fonts/OFL.txt` altındadır.

## Kontroller

```sh
npm run lint
npm run typecheck
npm test
npm run test:e2e
npm run build
```

Tarayıcı testleri Microsoft Edge kullanır. Test sırasında API yanıtları yalnız test kapsamındaki ağ taklitleriyle sağlanır; bu, frontend sözleşmesini doğrular ve gerçek backend entegrasyon testi değildir. Test sunucusu 3100 portunu, görüntüler ve raporlar `work/frontend-qa` klasörünü kullanır.

## Kayıt başvurusu inceleme

Kullanıcılar ve roller ekranındaki Kayıt başvuruları paneli, e-postası doğrulanmış talepleri 30 saniyede bir yeniler. Yönetici başvuruyu onaylar veya gerekçeyle reddeder; karar geçmişini filtreleyebilir. Onayda verilecek rol seçilir, sürücü aracı isteğe bağlı atanır. Kayıt ekranı tek işletmeyi otomatik seçer, birden fazla işletme olduğunda seçim ister. Onaylanan kullanıcı tekrar davet edilmeden mevcut şifresiyle giriş yapar.

## Haritadan konum seçimi

Sipariş ve depo formları ortak `LocationField` / `LocationPicker` bileşenini kullanır. Koordinat girişleri yerine harita düğmesi bulunur. Açık adres korunur; adres değişirse seçim yeniden onaylanır. İşaret tıklamayla, sürüklemeyle veya klavyeyle harita merkezi üzerinden seçilir. İç içe modal pencerelerinde Escape ve odak yalnız en üst pencereye aittir. [Kurulum ve API ayrıntıları](MAP_LOCATION_SELECTION.md).
