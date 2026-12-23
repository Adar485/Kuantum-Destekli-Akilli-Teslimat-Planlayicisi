"""99 siparişlik uygulama sınamasını yeni (yakınlık turu) gruplamasıyla çevrimdışı yeniden çalıştırır.

Veritabanına yalnızca OKUR: önceki QAOA çalıştırmasının kaydettiği anlık görüntüyü (sipariş, araç,
OSRM matrisi) alır, uygulamanın işçisindeki çağrıyla aynı biçimde solve_initial'ı çalıştırır.
Sonuç: sonuclar/uygulama_gruplama_99.json
"""
import itertools
import json
import math
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK / "backend"))
import os

os.chdir(KOK / "backend")  # .env burada okunur

import numpy as np
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.optimization import initial_planning as ip
from app.optimization.qaoa import solve_configured_qaoa
from app.optimization.validation import build_routes, validate

RUN = sys.argv[1] if len(sys.argv) > 1 else "0dbd9d22"
CIKTI = Path(__file__).parent / "sonuclar" / "uygulama_gruplama_99.json"

settings = get_settings()
with create_engine(settings.database_url.get_secret_value()).connect() as c:
    c.execute(text("set transaction read only"))
    snap, quantum, config = c.execute(
        text("select snapshot, quantum_config, config from optimization_runs where id::text like :r"), {"r": RUN + "%"}
    ).one()
print("anlık görüntü:", len(snap["orders"]), "sipariş,", len(snap["vehicles"]), "araç, matris", snap["matrix"]["provider"], flush=True)

D = np.asarray(snap["matrix"]["distances_m"], dtype=float)
pos = {o["id"]: i + 1 for i, o in enumerate(snap["orders"])}


def old_sweep_groups():
    """Önceki (açıya göre) gruplama, karşılaştırma için."""
    depot = snap["depot"]["location"]
    scale = math.cos(math.radians(depot["lat"]))
    orders = sorted(ip.eligible_orders(snap), key=lambda o: (o["window_end"], o["window_start"], o["location"]["lat"], o["location"]["lng"], o["id"]))
    ang = {o["id"]: math.atan2(o["location"]["lat"] - depot["lat"], (o["location"]["lng"] - depot["lng"]) * scale) for o in orders}
    r = sorted(orders, key=lambda o: ang[o["id"]])
    gaps = [(ang[r[(i + 1) % len(r)]["id"]] - ang[o["id"]]) % math.tau for i, o in enumerate(r)]
    s = (gaps.index(max(gaps)) + 1) % len(r)
    r = r[s:] + r[:s]
    ids = [o["id"] for o in r]
    groups = [ids[i : i + 4] for i in range(0, len(ids), 4)]
    groups.sort(key=lambda g: min((o["window_end"], o["window_start"], o["location"]["lat"], o["location"]["lng"], o["id"]) for o in orders if o["id"] in g))
    return groups


def group_stats(groups):
    """Grup içi en kısa açık yol toplamı ve ardışık gruplar arası (son->ilk en yakın) mesafe."""
    inside, between = 0.0, 0.0
    for g in groups:
        best = min(sum(D[pos[a]][pos[b]] for a, b in zip(p, p[1:])) for p in itertools.permutations(g))
        inside += best
    for a, b in zip(groups, groups[1:]):
        between += min(D[pos[x]][pos[y]] for x in a for y in b)
    return inside / 1000, between / 1000


eski = old_sweep_groups()
yeni = ip.partition_orders(snap, 16)
sonuc = {"grup_istatistigi": {}}
for ad, g in (("eski_aci", eski), ("yeni_tur", yeni)):
    ic, arasi = group_stats(g)
    sonuc["grup_istatistigi"][ad] = {"grup_sayisi": len(g), "grup_ici_km": round(ic, 1), "ardisik_gruplar_arasi_km": round(arasi, 1)}
    print(ad, sonuc["grup_istatistigi"][ad], flush=True)

config_q = dict(quantum)
print("QAOA ayarları:", config_q, flush=True)
bas = time.time()
sonuc_q = ip.solve_initial(
    snap,
    config_q,
    16,
    45056,
    3600,
    lambda: None,
    lambda model, cfg, shots, seconds, guard: solve_configured_qaoa(model, cfg, shots, seconds, guard, settings),
    lambda m, q: print("  grup tamam", m.get("completed_partitions"), "/", m.get("partition_count"), f"{time.time()-bas:.0f} sn", flush=True),
)
sure = time.time() - bas
routes = sonuc_q["routes"]
hata = sonuc_q.get("error_code")
dist = sum(r["distance_m"] for r in routes) / 1000
arac = sorted({r["vehicle_id"] for r in routes})
sonuc.update(
    hata=hata,
    sure_sn=round(sure, 1),
    toplam_km=round(dist, 2),
    arac_sayisi=len(arac),
    tur_sayisi=len(routes),
    rotalar=[
        {
            "arac": next(v["code"] for v in snap["vehicles"] if v["id"] == r["vehicle_id"]),
            "dalga": r.get("wave_no"),
            "km": round(r["distance_m"] / 1000, 2),
            "siparis": sum(1 for s in r["stops"] if s.get("order_id")),
            "bitis": r.get("end_at"),
        }
        for r in routes
    ],
    politika=sonuc_q["metrics"].get("partitioning_policy"),
    devam_eden_grup=sonuc_q["metrics"].get("continued_partitions"),
    dalga=sonuc_q["metrics"].get("wave_count"),
    dogrulama=validate(snap, routes, 0)[0][:3] if routes else None,
)
CIKTI.write_text(json.dumps(sonuc, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps({k: v for k, v in sonuc.items() if k != "rotalar"}, ensure_ascii=False, default=str), flush=True)
for r in sonuc["rotalar"]:
    print(r, flush=True)
