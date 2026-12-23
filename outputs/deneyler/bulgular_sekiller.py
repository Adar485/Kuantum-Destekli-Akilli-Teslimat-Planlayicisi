"""Tez Bölüm 4 için şekiller: yalnızca kaydedilmiş gerçek deney sonuçlarından çizilir.

Girdiler: sonuclar/karsilastirma_99siparis_1arac.json, sonuclar/gercek_cihaz_4siparis.json,
kökteki rota-raporu-klasik-ideal.pdf ve rota-raporu-klasik-kuantum.pdf (uygulamanın ürettiği raporlar).
Çıktı: sonuclar/grafikler/b4_*.png
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pymupdf
from PIL import Image

KOK = Path(__file__).resolve().parent
PROJE = KOK.parents[1]
SON = KOK / "sonuclar"
CIK = SON / "grafikler"
CIK.mkdir(exist_ok=True)

MAVI, TURUNCU, YESIL = "#257de0", "#f47230", "#00b894"
METIN, IKINCIL, IZGARA = "#1f1f1f", "#5c5c5c", "#e3e3e3"
plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman"], "font.size": 11,
    "axes.edgecolor": IKINCIL, "axes.labelcolor": METIN, "xtick.color": IKINCIL, "ytick.color": IKINCIL,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 220, "savefig.bbox": "tight",
})
tr = lambda x, n=1: f"{x:.{n}f}".replace(".", ",")

k = json.loads((SON / "karsilastirma_99siparis_1arac.json").read_text(encoding="utf-8"))
y = k["yontemler"]

# 1) Toplam mesafe
etiket = ["Klasik PyVRP\n(uygulama, 5 sn)", "Klasik PyVRP\n(en iyi, 120 sn)", "QAOA\nideal benzetim", "QAOA\nIBM ibm_fez"]
km = [y["klasik_pyvrp"]["mesafe_km"], k["klasik_ek_deney"]["en_iyi_km"], y["qaoa_ideal_simulator"]["mesafe_km"], y["qaoa_gercek_ibm_fez"]["mesafe_km"]]
sefer = [y["klasik_pyvrp"]["sefer_sayisi"], 2, y["qaoa_ideal_simulator"]["sefer_sayisi"], y["qaoa_gercek_ibm_fez"]["sefer_sayisi"]]
fig, ax = plt.subplots(figsize=(6.6, 3.0))
yy = range(len(km))[::-1]
ax.barh(list(yy), km, color=MAVI, height=0.55)
for i, (v, s) in zip(yy, zip(km, sefer)):
    ax.text(v + 2, i, f"{tr(v, 2)} km · {s} sefer", va="center", color=METIN, fontsize=10)
ax.set_yticks(list(yy), etiket)
ax.set_xlim(0, 235)
ax.set_xlabel("Toplam yol mesafesi (km)")
ax.xaxis.grid(True, color=IZGARA); ax.set_axisbelow(True)
fig.savefig(CIK / "b4_mesafe.png"); plt.close(fig)

# 2) Grup bazında uygulanabilir oran (logaritmik)
fig, ax = plt.subplots(figsize=(6.6, 3.2))
for ad, renk, isaret, eti in (("qaoa_ideal_simulator", MAVI, "o", "İdeal benzetim (25 grup)"),
                             ("qaoa_gercek_ibm_fez", TURUNCU, "s", "IBM ibm_fez (28 deneme)")):
    g = y[ad]["gruplar"]
    xs = [p["no"] for p in g if p["uygulanabilir_oran"] > 0]
    ys = [100 * p["uygulanabilir_oran"] for p in g if p["uygulanabilir_oran"] > 0]
    ax.plot(xs, ys, color=renk, lw=2, marker=isaret, ms=5, label=eti)
    sifir = [p["no"] for p in g if p["uygulanabilir_oran"] == 0]
    if sifir:
        ax.plot(sifir, [0.012] * len(sifir), ls="none", marker="v", ms=8, color=renk)
        ax.annotate("uygulanabilir örnek yok", (sifir[0], 0.012), xytext=(sifir[0] - 9, 0.02),
                    color=METIN, fontsize=9, arrowprops=dict(arrowstyle="-", color=IKINCIL, lw=0.8))
ax.set_yscale("log")
ax.set_ylim(0.009, 30)
ax.set_yticks([0.01, 0.1, 1, 10], ["0,01", "0,1", "1", "10"])
ax.set_xlabel("Grup (çözüm sırası)")
ax.set_ylabel("Uygulanabilir örnek oranı (%)")
ax.yaxis.grid(True, color=IZGARA); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=9.5)
fig.savefig(CIK / "b4_uygulanabilir_oran.png"); plt.close(fig)

# 3) 4 siparişlik pilot: 24 sıranın amaç değeri ve cihazın ölçtükleri
p = json.loads((SON / "gercek_cihaz_4siparis.json").read_text(encoding="utf-8"))
import itertools, sys
sys.path.insert(0, str(PROJE / "backend"))
olculen = {c["24_icinde_sira"]: c["amac_km"] for c in p["olculen_uygulanabilir_cozumler"]}
deger = p["tum_siralar_km"] if "tum_siralar_km" in p else None
if deger:
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    xs = list(range(1, len(deger) + 1))
    renk = [TURUNCU if i in olculen else "#c9d9ee" for i in xs]
    ax.bar(xs, deger, color=renk, width=0.75)
    ax.set_ylim(19, 26)
    ax.set_xlabel("Uygulanabilir çözümler (amaç değerine göre sıralı)")
    ax.set_ylabel("Rota uzunluğu (km)")
    ax.yaxis.grid(True, color=IZGARA); ax.set_axisbelow(True)
    ax.set_xticks([1, 5, 7, 16, 23, 24])
    secim = min(olculen.values())
    ax.annotate(f"cihazın seçtiği: {tr(secim, 2)} km", (min(olculen, key=olculen.get), secim),
                xytext=(2.2, 25.3), color=METIN, fontsize=9.5, arrowprops=dict(arrowstyle="-", color=IKINCIL, lw=0.8))
    ax.annotate(f"optimum: {tr(deger[0], 2)} km", (1, deger[0]), xytext=(1.2, 24.3), color=METIN, fontsize=9.5,
                arrowprops=dict(arrowstyle="-", color=IKINCIL, lw=0.8))
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=TURUNCU, label="Cihazda ölçülen (1'er atış)"), Patch(color="#c9d9ee", label="Ölçülmeyen")],
              frameon=False, fontsize=9.5, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    fig.savefig(CIK / "b4_pilot_siralar.png"); plt.close(fig)


# 4) Uygulamanın PDF raporlarından rota grafikleri
def grafik(pdf, sayfa):
    s = pymupdf.open(PROJE / pdf)[sayfa - 1]
    bas = s.search_for("Rota ")[0] if s.search_for("Rota ") else None
    alt = s.search_for("Şekil")[0]
    ust = (bas.y1 + 6) if bas else 60
    kirp = pymupdf.Rect(70, ust, s.rect.width - 70, alt.y0 - 6)
    pix = s.get_pixmap(clip=kirp, dpi=200)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    # boş kenarları kırp
    g = im.convert("L").point(lambda v: 0 if v > 245 else 255).getbbox()
    return im.crop((max(0, g[0] - 20), max(0, g[1] - 20), min(im.width, g[2] + 20), min(im.height, g[3] + 20)))


def panel(parcalar, ad, sutun=2):
    from PIL import ImageDraw, ImageFont
    w = max(p.width for p in parcalar); h = max(p.height for p in parcalar)
    satir = (len(parcalar) + sutun - 1) // sutun
    tuval = Image.new("RGB", (w * sutun, (h + 70) * satir), "white")
    yazi = ImageFont.truetype("C:/Windows/Fonts/times.ttf", 54)
    for n, p in enumerate(parcalar):
        x, yy0 = (n % sutun) * w, (n // sutun) * (h + 70)
        tuval.paste(p, (x + (w - p.width) // 2, yy0 + 70 + (h - p.height) // 2))
        ImageDraw.Draw(tuval).text((x + 20, yy0 + 5), f"({'abcd'[n]})", fill="black", font=yazi)
    tuval.save(CIK / ad)


KK, KI = "rota-raporu-klasik-kuantum.pdf", "rota-raporu-klasik-ideal.pdf"
panel([grafik(KK, 2), grafik(KK, 4)], "b4_rota_klasik.png")
panel([grafik(KI, 6), grafik(KI, 8)], "b4_rota_ideal.png")
panel([grafik(KK, 6), grafik(KK, 8), grafik(KK, 10), grafik(KK, 11)], "b4_rota_cihaz.png")
print("tamam", sorted(x.name for x in CIK.glob("b4_*")))
