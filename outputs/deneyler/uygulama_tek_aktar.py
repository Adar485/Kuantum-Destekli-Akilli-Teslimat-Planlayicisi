"""Yeni yöntemle arayüzden yapılan tek araçlı 8 siparişlik sınamayı veritabanından yalnız okuyarak dışa aktarır.

Müşteri adı ve sipariş numarası aktarılmaz. Çıktı: sonuclar/uygulama.json
Çalıştırma (proje kökünden): py -3.10 outputs/deneyler/uygulama_aktar.py
"""

import json
from pathlib import Path

import psycopg

KOK = Path(__file__).resolve().parents[2]
url = next(
    s.split("=", 1)[1].strip().strip("\"'")
    for s in (KOK / "backend" / ".env").read_text(encoding="utf-8").splitlines()
    if s.startswith("DATABASE_URL=")
).replace("+psycopg", "")

# Sınamada kullanılan altı çalıştırma (boyut başına bir klasik, bir QAOA); 5 siparişlik fazladan çalıştırma hariç.
with psycopg.connect(url) as c:
    c.read_only = True
    satirlar = c.execute(
        "select solver_mode, snapshot, metrics, timing, result_plan_version_id from optimization_runs "
        "where status='COMPLETED' and created_at >= '2026-12-20 02:35+03' and created_at < '2026-12-20 02:45+03' "
        "order by created_at"
    ).fetchall()
    kayitlar = []
    for mod, snap, metrik, zaman, plan in satirlar:
        secili = snap.get("planning_order_ids")
        siparisler = [o for o in snap["orders"] if secili is None or o["id"] in secili]
        if len(siparisler) not in (3, 6, 8):
            continue
        sutunlar = ["vehicle_id", "wave_no", "distance_m", "duration_s", "start_at", "end_at"]
        sorgu_sutun = sutunlar + ["ST_AsGeoJSON(geometry::geometry)"]
        rotalar = []
        for rid, *deger in c.execute(
            f"select id, {', '.join(sorgu_sutun)} from routes where plan_version_id=%s order by vehicle_id, wave_no", (plan,)
        ).fetchall():
            rota = dict(zip(sutunlar + ["geometri"], deger))
            rota["geometri"] = json.loads(rota["geometri"]) if rota["geometri"] else None
            rota["vehicle_id"] = str(rota["vehicle_id"])
            rota["start_at"], rota["end_at"] = rota["start_at"].isoformat(), rota["end_at"].isoformat()
            rota["duraklar"] = [
                str(o)
                for (o,) in c.execute(
                    "select order_id from route_stops where route_id=%s and order_id is not null order by sequence", (rid,)
                ).fetchall()
            ]
            rotalar.append(rota)
        for o in snap["orders"]:
            o["address_text"] = c.execute("select address_text from orders where id=%s", (o["id"],)).fetchone()[0]
            for alan in ("customer_name", "external_id"):
                o.pop(alan, None)
        for v in snap["vehicles"]:
            for alan in ("name", "driver_name", "driver_user_id", "code"):
                v.pop(alan, None)
        kayitlar.append(
            {
                "mod": mod,
                "boyut": len(siparisler),
                "snapshot": snap,
                "rotalar": rotalar,
                "parcalar": [
                    {"order_ids": p["order_ids"], "arac_sayisi": len(p["vehicle_ids"]), "kubit": p["quantum"]["n_qubits"]}
                    for p in metrik.get("quantum_partitions", [])
                ],
                "atis": metrik.get("total_shots"),
                "sure_ms": zaman.get("worker_ms"),
            }
        )
hedef = Path(__file__).resolve().parent / "sonuclar" / "uygulama_tek.json"
hedef.write_text(json.dumps(kayitlar, ensure_ascii=False, default=float), encoding="utf-8")
print([(k["mod"], k["boyut"], len(k["rotalar"])) for k in kayitlar])
print(sorted(kayitlar[0]["snapshot"]), sorted(kayitlar[0]["snapshot"]["orders"][0]), sorted(kayitlar[0]["snapshot"]["depot"]))
