"""Deney 2: Yeniden planlamada rota yaması seçimi.

12 sentetik senaryo (3 tür x 4): 3 araç, yayımlanmış planda 6 sipariş; bir aracın paketleri yüklenmiş.
  A: 1 yeni sipariş   B: 2 yeni sipariş   C: 1 yeni sipariş + bir araçta 45 dk gecikme
Aday havuzu patches.generate_pool ile üretilir, QUBO build_qubo ile kurulur (bütçe 2, 16 kübit);
tüm yöntemler aynı havuzu çözer.
Çalıştırma: py -3.10 deney2_yeniden_planlama.py [havuz|klasik|statevector|shots|noisy]
"""

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import ortak
from app.optimization.patches import apply_selection, generate_pool
from app.optimization.qubo import all_energies, build_qubo

BUTCE = 2
KUBIT = 16
TOHUMLAR = [11, 22, 33, 44, 55]
TURLER = {"A": (1, 0), "B": (2, 0), "C": (1, 2700)}


def senaryo(tur, k):
    yeni_adet, gecikme = TURLER[tur]
    taban_no = 500 + 10 * "ABC".index(tur) + k
    eski = ortak.siparisler(6, taban_no)
    yeni = ortak.siparisler(yeni_adet, taban_no + 5000, onek="y")
    araclar = ortak.araclar(3)
    tum = ortak.goruntu(eski + yeni, araclar)
    matris = ortak.matris(tum)

    # Yayımlanmış plan: yalnız eski siparişler için PyVRP çözümü.
    taban = ortak.goruntu(eski, araclar)
    taban["matrix"] = {
        "provider": matris["provider"],
        **{key: [row[:7] for row in matris[key][:7]] for key in ("distances_m", "durations_s")},
    }
    atama, atanmayan = ortak.pyvrp_assign(taban, 5, seed=11)
    assert not atanmayan, atanmayan
    base_routes = ortak.build_routes(taban, atama)
    assert not ortak.validate(taban, base_routes, 0)[0]

    # Plan yayımlandı: siparişler PLANNED; ilk rotanın paketleri araca yüklendi.
    yuklu_arac = sorted(base_routes, key=lambda r: (r["vehicle_id"], r["wave_no"]))[0]["vehicle_id"]
    yuklu = {
        s["order_id"]
        for r in base_routes
        if r["vehicle_id"] == yuklu_arac and r["wave_no"] == 1
        for s in r["stops"]
        if s["order_id"]
    }
    for o in eski:
        o["status"] = "PLANNED"
        if o["id"] in yuklu:
            o["status"] = "LOADED"
            o["loaded_vehicle_id"] = yuklu_arac
    snapshot = ortak.goruntu(eski + yeni, araclar, kind="REPLAN", base_routes=base_routes)
    snapshot["matrix"] = matris
    if gecikme:
        diger = sorted({r["vehicle_id"] for r in base_routes} - {yuklu_arac})
        arac = diger[0] if diger else yuklu_arac
        snapshot["delays"] = {arac: gecikme}
        snapshot["broken_vehicles"] = [arac]
    return snapshot


