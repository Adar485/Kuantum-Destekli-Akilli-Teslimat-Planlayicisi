"""Elazığ merkezinden gerçek yerleri (ad, adres, koordinat) Geoapify Places ile çeker."""
import json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path
kok = Path(__file__).resolve().parents[3]
anahtar = [m[1].strip().strip('"\'') for l in open(kok/'backend'/'.env', encoding='utf-8-sig') if (m := re.match(r'\s*GEOAPIFY_API_KEY\s*=(.*)', l))][0]
KATEGORILER = ["commercial.supermarket","commercial.clothing","commercial.food_and_drink","commercial.electronics",
  "commercial.books","commercial.gift_and_souvenir","commercial.florist","commercial.hardware_and_diy","commercial.furniture_and_interior",
  "catering.restaurant","catering.cafe","catering.fast_food","healthcare.pharmacy","healthcare.clinic_or_praxis","healthcare.hospital",
  "education.school","education.library","education.university","service.financial.bank","accommodation.hotel",
  "sport.fitness","service.beauty","service.vehicle","office.government","building.public_and_civil"]
# Elazığ il merkezi çevresi (lng_min,lat_min,lng_max,lat_max)
KUTU = "39.12,38.63,39.28,38.72"
sonuc = {}
for kat in KATEGORILER:
    q = urllib.parse.urlencode({"categories": kat, "filter": "rect:" + KUTU, "limit": 100, "lang": "tr", "apiKey": anahtar})
    try:
        veri = json.load(urllib.request.urlopen("https://api.geoapify.com/v2/places?" + q, timeout=30))
    except Exception as hata:
        print(kat, "HATA", str(hata).replace(anahtar, "***")[:100]); continue
    for f in veri.get("features", []):
        p = f["properties"]
        sonuc[p.get("place_id", p.get("formatted"))] = {"kategori": kat, "ozellik": p, "lng": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1]}
    print(kat, len(veri.get("features", [])))
    time.sleep(0.25)
(Path(__file__).parent / "ham_yerler.json").write_text(json.dumps(list(sonuc.values()), ensure_ascii=False, indent=1), encoding="utf-8")
print("toplam benzersiz:", len(sonuc))
