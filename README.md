# QUANTUM Smart Delivery Planner

### Kuantum Destekli Akıllı Teslimat Planlayıcısı

**Siparişleri, araçları ve sahadaki değişiklikleri tek bir planlama akışında buluşturan web uygulaması.**

Teslimat planı, araçlar yola çıktığında da değişmeye devam eder. Yeni bir sipariş gelir, bir teslimat iptal edilir veya bir araç gecikir. Her değişiklikte bütün rotaları yeniden kurmak; sürücülerin işini zorlaştırabilir, müşterilere verilen taahhütleri bozabilir ve operasyonun takibini güçleştirebilir.

QUANTUM, işletmelerin günlük araç–sipariş–rota planlamasını yönetmek ve gün içindeki değişikliklere kontrollü biçimde yanıt vermek için geliştiriliyor. Sipariş miktarları, araçların ağırlık ve hacim kapasiteleri, teslimat zaman aralıkları ve mevcut plan birlikte değerlendiriliyor. Hedefimiz, geçerli bir planı mümkün olduğunca koruyarak gerekli bölümlerini iyileştirmek.

Araştırma tasarımımızda klasik yöntemler uygulanabilir rota alternatifleri üretecek; küçük bir alternatif kümesinin seçimi **QUBO** biçiminde modellenerek **QAOA** ile araştırılacak. Böylece web uygulamasındaki operasyon ihtiyacı ile ölçülebilir bir kuantum optimizasyon deneyi aynı mimaride bir araya gelecek.

> **Mevcut sürüm:** E-posta/şifreyle giriş, kayıt, şifre sıfırlama ve rol bazlı operasyon ekranları hazırdır. Hazır hesaplar ve otomatik yüklenen örnek sipariş/filo verileri kaldırılmıştır. Frontend gerçek API yanıtlarını bekler. Backend klasörü henüz iskelettir; hesap doğrulama, e-posta gönderimi, veritabanı ve QUBO/QAOA yürütmesi backend aşamasında tamamlanacaktır.

## Kurulum ve çalıştırma

### Gereksinimler

- Node.js **20.9 veya üzeri** ve npm. Geliştirme ortamında Node.js 26.7 kullanıldı.
- Güncel bir web tarayıcısı.
- Bağımlılıkların ilk kurulumu için internet bağlantısı.

Arayüzü açmak için Node.js yeterlidir. Hesap ve operasyon işlemlerinin tamamlanması çalışan bir backend gerektirir. Kuantum cihazı anahtarları sunucu tarafında tutulacaktır.

### 1. Bağımlılıkları kurun

Depoyu indirin veya klonlayın. Terminali `frontend/`, `backend/` ve kök `package.json` dosyasının bulunduğu **proje ana klasöründe** açın:

```sh
npm ci
```

Proje npm workspaces kullanır; frontend bağımlılıkları da bu komutla kurulur.

### 2. Geliştirme sunucusunu başlatın

```sh
npm run dev
```

