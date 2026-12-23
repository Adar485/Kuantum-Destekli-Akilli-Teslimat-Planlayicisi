"""Uygulama sınamasında mesafe ve sürenin kaynağını ayrıştırır (sonuclar/uygulama.json -> uygulama_ozet.json)."""

import itertools
import json
import re

import ortak
from app.optimization.validation import build_routes, validate

metin = (ortak.SONUC / "uygulama.json").read_text(encoding="utf-8")
kayitlar = json.loads(re.sub(r"(T\d\d:\d\d:\d\d(?:\.\d+)?)Z\b", r"\1+00:00", metin))  # Python 3.10 "Z" okumaz
ozet = {}
for k in kayitlar:
    s = k["snapshot"]
    secili = s.get("planning_order_ids")
    s["orders"] = [o for o in s["orders"] if secili is None or o["id"] in secili]
    idx = {o["id"]: i + 1 for i, o in enumerate(s["orders"])}
    d, t = s["matrix"]["distances_m"], s["matrix"]["durations_s"]
    surus = sum(t[a][b] for r in k["rotalar"] for a, b in itertools.pairwise([0, *[idx[o] for o in r["duraklar"]], 0]))
    hizmet = sum(o["service_time_s"] for o in s["orders"])
    bitis = max(r["end_at"] for r in k["rotalar"])
    sonuc = {
        "tur": len(k["rotalar"]),
        "arac": len({r["vehicle_id"] for r in k["rotalar"]}),
        "km": sum(r["distance_m"] for r in k["rotalar"]) / 1000,
        "toplam_dk": sum(r["duration_s"] for r in k["rotalar"]) / 60,
        "surus_dk": surus / 60,
        "hizmet_dk": hizmet / 60,
        "bitis": bitis,
        "hacim_m3": sum(o["volume_cm3"] for o in s["orders"]) / 1e6,
    }
    if k["mod"] == "QAOA":
        # Aynı gruplar korunup her grubun sırası kusursuz seçilseydi mesafe.
        def tur(sira):
            yol = [0, *[idx[o] for o in sira], 0]
            return sum(d[a][b] for a, b in itertools.pairwise(yol))

        sonuc["gruplar"] = [len(p["order_ids"]) for p in k["parcalar"]]
        sonuc["grup_ici_en_iyi_km"] = sum(min(map(tur, itertools.permutations(p["order_ids"]))) for p in k["parcalar"]) / 1000
        sonuc["sure_s"] = k["sure_ms"] / 1000
    else:
        # Kapasite ve zaman koşulları altında, gruplama zorunluluğu olmadan en kısa plan.
        ortak.BASLANGIC = s["distribution_start"]
        ortak.YUKLEME_S = s["depot"].get("loading_time_s", 600)
        en_iyi = ortak.kesin_optimum(s, en_fazla_dalga=3)
        rotalar = build_routes(s, en_iyi["assignments"])
        assert not validate(s, rotalar, 0)[0]
        sonuc["kesin_km"] = sum(r["distance_m"] for r in rotalar) / 1000
        sonuc["kesin_tur"] = len(rotalar)
        sonuc["sure_s"] = k["sure_ms"] / 1000
    ozet.setdefault(str(k["boyut"]), {})[k["mod"]] = sonuc
(ortak.SONUC / "uygulama_ozet.json").write_text(json.dumps(ozet, indent=1), encoding="utf-8")
print(json.dumps(ozet, indent=1))
