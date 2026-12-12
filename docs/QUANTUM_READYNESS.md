# Kuantum ve harita güncellemesinin kapsamı

## Uygulanan yazılım

- Harita, çok araçlı seçimlerde yolları araçlara göre, tek araçlı seçimlerde siparişlere göre renklendirir. Sunucu renk sırasını sürücünün erişebileceği durakları filtrelemeden önce belirler. İşaretçiler ve harita açıklaması aynı renkleri kullanır.
- İlk QAOA planı klasik rota gerektirmez. Büyük girdiler süre/atış sınırları altında ölçülmüş alt problem sonuçlarıyla birleştirilir. Kapasite için çoklu depo çıkışı ve yeniden yükleme vardır. Zaman/kapasite/kapsama kontrolünü geçmeyen kısmi sonuç yayımlanabilir taslak olmaz.
- Büyük operasyonel yeniden planlama ek-tur politikasıyla yeni siparişleri hesaplayabilir; mevcut atamalar ve taahhütler korunur. Araştırma işleri bu daraltılmış politikaya sessizce geçirilmez.
- Standart ve warm-start QAOA; ideal statevector, shot ve basitleştirilmiş gürültülü Aer kipleri; yapılandırılmış IBM adaptörü bulunur. Shot/noisy/QPU kiplerinde gereksiz tam klasik durum taraması varsayılan kapalıdır.
- Ölçümlerin bit sırası, frekans türü ve toplamı doğrulanır. Süre, iptal ve shot bütçeleri kontrol edilir. IBM cihaz kapasitesi, operational durumu, sağlayıcı shot sınırı ve gönderim öncesi kalan süre kontrol edilir. Sağlayıcı hataları güvenli açıklamalarla raporlanır.
- Çoklu devre sayımları birleştirilip tek devre gibi gösterilmez. /quantum kapsamı, temsilci bölüm durumu ve toplam atışlar ayrıdır. İş ekranı toplu kaynakları ve gerçekten taslak oluşup oluşmadığını gösterir. /quantum/capabilities yalnız sunucu yapılandırmasını bildirir; dış sağlayıcıda başarı iddiası değildir.

## Açık sınırlar

Gerçek IBM donanımına iş gönderilerek uçtan uca doğrulama yapılmadı. Bunun için erişimi açık IBM hesabı/instance/backend yapılandırması gerekir. Yerel Aer yürütmesi gerçek kuantum donanımı yürütmesi olarak adlandırılmaz.

Gürültülü simülatör sabit depolarizasyon modelidir; gerçek cihazın güncel kalibrasyonu değildir. Cihaza dayalı kalibrasyon deneyi dış erişim olmadan tamamlanmış kabul edilmez.

Bölümleme ve araç aday daraltması klasik ön işlemedir; bir PyVRP başlangıç rotası değildir. Gruplar arası bütün olası atamalar taranmaz. QAOA da küresel optimum garantisi vermez. Zaman kuralları güvenli gerekli QUBO alt sınırları ve bağımsız tam fiziksel doğrulamayla uygulanır; bütün zaman durumlarını kuantum bitlerine kodladığımız iddia edilmez.

Büyük ek-tur yeniden planlaması mevcut atamaları değiştirmez; bunları değiştirmenin gerekli olduğu bazı durumlarda geçerli genel bir çözüm bulunsa bile bu politika sonuç bulamayabilir. Deney/araştırma QUBO sınırı 16 kübittir. Otomatik benchmark kampanyası veya kuantum hızlanması sonucu bu yazılım değişikliğinin çıktısı değildir.

## Kod ve doğrulama

Harita: services/road_routes.py, api/road_geometry.py, delivery-map.tsx ve order-route-colors.ts.
Kuantum: optimization/initial_qubo.py, initial_planning.py, append_replan.py, qaoa.py, ibm.py ve worker.py.
Kaynaklar: INITIAL_QUANTUM.md, QUANTUM.md, ROAD_ROUTES.md. Güncel test sonuçları VALIDATION.md içindedir.
