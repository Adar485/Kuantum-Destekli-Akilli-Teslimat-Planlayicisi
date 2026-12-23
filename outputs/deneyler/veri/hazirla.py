"""ham_yerler.json'dan 100 gerçek teslimat noktası seçer ve siparis/araç kümesini üretir.

Veritabanına dokunmaz. Çıktı: siparisler_100.json, araclar_5.json (tekrarlanabilir, sabit tohum).
"""
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np

KLASOR = Path(__file__).parent
TOHUM = 2026
GUN = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date(2026, 12, 21)
ADET = 100
EN_AZ_ARALIK_M = 80  # aynı noktaya iki sipariş düşmesin


def mesafe_m(a, b):
    r = 6371000
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def temizle(metin):
    metin = (metin or "").strip().replace("Elâzığ", "Elazığ")
    return re.sub(r"\bMah\.?$", "Mahallesi", metin).strip()


ham = json.loads((KLASOR / "ham_yerler.json").read_text(encoding="utf-8"))
adaylar = []
for kayit in ham:
    o = kayit["ozellik"]
    ad, sokak = (o.get("name") or "").strip(), (o.get("street") or "").strip()
    mahalle = temizle(o.get("suburb") or o.get("district"))
    if not ad or not sokak or not mahalle or len(ad) < 2:
        continue
    adres = f"{mahalle}, {sokak}" + (f" No: {o['housenumber']}" if o.get("housenumber") else "")
    adres += f", {o.get('postcode', '')} Elazığ/Merkez".replace(" ,", ",")
    adaylar.append({"musteri": ad[:100], "adres": adres[:250], "mahalle": mahalle,
                    "lat": round(kayit["lat"], 6), "lng": round(kayit["lng"], 6), "kategori": kayit["kategori"]})

rng = np.random.default_rng(TOHUM)
sira = rng.permutation(len(adaylar))
secilen, ad_sayisi, kat_sayisi = [], {}, {}
KATEGORI_SINIRI = 25  # tek bir tür (ör. eczane) listeye hâkim olmasın
for i in sira:
    a = adaylar[i]
    if ad_sayisi.get(a["musteri"], 0) >= 3:  # zincir mağazalar (BİM, A101...) listeyi doldurmasın
        continue
    if kat_sayisi.get(a["kategori"], 0) >= KATEGORI_SINIRI:
        continue
    if any(mesafe_m((a["lat"], a["lng"]), (b["lat"], b["lng"])) < EN_AZ_ARALIK_M for b in secilen):
        continue
    secilen.append(a)
    ad_sayisi[a["musteri"]] = ad_sayisi.get(a["musteri"], 0) + 1
    kat_sayisi[a["kategori"]] = kat_sayisi.get(a["kategori"], 0) + 1
    if len(secilen) == ADET:
        break
if len(secilen) < ADET:
    sys.exit(f"Yalnızca {len(secilen)} uygun nokta bulundu")

secilen.sort(key=lambda a: (a["mahalle"], a["lat"], a["lng"]))
siparisler = []
for n, a in enumerate(secilen, 1):
    kg = float(np.clip(rng.lognormal(math.log(15), 0.6), 2, 60))
    yogunluk = rng.uniform(80, 250)  # kg/m³, koli yoğunluğu
    m3 = float(np.clip(kg / yogunluk, 0.005, 1.0))
    siparisler.append({
        "externalId": f"26122{n:07d}",
        "customer": a["musteri"], "address": a["adres"], "district": "Merkez", "city": "Elazığ",
        "lat": a["lat"], "lng": a["lng"],
        "weightKg": round(kg, 1), "volumeM3": round(m3, 3),
        "serviceMinutes": 5, "windowStart": "06:00", "windowEnd": "23:30", "date": GUN.isoformat(),
        "locationVerified": True, "priority": "normal", "status": "pending", "packageLocation": "depot",
        "_mahalle": a["mahalle"], "_kategori": a["kategori"],
    })

araclar = [
    {"plate": "23 TSL 101", "name": "Mercedes Sprinter", "driver": "Sürücü 1", "capacityKg": 1000, "capacityM3": 10.0, "color": "#168b70"},
    {"plate": "23 TSL 102", "name": "Ford Transit", "driver": "Sürücü 2", "capacityKg": 800, "capacityM3": 8.0, "color": "#2563eb"},
    {"plate": "23 TSL 103", "name": "Fiat Doblo", "driver": "Sürücü 3", "capacityKg": 600, "capacityM3": 4.0, "color": "#d97706"},
    {"plate": "23 TSL 104", "name": "Renault Kangoo", "driver": "Sürücü 4", "capacityKg": 500, "capacityM3": 3.5, "color": "#9333ea"},
    {"plate": "23 TSL 105", "name": "Citroen Berlingo", "driver": "Sürücü 5", "capacityKg": 450, "capacityM3": 3.3, "color": "#dc2626"},
]
for a in araclar:
    a.update(shiftStart="08:00", shiftEnd="18:00", available=True)

(KLASOR / "siparisler_100.json").write_text(json.dumps(siparisler, ensure_ascii=False, indent=1), encoding="utf-8")
(KLASOR / "araclar_5.json").write_text(json.dumps(araclar, ensure_ascii=False, indent=1), encoding="utf-8")

kg = [s["weightKg"] for s in siparisler]
m3 = [s["volumeM3"] for s in siparisler]
print(f"{len(siparisler)} sipariş, tarih {GUN}")
print(f"ağırlık: toplam {sum(kg):.0f} kg (ort {np.mean(kg):.1f}, min {min(kg)}, maks {max(kg)}); filo {sum(a['capacityKg'] for a in araclar)} kg")
print(f"hacim:  toplam {sum(m3):.2f} m³ (ort {np.mean(m3):.3f}, min {min(m3)}, maks {max(m3)}); filo {sum(a['capacityM3'] for a in araclar):.1f} m³")
mah = {}
for s in siparisler:
    mah[s["_mahalle"]] = mah.get(s["_mahalle"], 0) + 1
print("mahalle dağılımı:", dict(sorted(mah.items(), key=lambda x: -x[1])))
depo = (38.674395, 39.192495)
uz = [mesafe_m(depo, (s["lat"], s["lng"])) / 1000 for s in siparisler]
print(f"depoya kuş uçuşu: ort {np.mean(uz):.1f} km, maks {max(uz):.1f} km")
