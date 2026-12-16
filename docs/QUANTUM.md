# Kuantum optimizasyonunun uygulanması

İlk plan klasik PyVRP veya doğrudan QAOA ile üretilebilir. Doğrudan QAOA, klasik rota veya yama havuzu oluşturmadan araç–konum kararlarını optimize eder. Model, kübit sınırı ve fiziksel son seçim ayrıntıları [INITIAL_QUANTUM.md](INITIAL_QUANTUM.md) içindedir. Yeniden planlamada ise klasik yöntemler uygulanabilir rota yamaları oluşturur ve QAOA bunların birlikte seçimini araştırır.

## 1. Snapshot ve adaylar

Sipariş, araç, depo, temel rotalar, kilitli/teslim edilmiş duraklar ve işlenmemiş olaylar çalıştırma girdisine sabitlenir. Mesafe matrisi OSRM'den veya PostGIS yedeğinden alınır ve kaynak bilgisi kaydedilir.

Adaylar; mevcut sırayı koruyarak yeniden zamanlama, yeni sipariş ekleme, depoya dönüşten sonraki yeni dalga, birden fazla yeni sipariş, izin verilen müşterinin başka araca aktarımı ve PyVRP komşuluk çözümleriyle üretilir. Her aday tam plan bağlamında bağımsız doğrulamadan geçer.

Kilitleme, paket mülkiyeti, kapasite, hazır olma zamanı, teslimat penceresi ve değişiklik bütçesi kontrol edilir. Araç üzerindeki pakete yeni araç atanamaz; yüklenmiş dalgaya depoya uğramadan yeni paket eklenemez.

## 2. QUBO değişkenleri ve koşullar

Her yama için z_r ∈ {0,1}; her yeni sipariş için dahili "atla" değişkeni u_i ∈ {0,1} (seçilirse sipariş plansız kalacağı için çalıştırma `ORDERS_UNPLACEABLE` ile başarısız olur, sipariş sessizce bırakılmaz); değişiklik bütçesi için sınırlı ikili slack bitleri y_j kullanılır.

Amaç:

```text
F = Σ_r Δcost_r z_r + ρ Σ_i u_i

Kapsama:             Σ_r a_ir z_r + u_i = 1
Bozuk araç onarımı:  Σ_(r: v∈r) z_r = 1
Araç çatışması:      z_r z_s = 0   (aynı araca dokunan yamalar)
Bütçe:               Σ_r changes_r z_r + Σ_j w_j y_j = B
```

Bütçe slack ağırlıkları B'yi tam temsil eden sınırlı ikili kodlamadır. B=0 için slack bit oluşturulmaz. Pozitif değişiklik gerektiren yama seçilemez.

Ceza katsayısı:

```text
P = Σ_r |Δcost_r| + ρ × yeni_sipariş_sayısı + 1
E = F + P×kapsama_kareleri + P×onarım_kareleri
      + P×çatışma_çarpımları + P×bütçe_karesi
```

Katsayılar [qubo.py](../backend/app/optimization/qubo.py) içinde oluşturulur. Enerji sözleşmesi, sabit terim dahil `constant + Σ a_i x_i + Σ_(i<j) b_ij x_i x_j` biçimindedir. Simetrik Q matrisinin üst ve alt üçgenini iki kez toplama yapılmaz.

## 3. Ising dönüşümü

x_i=(1−Z_i)/2 ile:

```text
h_i = −a_i/2 − Σ_(j≠i) b_ij/4
J_ij = b_ij/4
C = constant + Σ_i a_i/2 + Σ_(i<j) b_ij/4
```

h ve J birlikte en büyük mutlak katsayıya göre normalize edilir. Ölçülen bit dizileri özgün QUBO enerjisi ve fiziksel kısıtlarla değerlendirilir. Qiskit'in sağdan sola kübit sırası, açık mantıksal bit_order sırasına çevrilir.

## 4. QAOA ve warm-start

Standart QAOA, eşit süperpozisyonla başlar; p maliyet ve karıştırıcı katman uygulanır. Maliyet devresinde RZ ve RZZ, standart karıştırıcıda RX kullanılır. COBYLA, 2p parametreyi optimize eder.

Yeniden planlamanın warm-start sürümü, aynı aday havuzundan açgözlü bir başlangıç seçimi kurar. Bitler ε=0.25 ile yumuşatılır; RY başlangıcı ve döndürülmüş Z karıştırıcısı kullanılır. Tam sayımla bulunan optimum, warm-start başlangıcına verilmez.

Kipler:

