"""Grupları tek turda birleştirme denemesi (uygulama kodu değiştirilmez).

Uygulama sınamasındaki 8 sipariş, tek araç (500 kg, 12 m³). Üç durum:
  mevcut      : uygulamanın teslimat saatine göre grupları, her grup ayrı tur
  zincir      : aynı gruplar, depoya dönmeden tek tur
  yakin_zincir: depo çevresinde açıya göre süpürme grupları, tek tur
Zincirde her grubun QUBO'su, matrisin depo satırı/sütunu değiştirilerek kurulur:
başlangıç = önceki grubun son durağı; bitiş = sonraki grubun en yakın noktası (son grupta depo).
Çıktı: sonuclar/uygulama_birlestirme.json
"""

import copy
import itertools
import json
import math
import re
import time
from concurrent.futures import ProcessPoolExecutor

import ortak
from app.optimization.initial_planning import partition_orders
from app.optimization.initial_qubo import InitialQubo
from app.optimization.qaoa import solve_qaoa
from app.optimization.validation import build_routes, validate

TOHUMLAR = [11, 22, 33, 44, 55]


def yukle():
    metin = (ortak.SONUC / "uygulama.json").read_text(encoding="utf-8")
    kayitlar = json.loads(re.sub(r"(T\d\d:\d\d:\d\d(?:\.\d+)?)Z\b", r"\1+00:00", metin))
    s = next(k for k in kayitlar if k["boyut"] == 8 and k["mod"] == "PYVRP")["snapshot"]
    arac = s["vehicles"][0]
    arac.update(capacity_weight_g=500_000, capacity_volume_cm3=12_000_000)
    s["vehicles"] = [arac]
    s["selected_vehicle_ids"] = [arac["id"]]
    return s


def supurme_gruplari(s):
    depo = s["depot"]["location"]
    aci = {
        o["id"]: math.atan2(
            o["location"]["lat"] - depo["lat"], (o["location"]["lng"] - depo["lng"]) * math.cos(math.radians(depo["lat"]))
        )
        for o in s["orders"]
    }
    sirali = sorted(aci, key=aci.get)
    bosluk = [(aci[sirali[(i + 1) % len(sirali)]] - aci[sirali[i]]) % math.tau for i in range(len(sirali))]
    bas = (bosluk.index(max(bosluk)) + 1) % len(sirali)  # en büyük açısal boşluktan sonra başla
    sirali = sirali[bas:] + sirali[:bas]
    return [sirali[:4], sirali[4:]]


def coz(is_):
    durum, tohum = is_
    s = yukle()
    arac = s["vehicles"][0]["id"]
    idx = {o["id"]: i + 1 for i, o in enumerate(s["orders"])}
    gruplar = supurme_gruplari(s) if durum == "yakin_zincir" else partition_orders(s, 16)
    d, t = s["matrix"]["distances_m"], s["matrix"]["durations_s"]
    config = {"backend": "statevector", "p": 2, "warm_start": False, "shots": 1024, "final_shots": 4096,
              "maxiter": 30, "restarts": 1, "seed": tohum, "reference_diagnostics": False}
    basla = time.perf_counter()
    turlar, konum, kubit = [], 0, []
    for g, grup in enumerate(gruplar):
        alt = copy.deepcopy(s)
        if durum != "mevcut":
            sonraki = [idx[o] for o in gruplar[g + 1]] if g + 1 < len(gruplar) else [0]
            for i in (idx[o] for o in grup):
                for m, kaynak in ((alt["matrix"]["distances_m"], d), (alt["matrix"]["durations_s"], t)):
                    m[0][i] = kaynak[konum][i]
                    m[i][0] = min(kaynak[i][j] for j in sonraki)
        model = InitialQubo(alt, 16, grup, {}, [arac])
        kubit.append(model.n)
        bits = solve_qaoa(model, config, 45056, 600)["bits"]
        if bits is None:
            return {"durum": durum, "tohum": tohum, "gecerli": False}
        sira = [o for tur in model.assignments(bits)[arac] for o in tur]
        turlar.append(sira)
        konum = idx[sira[-1]]
    if durum != "mevcut":
        turlar = [[o for tur in turlar for o in tur]]
    rotalar = build_routes(s, {arac: turlar})
    return {
        "durum": durum, "tohum": tohum, "gecerli": not validate(s, rotalar, 0)[0], "tur": len(rotalar),
        "km": sum(r["distance_m"] for r in rotalar) / 1000, "dk": sum(r["duration_s"] for r in rotalar) / 60,
        "kubit": kubit, "sira": [[idx[o] for o in tur] for tur in turlar], "saniye": time.perf_counter() - basla,
    }


def kesin():
    s = yukle()
    arac = s["vehicles"][0]["id"]
    d = s["matrix"]["distances_m"]

    def uzunluk(p):
        yol = [0, *p, 0]
        return sum(d[a][b] for a, b in itertools.pairwise(yol))

    for p in sorted(itertools.permutations(range(1, 9)), key=uzunluk):
        rotalar = build_routes(s, {arac: [[s["orders"][i - 1]["id"] for i in p]]})
        if not validate(s, rotalar, 0)[0]:
            return {"km": uzunluk(p) / 1000, "dk": sum(r["duration_s"] for r in rotalar) / 60}


if __name__ == "__main__":
    isler = [(d, t) for d in ("mevcut", "zincir", "yakin_zincir") for t in TOHUMLAR]
    with ProcessPoolExecutor(6) as havuz:
        sonuclar = list(havuz.map(coz, isler))
    cikti = {"kesin_tek_tur": kesin(), "calistirmalar": sonuclar}
    (ortak.SONUC / "uygulama_birlestirme.json").write_text(json.dumps(cikti, indent=1), encoding="utf-8")
    print("kesin", cikti["kesin_tek_tur"])
    for r in sonuclar:
        print(r["durum"], r["tohum"], r["gecerli"], r.get("tur"), r.get("km"), round(r.get("dk", 0), 1), r.get("sira"))
