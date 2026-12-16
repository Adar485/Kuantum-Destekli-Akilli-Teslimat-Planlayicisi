# İlk plan ve bölümlemeli doğrudan QAOA

İlk plan klasik rota veya PyVRP çözümü gerektirmeden QAOA ile hesaplanır. Küçük problem doğrudan tek devreyle; kübit sınırını aşan veya depoda yeniden yükleme gerektiren problem sınırlı gruplar halinde çözülür. Her grup için araç ataması ve sipariş sırası, gerçekten ölçülen geçerli QAOA bit dizisinden alınır. Klasik rota çözücüsüne otomatik yedek geçiş yoktur.

## Doğrudan model

N sipariş ve V aktif araç için x[v,p,i] siparişin aracın p pozisyonuna atanmasını belirtir. Her sipariş bir kez kapsanır; bir pozisyona en çok bir sipariş atanır, boş pozisyondan sonra dolu pozisyon gelemez. Araç kullanılmayabilir. Amaç yönlü yol mesafesi maliyeti ve araç sabit maliyetidir. Kullanılmış araçta sonraki yükleme dalgalarının sabit maliyeti tekrar sayılmaz.

Ağırlık/hacim kapasitesi gcd ile sıkıştırılmış tam sayı slack bitleri ve kare cezalarla kodlanır. Pozisyon çatışmasının cezası boşluk cezasının N+1 katıdır; negatif çapraz terimlerle çatışmanın gizlenmesi önlenir. Araç önceki dalgadan ne zaman döndüyse yeni dalga en erken o zamanda hazırlanır.

Hazır olma, yükleme, önceki dalganın bitişi ve zaman pencerelerinden türetilen güvenli gerekli tekli/komşu-çift zaman sınırları QUBO'ya eklenir. Bu sınırlar yönlü yol matrisinde üçgen eşitsizliği varsaymaz. **Bütün zaman kısıtları saat bitleriyle tamamen kodlanmış değildir.** Ölçülen seçimin bütün rota takvimi bağımsız olarak tekrar doğrulanır; uygun olmayan bit dizileri kullanılmaz.

## Bölümleme ve çoklu yükleme

1. Her siparişin en az bir aktif aracın tek yükleme kapasitesine sığdığı denetlenir; sığmıyorsa INITIAL_ORDER_CAPACITY/422 ile iş kuyruğa alınmaz.
2. Bütün problem doğrudan kübit tavanına sığıyorsa tek grup korunur. Diğer durumlarda teslimat son zamanı, başlangıç zamanı ve konum sırasına göre deterministik gruplar hazırlanır.
3. Grup için uygun araç adayları kapasite ve önceki dalgadan dönebilme zamanına göre sınırlandırılır. Seçim bu aday araçlar arasında QAOA tarafından yapılır. Araç adaylarını sınırlamak ve grupları önceden belirlemek klasik ön işlemedir; küresel arama alanını daraltır.
4. Grup ölçümünden seçilen atamalar önceki planlanmış dalgalara eklenir. Aynı araç yeni gruba giderse önce depoya döner ve yeniden yüklenir; kapasite her yüklemede tekrar kontrol edilir.
5. Birden çok siparişli grupta geçerli örnek bulunamazsa grup ikiye bölünerek kalan bütçeyle yeniden QAOA denenir. Tek siparişli grupta fiziksel takvim imkânsızlığı ile yalnız ölçümde geçerli örnek bulunamaması farklı kodlarla bildirilir.
6. En sonda siparişlerin tamamı, kapasite, zaman pencereleri, yükleme süreleri ve dalga çakışmaları küresel olarak denetlenir. Sonraki grup başarısızsa önceki gruplar **kısmi teslimat planı olarak yayımlanmaz**. Sipariş sessizce düşürülmez; rotaya yerleştirilemeyen sipariş olursa çalıştırma `ORDERS_UNPLACEABLE` koduyla başarısız olur ve mesajda siparişlerin 12 haneli numaraları ile nedeni yazar.

Bu, sınırsız ölçekli veya küresel optimum garantili bir kuantum VRP çözücüsü değildir. Bölüm sırası ve araç aday kısıtlaması bazı iyi çözümleri dışlayabilir; sınırlı QAOA örneklemesi geçerli bir çözümü bulamayabilir. Ölçek sınırı artık yalnız toplam siparişin 16 kübite sığması değildir; toplam süre, toplam shot, araç kapasitesi ve fiziksel vardiya/zaman koşulları da sınırdır.

## Ortak bütçe ve iptal

Bütün grup çağrıları tek işin kalan duvar saati ve toplam shot bütçesini paylaşır. Her çağrı bütçeyi yeniden sıfırlamaz. Tek doğrudan problemde istenen yapılandırma bütçeye sığıyorsa restarts ve referans tanılaması korunur. Noisy/shot/QPU gruplarında iç atış sayısı, son atış sayısı, değerlendirme ve yeniden başlatma sayısı kalan gruplar için en az kaynak kalacak şekilde azaltılabilir; gerçekte kullanılan konfigürasyon kayıt altındadır. Başarısız ölçüm girişimleri de toplam shot'a dahildir.