| Kip | Parametre optimizasyonu | Son örnekleme |
|---|---|---|
| statevector | Tam durum vektöründen beklenti | Aer ölçüm sayımları |
| shots | İdeal Aer örnekleri | Ayrı final_shots |
| noisy | Açık depolarizasyon modeliyle Aer örnekleri | Ayrı final_shots |
| qpu | IBM Runtime SamplerV2 örnekleri | Aynı sağlayıcı üzerinden final_shots |

Gürültü modeli tek kübitte 0.001, CX üzerinde 0.01 depolarizasyon içerir; belirli bir cihazın kalibrasyonu olduğu iddia edilmez.

Üst sınır 16 mantıksal kübit ve p=1..3'tür. Her değerlendirme ve son ölçüm gerçek shot bütçesinden düşülür. İdeal statevector maliyet hesabı shot tüketmez; son örnekleme tüketir. Bütçe veya süre aşımı başarılı çözüm gibi sunulmaz. Parametre araması son ölçüm için süre bırakır; işçi, kuantum modülü/sağlayıcı hazırlığından sonra kalan süreyi yeniden hesaplar ve doğrulama/kayıt için pay ayırır. Tam sayım tanılaması kalan süreye sığmıyorsa optimality_diagnostics_complete=false ve prob_optimal=null kaydedilir; kısmi tarama optimum diye raporlanmaz.

## 5. Sonucun seçimi ve doğrulanması

Ham ölçümler arasından kapsama/onarım/araç çatışması ve değişiklik bütçesini sağlayan en iyi amaç değerli seçim alınır. Slack bitleri yardımcı temsildir; uygulama fizibilitesi gerçek eşitsizliklerle tekrar denetlenir. Sonrasında tüm rota planı bağımsız doğrulanır.

Geçerli örnek bulunamaması NO_FEASIBLE_SELECTION; iyileşme bulunamaması NO_IMPROVEMENT olarak kaydedilir. Rotaya yerleştirilemeyen sipariş olursa çalıştırma başarısız olur ve mesaj siparişleri (12 haneli numara) ve nedenini (saat aralığı kapanmış, kapasite aşımı, yerleştirilemedi) belirtir. Kaynak revision değişmişse STALE olur. Kullanıcı yayımlamadan aktif plan değişmez.

## 6. Deney adaleti ve ölçümler

Kanonik POST /experiments bir snapshot ve tek immutable patch_pool oluşturur. EXACT, QAOA, SIMULATED_ANNEALING ve RANDOM_SAMPLING bu havuzu kullanır; hash değerleri kayıt altındadır.

Tam sayım küçük QUBO için referans optimum sağlar. Aynı tohum için tavlama/rastgele örnekleme, tamamlanmış ilk QAOA koşulunun toplam gerçek örnekleme sayısını referans alır; referans çalıştırma kimliği kaydedilir. Birden fazla QAOA konfigürasyonu varsa bütün koşulların eşit bütçeli olduğu varsayılmamalıdır. Süre sınırına çarpan kontroller için gerçek sample_count esas alınır.

Kaydedilenler: amaç, değişen atama, fiziksel ham geçerlilik oranı, optimuma erişim olasılığı, parametreler, değerlendirme sayısı, toplam shot, devre derinliği, iki kübit kapıları, aday havuzu hash'i, matris kaynağı, kuyruk/işçi/toplam süre. Referans tanılaması tamamlandıysa statevector prob_optimal teorik olasılık; shot/noisy/QPU kiplerinde son ölçümün deneysel oranıdır. Referans kapalı veya eksikse bu değer null olur.

Optimum bilgisi QAOA başlangıcı veya parametre aramasına verilmez. Küçük problemlerde optimum/olasılık raporlamak için yapılan klasik tam tarama bir tanılamadır; kuantum hızlanmasının kanıtı değildir.

## Sınırlar ve araştırma değerlendirmesi

Bu sürüm tek depo, araç başına depoya dönüş dalgaları, haritadan seçilen/doğrulanmış koordinatlar ve sınırlı yerel QUBO ile çalışır. İlk planda büyük girdiler otomatik olarak 16 kübite uygun gruplarda hesaplanır; kapasite için depoda yeniden yükleme dalgaları kullanılabilir. Büyük operasyonel yeniden planlama mevcut atamaları koruyan ek-tur politikasıyla bölümlenebilir. Araştırma çalışmaları aynı havuzlu karşılaştırma anlamını korumak için otomatik bu politikaya geçirilmez. Bölümleme küresel optimum garantisi vermez; toplam süre/atış ve fiziksel koşullar hâlâ sınırdır. Ayrıntılar INITIAL_QUANTUM.md içindedir. Trafik telemetrisi, üretim GPS entegrasyonu ve cihaz kalibrasyonuna dayalı gürültü modeli kapsam dışındadır.