def havuz_kur():
    senaryolar = {}
    for tur in TURLER:
        for k in range(1, 5):
            ad = f"{tur}{k}"
            snapshot = senaryo(tur, k)
            basla = time.perf_counter()
            pool = generate_pool(snapshot, BUTCE, KUBIT)
            sure = time.perf_counter() - basla
            model = build_qubo(pool, KUBIT)
            bits, energies = all_energies(model)
            gecerli = [(i, model.objective(b)) for i, b in enumerate(bits) if model.feasible(b)]
            en_iyi = min(v for _, v in gecerli) if gecerli else None
            n_opt = sum(abs(v - en_iyi) < 1e-7 for _, v in gecerli) if gecerli else 0
            # Karşılaştırma: taahhütleri yok sayıp her şeyi baştan PyVRP ile çözmek.
            bastan = json.loads(json.dumps(snapshot))
            bastan.update(kind="INITIAL_PLAN", base_routes=[], delays={}, broken_vehicles=[])
            for o in bastan["orders"]:
                o["status"] = "PENDING"
                o.pop("loaded_vehicle_id", None)
            atama, atanmayan = ortak.pyvrp_assign(bastan, 5, seed=11)
            rota = ortak.build_routes(bastan, atama)
            eski_atama = {s["order_id"]: r["vehicle_id"] for r in snapshot["base_routes"] for s in r["stops"] if s["order_id"]}
            yeni_atama = {s["order_id"]: r["vehicle_id"] for r in rota for s in r["stops"] if s["order_id"]}
            yuklu = [o for o in snapshot["orders"] if o.get("loaded_vehicle_id")]
            senaryolar[ad] = {
                "snapshot": snapshot,
                "pool": pool,
                "bilgi": {
                    "senaryo": ad,
                    "tur": tur,
                    "aday": len(pool["patches"]),
                    "uretilen": pool["generated"],
                    "kubit": model.n,
                    "havuz_s": round(sure, 3),
                    "gecerli_durum": len(gecerli),
                    "optimum_durum": n_opt,
                    "optimum": en_iyi,
                    "taban_mesafe_m": sum(r["distance_m"] for r in snapshot["base_routes"]),
                    "bastan_mesafe_m": sum(r["distance_m"] for r in rota),
                    "bastan_atanmayan": len(atanmayan),
                    "bastan_degisen_atama": sum(yeni_atama.get(i) != v for i, v in eski_atama.items()),
                    "bastan_yanlis_yuklu": sum(yeni_atama.get(o["id"]) != o["loaded_vehicle_id"] for o in yuklu),
                    "yuklu_paket": len(yuklu),
                },
            }
            print(ad, senaryolar[ad]["bilgi"], flush=True)
    (ortak.SONUC / "deney2_senaryolar.json").write_text(json.dumps(senaryolar, ensure_ascii=False), encoding="utf-8")


def sicak_bitler(model):
    """Uygulamadaki sıcak başlangıç sezgiselinin bit dizisi (devredeki ilk RY açılarından okunur)."""
    from app.optimization.qaoa import circuit

    qc = circuit(model, [0.0, 0.0], True)
    return [int(float(qc.data[i].operation.params[0]) > 1.5707964) for i in range(model.n)]


def degerlendir(kayit, veri, model, bits):
    optimum = veri["bilgi"]["optimum"]
    if bits is None:
        kayit.update(bulundu=False, optimum_mu=False)
        return
    snapshot = veri["snapshot"]
    routes = apply_selection(snapshot, veri["pool"], bits)
    issues, degisen = ortak.validate(snapshot, routes, BUTCE)
    amac = model.objective(bits)
    kayit.update(
        bulundu=bool(model.feasible(bits)),
        amac=amac,
        fark=amac - optimum,
        optimum_mu=bool(model.feasible(bits)) and abs(amac - optimum) < 1e-7,
        plan_gecerli=not issues,
        sorunlar=sorted({i["code"] for i in issues}),
        degisen_atama=degisen,
        mesafe_m=sum(r["distance_m"] for r in routes),
    )


