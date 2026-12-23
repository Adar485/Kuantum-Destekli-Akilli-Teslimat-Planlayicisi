"""Deneylerin ortak parçaları: senaryo üretimi, yol matrisi ve kesin (kaba kuvvet) optimum.

Çözücüler projenin kendi kodudur (backend/app/optimization). Veritabanı ve .env kullanılmaz.
Sipariş noktaları sentetiktir (Elazığ kent merkezi sınırları içinde, sabit tohumla üretilir);
mesafe ve süreler OSRM yol ağı servisinden alınır ve sonuclar/matrisler.json içinde saklanır.
"""

import json
import os
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK / "backend"))

from app.optimization.routing import fetch_matrix, pyvrp_assign  # noqa: E402
from app.optimization.validation import build_routes, plan_cost, validate  # noqa: E402

SONUC = Path(__file__).resolve().parent / "sonuclar"
SONUC.mkdir(exist_ok=True)

GUN = "2026-12-19"
BASLANGIC = GUN + "T09:00:00+03:00"
DEPO = {"lat": 38.6748, "lng": 39.2225}
YUKLEME_S = 600
HIZMET_S = 300


def saat(value):
    hour, minute = divmod(int(value * 60), 60)
    return f"{GUN}T{hour:02d}:{minute:02d}:00+03:00"


def siparisler(adet, tohum, onek="s"):
    rng = random.Random(tohum)
    sonuc = []
    for i in range(adet):
        kg = rng.randint(5, 30)
        bas = rng.choice([9, 9, 10, 11, 12])
        bit = min(18, bas + rng.choice([4, 5, 6, 8, 9]))
        sonuc.append(
            {
                "id": f"{onek}{i + 1:02d}",
                "status": "PENDING",
                "location": {
                    "lat": round(rng.uniform(38.6640, 38.6900), 6),
                    "lng": round(rng.uniform(39.1960, 39.2480), 6),
                },
                "weight_g": kg * 1000,
                "volume_cm3": kg * 6000,
                "service_time_s": HIZMET_S,
                "window_start": saat(bas),
                "window_end": saat(bit),
            }
        )
    return sonuc


def araclar(adet, kapasite_kg=100):
    return [
        {
            "id": f"arac{i + 1}",
            "is_active": True,
            "capacity_weight_g": kapasite_kg * 1000,
            "capacity_volume_cm3": kapasite_kg * 8000,
            "cost_per_km": 1,
            "fixed_cost": 0,
        }
        for i in range(adet)
    ]


def matris(snapshot):
    """OSRM matrisi; önbellekte varsa oradan. Servise ulaşılamazsa sessizce yedeğe düşmez, durur."""
    dosya = SONUC / "matrisler.json"
    onbellek = json.loads(dosya.read_text(encoding="utf-8")) if dosya.exists() else {}
    noktalar = [snapshot["depot"]["location"]] + [o["location"] for o in snapshot["orders"]]
    anahtar = ";".join(f"{p['lng']},{p['lat']}" for p in noktalar)
    if anahtar not in onbellek:
        for deneme in range(4):
            try:
                onbellek[anahtar] = fetch_matrix(snapshot)
                break
            except ValueError:
                if deneme == 3:
                    raise
                time.sleep(5 * (deneme + 1))
        dosya.write_text(json.dumps(onbellek), encoding="utf-8")
        time.sleep(1.1)  # genel OSRM sunucusunu yormamak için
    return onbellek[anahtar]


def goruntu(orders, vehicles, kind="INITIAL_PLAN", base_routes=()):
    snapshot = {
        "plan_date": GUN,
        "kind": kind,
        "distribution_start": BASLANGIC,
        "depot": {"location": DEPO, "loading_time_s": YUKLEME_S},
        "settings": {"osrm_enabled": True, "osrm_base_url": "https://router.project-osrm.org"},
        "vehicles": vehicles,
        "orders": orders,
        "base_routes": list(base_routes),
        "delays": {},
        "broken_vehicles": [],
    }
    return snapshot


def kesin_optimum(snapshot, en_fazla_dalga=2):
    """Zaman penceresi ve kapasite kısıtlarıyla toplam mesafeyi en küçükleyen plan (dal-sınır).

    Araç başına en fazla iki dalga (PyVRP ayarıyla aynı). Zamanlama validation.build_routes ile aynıdır.
    Dönen plan ayrıca build_routes + validate ile bağımsız olarak denetlenir.
    """
    orders = snapshot["orders"]
    n = len(orders)
    d = snapshot["matrix"]["distances_m"]
    t = snapshot["matrix"]["durations_s"]
    vehicles = snapshot["vehicles"]
    start = datetime.fromisoformat(BASLANGIC)
    pencere = [
        (
            (datetime.fromisoformat(o["window_start"]) - start).total_seconds(),
            (datetime.fromisoformat(o["window_end"]) - start).total_seconds(),
        )
        for o in orders
    ]
    best = [float("inf"), None]
    plan = [[] for _ in vehicles]

    def arac(v, kalan, mesafe):
        if mesafe >= best[0]:
            return
        if not kalan:
            best[0] = mesafe
            best[1] = [[list(w) for w in waves] for waves in plan]
            return
        if v == len(vehicles):
            return
        # Bu aracı hiç kullanma ya da yeni bir dalga aç.
        dalga(v, kalan, mesafe, 0.0)

    def dalga(v, kalan, mesafe, hazir):
        arac(v + 1, kalan, mesafe)
        if len(plan[v]) >= en_fazla_dalga:
            return
        plan[v].append([])
        durak(v, kalan, mesafe, 0, hazir + YUKLEME_S, 0, 0)
        plan[v].pop()

    def durak(v, kalan, mesafe, konum, an, kg, m3):
        cap = vehicles[v]
        for i in sorted(kalan):
            o = orders[i]
            if kg + o["weight_g"] > cap["capacity_weight_g"] or m3 + o["volume_cm3"] > cap["capacity_volume_cm3"]:
                continue
            servis = max(an + t[konum][i + 1], pencere[i][0])
            if servis > pencere[i][1]:
                continue
            yeni = mesafe + d[konum][i + 1]
            if yeni >= best[0]:
                continue
            ayril = servis + o["service_time_s"]
            plan[v][-1].append(i)
            rest = kalan - {i}
            # dalgayı burada bitir
            donus = yeni + d[i + 1][0]
            dalga(v, rest, donus, ayril + t[i + 1][0]) if rest else arac(v + 1, rest, donus)
            if rest:
                durak(v, rest, yeni, i + 1, ayril, kg + o["weight_g"], m3 + o["volume_cm3"])
            plan[v][-1].pop()

    arac(0, frozenset(range(n)), 0)
    if best[1] is None:
        return None
    assignments = {
        vehicles[v]["id"]: [[orders[i]["id"] for i in wave] for wave in waves]
        for v, waves in enumerate(best[1])
        if waves
    }
    routes = build_routes(snapshot, assignments)
    assert not validate(snapshot, routes, 0)[0], validate(snapshot, routes, 0)[0]
    toplam = sum(r["distance_m"] for r in routes)
    assert toplam == best[0], (toplam, best[0])
    return {"distance_m": toplam, "assignments": assignments}


__all__ = [
    "SONUC",
    "araclar",
    "build_routes",
    "goruntu",
    "kesin_optimum",
    "matris",
    "plan_cost",
    "pyvrp_assign",
    "siparisler",
    "validate",
    "timedelta",
]
