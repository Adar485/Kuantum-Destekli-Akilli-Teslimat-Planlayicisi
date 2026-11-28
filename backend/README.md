# Backend

Bu klasör raporda tasarlanan FastAPI backend'i için ayrılmıştır. **Henüz çalışan API, veritabanı veya hesap/oturum sunucu uygulaması içermez.** Frontend arayüzü açılır; hesap ve veri işlemleri gerçek API gerektirir.

```text
backend/
  app/
    api/                    Sipariş, filo, plan, olay, kullanıcı ve deney uçları
    auth/                   hesap/oturum akışı, sunucu oturumu, CSRF ve rol/kaynak yetkisi
    domain/                 İşletme, sipariş, araç ve plan kuralları
    database/               PostgreSQL modelleri ve veri erişimi
    optimization/
      classical/            İlk plan, aday yama üretimi ve bağımsız doğrulama
      quantum/              QUBO, Ising, QAOA ve sağlayıcı adaptörleri
  tests/                    Backend ve matematik doğrulamaları
```

Frontend bağlantı sözleşmesi: [Roller ve oturum](../docs/ROLES_AND_AUTH.md), [frontend dokümanı](../docs/FRONTEND.md).

İlk backend iş paketi; e-posta/şifre doğrulama, kayıt ve rol talebi onayı, CSRF başlangıç uç noktası, HttpOnly/Secure oturum çerezi, e-posta ile tek kullanımlık parola sıfırlama, oturum yenileme/çıkış ve kullanıcı/işletme kapsamıdır. Güncel uç noktalar rol ve oturum sözleşmesinde tanımlıdır. Önce bu sözleşme gerçek sunucuda uygulanıp test edilmelidir.

Operasyon ve deney akışları ayrıdır. `/planning-runs` canlı plan taslağı üretebilir; `/experiments/runs` anonim veri kümeleriyle çalışır ve canlı planı değiştirmez. Araştırmacının canlı plan yayımlaması varsayılan olarak kapalıdır ve ayrı sunucu izni gerektirir.
