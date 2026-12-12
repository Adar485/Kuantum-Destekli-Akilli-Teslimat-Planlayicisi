# Haritadan sipariş ve depo konumu seçimi

## Kullanım

1. Sipariş formunda açık adresi ve ilçe/bölgeyi yazın. Bina, kat, daire ve teslimat açıklamalarını açık adreste koruyun.
2. **Alıcı adresini haritadan seç** düğmesine basın.
3. **Adresi ara** ile eşleşmeleri görüntüleyin ve uygun sonucu seçin. Arama Türkiye ile sınırlandırılmıştır; otomatik bina doğruluğu garantisi vermez.
4. Gerçek sokak haritasında bina girişine tıklayın veya işareti sürükleyin. Klavyeyle haritayı kaydırıp **Haritanın merkezini seç** düğmesini de kullanabilirsiniz.
5. **Bu konumu kullan** ile noktayı onaylayın, ardından siparişi kaydedin. Konum seçilmeden yeni sipariş kaydedilmez.
6. Açık adres veya ilçe değişirse eski seçim geçersiz olur; yeniden nokta seçin. Pencereyi iptal etmek önceki onaylı seçimi değiştirmez.

Depo için **Ayarlar → Depoyu haritadan seç** akışını kullanın, ardından **Ayarları kaydet** düğmesine basın. Önceden kayıtlı depo ve doğrulanmış sipariş noktaları korunur. CSV içe aktarmasından gelen doğrulanmamış siparişler düzenleme ekranında tek tek haritadan onaylanır.

## Mimari ve anahtar

- `LocationField` / `LocationPicker`: sipariş ve depo için ortak, istemcide yüklenen MapLibre bileşeni.
- Harita zemini: Geoapify osm-carto raster haritası. Görseller oturum gerektiren backend harita proxy’sinden alınır; doğrudan tile.openstreetmap.org kullanılmaz. Geoapify anahtarı tarayıcıya verilmez.
- Adres araması: FastAPI → Geoapify HTTPS API. `backend/.env` içindeki `GEOAPIFY_API_KEY` yalnız sunucuda okunur; frontend ortam değişkenine veya Git'e eklenmez.
- `GET /api/v1/locations/tiles/{z}/{x}/{y}.png`: yönetici ve sürücü oturumlarıyla gerçek harita görselleri.
- `GET /api/v1/locations/search?q=...`: yönetici oturumuyla, en fazla 5 Türkiye adres eşleşmesi.
- `GET /api/v1/locations/reverse?lat=...&lng=...`: yönetici oturumuyla seçilen noktaya yakın adres önerisi. Bu öneri açık adresi otomatik olarak değiştirmez.
- API yanıtı yalnız `lat`, `lng`, `label`, `district` alanlarını içerir.
- Enlem ve boylam kullanıcı formundan kaldırılmıştır; mevcut API/SQLAlchemy/PostGIS konum alanlarına yazılmaya devam eder. İl bilgisi için 0006 migration’ı uygulanır.
- Siparişin `locationVerified=true` değeri kullanıcının harita onayını belirtir; bir harita sağlayıcısının bağımsız doğrulaması değildir.
- Mesafe matrisi ve rota optimizasyonu OSRM/PostGIS/PyVRP/QAOA üzerinden sürer. Geoapify'ın rota optimizasyon servisi kullanılmaz.

## İşletim ve sınırlar

Anahtarı ekledikten sonra backend'i yeniden başlatın. Frontend anahtarı veya veritabanı sıfırlama gerekmez. Güncel bağımlılıklar npm ci ile kurulur.

Adres araması düğmeyle yapılır; her tuş basımında istek gönderilmez. Ters adres araması, işaret hareketi bittikten 650 ms sonra yapılır. Eski isteklerin yanıtları yeni seçimi değiştirmez. Arama kullanılamasa bile çalışan haritada elle nokta seçilebilir; ters adres aramasının başarısız olması seçilen koordinatları silmez.

Her API sürecinde en fazla 256 arama girdisi 10 dakika boyunca işletme bazında ayrılmış önbellekte tutulur. Önbellek dışı aramalar için toplam 4 istek/saniye ve kullanıcı başına 20 istek/dakika sınırı vardır. Çok süreçli dağıtımda bu sayaçlar ortak değildir; canlı ortamda paylaşılan sınırlandırma gerekir. Bu sınırlar sağlayıcının günlük kotasını artırmaz; kota sağlayıcı panelinden izlenmelidir.

Harita, adres arama ve canlı iş akışı kimlik doğrulamasında kısa ömürlü veritabanı oturumu kullanılır. Doğrulama tamamlanınca bağlantı havuza döner; sağlayıcıyı beklerken veya SSE verisi gönderirken bağlantı tutulmaz. Oturum ve rol yetkisi her istekte yeniden denetlenir.

Harita proxy’si sağlayıcıya yaklaşık 3 istek/saniye ile çıkar; en fazla 128 görseli 1 saat önbellekte tutar. Oturum kontrolünden sonra tarayıcıya `private, max-age=3600` başlığı gönderilir. 403/kota/bağlantı hatalarında kullanıcıya hata gösterilir; gizli anahtar veya sağlayıcı yanıt gövdesi iletilmez. Aynı Geoapify hesabının harita ve arama kotası kullanılır.

Genel bakış ve rota ekranlarında gerçek harita varsayılandır. Depo, doğrulanmış siparişler ve yayımlanmış planın durakları kullanılır; görünüm bu koordinatlara otomatik sığdırılır. İstanbul’a sabit şema kaldırılmıştır. Yol geometrisi otomatik yüklenir ve araç rengiyle kesintisiz çizilir. Yol geometrisi yoksa düz bağlantı çizilmez; yeniden deneme gösterilir. [Yol rotası ayrıntıları](ROAD_ROUTES.md). Araçların canlı GPS konumu olduğu iddia edilmez.

İl/ilçe listeleri `turkey-neighbourhoods@4.0.3` paketinden üretilmiştir (MIT). 81 ilin yalnız il/ilçe verisi frontend ve backend’e alınır; mahalle veri kümesi tarayıcı paketine eklenmez. Kaynak paket güncellendiğinde `npm run data:provinces` ile yeniden üretilir. Kaynak: https://www.npmjs.com/package/turkey-neighbourhoods .


## Resmî kaynaklar

- [Geoapify adres arama](https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/)
- [Geoapify ters adres arama](https://apidocs.geoapify.com/docs/geocoding/reverse-geocoding/)
- [Geoapify fiyat ve kota bilgileri](https://www.geoapify.com/pricing/)
- [OpenStreetMap harita kullanım politikası](https://operations.osmfoundation.org/policies/tiles/)
- [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/)
