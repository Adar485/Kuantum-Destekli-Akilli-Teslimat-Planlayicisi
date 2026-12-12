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
