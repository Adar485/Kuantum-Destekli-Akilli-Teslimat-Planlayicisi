# Sipariş, filo, iş geçmişi ve profil güncellemeleri

- Sipariş numarası yeni siparişlerde, düzenlemede ve CSV aktarımında tam 12 ASCII rakamdır. Metin olarak saklanır; baştaki sıfırlar korunur. Eski kayıtların numaraları migration ile değiştirilmez; eski bir sipariş düzenlenirken geçerli numara girilmelidir.
- Sipariş iptali DELETE /orders/{id} üzerinden yapılır ve sipariş operasyon listesinden kaldırılır. Yüklenmiş/teslim edilmiş siparişler iptal edilmez. İptal olayı ve satır, değişmez plan geçmişinin ilişkileri için korunur; UI iptal edilmiş satırları göstermez.
- Araç silme DELETE /vehicles/{id} ile filo dışına çıkarır, planlamaya kapatır ve sürücü atamasını kaldırır. Güncel/yaklaşan yayımlanmış planda kullanılan veya üzerinde paket bulunan araçlar önce operasyon dışına alınmalıdır. Silinen aracı içeren yayımlanmamış taslaklar reddedilir; geçmiş ilişkiler korunur. Arşiv satırı geçmiş planların yabancı anahtarlarını korur; silinmiş araca tekrar sürücü atanamaz.
- Bitmiş işler DELETE /runs/{id} ile iş geçmişinden kaldırılır. Devam eden iş önce iptal edilip sonlanmalıdır. Sonuç planı, araştırma ölçümleri ve kaynak ilişkileri silinmez.
- Profilde POST /auth/change-password mevcut şifreyi doğrular; yeni şifre 12–128 karakter olmalı ve farklı olmalıdır. Mevcut oturum korunur, diğer oturumlar ve kullanılmamış hesap bağlantıları iptal edilir. Beş yanlış denemeden sonra beş dakika beklenir.
- İl ve ilçe bağlı seçimlerdir; il değişince ilçe ve konum onayı temizlenir. Backend il/ilçe eşleşmesini denetler. Önceki kayıtlar korunur; il otomatik tahmin edilmez.
- Ayarlardaki Veri bağlantısı teknik tanıtım kartı kaldırılmıştır.

0006_operations_updates migration’ı orders.city, vehicles.deleted_at ve optimization_runs.hidden_at alanlarını ekler. Yerel AUTO_MIGRATE=true ayarında API yeniden başlatılınca uygulanır. Veritabanı yeniden oluşturulmaz.

[Harita kurulumu ve güncel davranış](MAP_LOCATION_SELECTION.md).

- Araç vardiyası ve depo çalışma saati planlamayı **sınırlamaz**; plan her saatte yapılabilir. Planlama başlatılırken önce **Dağıtım başlangıç saati** sorulur (zorunlu, varsayılan yok). Araçlar depodan tam bu saatte çıkar (`distribution_start_time`, `HH:MM`, Europe/Istanbul); planı yaptığınız an başlangıç sayılmaz ve yeniden planlamanın devam saati de bu saattir. Seçili bir siparişin teslimat saat aralığı bu saatten önce bitiyorsa istek kuyruğa alınmadan `422 DISTRIBUTION_START_TOO_LATE` ile reddedilir; mesaj başlangıç saatini ve ilgili sipariş kodlarını listeler. Yalnızca sipariş teslimat saat aralıkları bağlayıcıdır. `shift_start/shift_end/open_time/close_time` alanları yalnızca API uyumluluğu için saklanır. Başlangıç saati olmayan deneyler ilk teslimat penceresine yetişecek şekilde başlar.
- Yeniden planlamada, seçili siparişlerden PLANNED olup araca yüklenmemiş ve kilitlenmemiş olanlar mevcut rotadan çıkarılır ve yeni sipariş gibi her zaman baştan planlanır; böylece planlanmış siparişler başka rotalar için de kullanılabilir. Yüklü, teslim edilmiş ve kilitli duraklar korunur.
