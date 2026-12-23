"""Ham deney kayıtlarından özet istatistikleri (sonuclar/ozet.json) ve rapor grafiklerini üretir.

Çalıştırma: py -3.10 analiz.py
"""

import json
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SONUC = Path(__file__).resolve().parent / "sonuclar"
GRAFIK = SONUC / "grafikler"
GRAFIK.mkdir(exist_ok=True)


def oku(ad):
    dosya = SONUC / ad
    return [json.loads(s) for s in dosya.read_text(encoding="utf-8").splitlines() if s.strip()]


senaryolar = json.loads((SONUC / "deney2_senaryolar.json").read_text(encoding="utf-8"))
bilgi = {ad: v["bilgi"] for ad, v in senaryolar.items()}


def tekduze(ad):
    """Tekdüze rastgele bir bit dizisinin optimum olma olasılığı."""
    return bilgi[ad]["optimum_durum"] / 2 ** bilgi[ad]["kubit"]


# ---------------------------------------------------------------- Deney 1
d1 = oku("deney1.jsonl")
d1b = oku("deney1b.jsonl")
optimum = {(r["n"], r["ornek"]): r["distance_m"] for r in d1 if r["yontem"] == "KESIN"}
BOYUT = sorted({r["n"] for r in d1})


def fark(r):
    return 100 * (r["distance_m"] - optimum[r["n"], r["ornek"]]) / optimum[r["n"], r["ornek"]]


deney1 = {}
for n in BOYUT:
    satir = {"optimum_km": st.mean(v for (m, _), v in optimum.items() if m == n) / 1000}
    kayitlar = {y: [r for r in d1 if r["n"] == n and r["yontem"] == y] for y in ("PYVRP", "QAOA_STATEVECTOR", "QAOA_SHOTS")}
    kayitlar["AYRISTIRMA"] = [r for r in d1b if r["n"] == n]
    for y, v in kayitlar.items():
        ok = [r for r in v if r["feasible"]]
        farklar = [fark(r) for r in ok]
        satir[y] = {
            "calistirma": len(v),
            "basarili": len(ok),
            "fark_ort": st.mean(farklar),
            "fark_maks": max(farklar),
            "optimum_sayisi": sum(f < 0.005 for f in farklar),
            "km": st.mean(r["distance_m"] for r in ok) / 1000,
            "saniye": st.mean(r.get("seconds", 0) for r in v),
            "atis": st.mean(r.get("shots") or 0 for r in v),
            "grup": st.mean(r.get("partitions") or 0 for r in v),
            "kubit": max(r.get("qubits") or 0 for r in v),
        }
    deney1[n] = satir

# ---------------------------------------------------------------- Deney 2
klasik = oku("deney2_klasik.jsonl")
kuantum = oku("deney2_statevector.jsonl") + oku("deney2_shots.jsonl")
gurultu = oku("deney2_noisy.jsonl")
tum = klasik + kuantum + gurultu


def kapsayan(r):
    """Seçim tüm yeni siparişleri kapsıyor (atanmama cezası 1000 birim, maliyet farkları birkaç birim)."""
    return r["bulundu"] and r["fark"] < 500


def ozetle(v):
    s = {
        "calistirma": len(v),
        "optimum": sum(r["optimum_mu"] for r in v),
        "kapsayan": sum(kapsayan(r) for r in v),
        "plan_gecerli": sum(r.get("plan_gecerli", False) for r in v),
        "saniye": st.mean(r["saniye"] for r in v),
    }
    farklar = [r["fark"] for r in v if kapsayan(r)]
    s["fark_ort"] = st.mean(farklar) if farklar else None
    if "p_optimal" in v[0]:
        s["p_opt_ort"] = st.mean(r["p_optimal"] for r in v)
        s["p_opt_medyan"] = st.median(r["p_optimal"] for r in v)
        s["gecerli_oran"] = st.mean(r["gecerli_oran"] for r in v)
        s["yukseltme_medyan"] = st.median(r["p_optimal"] / tekduze(r["senaryo"]) for r in v)
    if "atis" in v[0]:
        s["atis"] = st.mean(r["atis"] for r in v)
    return s


def sec(kayitlar, **kosul):
    return [r for r in kayitlar if all(r.get(k) == v for k, v in kosul.items())]


