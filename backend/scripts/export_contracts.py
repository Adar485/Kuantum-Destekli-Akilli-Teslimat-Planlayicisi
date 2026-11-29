"""Run from backend: python scripts/export_contracts.py. Does not connect to a database."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app
from app.database.models import Base

root = Path(__file__).resolve().parents[2]
document = app.openapi()
(root / "docs" / "openapi.json").write_text(
    json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
)
lines = [
    "# API uç noktaları",
    "",
    "Üretilen sözleşme: [openapi.json](openapi.json). Temel adres: http://127.0.0.1:8000/api/v1.",
    "",
    "| Yöntem | Yol | İşlem |",
    "|---|---|---|",
]
count = 0
for path, operations in sorted(document["paths"].items()):
    for method, operation in operations.items():
        if method in {"get", "post", "put", "patch", "delete"}:
            count += 1
            lines.append("| " + method.upper() + " | " + path + " | " + operation.get("summary", "") + " |")
lines.extend(
    [
        "",
        "Toplam " + str(count) + " HTTP işlemi. SSE uçları aynı çalıştırmayı izler; yeni iş başlatmaz.",
        "",
        "## İstek ve yanıt kuralları",
        "",
        "- Değiştiren isteklerde X-CSRF-Token; sipariş, olay ve çalıştırma oluşturmada UUID Idempotency-Key kullanılır.",
        "- GET /auth/csrf ile token alınır. Girişten sonra yeni session yanıtındaki csrfToken kullanılmalıdır.",
        "- Oturum qsdp_session HttpOnly çerezidir. Authorization başlığına JWT koymak bu sözleşmenin parçası değildir.",
        "- Liste yanıtları items, total, page, page_size alanlarını taşır. page_size en fazla 200'dür.",
        "- Kanonik API gram, cm³, saniye, metre; frontend uyum uçları kg, m³, dakika ve km kullanır.",
        "- Hata gövdesi: error.code, error.message, error.details; eski istemci için detail alanı da bulunur.",
        "- PUT tam yapılandırma, PATCH kısmi güncellemedir. Bilinmeyen istek alanları 422 üretir.",
        "- If-Match değeri işletme revision sayısıdır. expected_active_version ise aktif planın version_no veya UUID değeridir.",
        "- counts_top histogramı kısaltabilir; returned_shots ve counts_truncated alanlarını final_shots ile birlikte okuyun.",
        "- Araştırma verileri POST /datasets ile alınır. İsimler/adresler kaldırılır ve UUID'ler yeniden üretilir; koordinatların korunması tam anonimlik garantisi vermez.",
        "- POST /experiments aynı snapshot ve kalıcı aday havuzundan EXACT, QAOA, SIMULATED_ANNEALING, RANDOM_SAMPLING koşullarını üretir.",
        "- Deney çalıştırmaları canlı plan taslağı oluşturmaz ve yayımlanamaz.",
        "",
        "Swagger: /docs. Şema: /openapi.json. /api yolları eski istemciler için belgelenmeyen uyumluluk takma adlarıdır.",
        "",
    ]
)
(root / "docs" / "API.md").write_text("\n".join(lines), encoding="utf8")
lines = [
    "# Veritabanı sözlüğü",
    "",
    "Kaynak: SQLAlchemy modelleri ve Alembic migration dosyaları. PostGIS tabloları bu listeye dahil değildir.",
    "",
    "Uygulama tabloları: "
    + str(len(Base.metadata.tables))
    + ". Kimlikler UUID, coğrafi alanlar WGS84 geography türündedir.",
    "",
]
for table in sorted(Base.metadata.tables.values(), key=lambda t: t.name):
    lines.extend(["## " + table.name, "", "| Alan | Tür | Boş olabilir | İlişki |", "|---|---|---|---|"])
    for col in table.columns:
        relation = ", ".join(sorted(fk.target_fullname for fk in col.foreign_keys))
        lines.append(
            "| "
            + col.name
            + " | "
            + str(col.type).replace("|", "/")
            + " | "
            + ("Evet" if col.nullable else "Hayır")
            + " | "
            + relation
            + " |"
        )
    lines.append("")
(root / "docs" / "DATABASE_FIELDS.md").write_text("\n".join(lines), encoding="utf8")
print(str(len(Base.metadata.tables)) + " tables; " + str(count) + " API operations exported.")