Tarayıcıdan [giriş ekranını](http://127.0.0.1:3000/giris) açın. Durdurmak için terminalde `Ctrl+C` kullanın.

Gerekirse farklı port seçebilirsiniz:

```sh
npm run dev -- --port 3100
```

### 3. Hesabınızla giriş yapın

Giriş ekranında e-posta adresinizi ve şifrenizi kullanın. Yeni hesap için **Kaydol** bağlantısını açın; ad soyad, e-posta, şifre ve talep ettiğiniz kullanıcı rolünü seçin. Rol seçimi doğrudan erişim vermez; işletme üyeliği ve yetki onayı sunucuda doğrulanır.

**Şifreni mi unuttun?** bağlantısı e-posta ile sıfırlama isteği ekranını açar. Sunucunun gönderdiği bağlantı üzerinden yeni şifre belirlenir. Hazır kullanıcı kimliği veya tarayıcıda saklanan parola bulunmaz.

### Üretim derlemesini yerelde çalıştırma

```sh
npm run build
npm start
```

Bu komutlar frontend'in optimize edilmiş sürümünü çalıştırır. Kimlik doğrulama ve kuantum servisleri ayrıca çalışan backend üzerinden sağlanmalıdır.

### Backend bağlantısını yapılandırma

Frontend yalnız API ile çalışır. `frontend/.env.example` dosyasını aynı klasörde `.env.local` adıyla kopyalayın ve backend adresini ayarlayın:

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

Sunucuyu yeniden başlatın. Oturum, sipariş ve planlama uçları gerçek backend'den beklenir; bağlantı hatasında örnek veri yüklenmez. Sağlayıcı sırları ve erişim anahtarları `NEXT_PUBLIC_*` değişkenlerine yazılmaz.

## Kullandığımız teknolojiler

### Çalışan frontend

| Teknoloji                                   | Projedeki görevi                                                      |
| ------------------------------------------- | --------------------------------------------------------------------- |
| **Next.js 16 / App Router**                 | Sayfalar, uygulama çatısı ve üretim derlemesi                         |
| **React 19**                                | Etkileşimli ekranlar, formlar ve istemci durumu                       |
| **TypeScript 5**                            | Sipariş, araç, plan, oturum ve API sözleşmelerinin tipleri            |
| **CSS**                                     | Mobil uyumlu tasarım; sarı ve turkuaz geçişli arka planlar            |
| **MapLibre GL JS**                          | Etkileşimli harita katmanı ve rota geometrisi gösterimi               |
| **Papa Parse**                              | CSV sipariş dosyalarının ayrıştırılması                               |
| **Zod**                                     | Formların, oturumun ve saklanan verilerin çalışma anında doğrulanması |
| **Lucide React**                            | Arayüz simgeleri                                                      |
| **DM Sans**                                 | Yerel dosyalardan sunulan yazı tipi                                   |
| **Playwright / Microsoft Edge**             | Masaüstü ve mobil tarayıcı akışlarının doğrulanması                   |
| **Node.js test runner, ESLint ve Prettier** | Birim testleri, kod kontrolleri ve biçimlendirme                      |

Harita görünümüne alternatif olarak internetsiz çalışan SVG şeması bulunur. Çevrimiçi harita CARTO/OpenStreetMap döşemelerini kullanır; atıflar arayüzde gösterilir. Yol geometrisi sağlanmadığında rota çizgileri durak bağlantılarıdır; gerçek yol geometrisi backend'den alınır.

### Raporda planlanan backend ve araştırma bileşenleri

Aşağıdaki bileşenler hedef mimarinin parçasıdır; mevcut depoda çalışan servisler olarak sunulmamaktadır.

| Teknoloji                        | Planlanan görevi                                                                |
| -------------------------------- | ------------------------------------------------------------------------------- |
| **Python, FastAPI ve Pydantic**  | İş kuralları, doğrulanmış API sözleşmeleri ve servis katmanı                    |
| **PostgreSQL ve PostGIS**        | İşletme, sipariş, filo, plan sürümleri ve coğrafi veriler                       |
| **Celery ve Redis**              | Uzun süren optimizasyon görevleri ve kuyruk yönetimi                            |
| **PyVRP; gerektiğinde OR-Tools** | Klasik başlangıç planı ve uygulanabilir rota alternatifleri                     |
| **Qiskit ve Aer**                | QUBO–Ising dönüşümü, QAOA devreleri ve simülasyon deneyleri                     |
| **IBM Runtime**                  | Sağlayıcı bağlantısı tamamlandığında gerçek kuantum cihazı deneyleri            |
| **Sunucu kimlik servisi**        | E-posta/şifre, hesap ve rol onayı, güvenli oturum, e-posta ile parola sıfırlama |

## Yazılım mimarisi

Frontend hesap ve operasyon verilerini API üzerinden ister. Kesikli bağlantılar aşağıdaki hedef mimaride henüz geliştirilecek sunucu bileşenlerini gösterir:

```mermaid
flowchart TD
    U["Yönetici · Planlamacı · Sürücü · Araştırmacı"] --> F["Next.js / React frontend"]
    F -. "Hedef: yetkili API" .-> A["FastAPI<br/>Oturum, roller ve iş kuralları"]
    A -.-> DB["PostgreSQL / PostGIS"]
    A -.-> W["Celery / Redis<br/>Optimizasyon görevleri"]
    W -.-> C["Klasik plan ve rota yaması üretimi"]
    C -.-> Q["QUBO / Ising modeli"]
    Q -.-> S["QAOA veya klasik alt çözücü"]
    S -.-> V["Bağımsız kısıt ve sürüm doğrulaması"]
    V -.-> P["Plan taslağı ve kullanıcı onayı"]
    P -.-> A
```

Optimizasyonun HTTP isteğini bekleten tek bir işlem yerine izlenebilir bir görev olarak yürütülmesi planlanır. Frontend; iş aşamalarını, iptal isteğini, sonuç taslağını ve yayımlama kararını ayrı gösterir. Bir sonuç güncel veri sürümüyle eşleşmiyorsa canlı plana uygulanmaz.

## Yeniliklerimiz ve araştırma hedefimiz

Araştırma odağımız, **dinamik ve heterojen araç rotalamada açık plan değişikliği bütçeleri altında taahhütleri koruyan QAOA tabanlı rota onarımıdır**. QAOA'nın araç rotalamada kullanılması tek başına özgünlük iddiamız değildir. Katkı hedefimiz aşağıdaki tasarım kararlarının birlikte tanımlanması ve kontrollü deneylerle değerlendirilmesidir.

### 1. Planı değiştirmenin açık bir sınırı olması

Planlamacı, mevcut müşterilerden en fazla kaçının araç atamasının değişebileceğini belirler. Bu **sert değişiklik bütçesi**, yalnız maliyete eklenen bir tercih ağırlığı olarak ele alınmaz. Örneğin bütçe iki ise yeni plan mevcut müşterilerden en fazla ikisini farklı bir araca atayabilir. Teslim edilmiş ve kilitli durakların korunması ayrıca denetlenir.

### 2. Çatışma bilgisine göre genişleyen onarım alanı

Yeni sipariş veya gecikme geldiğinde önce ilgili araçlar ve müşteriler çevresinde küçük bir onarım alanı oluşturulması hedeflenir. Mevcut adaylar yeterli değilse alan, kısıt çatışmalarından elde edilen bilgiyle genişletilir. Böylece hangi genişletmenin neden yapıldığı izlenebilir. Bir aday havuzunda çözüm bulunamaması, bütün rotalama probleminin çözümsüz olduğu anlamına gelmez.

### 3. Kuantum tarafında küçük ve açık bir seçim problemi

Klasik katman; sıralaması, kapasitesi, zamanlaması ve paket konumu doğrulanmış **tam rota yamaları** üretir. Her aday yama bir ikili değişkenle temsil edilir. QUBO modeli; yeni siparişlerin tam bir kez karşılanmasını, birlikte kullanılamayan yamaların seçilmemesini ve değişiklik bütçesini ifade eder. QAOA'nın görevi, bu adaylar arasındaki seçimi araştırmaktır.

Bu yaklaşımın kübit ihtiyacını tam filo kodlamasına göre azaltıp azaltmadığı, çözüm kalitesi ve aday üretim maliyetiyle birlikte ölçülecektir. QAOA'nın geçerli veya en iyi çözümü mutlaka bulduğu varsayılmayacaktır.

### 4. Kuantum katkısının ayrı ölçülmesi

Aynı aday havuzu üzerinde QAOA, klasik tam sayım veya MILP ve simulated annealing karşılaştırılacak; bütün sistem ayrıca güçlü klasik rota çözücüleriyle değerlendirilecektir. Böylece klasik hazırlıktan gelen iyileşme ile kuantum alt çözücüsünün etkisi ayrılabilecektir. Uygulanabilirlik oranı, amaç değeri, plan değişikliği sayısı, toplam süre ve kuantum kaynak tüketimi birlikte raporlanacaktır.

### 5. Araştırma sonucundan operasyon kararına kontrollü geçiş

Sonuç önce bağımsız doğrulayıcıdan geçecek ve taslak olarak sunulacaktır. Yetkili kullanıcı onayı, güncel veri sürümü ve geçerli kısıtlar sağlanmadan yayımlama yapılmayacaktır. Araştırmacı deneyleri anonim veri üzerinde, canlı operasyon planından ayrı yürütülecektir.

**Bu başlıklar önerilen katkılardır.** Literatürde ilk olma, kuantum üstünlüğü veya kanıtlanmış maliyet avantajı iddiası için literatür değerlendirmesi ve deneysel sonuçlar gerekir. Mevcut frontend; bütçe, kilitler, sürüm kontrolü, deney ayrımı ve kullanıcı onayı akışlarının prototipini sağlar. Çatışmaya dayalı genişletme ve gerçek QUBO/QAOA çözücüleri backend araştırma aşamasındadır.

## Ekranlar ve kullanıcı rolleri

| Rol                    | Erişim kapsamı                                                                             |
| ---------------------- | ------------------------------------------------------------------------------------------ |
| **İşletme yöneticisi** | Operasyon, filo, depo/işletme ayarları, kullanıcılar ve rol atamaları                      |
| **Planlama sorumlusu** | Siparişler, filo görüntüleme, rota planlama, yeniden planlama, iş takibi ve yayımlama      |
| **Sürücü**             | Yalnız atanmış aracın rotası ve kendi teslimat bildirimleri                                |
| **Araştırmacı**        | Anonim deneyler ve karşılaştırmalar; canlı planı inceleme/yayımlama ayrıca yetkilendirilir |

Ana ekranlar; günlük operasyon, siparişler ve CSV aktarımı, filo, rota planlama, yeniden planlama, işler, deney laboratuvarı, sürücü, ayarlar, kullanıcılar ve profildir. Giriş, hesap desteği ve yetkisiz erişim sayfaları da bulunur. Oturum süresini sunucu belirler; süre dolması, yenileme ve çıkış akışları profil ekranından yönetilir.

## Proje dizini

```text
frontend/                     Next.js web uygulaması
  src/app/                    Sayfalar, yerleşim ve stiller
  src/components/             Ekranlar, formlar, harita ve oturum katmanı
  src/lib/                    Tipler, rol politikaları, API ve boş başlangıç durumu
  public/fonts/               Yerel font dosyaları ve lisansı
  tests/                      Birim testleri
    e2e/                      Playwright tarayıcı testleri
backend/                      Backend geliştirmesi için iskelet
  app/api/                    API uçları
  app/auth/                   Kimlik ve oturum
  app/domain/                 İş kuralları
  app/database/               Veri erişimi
  app/optimization/classical/ Klasik planlama
  app/optimization/quantum/   QUBO ve QAOA
  tests/                      Backend test alanı
docs/                         Teknik belgeler
outputs/                      Genel proje raporu
playwright.config.ts          Tarayıcı testi yapılandırması
package.json                  Ortak çalıştırma komutları
```

## Doğrulama

Komutları proje ana klasöründe çalıştırın:

```sh
npm run lint
npm run typecheck
npm test
npm run test:e2e
npm run build
```

Birim testleri alan kurallarını, veri aktarımını, rol politikalarını ve kalıcılığı kapsar. Tarayıcı testleri; masaüstü/mobil görünüm, giriş ve oturum, rol erişimleri, kullanıcı yönetimi, sipariş aktarımı, plan taslağı/yayımlama, eski sürümün reddi ve sürücü bildirimlerini doğrular.

Playwright yapılandırması sistemdeki **Microsoft Edge** tarayıcısını kullanır. Edge yoksa `playwright.config.ts` içindeki `channel: 'msedge'` seçimini kaldırıp `npx playwright install chromium` komutuyla Chromium kurabilirsiniz. Test sunucusu 3100 portunu kullanır; rapor ve ekran görüntüleri `work/frontend-qa/` altında oluşur. Görsel düzenleme sonrasında masaüstü ve mobil ekranların ayrıca incelenmesi önerilir.

## Belgeler ve geliştirme sırası

- [Genel proje raporu ve kaynakça](outputs/Quantum_Smart_Delivery_Planner_Genel_Proje_Raporu.docx)
- [Frontend ekranları ve API sözleşmesi](docs/FRONTEND.md)
- [Kullanıcı rolleri, oturum ve yetki sözleşmesi](docs/ROLES_AND_AUTH.md)
- [Backend kapsamı ve ilk iş paketi](backend/README.md)

Sıradaki geliştirme aşaması; e-posta/şifre doğrulama ve sıfırlama servisi, işletme/rol kapsamlı API ve PostgreSQL veri modelidir. Ardından klasik planlama, bağımsız doğrulayıcı, QUBO modeli ve QAOA deneyleri eklenecektir. Böylece arayüz prototipinden ölçülebilir ve tekrarlanabilir bir araştırma sistemine ilerlenmesi hedeflenir.

## Lisans

Proje [GNU GPL v3](LICENSE) lisansı altında sunulur. Kullanılan kütüphane, yazı tipi ve harita verilerinin kendi lisans ve atıf koşulları ayrıca geçerlidir.