deney2 = {
    "EXACT": ozetle(sec(klasik, yontem="EXACT")),
    "SEZGISEL": ozetle(sec(klasik, yontem="SEZGISEL")),
}
for yontem in ("SIMULATED_ANNEALING", "RANDOM_SAMPLING"):
    for atis in (4096, 45056):
        deney2[f"{yontem}_{atis}"] = ozetle(sec(klasik, yontem=yontem, ornek_sayisi=atis))
for p in (1, 2, 3):
    for sicak in (False, True):
        deney2[f"SV_p{p}_{int(sicak)}"] = ozetle(sec(kuantum, yontem="QAOA_STATEVECTOR", p=p, sicak=sicak))
for sicak in (False, True):
    deney2[f"SHOTS_{int(sicak)}"] = ozetle(sec(kuantum, yontem="QAOA_SHOTS", p=2, sicak=sicak))

# Gürültü: aynı senaryo ve tohumlarda ideal örnekleme ile eşleştirilmiş karşılaştırma.
kucuk = sorted({r["senaryo"] for r in gurultu})
tohum = sorted({r["tohum"] for r in gurultu})
gurultu_ozet = {"senaryolar": kucuk, "kubit": [bilgi[a]["kubit"] for a in kucuk]}
for sicak in (False, True):
    for ad, yontem, kaynak in (("ideal", "QAOA_SHOTS", kuantum), ("gurultulu", "QAOA_NOISY", gurultu)):
        v = [r for r in sec(kaynak, yontem=yontem, p=2, sicak=sicak) if r["senaryo"] in kucuk and r["tohum"] in tohum]
        s = ozetle(v)
        s["derinlik"] = st.mean(r["derinlik"] for r in v)
        s["iki_kubit"] = st.mean(r["iki_kubit"] for r in v)
        gurultu_ozet[f"{ad}_{int(sicak)}"] = s

devre = {}
for p in (1, 2, 3):
    devre[p] = {}
    for grup, kosul in (("16", lambda k: k == 16), ("kucuk", lambda k: k <= 11)):
        v = [r for r in kuantum if r["yontem"] == "QAOA_STATEVECTOR" and r["p"] == p and not r["sicak"] and kosul(r["kubit"])]
        devre[p][grup] = {
            "derinlik": st.mean(r["derinlik"] for r in v),
            "iki_kubit": st.mean(r["iki_kubit"] for r in v),
            "saniye": st.mean(r["saniye"] for r in v),
        }

sezgisel = {r["senaryo"]: r["optimum_mu"] for r in sec(klasik, yontem="SEZGISEL")}
sicak_etki = {}
for dogru in (True, False):
    for sicak in (False, True):
        v = [r for r in kuantum if r["yontem"] == "QAOA_STATEVECTOR" and r["sicak"] == sicak and sezgisel[r["senaryo"]] == dogru]
        sicak_etki[f"{int(dogru)}_{int(sicak)}"] = {**ozetle(v), "senaryo": sum(x == dogru for x in sezgisel.values())}

kesin = {r["senaryo"]: r for r in sec(klasik, yontem="EXACT")}
taahhut = {
    ad: {
        **{k: bilgi[ad][k] for k in ("taban_mesafe_m", "bastan_mesafe_m", "bastan_degisen_atama", "bastan_yanlis_yuklu", "yuklu_paket")},
        "yama_mesafe_m": kesin[ad]["mesafe_m"],
        "yama_degisen_atama": kesin[ad]["degisen_atama"],
    }
    for ad in bilgi
}

ozet = {
    "deney1": deney1,
    "senaryolar": bilgi,
    "deney2": deney2,
    "gurultu": gurultu_ozet,
    "devre": devre,
    "sicak_etki": sicak_etki,
    "taahhut": taahhut,
    "tekduze_p_opt": st.mean(tekduze(a) for a in bilgi),
    "tekduze_gecerli": st.mean(b["gecerli_durum"] / 2 ** b["kubit"] for b in bilgi.values()),
    "toplam_calistirma": {"deney1": len(d1) + len(d1b), "deney2": len(tum)},
}
(SONUC / "ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------------------------------------------------------------- grafikler
plt.rcParams.update(
    {
        "font.family": "Times New Roman",
        "font.size": 10,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.formatter.use_locale": False,
        "legend.frameon": False,
    }
)
CM = 1 / 2.54
LACIVERT, TURKUAZ, GRI = "#1F3A5F", "#1C7C7D", "#8A939D"


def tr(x, basamak=2):
    return f"{x:.{basamak}f}".replace(".", ",")


def virgul(eksen, basamak):
    eksen.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: tr(v, basamak)))


