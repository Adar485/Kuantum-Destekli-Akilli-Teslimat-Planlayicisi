# API uç noktaları

Üretilen sözleşme: [openapi.json](openapi.json). Temel adres: http://127.0.0.1:8000/api/v1.

| Yöntem | Yol | İşlem |
|---|---|---|
| POST | /api/v1/auth/change-password | Change Password |
| GET | /api/v1/auth/csrf | Get Csrf |
| POST | /api/v1/auth/forgot-password | Forgot |
| POST | /api/v1/auth/login | Login |
| POST | /api/v1/auth/logout | Logout |
| GET | /api/v1/auth/me | Me |
| PATCH | /api/v1/auth/profile | Profile |
| POST | /api/v1/auth/refresh | Refresh |
| POST | /api/v1/auth/register | Register |
| GET | /api/v1/auth/registration-organizations | Registration Organizations |
| POST | /api/v1/auth/reset-password | Reset Password |
| GET | /api/v1/auth/session | Session |
| POST | /api/v1/auth/verify-email | Verify Email |
| GET | /api/v1/datasets | Datasets |
| POST | /api/v1/datasets | Create Dataset |
| GET | /api/v1/datasets/{identity} | Dataset |
| GET | /api/v1/depot | Get Depot |
| PUT | /api/v1/depot | Put Depot |
| POST | /api/v1/driver/delay | Delay |
| GET | /api/v1/driver/route | Route |
| POST | /api/v1/driver/stops/{identity}/delivered | Delivered |
| GET | /api/v1/events | List Events |
| POST | /api/v1/events | Create Event |
| POST | /api/v1/experiments | Create Experiment |
| GET | /api/v1/experiments | Experiments |
| POST | /api/v1/experiments/runs | Experiment Run |
| GET | /api/v1/experiments/runs/{identity} | Experiment Get |
| POST | /api/v1/experiments/runs/{identity}/cancel | Experiment Cancel |
| GET | /api/v1/experiments/runs/{identity}/events | Stream |
| GET | /api/v1/experiments/{identity} | Experiment |
| GET | /api/v1/frontend-state | State |
| GET | /api/v1/health | Health |
| GET | /api/v1/locations/reverse | Reverse |
| GET | /api/v1/locations/search | Search |
| GET | /api/v1/locations/tiles/{z}/{x}/{y}.png | Tile |
| POST | /api/v1/order-imports | Json Import |
| GET | /api/v1/orders | List Orders |
| POST | /api/v1/orders | Create Order |
| POST | /api/v1/orders/import | Csv Import |
| GET | /api/v1/orders/{identity} | Get Order |
| PATCH | /api/v1/orders/{identity} | Patch Order |
| DELETE | /api/v1/orders/{identity} | Delete Order |
| GET | /api/v1/plan-versions | Plan Versions |
| GET | /api/v1/plan-versions/{identity} | Plan Version |
| POST | /api/v1/plan-versions/{identity}/publish | Publish |
| POST | /api/v1/plan-versions/{identity}/reject | Reject |
| GET | /api/v1/plan-versions/{identity}/road-geometry | Road Geometry |
| PATCH | /api/v1/plan-versions/{identity}/route-stops | Reorder |
| POST | /api/v1/planning-runs | Frontend Create |
| GET | /api/v1/planning-runs/{identity} | Frontend Get |
| POST | /api/v1/planning-runs/{identity}/cancel | Frontend Cancel |
| GET | /api/v1/planning-runs/{identity}/events | Stream |
| GET | /api/v1/plans/active | Active Plan |
| GET | /api/v1/quantum/capabilities | Capabilities |
| GET | /api/v1/registration-requests | Registration Requests |
| POST | /api/v1/registration-requests/{identity}/approve | Approve Registration |
| POST | /api/v1/registration-requests/{identity}/reject | Reject Registration |
| GET | /api/v1/route-report.pdf | Route Report Pdf |
| POST | /api/v1/runs | Create Run |
| GET | /api/v1/runs | List Runs |
| GET | /api/v1/runs/{identity} | Get Run |
| DELETE | /api/v1/runs/{identity} | Delete Run |
| POST | /api/v1/runs/{identity}/cancel | Cancel Run |
| GET | /api/v1/runs/{identity}/patches | Patches |
| GET | /api/v1/runs/{identity}/quantum | Quantum |
| GET | /api/v1/settings | Get Settings |
| PUT | /api/v1/settings | Put Settings |
| PATCH | /api/v1/settings | Frontend Settings |
| GET | /api/v1/users | Users |
| POST | /api/v1/users | Create User |
| POST | /api/v1/users/invitations | Invite |
| PATCH | /api/v1/users/{identity} | Patch User |
| GET | /api/v1/vehicles | Vehicles |
| POST | /api/v1/vehicles | Create Vehicle |
| GET | /api/v1/vehicles/states | Vehicle States |
| PATCH | /api/v1/vehicles/{identity} | Patch Vehicle |
| DELETE | /api/v1/vehicles/{identity} | Delete Vehicle |

Toplam 77 HTTP işlemi. SSE uçları aynı çalıştırmayı izler; yeni iş başlatmaz.

## İstek ve yanıt kuralları

- Değiştiren isteklerde X-CSRF-Token; sipariş, olay ve çalıştırma oluşturmada UUID Idempotency-Key kullanılır.
- GET /auth/csrf ile token alınır. Girişten sonra yeni session yanıtındaki csrfToken kullanılmalıdır.
- Oturum qsdp_session HttpOnly çerezidir. Authorization başlığına JWT koymak bu sözleşmenin parçası değildir.
- Liste yanıtları items, total, page, page_size alanlarını taşır. page_size en fazla 200'dür.
- Kanonik API gram, cm³, saniye, metre; frontend uyum uçları kg, m³, dakika ve km kullanır.
- Hata gövdesi: error.code, error.message, error.details; eski istemci için detail alanı da bulunur.
- PUT tam yapılandırma, PATCH kısmi güncellemedir. Bilinmeyen istek alanları 422 üretir.
- If-Match değeri işletme revision sayısıdır. expected_active_version ise aktif planın version_no veya UUID değeridir.
- counts_top histogramı kısaltabilir; returned_shots ve counts_truncated alanlarını final_shots ile birlikte okuyun.
- Araştırma verileri POST /datasets ile alınır. İsimler/adresler kaldırılır ve UUID'ler yeniden üretilir; koordinatların korunması tam anonimlik garantisi vermez.
- POST /experiments aynı snapshot ve kalıcı aday havuzundan EXACT, QAOA, SIMULATED_ANNEALING, RANDOM_SAMPLING koşullarını üretir.
- Deney çalıştırmaları canlı plan taslağı oluşturmaz ve yayımlanamaz.

Swagger: /docs. Şema: /openapi.json. /api yolları eski istemciler için belgelenmeyen uyumluluk takma adlarıdır.
