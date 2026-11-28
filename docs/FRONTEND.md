# Quantum Smart Delivery Planner

Kuantum Destekli Akıllı Teslimat Planlayıcısı projesinin **frontend uygulaması**. Genel proje raporunun 10 ve 11. bölümlerindeki ekranlar ve veri akışları esas alınmıştır.

## Çalıştırma

Node.js **20.9 veya üzeri** ve npm gerekir. Geliştirmede Node.js 26.7 kullanıldı. Projenin ana klasöründe:

```sh
npm install
npm run dev
```

Tarayıcı: **http://127.0.0.1:3000**

Varsayılan olarak backend gerektirmeyen demo açılır. Örnek operasyon tarihi **28 Kasım 2026**, 24 sipariş, 4 araç ve yayımlanmış v7 planı bulunur. Demo verileri tarayıcının localStorage alanında; seçili gün sessionStorage alanında saklanır. Ayarlar ekranından dışa aktarılabilir veya sıfırlanabilir. Sekmeler arasında veri değişiklikleri izlenir. Sayfa yenilendiğinde taslak ve iş geçmişi korunur, devam eden demo işi aynı kimlikle sürdürülür.

Üretim derlemesi:

```sh
npm run build
npm start
```

## Ekranlar ve tamamlanan akışlar

| Yol                 | İçerik                                                                                                         |
| ------------------- | -------------------------------------------------------------------------------------------------------------- |
| `/`                 | Günlük operasyon, sipariş ve teslimat sayıları, harita, filo özeti, hareketler, JSON özet                      |
| `/siparisler`       | Ekleme/düzenleme, arama, durum ve bölge filtreleri, sayfalama, satır seçimi, CSV dışa aktarma, iptal, ayrıntı  |
| `/filo`             | Araç ve sürücü kartları, ağırlık/hacim/mesai düzenleme, yeni araç, rota bağlantısı                             |
| `/rotalar`          | Şema ve MapLibre haritası, araç seçimi, durak sırası, kilitler, taslakta sıra değiştirme, kontrol ve yayımlama |
| `/yeniden-planlama` | Yeni siparişler, sert değişiklik bütçesi, yöntem/hesaplama ayarları, önce/sonra plan özeti                     |
| `/isler`            | Aynı iş kimliğiyle aşama takibi, zaman çizelgesi, iptal, hata ve eski sürüm sonucu, JSON iş kaydı              |
| `/deneyler`         | Yöntem filtreleri, deney ayarlarını karşılaştırma, anonim deney özeti dışa aktarma                             |
| `/surucu`           | Mobil teslimat kartı, sıradaki durak, rota sırası, OSM yol tarifi, onaylı teslimat bildirimi                   |
| `/ayarlar`          | İşletme/depo/varsayılan bütçe, bildirim tercihi, yedek dışa aktarma ve demo sıfırlama                          |

Ek olarak Ctrl/⌘+K ile genel arama, bildirim merkezi, yardım rehberi, boş/yükleniyor/hata durumları, mobil menü, klavye ile kullanılabilir harita alternatifi, odağı hapseden ve Escape ile kapanan erişilebilir pencereler bulunur. Pencere açıkken arka plan `inert` olur.

## Demo sınırı

**Frontend, QUBO veya QAOA çalıştırmaz.** Planlama düğmesi ekran akışını gösterir. Demo aşamaları, seçilen yöntemin gerçek yürütmesi değildir. Sonuç için mevcut atamaları koruyan basit bir ekleme önizlemesi kullanılır. Kübit, atış, enerji ve kuantum başarı yüzdesi ölçülmüş gibi üretilmez. Kuantum maliyeti veya hızlanma iddiası yoktur.

Önizleme denetimi; koordinat onayı, tekil kapsama, ağırlık/hacim, basit zaman ve vardiya sınırı, paket araç uyumu, kilitli/teslim edilmiş durak ve değişiklik bütçesini kontrol eder. Seyahat tahmini kuş uçuşu mesafeye 1,3 katsayısı ve 25 km/sa varsayımı uygular. **Yol ağı, trafik, mevcut hareketli araç konumu ve gerçek yükleme süreçlerini modellemez. Üretim doğrulayıcısının yerine kullanılamaz.**