OSRM ve gerçek IBM cihaz çağrıları dış servis yapılandırması gerektirir. Simülatörde geçen testler gerçek cihaz performansını doğrulamaz. Akademik katkı; çoklu örnek, tohum, olay türü ve bütçe altında ablation deneyleriyle ölçülmelidir.

## Uygulama kaynakları

- Quantum_SmartDelivery_Planner_Proje_Dokumani.pdf, sürüm 2.0; özellikle s. 75–96 ve 127–133.
- [PyVRP kaynak kodu, v0.11.3](https://github.com/PyVRP/PyVRP/tree/v0.11.3) ve [çoklu yükleme](https://pyvrp.org/stable/notebooks/reloading.html).
- [IBM QAOA öğreticisi](https://quantum.cloud.ibm.com/docs/en/tutorials/quantum-approximate-optimization-algorithm).
- [IBM warm-start QAOA](https://quantum.cloud.ibm.com/docs/en/tutorials/warm-start-qaoa).
- [IBM SamplerV2](https://quantum.cloud.ibm.com/docs/en/api/qiskit-ibm-runtime/server-side-sampler-sampler-v2).

Python 3.10 uyarlamasında PyVRP 0.11.3 ve Aer 0.17.2 kullanılır. Depoda yükleme süresi PyVRP modelinde her depo çıkışının süresine eklenir; bağımsız rota doğrulayıcısında ayrıca kontrol edilir.


## Çalışma zamanı ve gerçek cihaz hazırlığı

- Shot/noisy/QPU kipleri varsayılan olarak 2^n klasik durumu taramaz. Beklenti ve son çözüm gerçek örnekleme sonuçlarından hesaplanır. QPU kipinde Aer başlatılmaz. `reference_diagnostics` iç çalışma bayrağı açıkça true verilirse, süreye bağlı küçük-model referans tanılaması etkinleşebilir. Statevector kipinde beklenti hesabı için durum enerjileri gereklidir; referans fizibilite taraması alt problem çağrılarında ayrıca kapatılabilir.
- Sonuç olarak yalnız son ölçümde gerçekten gözlenen geçerli bit dizileri seçilir. Optimum bilgisi başlangıç veya seçim yedeği olarak kullanılmaz. İstenen referans tanılaması kapalıysa veya tamamlanmadıysa `prob_optimal=null`; `optimality_diagnostics_requested` ve `optimality_diagnostics_complete` ayrıdır.
- Sağlayıcı sayımlarının mantıksal bit genişliği, ikili anahtarları, tam sayı/nonnegatif frekansları ve istenen shot toplamı denetlenir. Eksik ölçüm, bozuk bit dizisi veya float/bool frekansı rota sonucu oluşturamaz. Qiskit klasik register dizisi mantıksal sıraya çevrilir; fiziksel qubit yerleşimiyle karıştırılmaz.
- Aer işleri beklenirken süre ve iptal denetlenir. Aer/IBM iptali best-effort çağrısıdır; sağlayıcının zaten çalışmaya başlamış işi durduracağı garantisi yoktur. İptal sırasında ek bir sağlayıcı hatası asıl iptal/süre hatasını gizlemez.
- IBM adaptörü çalışma anında backend operational durumunu ve internal/bekletilmiş durumunu, mantıksal qubit kapasitesini ve sağlayıcı bildirdiyse shot sınırını kontrol eder. Transpilation süresi bittikten sonra bütçe yeniden kontrol edilir; süre bitmişse iş gönderilmez. Başarısız terminal iş sonsuza kadar DONE beklenerek tutulmaz.
- Hazırlık, gönderme veya sonuç hataları güvenli kodlarla raporlanır. İş oluşturulduktan sonra job_id okuma dahi başarısız olursa iptal denenir. Sağlayıcı erişim bilgileri yanıt gövdelerine taşınmaz.
- Bu kontroller gerçek cihaz deneyinin yerine geçmez. Testler gerçek yerel Aer ve sahte IBM istemcileri kullanır; gerçek IBM QPU kuyruğuna iş gönderilmemiştir. Gerçek hesap/instance/backend erişimi ve operasyonel cihazda uçtan uca test ayrıca gereklidir. Gürültü modeli hâlâ sabit depolarizasyondur; gerçek cihaz kalibrasyonu olduğu iddia edilmez.
