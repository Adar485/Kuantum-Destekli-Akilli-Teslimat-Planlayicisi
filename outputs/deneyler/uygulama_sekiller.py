"""Uygulama sınaması için harita ve graf şekillerini üretir (sonuclar/grafikler/uygulama-*.png).

Harita zemini: Geoapify osm-carto karoları (© OpenStreetMap katkıcıları), anahtar backend/.env'den okunur.
Yol geometrisi: kayıtlı rota geometrisi; kayıtlı değilse OSRM'den aynı durak sırasıyla alınır.
"""

import io
import itertools
import json
import math
import tempfile
import time
from pathlib import Path

import httpx
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
from PIL import Image

KLASOR = Path(__file__).resolve().parent
KOK = KLASOR.parents[1]
CIKTI = KLASOR / "sonuclar" / "grafikler"
ONBELLEK = Path(tempfile.gettempdir()) / "rota-karolari"
ONBELLEK.mkdir(exist_ok=True)
ANAHTAR = next(
    s.split("=", 1)[1].strip().strip("\"'")
    for s in (KOK / "backend" / ".env").read_text(encoding="utf-8").splitlines()
    if s.startswith("GEOAPIFY_API_KEY=")
)
K = json.loads((KLASOR / "sonuclar" / "uygulama.json").read_text(encoding="utf-8"))
TEK = json.loads((KLASOR / "sonuclar" / "uygulama_tek.json").read_text(encoding="utf-8"))
for k in TEK:
    k["boyut"] = "tek"
K += TEK
RENK = ["#1f5fbf", "#d9480f", "#0b7a4b", "#7b2cbf"]
plt.rcParams["font.family"] = "Times New Roman"

sekiz = next(k for k in K if k["boyut"] == 8 and k["mod"] == "PYVRP")
siparis = {o["id"]: o for o in sekiz["snapshot"]["orders"]}
sira = [o for r in sorted(sekiz["rotalar"], key=lambda r: r["start_at"]) for o in r["duraklar"]]
NO = {o: i + 1 for i, o in enumerate(sira)}
DEPO = sekiz["snapshot"]["depot"]["location"]


def nokta(o):
    return siparis[o]["location"]


def geometri(rota):
    if rota["geometri"]:
        return rota["geometri"]["coordinates"]
    noktalar = [DEPO, *[nokta(o) for o in rota["duraklar"]], DEPO]
    adres = ";".join(f"{p['lng']},{p['lat']}" for p in noktalar)
    yanit = httpx.get(
        f"https://router.project-osrm.org/route/v1/driving/{adres}?overview=full&geometries=geojson", timeout=30
    ).json()["routes"][0]
    print("OSRM geometri km", round(yanit["distance"] / 1000, 2), "kayit km", rota["distance_m"] / 1000)
    rota["geometri"] = {"coordinates": yanit["geometry"]["coordinates"]}
    time.sleep(1)
    return rota["geometri"]["coordinates"]


for k in K:
    for r in k["rotalar"]:
        geometri(r)

Z = 14


def piksel(lng, lat):
    n = 256 * 2**Z
    rad = math.radians(lat)
    return (lng + 180) / 360 * n, (1 - math.asinh(math.tan(rad)) / math.pi) / 2 * n


hepsi = [piksel(*c) for k in K for r in k["rotalar"] for c in r["geometri"]["coordinates"]]
x0, x1 = min(p[0] for p in hepsi) - 60, max(p[0] for p in hepsi) + 60
y0, y1 = min(p[1] for p in hepsi) - 60, max(p[1] for p in hepsi) + 60
# panel en/boy oranı 1,5
en, boy = x1 - x0, y1 - y0
if en / boy < 1.5:
    x0, x1 = x0 - (1.5 * boy - en) / 2, x1 + (1.5 * boy - en) / 2
else:
    y0, y1 = y0 - (en / 1.5 - boy) / 2, y1 + (en / 1.5 - boy) / 2
