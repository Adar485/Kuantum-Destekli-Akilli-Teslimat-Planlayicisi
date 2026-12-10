# Veritabanı ve ilişkiler

ORM kaynağı: [models.py](../backend/app/database/models.py). Alanlar: [DATABASE_FIELDS.md](DATABASE_FIELDS.md). Şema kurulumu Alembic ile yapılır; PostGIS yönetici tarafından önceden etkinleştirilir.

## Temel ilişkiler

```mermaid
erDiagram
  organizations ||--o{ memberships : contains
  users ||--o{ memberships : joins
  organizations ||--|| depots : owns
  organizations ||--|| system_settings : configures
  organizations ||--o{ vehicles : owns
  users o|--o| vehicles : drives
  organizations ||--o{ orders : receives
  plan_versions ||--o{ routes : contains
  vehicles ||--o{ routes : executes
  routes ||--o{ route_stops : orders
  orders o|--o{ route_stops : visited_in_versions
  vehicles ||--o{ vehicle_states : records
  plan_versions o|--o{ plan_versions : supersedes
  events o|--o{ optimization_runs : triggers
  optimization_runs o|--o| plan_versions : produces
  optimization_runs ||--o{ candidate_patches : evaluates
  optimization_runs ||--o| quantum_executions : records
  optimization_runs ||--o{ run_events : reports
  experiments ||--o{ optimization_runs : compares
  experiments o|--o| patch_pools : shares
  datasets o|--o{ experiments : supplies
  organizations ||--o{ registration_requests : receives
  users ||--o{ registration_requests : submits
  memberships ||--o{ registration_requests : reviews
  users ||--o{ auth_sessions : opens
  users ||--o{ action_tokens : requests
  action_tokens ||--o{ mail_outbox : dispatches
```

## Kalıcı tablolar

PDF'deki 16 çekirdek tablo: users, depots, vehicles, vehicle_states, orders, plan_versions, routes, route_stops, events, optimization_runs, experiments, candidate_patches, quantum_executions, travel_matrices, system_settings, audit_logs.

İşletme kapsamı ve güncel frontend için eklenen 11 tablo: organizations, memberships, auth_sessions, action_tokens, mail_outbox, login_attempts, datasets, patch_pools, idempotency_records, run_events, registration_requests.

## Tutarlılık kuralları

- İşletmeye bağlı kayıtlarda org_id bulunur. Çapraz ilişkilerde (org_id, id) bileşik yabancı anahtarlar farklı işletmelerin plan, araç ve siparişlerinin birleştirilmesini engeller.
- Kullanıcı adı küçük harftir ve benzersizdir. E-posta küçük harf olarak tutulur; üye rolü memberships üzerinden okunur. users.role ve memberships.role yalnız ADMIN/DRIVER kabul eder. Ayrı yayımlama izin sütunu yoktur.
- Araç sürücüsü aynı işletmenin DRIVER üyeliğine bağlıdır; araç başına tek sürücü ve sürücü başına tek araç vardır.
- Aynı işletme ve gün için tek PUBLISHED plan bulunur. Eski sürümler korunur.
- Rota anahtarı (plan_version_id, vehicle_id, wave_no), durak anahtarı (route_id, sequence) ile tekildir.
- DELIVERY durağı sipariş kimliği taşır; depo durakları sipariş taşımaz. Zaman ve negatif yük kuralları CHECK ile korunur.
- Yayımlanmış/süresi geçmiş plan bileşenlerinin değiştirilmesi tetikleyicilerle engellenir. Yayımlanmış durakta teslimat ve kilit güncellemesi sınırlandırılmış olarak yapılabilir.
- Araştırma snapshot ve aday havuzu UPDATE ile değiştirilemez. Araç durum geçmişi ve audit kayıtlarının güncellenmesi de engellenir.
- Ağırlık gram, hacim cm³, süre saniye, mesafe metredir. Coğrafi koordinat geography(Point,4326), gerçek yol geometrisi geography(LineString,4326) olarak tutulur.
- QUBO/ölçüm ve küçük snapshot yapıları JSONB; filtrelenen temel alanlar gerçek sütunlardır. Ham durum vektörü veritabanına yazılmaz.
- Konum alanları GiST, kuyruk ve işlenmemiş olaylar kısmi indeks kullanır.

İşletme erişimi API yetkilendirmesiyle uygulanır; PostgreSQL RLS politikası kurulmuş olduğu iddia edilmez. Bileşik FK'ler ilişkisel bütünlük katmanıdır.

## Migration akışı

`0001_extensions` PostGIS'i denetler. `0002_schema` 26 uygulama tablosunu ve indeksleri oluşturur. `0003_integrity_guards` tarihçe, araştırma girdisi ve sürücü rolü tetikleyicilerini kurar. `0004_two_roles` planlama/araştırma rollerini ADMIN ile birleştirir, değişen oturumları iptal eder ve publish_permission sütununu kaldırır. 0005_registration_requests başvuru ve yönetici kararlarını saklayan tabloyu ekler; güncel uygulama tablosu sayısı 27 olur.

Startup migration işlemi advisory lock kullanır. Yeni şema eklenir; mevcut veriler her başlangıçta silinmez. Başlangıçta veritabanı oluşturmak veya bir PostGIS Windows kurulumunu otomatik yapmak uygulamanın görevi değildir.

Yalnız kod güncellemesiyle yeni tablo/sütun eklemek için yeni Alembic migration gerekir. ORM modelini değiştirmek mevcut veritabanını tek başına güncellemez.

registration_requests işletme/kullanıcı başına tekildir. Başvuru rolü, durum, verilen rol, inceleyen yönetici, karar zamanı ve ret gerekçesi tutulur. İnceleyen yönetici aynı işletmenin üyeliğine bileşik yabancı anahtarla bağlıdır. Karar alanlarının durumla tutarlılığı CHECK ile korunur.
