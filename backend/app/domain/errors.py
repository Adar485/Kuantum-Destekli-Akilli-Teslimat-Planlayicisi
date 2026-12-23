class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        self.status, self.code, self.message, self.details = status, code, message, details or {}
        super().__init__(code)


class OrdersUnplaceable(Exception):
    """A solver left selected orders out of every route; the run must fail and name them."""

    def __init__(self, message):
        self.message = message
        super().__init__("ORDERS_UNPLACEABLE")


def optimization_error_message(code):
    return {
        "QPU_EXECUTION_FAILED": "Kuantum sağlayıcısı işi tamamlayamadı veya ölçüm sonucu alınamadı. Cihaz durumunu kontrol edin ya da simülatör seçin.",
        "NO_FEASIBLE_QUANTUM_SAMPLE": "Bu ölçüm bütçesinde geçerli bir kuantum sonucu gözlenmedi. Atış veya süre bütçesini artırıp yeniden deneyin.",
        "INITIAL_ORDER_CAPACITY": "En az bir sipariş hiçbir aracın ağırlık veya hacim kapasitesine sığmıyor. Sipariş miktarını ve araç kapasitelerini kontrol edin.",
        "INITIAL_ORDER_TIME_WINDOW": "En az bir sipariş teslimat saat aralığı içinde gerçekleştirilemiyor. Zaman aralıklarını kontrol edin.",
        "QUANTUM_COUNTS_INVALID": "Kuantum sağlayıcısından beklenen biçimde ölçüm sonucu alınamadı. Sonuç plana uygulanmadı; yeniden deneyin.",
        "QPU_BACKEND_UNAVAILABLE": "Seçilen kuantum cihazı kullanılamıyor. Sağlayıcı erişimini ve cihaz durumunu kontrol edin veya simülatör seçin.",
        "QPU_BACKEND_CAPACITY": "Seçilen kuantum cihazının kübit kapasitesi bu devre için yetersiz.",
        "QPU_SHOT_LIMIT": "İstenen ölçüm sayısı kuantum cihazının izin verdiği sınırı aşıyor.",
        "QPU_QUEUE_TIMEOUT": "Kuantum cihazı kuyruğu veya yürütmesi için ayrılan süre doldu. Süre bütçesini artırın ya da simülatör seçin.",
        "QPU_TIME_LIMIT": "Bu çalıştırma için ayarlanan gerçek cihaz süresi sınırına ulaşıldı. Sınırı artırın veya simülatör seçin.",
        "QPU_NOT_CONFIGURED": "Gerçek kuantum cihazı için IBM erişim ayarları eksik. Simülatör kullanabilir veya sunucu ayarlarını tamamlayabilirsiniz.",
        "COMPUTE_BUDGET_EXCEEDED": "Planlama için ayrılan süre doldu. Hesaplama ayarlarından süre bütçesini artırarak yeniden deneyin; mevcut yayımlanmış planınız korunuyor.",
        "SHOT_BUDGET_EXCEEDED": "Toplam kuantum atış sınırı aşıldı. Atış bütçesini artırın veya kuantum değerlendirme sayısını azaltın.",
        "QUBIT_BUDGET_EXCEEDED": "Bu problem mantıksal kübit sınırını aşıyor. Sipariş/araç sayısını azaltın veya klasik yöntemi seçin.",
        "VALIDATION_TIME_WINDOW": "Plan, siparişlerin teslimat saat aralıklarının dışında kalıyor (örneğin pencere kapandıktan sonra planlama). Siparişlerin zaman aralıklarını genişletin ya da planlamayı bu aralıklar içinde yapın.",
        "VALIDATION_CAPACITY": "Plan, araçların ağırlık veya hacim kapasitesini aşıyor. Sipariş miktarlarını veya araç kapasitelerini kontrol edin.",
        "ORDERS_UNPLACEABLE": "Bazı siparişler hiçbir rotaya yerleştirilemedi; plan oluşturulmadı. Sipariş saat aralıklarını, miktarlarını ve araç kapasitelerini kontrol edin.",
        "VALIDATION_FAILED": "Üretilen rota kapasite, zaman veya teslimat kurallarını sağlamadı. Sipariş, filo ve depo ayarlarını kontrol edip yeniden planlayın.",
    }.get(
        code,
        "Optimizasyon tamamlanamadı. Yeniden deneyin; sorun sürerse işçi günlüğündeki hata kodunu kontrol edin.",
    )