def kaydet(fig, ad):
    fig.savefig(GRAFIK / f"{ad}.png", dpi=300)
    plt.close(fig)


# 1) optimumdan uzaklık - sipariş sayısı
fig, ax = plt.subplots(figsize=(15 * CM, 8 * CM), layout="constrained")
for anahtar, etiket, renk, isaret, cizgi in (
    ("QAOA_SHOTS", "QAOA (atış örneklemesi)", TURKUAZ, "s", "-"),
    ("QAOA_STATEVECTOR", "QAOA (durum vektörü)", TURKUAZ, "o", "--"),
    ("AYRISTIRMA", "Gruplama + tam sayım", GRI, "^", "-."),
    ("PYVRP", "PyVRP", LACIVERT, "D", "-"),
):
    ax.plot(BOYUT, [deney1[n][anahtar]["fark_ort"] for n in BOYUT], label=etiket, color=renk, marker=isaret,
            linestyle=cizgi, linewidth=1.4, markersize=5)
ax.set_xlabel("Sipariş sayısı")
ax.set_ylabel("Optimumdan uzaklık (%)")
ax.set_xticks(BOYUT)
ax.legend(loc="upper left")
kaydet(fig, "optimumdan_uzaklik")

# 2) optimum örnekleme olasılığı - katman sayısı ve başlangıç türü (senaryo başına ortalama)
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15 * CM, 8 * CM), layout="constrained")
for ax, anahtar, baslik in ((ax1, "p_optimal", "Optimum örnekleme olasılığı"), (ax2, "gecerli_oran", "Uygulanabilir örnek oranı")):
    for sicak, etiket, renk, kayma in ((False, "Standart", LACIVERT, -0.18), (True, "Sıcak başlangıçlı", TURKUAZ, 0.18)):
        ort = []
        for p in (1, 2, 3):
            v = sec(kuantum, yontem="QAOA_STATEVECTOR", p=p, sicak=sicak)
            ort.append(st.mean(r[anahtar] for r in v))
            noktalar = [st.mean(r[anahtar] for r in v if r["senaryo"] == a) for a in bilgi]
            ax.plot([p + kayma] * len(noktalar), noktalar, ".", color=GRI, markersize=4, zorder=3)
        ax.bar([p + kayma for p in (1, 2, 3)], ort, width=0.32, color=renk, label=etiket, zorder=2)
    taban = ozet["tekduze_p_opt" if anahtar == "p_optimal" else "tekduze_gecerli"]
    ax.axhline(taban, color="black", linestyle=":", linewidth=1, label="Tekdüze rastgele")
    ax.set_xticks([1, 2, 3])
    ax.set_xlabel("QAOA katman sayısı (p)")
    ax.set_ylabel(baslik)
    virgul(ax.yaxis, 1)
ax1.set_ylim(0, 0.95)
ax1.legend(loc="upper left", fontsize=9)
kaydet(fig, "katman_ve_sicak_baslangic")

# 3) gürültü
fig, ax = plt.subplots(figsize=(15 * CM, 7.5 * CM), layout="constrained")
etiketler = ["Standart QAOA", "Sıcak başlangıçlı QAOA"]
x = [0, 1, 2.6, 3.6]
ideal = [gurultu_ozet[f"ideal_{s}"][m] for m in ("p_opt_ort", "gecerli_oran") for s in (0, 1)]
gur = [gurultu_ozet[f"gurultulu_{s}"][m] for m in ("p_opt_ort", "gecerli_oran") for s in (0, 1)]
b1 = ax.bar([v - 0.2 for v in x], ideal, width=0.38, color=LACIVERT, label="İdeal örnekleme")
b2 = ax.bar([v + 0.2 for v in x], gur, width=0.38, color=TURKUAZ, label="Gürültülü benzetim")
for kutular in (b1, b2):
    ax.bar_label(kutular, labels=[tr(k.get_height()) for k in kutular], fontsize=9, padding=2)
ax.set_xticks(x, [f"Optimum olasılığı\n{e}" if i < 2 else f"Uygulanabilir oran\n{e}" for i, e in enumerate(
    ["standart", "sıcak başlangıçlı", "standart", "sıcak başlangıçlı"])])
ax.set_ylim(0, max(ideal + gur) * 1.25)
virgul(ax.yaxis, 1)
ax.legend(loc="upper left")
kaydet(fig, "gurultu_etkisi")
print(json.dumps({k: ozet[k] for k in ("deney2", "gurultu", "devre", "sicak_etki", "toplam_calistirma")}, ensure_ascii=False))