Yayımlama yalnız güncel veri sürümüyle eşleşen, yeniden kontrol edilen taslağı kabul eder. İş sürerken sipariş, filo, ayar veya teslimat verisi değişirse sonuç STALE olur. Yeni plan kendi kendine yayımlanmaz. Demo ilk plandaki mesafeler örnek fikstürdür; yeni önizleme tahminleriyle karşılaştırılarak algoritma kazancı çıkarılmamalıdır.

Ayşe Yılmaz profili ve sürücü araç seçimi **örnek kullanıcı görünümüdür**. Kimlik doğrulama, gerçek rol/yetki denetimi, çok işletme izolasyonu, kalıcı sunucu veritabanı ve QPU erişimi bu frontend teslimatının içinde değildir. Demo üzerinde gerçek müşteri verisi kullanmayın.

## Harita

Varsayılan şema internetsiz çalışır ve özgün SVG çizimidir. Şema katmanı anahtarından MapLibre haritasına geçilebilir. Bu katman CARTO'nun herkese açık raster harita döşemelerini kullanır; OpenStreetMap/CARTO atfı gösterilir. Döşeme yüklenmezse şemaya dönüş bağlantısı bulunur. Yakınlaştırma ve depoya odaklanma kontrolleri harita kipinde etkindir.

Örnek rota çizgileri **durak bağlantılarıdır, yol geometrisi değildir**; haritada da belirtilir. Backend `Route.geometry` alanını `[boylam, enlem][]` olarak sağladığında MapLibre gerçek geometriyi çizer. Harita optimizasyon yapmaz. Harita döşemeleri açıldığında görünür coğrafi alan için dış servise döşeme istekleri gider; varsayılan şema dış servis kullanmaz. Fontlar yereldir; DM Sans OFL lisansı `apps/web/public/fonts/OFL.txt` içindedir.

## Backend bağlama sözleşmesi

`apps/web/.env.example` dosyasını `.env.local` olarak kopyalayın:

```dotenv
NEXT_PUBLIC_DATA_MODE=api
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
```

Ardından geliştirme sunucusunu yeniden başlatın. API kipinde bağlantı başarısız olursa demo verisine sessizce dönülmez; bağlantı hata ekranı açılır.

`src/lib/api.ts` cookie tabanlı istek, istek zaman aşımı, Idempotency-Key, 409 hatası ve SSE bağlantı/polling adaptörünü içerir. SSE bağlantı hatasında **aynı iş** GET ile sorgulanır; yeni iş başlatılmaz. Native EventSource tekrar bağlantıda Last-Event-ID kullanır. Çapraz origin cookie oturumu için backend CORS/credentials/SameSite/CSRF düzeni ayrıca uygulanmalıdır; gizli anahtarlar `NEXT_PUBLIC_*` değişkenlerine konmaz.

Frontend state yapısı `src/lib/types.ts`, çalışma anı doğrulaması `src/lib/persistence.ts` içindedir. Backend DTO'ları snake_case ise bunları aşağıdaki camelCase istemci modellerine dönüştüren bir adaptör ekleyin. OpenAPI şeması henüz bulunmadığından tipler burada elle tanımlıdır; backend hazır olduğunda üretilmiş istemciyle değiştirilebilir.

