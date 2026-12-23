"""Uygulamanın güncel ilk planlama kodunu (yakınlık grupları + tek tur) sınama verisiyle çalıştırır.

Senaryolar: sınamadaki 3, 6, 8 siparişlik kümeler (iki araç) ve 8 sipariş / tek büyük araç (500 kg, 12 m³).
Ayarlar uygulamanın varsayılanı; 3 tohum. Çıktı: sonuclar/uygulama_yeni_yontem.json
"""

import copy
import json
import re
from concurrent.futures import ProcessPoolExecutor

import ortak
from app.optimization.initial_planning import solve_initial
from app.optimization.qaoa import solve_qaoa
from app.optimization.validation import validate

metin = (ortak.SONUC / "uygulama.json").read_text(encoding="utf-8")
KAYIT = json.loads(re.sub(r"(T\d\d:\d\d:\d\d(?:\.\d+)?)Z\b", r"\1+00:00", metin))


def senaryo(ad):
    boyut = 8 if ad == "8-tek-arac" else int(ad)
    s = copy.deepcopy(next(k for k in KAYIT if k["boyut"] == boyut and k["mod"] == "PYVRP")["snapshot"])
    if s.get("planning_order_ids") is not None:
        s["orders"] = [o for o in s["orders"] if o["id"] in s["planning_order_ids"]]
    if ad == "8-tek-arac":
        s["vehicles"] = [{**s["vehicles"][0], "capacity_weight_g": 500_000, "capacity_volume_cm3": 12_000_000}]
    return s


def coz(is_):
    ad, tohum = is_
    s = senaryo(ad)
    config = {"backend": "statevector", "p": 2, "warm_start": False, "shots": 1024, "final_shots": 4096,
              "maxiter": 30, "restarts": 1, "seed": tohum, "reference_diagnostics": True}
    r = solve_initial(s, config, 16, 45056, 600, lambda: None, lambda m, c, sh, sec, check: solve_qaoa(m, c, sh, sec, check))
    if not r["routes"]:
        return {"senaryo": ad, "tohum": tohum, "hata": r.get("error_code")}
    return {
        "senaryo": ad, "tohum": tohum, "gecerli": not validate(s, r["routes"], 0)[0], "tur": len(r["routes"]),
        "km": sum(x["distance_m"] for x in r["routes"]) / 1000, "dk": sum(x["duration_s"] for x in r["routes"]) / 60,
        "gruplar": [len(p["order_ids"]) for p in r["metrics"]["quantum_partitions"]],
        "atis": r["metrics"]["total_shots"], "politika": r["metrics"]["partitioning_policy"],
    }


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as havuz:
        sonuc = list(havuz.map(coz, [(a, t) for a in ("3", "6", "8", "8-tek-arac") for t in (11, 22, 33)]))
    (ortak.SONUC / "uygulama_yeni_yontem.json").write_text(json.dumps(sonuc, indent=1), encoding="utf-8")
    for r in sonuc:
        print(r["senaryo"], r["tohum"], r.get("hata") or (r["gecerli"], r["tur"], r["km"], round(r["dk"], 1), r["gruplar"], r["politika"][:9]))
