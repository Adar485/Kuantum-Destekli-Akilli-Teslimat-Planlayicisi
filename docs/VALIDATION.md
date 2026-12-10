# Doğrulama kaydı

## 10 Aralık 2026 — e-posta sonrası yönetici başvuru incelemesi

- 46 backend testi gerçek PostgreSQL/PostGIS üzerinde geçti. Onay/red, doğrulanmamış hesabın engellenmesi, rolün yönetici tarafından belirlenmesi, tekrar kararın engellenmesi, çapraz işletme izolasyonu, sürücü erişiminin reddi ve eski davetle ret kararının aşılamaması test edildi.
- Onaylanan hesap, kayıt sırasında belirlediği şifreyle giriş yaptı; parola özeti değişmedi. Ret başka işletmenin üyeliğini devre dışı bırakmaz.
- Tek ve çok işletmeli eski kayıt geçişleri dış transaction altında downgrade/upgrade ile test edildi. Belirsiz kayıtlar birden çok işletmeye açıklanmadı.
- 17 frontend birim testi ve 10 hesap/başvuru tarayıcı senaryosu geçti. Onay/red senaryoları mobilde de kontrol edildi; işlem düğmeleri yatay kaydırma olmadan görünür.
- TypeScript, ESLint ve Ruff kontrolleri başarılı. Next.js üretim derlemesi tamamlandı.
- Sıfırdan PostGIS kurulumu 0001..0005 migration zinciriyle doğrulandı; 27 uygulama tablosu ve sıfır ORM şema farkı.
- Güncel OpenAPI ve alan sözlüğü üretildi: 67 HTTP işlemi. Yeni kayıt/başvuru uçları ve org_id alanı belgelendi.
- quantum_delivey üzerine 0005_registration_requests uygulandı. Mevcut şifreler, hesap durumları ve operasyon kayıt sayıları korundu. Önceden doğrulanmış hesap için 1 bekleyen başvuru oluştu; hiçbir hesap otomatik onaylanmadı.
- Test ayarları gerçek SMTP hesabından ayrıldı; otomatik testler gerçek e-posta göndermedi. Kullanıcının SMTP ayarları değiştirilmedi.

## 10 Aralık 2026 — iki rollü güncelleme

- Python 3.10 ile gerçek PostgreSQL/PostGIS üzerinde 37 backend testi geçti.
- 17 frontend birim testi geçti. TypeScript, ESLint, Ruff ve Next.js üretim derlemesi başarılı.
- Son Playwright koşusunda 12 tarayıcı senaryosu 48,4 saniyede geçti ve süreç exit 0 ile tamamlandı. Yönetici operasyon ekranları, sürücü kısıtları, iki seçenekli kayıt, hesap akışları ve mevcut sıcak cam tema doğrulandı.
- Varsayılan Windows webServer kapanışında bekleme görüldüğünden, son tarayıcı koşusu mevcut 3100 test sunucusunu kullanan work/two-role.playwright.config.ts üzerinden çalıştırıldı. Önceki bekleyen test başlatıcısı ayrıca durduruldu.
- Yeni test veritabanında PostGIS sonrası 0001 → 0004 kurulum zinciri tamamlandı; Alembic/ORM şema farkı sıfır.
- Eski PLANNER/RESEARCHER kayıtlarıyla downgrade → upgrade veri dönüşümü test edildi. Kimlikler, parola özetleri, etkinlik ve davet durumları korundu. Değişen kullanıcıların oturumları iptal edildi, sürücü oturumu korundu; dönüşüm audit kayıtları oluştu.
- quantum_delivey veritabanına 0004_two_roles uygulandı. Mevcut iki hesabın kimlikleri, parola özetleri, etkinlik/doğrulama durumları ile üyelik durumları karşılaştırılarak korunduğu doğrulandı. Sipariş, araç, plan, rota ve durak kayıt sayıları değişmedi.
- Güncel model 26 uygulama tablosu ve 63 belgelenmiş HTTP işlemi içeriyor. Rol değerleri yalnız ADMIN/DRIVER; bağımsız yayımlama izin alanı kaldırıldı.
- SMTP teslimi ve gerçek IBM cihaz çalıştırması bu rol güncellemesinde yapılmadı. Testler için kullanılan 55432 PostgreSQL süreci kapatıldı; kullanıcı veritabanının 5432 servisine müdahale edilmedi.

## Önceki doğrulamalar


Tarih: 29 Kasım 2026. İşlemler masaüstündeki proje klasöründe yapıldı. Kullanıcının 5432 portundaki gerçek veritabanı yerine, proje work klasöründe 55432 portunda çalışan ayrı PostgreSQL 18 / PostGIS 3.7 test kümesi kullanıldı.

## Geçen kontroller