tx, ty = range(int(x0 // 256), int(x1 // 256) + 1), range(int(y0 // 256), int(y1 // 256) + 1)
print("karo", len(tx) * len(ty))
assert len(tx) * len(ty) <= 80
zemin = Image.new("RGB", (len(tx) * 256, len(ty) * 256))
with httpx.Client(timeout=30, headers={"User-Agent": "rota-raporu/1.0"}) as istemci:
    for i, x in enumerate(tx):
        for j, y in enumerate(ty):
            dosya = ONBELLEK / f"{Z}-{x}-{y}.png"
            if not dosya.exists():
                yanit = istemci.get(f"https://maps.geoapify.com/v1/tile/osm-carto/{Z}/{x}/{y}.png", params={"apiKey": ANAHTAR})
                assert yanit.status_code == 200, yanit.status_code
                dosya.write_bytes(yanit.content)
                time.sleep(0.25)
            zemin.paste(Image.open(dosya).convert("RGB"), (i * 256, j * 256))
ox, oy = tx[0] * 256, ty[0] * 256


def ad(k, rota):
    araclar = sorted({r["vehicle_id"] for r in k["rotalar"]})
    return f"Araç {araclar.index(rota['vehicle_id']) + 1}, tur {rota['wave_no']}"


def duraklar(ax, k, donustur):
    for r in k["rotalar"]:
        for o in r["duraklar"]:
            x, y = donustur(nokta(o))
            ax.plot(x, y, "o", ms=10, mfc="white", mec="black", mew=1, zorder=5)
            ax.text(x, y, str(NO[o]), ha="center", va="center", fontsize=7.5, fontweight="bold", zorder=6)
    x, y = donustur(DEPO)
    ax.plot(x, y, "s", ms=11, color="black", zorder=5)
    ax.text(x, y, "D", ha="center", va="center", fontsize=7.5, color="white", fontweight="bold", zorder=6)


def harita(ax, k):
    ax.imshow(zemin, alpha=0.75)
    for i, r in enumerate(sorted(k["rotalar"], key=lambda r: (r["vehicle_id"], r["wave_no"]))):
        xy = [piksel(*c) for c in r["geometri"]["coordinates"]]
        ax.plot([p[0] - ox for p in xy], [p[1] - oy for p in xy], color=RENK[i], lw=2.4 - 0.35 * i, label=ad(k, r))
    duraklar(ax, k, lambda p: tuple(a - b for a, b in zip(piksel(p["lng"], p["lat"]), (ox, oy))))
    ax.set_xlim(x0 - ox, x1 - ox)
    ax.set_ylim(y1 - oy, y0 - oy)
    ax.text(0.995, 0.008, "© OpenStreetMap katkıcıları · Geoapify", transform=ax.transAxes, ha="right", va="bottom",
            fontsize=5.5, bbox={"fc": "white", "alpha": 0.8, "lw": 0, "pad": 1})
    ax.legend(loc="lower left", fontsize=7, framealpha=0.9, handlelength=1.5)


def graf(ax, k):
    idx = {o["id"]: i + 1 for i, o in enumerate(k["snapshot"]["orders"])}
    d = k["snapshot"]["matrix"]["distances_m"]
    konum = lambda p: (piksel(p["lng"], p["lat"])[0], -piksel(p["lng"], p["lat"])[1])
    for i, r in enumerate(sorted(k["rotalar"], key=lambda r: (r["vehicle_id"], r["wave_no"]))):
        yol = [None, *r["duraklar"], None]
        for a, b in itertools.pairwise(yol):
            p, q = konum(nokta(a) if a else DEPO), konum(nokta(b) if b else DEPO)
            egri = 0.16 if len(r["duraklar"]) > 1 else 0.3 + 0.32 * sum(len(t["duraklar"]) == 1 and t["start_at"] < r["start_at"] for t in k["rotalar"])
            ax.add_patch(FancyArrowPatch(p, q, connectionstyle=f"arc3,rad={egri}", arrowstyle="-|>",
                                         mutation_scale=8, color=RENK[i], lw=1.3, shrinkA=6, shrinkB=6))
            dx, dy = q[0] - p[0], q[1] - p[1]
            km = d[idx[a] if a else 0][idx[b] if b else 0] / 1000
            ax.text((p[0] + q[0]) / 2 + egri * dy * 0.5, (p[1] + q[1]) / 2 - egri * dx * 0.5,
                    f"{km:.1f}".replace(".", ","), fontsize=7, color=RENK[i], ha="center", va="center",
                    bbox={"fc": "white", "lw": 0, "pad": 0.4, "alpha": 0.9}, zorder=4)
    duraklar(ax, k, konum)
    ax.set_xlim(x0, x1)
    ax.set_ylim(-y1, -y0)


for boyut in (3, 6, 8, "tek"):
    fig, eksen = plt.subplots(2, 2, figsize=(6.1, 4.5), dpi=300)
    for sutun, (mod, baslik) in enumerate((("PYVRP", "Klasik (PyVRP)"), ("QAOA", "Kuantum (QAOA)"))):
        k = next(k for k in K if k["boyut"] == boyut and k["mod"] == mod)
        km = f"{sum(r['distance_m'] for r in k['rotalar']) / 1000:.1f}".replace(".", ",")
        harita(eksen[0][sutun], k)
        graf(eksen[1][sutun], k)
        eksen[0][sutun].set_title(f"({'ab'[sutun]}) {baslik}: {len(k['rotalar'])} tur, {km} km", fontsize=9)
        eksen[1][sutun].set_title(f"({'cd'[sutun]}) {baslik} grafı", fontsize=9)
    for ax in eksen.flat:
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_aspect("equal")
    fig.tight_layout(pad=0.3, w_pad=0.5, h_pad=0.6)
    fig.savefig(CIKTI / f"uygulama-{boyut}.png")
    plt.close(fig)

(KLASOR / "sonuclar" / "uygulama_duraklar.json").write_text(
    json.dumps(
        [
            {"no": NO[o], "adres": siparis[o]["address_text"], "kg": siparis[o]["weight_g"] / 1000,
             "m3": siparis[o]["volume_cm3"] / 1e6,
             "boyutlar": sorted({k["boyut"] for k in K if k["boyut"] != "tek" for r in k["rotalar"] if o in r["duraklar"]})}
            for o in sira
        ],
        ensure_ascii=False,
    ),
    encoding="utf-8",
)
print(json.loads((KLASOR / "sonuclar" / "uygulama_duraklar.json").read_text(encoding="utf-8")))