İptal kontrolü grup hazırlığında, solver içinde, grup dönüşünde ve sonuç kaydında sürer. Tamamlanmış her girişimin telemetrisi kısa DB işlemiyle saklanır; sonraki süre/iptal hatası tamamlanan grupların geçmişini silmez. Sağlayıcı çağrısı sonucu alınmadan hatayla biterse ölçüm sayısı tahmin edilmez; shot_accounting_complete=false ile kaydın eksik olduğu belirtilir.

## Yürütme kayıtlarının anlamı

Tek quantum_executions satırı, bir devrenin parametre/bit sırası/sayımını ifade etmeye devam eder. Bölümleme yapıldıysa **son seçilmiş gerçek bölümün** devresini saklar; farklı devrelerin bit dizileri, enerjileri veya parametreleri toplanıp tek devre gibi gösterilmez.

optimization_runs.metrics.quantum_partitions her girişim için index, order_ids, vehicle_ids, status, total_shots, gerçek config, quantum, metrics ve selected_bits alanlarını taşır. Başarısız ölçüm girişimi NO_FEASIBLE_SELECTION olarak saklanır. En az bir SELECTED girişimi varsa partition_index son SELECTED girişimi belirtir; hiçbir seçim yoksa son gerçek başarısız ölçüme işaret eder ve representative_status bunu açıklar. Toplam partition_count, completed_partitions, wave_count, max_logical_qubits, total_shots ve global_optimality_guarantee=false ayrıca bulunur. Frontend polling için özetler kullanılır; tüm ham ölçümler sürekli tarayıcıya gönderilmez.

Tek grup için formulation=DIRECT_VEHICLE_POSITION; bölünmüş/araç adayı daraltılmış problem için DECOMPOSED_DIRECT_QAOA bulunur. `/runs/{id}/quantum` yanıtında execution_scope ve tüm bölümlerin shot toplamı açıklanır. Henüz SELECTED girişim yoksa son gerçekten ölçülmüş başarısız devre temsilci olarak saklanır ve representative_status=NO_FEASIBLE_SELECTION olur. İlk SELECTED girişimden sonra temsilci daima son SELECTED devredir. Sağlayıcı hiç sayım döndürmeden hata verirse devre kaydı oluşmayabilir; eksik shot muhasebesi açıkça belirtilir.

## API ve veritabanı

POST /api/v1/runs için kind=INITIAL_PLAN, solver_mode=QAOA ve quantum_config kullanılır; temel plan/olay kimliği verilmez. Frontend /planning-runs base_plan_version=0 ve qaoa_statevector/qaoa_noisy_simulator/qpu ile ilk planı başlatabilir. Büyük toplam model için doğrudan 422 yerine bölümleme uygulanır; tek sipariş kapasite imkânsızlığı yine açık 422'dir.

0007_initial_quantum migration'ı ilk QAOA planını destekler. Bölümleme için yeni tablo veya migration gerekmez; mevcut ilişkiler korunur. IBM gerçek cihaz kullanımı ayrı hesap/sağlayıcı yapılandırması ve donanım doğrulaması gerektirir; simülatördeki doğrulama gerçek donanım başarısı veya kuantum üstünlüğü anlamına gelmez.


## Büyük operasyonel yeniden planlama

Mevcut atamalar korunarak yeni siparişlere ek depo çıkışları üretilebilen bir yol da bulunur. Normal yama QUBO'sunun asgari yeni-sipariş + değişiklik-slack + bir yama bit sayısı kübit tavanını aşıyorsa, yalnız operasyonel QAOA yeniden planlaması DECOMPOSED_APPEND_ONLY_QAOA politikasına geçer. Mevcut siparişler yeni kuantum gruplarına tekrar sokulmaz; orijinal planın araç atamaları sabittir, yeni siparişlerin araç ve durak sırası ölçülmüş QAOA sonuçlarıyla belirlenir.

Bu politika eski siparişleri başka araca taşımaz; ek teslimatlar yeni yükleme dalgalarıyla depodan başlar. Değişiklik sayısı sıfırdır; kullanıcının verdiği üst bütçe aşılmaz. Birikmiş plan orijinal snapshot karşısında kilitler, yüklenmiş paketler, teslim edilmiş duraklar, zaman ve kapasite bakımından doğrulanır. Eski yayımlanmış plan veritabanında değiştirilmez; sonuç yeni bir taslaktır. Genel bir rota değişikliği mümkün olsa bile sabit atamalar/ek turlar politikasında çözüm bulunamayabilir. Bu daraltma global optimum garantisi olarak sunulmaz.

Paylaşılan aday havuzlu deneyler ve bağımsız veri kümesi araştırma işleri bu yola geçirilmez; karşılaştırma girdileri ve araştırma anlamı korunur. Araştırma QUBO'ları mevcut 16 kübit sınırı içinde kalır.

Tek bir grup çözülse bile aday araç kümesi daraltıldıysa model DECOMPOSED_DIRECT_QAOA olarak işaretlenir; tüm araçları değerlendirmiş bir çözüm gibi raporlanmaz.

Sağlayıcı hatasında ölçüm muhasebesi tamamlanamadıysa /quantum shot_accounting_complete=false ve total_shots_all_partitions=null döndürür; yalnız doğrulanmış alt toplam known_shots_all_partitions alanındadır.