| Kontrol | Sonuç |
|---|---|
| Backend tam pytest çalıştırması | 26 geçti |
| Son teslimat-zamanı düzeltmesinden sonraki rota testleri | 4 geçti; biri yeni regresyon testi |
| Frontend Node birim testleri | 17 geçti |
| TypeScript ve Next.js üretim derlemesi | Geçti; e-posta doğrulama sayfası dahil |
| ESLint ve Ruff | Geçti |
| Yeni veritabanına kurulum | 26 uygulama tablosu oluşturuldu |
| Ayrı migration / uygulama rolleri | Migration sahibi ve sınırlı uygulama rolüyle doğrulandı |
| Tekrar migration / başlangıç | Mevcut kontrol kaydı korundu |
| Upgrade → downgrade → upgrade | Geçti |
| Alembic ORM/şema farkı | Yeni işlem saptanmadı |
| OpenAPI üretimi | 63 HTTP işlemi; istek/yanıt ve hata şemaları |
| Gerçek tarayıcı + API + ayrı işçi | Giriş, ayar, araç, sipariş, kullanıcı, plan üretimi ve yayımlama geçti |
| Oturum çerezi | Gerçek tarayıcıda HttpOnly ve SameSite=Strict doğrulandı |

Backend testleri gerçek PostgreSQL/PostGIS ve gerçek Qiskit/Aer yürütmesi kullanır. Standart/warm-start, statevector/shot/noisy kipleri, bit sırası, QUBO–Ising eşitliği, shot bütçesi, ortak aday havuzu ve kontrol yöntemlerinin örnek sayıları denetlendi.

Frontend'in mevcut 12 Playwright senaryosunun test adımları geçti. Windows'ta test sunucusunun kapanışını bekleyen runner sonlandırıldığı için bu çalıştırmaya başarılı süreç çıkışı atfedilmedi. Buna ek olarak, mock API kullanmayan ayrı tarayıcı akışı başarıyla tamamlandı; sayfa JavaScript hatası saptanmadı.

## Dış servisler ve yerel ayarlar

Gerçek SMTP teslimi ve gerçek IBM cihaz yürütmesi bu doğrulamanın parçası değildir. E-posta outbox mantığı sahte SMTP alıcısıyla test edildi; gerçek e-posta gönderilmedi. Yol matrisi için PostGIS yedeği gerçek veritabanında denetlendi; OSRM ağ hizmetinin çalışması garanti edilmez.

Gerçek işletme veritabanının adı, kullanıcıları ve parolaları backend/.env içinde operatör tarafından yapılandırılmalıdır. Kurulum dosyaları hazırdır; yerel kullanıcı bilgileri tahmin edilerek gerçek veritabanına yazılmadı.

Test için açılan frontend, API ve işçi süreçleri kapatıldı. 3000 portu kapalı tutuldu. Geçici Python test ortamı ve test kümesi Git dışındaki work klasöründedir; kullanıcı kurulumunda venv zorunluluğu yoktur.

## Python 3.10 uyarlaması — 29 Kasım 2026

Kullanıcının mevcut Python 3.10 tercihi üzerine paket kilitleri, enum sınıfları, UTC/Z tarih ayrıştırması ve PowerShell komutları güncellendi. PyVRP 0.11.3, Aer 0.17.2, NumPy 2.2.6, SciPy 1.15.3 ve SQLAlchemy 2.0.58 kullanılır. PyVRP'nin bu sürümünde depoda yükleme süresi her depo çıkışında kenar süresine eklenir. Çoklu yükleme dalgaları korunur.

Python 3.10 Windows paketleri temiz, geçici bir test ortamına hazır wheel dosyalarıyla kuruldu. Bu araç ortamından kullanıcının paylaştığı Python 3.10.9 yolu görünmediği için testlerde proje work klasöründe Python 3.10.22 kullanıldı. Sistem Python kurulumu ve backend/.env dosyası değiştirilmedi.

Python 3.10 altında OpenAPI çıktısı 63 işlemi içerir; Alembic check ORM ile şema arasında yeni fark saptamadı. Ruff kontrolü geçti. IBM donanımı ve gerçek SMTP teslimi bu uyarlama testinde çalıştırılmadı.

Sonuç: Python 3.10 test ortamında 29 backend testi geçti; bunlar gerçek PostgreSQL/PostGIS ve gerçek Aer çalıştırmalarını kapsar. Geçici test veritabanı sunucusu doğrulamadan sonra kapatıldı.

## Sanal ortam zorunluluğu olmadan ortak paket uyumu

Kullanıcının kurulum çıktısındaki TensorFlow, Gradio, google-genai ve IBM SDK sürüm kısıtları için paket kilitleri güncellendi. FastAPI 0.124.4, Pydantic 2.12.4, Starlette 0.50.0, HTTPX 0.28.1, NumPy 2.1.3, websockets 15.0.1 ve python-dateutil 2.9.0.post0 ile 29 backend testi geçti. Test ortamındaki 72 paket için bağımlılık denetimi uyumlu bulundu; çıktıda bildirilen beş kısıt ayrıca denetlendi. Diğer uygulamaların kendileri bu testte yürütülmedi. Kullanıcının yerel paketlerini güncellemesi için requirements.txt kurulumu yeniden çalıştırılmalıdır.