def calistir(is_):
    ad, veri, yontem, p, sicak, tohum, atis = is_
    model = build_qubo(veri["pool"], KUBIT)
    kayit = {"senaryo": ad, "yontem": yontem, "p": p, "sicak": sicak, "tohum": tohum, "kubit": model.n}
    basla = time.perf_counter()
    if yontem in {"EXACT", "SIMULATED_ANNEALING", "RANDOM_SAMPLING"}:
        from app.optimization.solvers import classical

        sonuc = classical(model, yontem, atis or 45056, tohum, 3600)
        kayit["ornek_sayisi"] = sum(sonuc["counts"].values())
        bits = sonuc["bits"]
        if yontem != "EXACT":
            opt = veri["bilgi"]["optimum"]
            iyi = sum(
                c
                for key, c in sonuc["counts"].items()
                if model.feasible(list(map(int, key))) and abs(model.objective(list(map(int, key))) - opt) < 1e-7
            )
            kayit["p_optimal"] = iyi / kayit["ornek_sayisi"]
            kayit["gecerli_oran"] = (
                sum(c for key, c in sonuc["counts"].items() if model.feasible(list(map(int, key))))
                / kayit["ornek_sayisi"]
            )
    elif yontem == "SEZGISEL":
        bits = sicak_bitler(model)
        if not model.feasible(bits):
            bits = None
    else:
        from app.optimization.qaoa import solve_qaoa

        config = {
            "backend": yontem.split("_")[1].lower(),
            "p": p,
            "warm_start": sicak,
            "shots": 1024,
            "final_shots": 4096,
            "maxiter": 30,
            "restarts": 1,
            "seed": tohum,
            "reference_diagnostics": True,
        }
        sonuc = solve_qaoa(model, config, 45056, 3600)
        bits = sonuc["bits"]
        q, m = sonuc["quantum"], sonuc["metrics"]
        kayit.update(
            p_optimal=q["prob_optimal"],
            gecerli_oran=q["raw_feasible_rate"],
            enerji=q["best_energy"],
            degerlendirme=q["n_evaluations"],
            atis=m["total_shots"],
            derinlik=m["circuit_depth"],
            iki_kubit=m["two_qubit_gate_count"],
            tani_tamam=m["optimality_diagnostics_complete"],
        )
    kayit["saniye"] = round(time.perf_counter() - basla, 3)
    degerlendir(kayit, veri, model, bits)
    return kayit


def isler(grup, senaryolar):
    liste = []
    for ad, veri in senaryolar.items():
        if grup == "klasik":
            liste.append((ad, veri, "EXACT", 0, False, 11, 0))
            liste.append((ad, veri, "SEZGISEL", 0, False, 11, 0))
            for tohum in TOHUMLAR:
                for atis in (4096, 45056):
                    liste.append((ad, veri, "SIMULATED_ANNEALING", 0, False, tohum, atis))
                    liste.append((ad, veri, "RANDOM_SAMPLING", 0, False, tohum, atis))
        elif grup == "statevector":
            for p in (1, 2, 3):
                for sicak in (False, True):
                    for tohum in TOHUMLAR:
                        liste.append((ad, veri, "QAOA_STATEVECTOR", p, sicak, tohum, 0))
        elif grup == "shots":
            for sicak in (False, True):
                for tohum in TOHUMLAR:
                    liste.append((ad, veri, "QAOA_SHOTS", 2, sicak, tohum, 0))
        elif grup == "noisy":
            if veri["bilgi"]["kubit"] > 11:  # 16 kübitte gürültülü benzetim pratik sürede bitmiyor
                continue
            for sicak in (False, True):
                for tohum in TOHUMLAR[:3]:
                    liste.append((ad, veri, "QAOA_NOISY", 2, sicak, tohum, 0))
    return liste


def main():
    grup = sys.argv[1]
    if grup == "havuz":
        havuz_kur()
        return
    senaryolar = json.loads((ortak.SONUC / "deney2_senaryolar.json").read_text(encoding="utf-8"))
    liste = isler(grup, senaryolar)
    hedef = ortak.SONUC / f"deney2_{grup}.jsonl"
    bitmis = set()
    if hedef.exists():
        for satir in hedef.read_text(encoding="utf-8").splitlines():
            r = json.loads(satir)
            bitmis.add((r["senaryo"], r["yontem"], r["p"], r["sicak"], r["tohum"], r.get("ornek_sayisi", 0)))
    if bitmis and grup != "klasik":
        liste = [i for i in liste if (i[0], i[2], i[3], i[4], i[5], 0) not in bitmis]
    elif grup == "klasik":
        hedef.unlink(missing_ok=True)
    basla = time.time()
    with ProcessPoolExecutor(int(os.environ.get("ISCI", "6"))) as havuz, open(hedef, "a", encoding="utf-8") as dosya:
        gelecek = [havuz.submit(calistir, i) for i in liste]
        for sayi, f in enumerate(as_completed(gelecek), 1):
            dosya.write(json.dumps(f.result(), ensure_ascii=False) + "\n")
            dosya.flush()
            if sayi % 25 == 0:
                print(f"{sayi}/{len(liste)} {time.time() - basla:.0f}s", flush=True)
    print("bitti", grup, len(liste), f"{time.time() - basla:.0f}s")


if __name__ == "__main__":
    main()
