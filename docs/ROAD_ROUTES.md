# Planlanan rotanın yollar üzerinde gösterilmesi

Planlayıcı (ilk planda PyVRP/HGS veya doğrudan QAOA, yeniden planlamada QUBO çözücüsü) araçları ve durak sırasını belirler. Harita bu sabit sıranın yolları takip eden geometrisini ayrı bir okuma isteğiyle yükler.

## Kullanım

**Rotalar → Plan oluştur** ekranında kullanmak istediğiniz araçları ve teslim edilecek siparişleri işaretleyin. Aynı seçim klasik ve kuantum yöntemlerine uygulanır. Birden fazla araç seçtiğinizde planlayıcı siparişleri bu araçlar arasında dağıtabilir. Haritada yalnızca teslimat atanan araçlar için rota görünür. Yayımlanmış bir planı güncellerken kilitsiz sipariş ve araçları yeniden seçebilirsiniz. Yüklü veya teslim edilmiş siparişlerin araçları ve kilitli duraklara kadar olan sıra korunur. Çıkarılan siparişler yeni plan yayımlandığında plan bekliyor durumuna döner.

Birden fazla araç seçildiğinde her aracın yolu ve durak işaretleri aynı renktedir. Depoya dönüş o aracın renginde kesikli çizilir. Tek araç seçildiğinde her siparişin yol parçası ayrı renktedir ve depoya dönüş gridir. Rotalar arasında filtreleme yaparken renkler korunur. Genel bakış haritası ayrıca plan bekleyen siparişleri gösterir.

Gün içi yeniden planlamada rota kartındaki **Kalan süre**, kartta belirtilen saatten aracın son depo dönüşüne kadar olan planlı süreyi gösterir. İlk planda kart, yükleme ve teslimat hizmeti dahil tahmini tur süresini gösterir.

Mevcut yayımlanmış planların yeniden oluşturulması gerekmez. Bu görselleştirme durak sırasını, yayımlanmış planın toplamlarını, teslimat saatlerini veya fiziksel yük atamalarını değiştirmez. Önceki plan yaklaşık mesafe matrisiyle hazırlanmışsa haritada yaklaşık hesap uyarısı gösterilir. Yol çiziminin gelmesi önceki optimizasyonun gerçek yol matrisiyle tekrar çözüldüğü anlamına gelmez.

## API ve sağlayıcı

`GET /api/v1/plan-versions/{identity}/road-geometry?vehicle_id={uuid}`

- Yönetici kendi işletmesinin planlarını; sürücü yalnız bugünkü yayımlanmış planda kendi aracının yollarını alabilir.
- İstek önce kimlik ve işletme kapsamını denetler. Durakların **plan sürümünde kayıtlı** koordinatları sıra numarasıyla alınır; güncel depo/sipariş adresleriyle eski plan değiştirilmez.
- DB bağlantısı dış servis çağrısından önce bırakılır.
- Kayıtlı bütün rota çizgisi sipariş sınırlarını güvenilir biçimde vermez. Sipariş yol parçaları için izin listesindeki OSRM `route/v1/driving` çağrısı yapılır. OSRM, steps=true ile her ardışık durak için gerçek yol adımlarını döndürür. OSRM hata/zaman aşımında mevcut backend `GEOAPIFY_API_KEY` ile Geoapify Routing kullanılır.
- Geoapify'a `optimize_stops=false` gönderilir. Harita sağlayıcısı teslimat sırasını yeniden optimize etmez. OSRM `route` hizmeti kullanılır; sıralamayı değiştirebilen `trip` hizmeti kullanılmaz.
- Koordinat sırası OSRM/GeoJSON için boylam–enlem, Geoapify waypoint parametresinde enlem–boylamdır.
- Geoapify yanıtındaki yol parçası sayısı ve uçları ardışık duraklarla karşılaştırılır. Bina girişi ile yol arasındaki mesafe için 500 metre tolerans uygulanır. Yalnız bütün rota geometrisi mevcutsa bu rota araç görünümünde araç renginde, sipariş görünümünde gri çizilir.
- Çıktı dalga başına `route_id`, `vehicle_id`, `wave_no`, `geometry`, `provider`, `error`, `legs` ve plan için `plan_version`, `matrix_provider` içerir. LineString ve MultiLineString desteklenir. Her leg from_sequence, to_sequence, order_id (depoya dönüşte null), stop_type ve gerçek yol geometry alanını taşır. Hata durumunda geometri null olur; eski kayıtlı geometri varsa tarafsız fallback olarak korunabilir.
- Başarılı geometri işletme/koordinat/sunucu adresine göre 1 saat, en fazla 64 girdiyle API belleğinde önbelleğe alınır. Her istekte yetki yeniden denetlenir. API yeniden başlatılınca önbellek yeniden dolar.
- Sağlayıcı çağrıları sınırlıdır: sunucuda en fazla 4 geometri çözümü, istek başına en fazla 2 dalga, tarayıcıda en fazla 2 araç aynı anda işlenir. Bir dalgada 80 waypoint sınırı vardır; aşım açık hata verir.
- Yeni tablo veya migration gerekmez. Yayımlanmış route/plan satırları değiştirilmez; mevcut değişmezlik korumaları sürer.

## Kaynaklar

- [OSRM Route service](https://project-osrm.org/docs/v5.24.0/api/#route-service)
- [Geoapify Routing API](https://apidocs.geoapify.com/docs/routing/)

Gerçek yol servisiyle mevcut yayımlanmış bir plandaki 4 waypoint için 440 yol koordinatı alındı. Otomatik testler sağlayıcı hatası/yedekleme, gizli anahtar, yetki kapsamı, değişmeyen durak sırası, açık DB bağlantısı tutulmaması ve tarayıcı yeniden deneme akışını denetler.

Renk sırası tüm kayıtlı plan üzerinden sunucuda hesaplanır; yalnız erişim izni olan yol parçalarının color_index değeri döner. Diğer sipariş kimlikleri açığa çıkmadan yönetici, sürücü ve araç filtrelerinde aynı sipariş aynı renkte kalır.

Haritadaki **Araç renkleri** veya **Sipariş renkleri** başlığını açarak renklerin karşılıklarını görebilirsiniz.