| İstek                              | Beklenen sözleşme                                                                                                                                                          |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /frontend-state`              | Bu frontend için toplulaştırma uç noktası: `AppState` döndürür. Rapordaki ayrı liste uçlarına alternatif bir frontend bootstrap kararıdır. Henüz sunucu uygulaması yoktur. |
| `POST/PATCH /orders[/{id}]`        | Sipariş kaydı. `Order` form verisi; ardından state yeniden okunur.                                                                                                         |
| `POST /order-imports`              | `{ orders: Order[] }`; sunucu tüm satırları atomik doğrulamalıdır.                                                                                                         |
| `POST/PATCH /vehicles[/{id}]`      | Araç oluşturma/düzenleme.                                                                                                                                                  |
| `POST /planning-runs`              | Rapordaki solver_mode, stability, compute_budget, qaoa, base_plan_version alanları; istemcinin izleyebileceği `PlanningRun` döner.                                         |
| `GET /planning-runs/{id}`          | Tam `PlanningRun`; SSE kopmasında aynı işin durumu.                                                                                                                        |
| `GET /planning-runs/{id}/events`   | Cookie yetkili SSE; `id:` ve JSON `PlanningRun` verisi taşıyan `data:` mesajları.                                                                                          |
| `POST /planning-runs/{id}/cancel`  | İptal isteği; gerçek sağlayıcı iptal durumu sunucudan izlenmelidir.                                                                                                        |
| `POST /plan-versions/{id}/publish` | `If-Match` ile beklenen sürüm; sunucu atomik kontrol eder.                                                                                                                 |
| `POST /events`                     | Benzersiz event_id ile ORDER_CANCELLED veya ORDER_DELIVERED.                                                                                                               |
| `PATCH /settings`                  | İşletme/depo/varsayılan planlama tercihleri.                                                                                                                               |

Sunucu entegrasyonu henüz uçtan uca test edilmemiştir. API adaptörü başlangıç sözleşmesidir. Özellikle gerçek snapshot kimliği, plan sürümü/ETag ayrımı, sunucu saati, yetkiler ve hata DTO'ları backend ile birlikte kesinleştirilmelidir. Manuel durak taşıma demo özelliğidir; API kipinde bu işlem için sunucuda ayrı taslak revizyon/validasyon uç noktası gerekir.

## Yapı

```text
apps/web/
  src/app/               Next.js App Router, sayfalar ve tasarım sistemi
  src/components/        Ekranlar, formlar, harita ve uygulama durumu
  src/lib/types.ts       Veri ve çözücü sözleşmeleri
  src/lib/domain.ts      Demo doğrulama ve plan önizlemesi
  src/lib/persistence.ts Kalıcı veri şeması ve bozuk kayıt denetimi
  src/lib/api.ts         API ve SSE/polling adaptörü
  src/lib/csv.ts         CSV ayrıştırma ve satır doğrulama
  src/lib/seed.ts        Sentetik örnek sipariş ve filo verisi
  public/fonts/          Yerel fontlar ve lisans
  tests/                 Matematik/alan/veri aktarımı testleri
tests/e2e/               Playwright kullanıcı akışı ve görünüm testleri
outputs/                 Kullanıcıya teslim edilmiş proje raporu
work/                    Araştırma, render ve test ara dosyaları
```

Uygulama demo verisi tarayıcıya bağlı olduğundan çalışma alanı istemcide yüklenir. `application.tsx` istemci sınırı, sunucudan akıtılan sayfalarla localStorage yüklemesinin çakışmasını önler. Üretim oturum verisi backend bağlandığında ayrı sunucu katmanında ele alınmalıdır.

## Doğrulama

```sh
npm run typecheck
npm run lint
npm test
npm run test:e2e
npm run build
```

Playwright varsayılan olarak sistemdeki Microsoft Edge'i headless açar. Edge yoksa `playwright.config.ts` içindeki `channel: 'msedge'` satırını kaldırıp `npx playwright install chromium` çalıştırın. Test geçici dosyaları proje içindeki `work/browser-temp` klasörüne, ekran görüntüleri `work/frontend-qa` altına yazılır.

Testler; 9 ekranın masaüstü/mobil açılışı, yatay taşma, tarayıcı hataları, sipariş kaydı/kalıcılığı/iptali, CSV doğrulaması, plan taslağı/yayımlama, eski sürüm reddi, genel arama, mobil menü ve boş gün durumunu kapsar.

Teknik başvuru: [Next.js App Router](https://nextjs.org/docs/app), [React](https://react.dev/), [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/), [Papa Parse](https://www.papaparse.com/docs), [Zod](https://zod.dev/), [Playwright](https://playwright.dev/docs/intro), [Lucide](https://lucide.dev/), [DM Sans](https://github.com/google/fonts/tree/main/ofl/dmsans).
