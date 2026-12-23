"""Deney 1: İlk planlama. PyVRP ile ayrıştırmalı doğrudan QAOA, kaba kuvvet optimumuna karşı.

Her büyüklükte 5 sentetik örnek; QAOA ayarları uygulamanın varsayılanlarıdır
(p=2, COBYLA en fazla 30 yineleme, 1024 + 4096 atış, toplam atış sınırı 45056, 16 kübit).
Çalıştırma: py -3.10 deney1_ilk_planlama.py   (sonuç: sonuclar/deney1.jsonl)
"""

import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import ortak

BOYUTLAR = [2, 3, 4, 6, 8]
ORNEK = 5
TOHUM_QAOA = [11, 22, 33]


def ornek(n, k):
    orders = ortak.siparisler(n, 1000 * n + k)
    snapshot = ortak.goruntu(orders, ortak.araclar(2))
    snapshot["matrix"] = ortak.matris(snapshot)
    return snapshot


def ozet(snapshot, assignments):
    routes = ortak.build_routes(snapshot, assignments)
    issues = ortak.validate(snapshot, routes, 0)[0]
    return {
        "feasible": not issues,
        "issues": sorted({i["code"] for i in issues}),
        "distance_m": sum(r["distance_m"] for r in routes),
        "duration_s": sum(r["duration_s"] for r in routes),
        "waves": len(routes),
    }


def calistir(is_):
    n, k, yontem, tohum, snapshot = is_
    kayit = {"n": n, "ornek": k, "yontem": yontem, "tohum": tohum}
    basla = time.perf_counter()
    if yontem == "PYVRP":
        assignments, unserved = ortak.pyvrp_assign(snapshot, 5, seed=tohum)
        kayit.update(ozet(snapshot, assignments), unserved=len(unserved))
    elif yontem == "KESIN":
        sonuc = ortak.kesin_optimum(snapshot)
        kayit.update(ozet(snapshot, sonuc["assignments"]))
    else:
        from app.optimization.initial_planning import solve_initial
        from app.optimization.qaoa import solve_qaoa

        config = {
            "backend": yontem.split("_")[1].lower(),
            "p": 2,
            "warm_start": False,
            "shots": 1024,
            "final_shots": 4096,
            "maxiter": 30,
            "restarts": 1,
            "seed": tohum,
        }
        sonuc = solve_initial(
            snapshot,
            config,
            16,
            45056,
            3600,
            lambda: None,
            lambda model, cfg, shots, seconds, check: solve_qaoa(model, cfg, shots, seconds, check),
        )
        m = sonuc["metrics"]
        kayit.update(
            error_code=sonuc.get("error_code"),
            partitions=m.get("partition_count"),
            qubits=m.get("max_logical_qubits"),
            shots=m.get("total_shots"),
            evaluations=m.get("n_evaluations"),
        )
        if sonuc["routes"]:
            routes = sonuc["routes"]
            kayit.update(
                feasible=not ortak.validate(snapshot, routes, 0)[0],
                distance_m=sum(r["distance_m"] for r in routes),
                duration_s=sum(r["duration_s"] for r in routes),
                waves=len(routes),
            )
        else:
            kayit.update(feasible=False)
    kayit["seconds"] = round(time.perf_counter() - basla, 3)
    return kayit


def main():
    ornekler = {(n, k): ornek(n, k) for n in BOYUTLAR for k in range(1, ORNEK + 1)}
    (ortak.SONUC / "deney1_ornekler.json").write_text(
        json.dumps({f"{n}-{k}": s for (n, k), s in ornekler.items()}, ensure_ascii=False), encoding="utf-8"
    )
    isler = []
    for (n, k), snapshot in ornekler.items():
        isler.append((n, k, "KESIN", 0, snapshot))
        isler.append((n, k, "PYVRP", 11, snapshot))
        for tohum in TOHUM_QAOA:
            isler.append((n, k, "QAOA_STATEVECTOR", tohum, snapshot))
            isler.append((n, k, "QAOA_SHOTS", tohum, snapshot))
    basla = time.time()
    with ProcessPoolExecutor(int(os.environ.get("ISCI", "6"))) as havuz, open(ortak.SONUC / "deney1.jsonl", "w", encoding="utf-8") as dosya:
        gelecek = [havuz.submit(calistir, i) for i in isler]
        for sayi, f in enumerate(as_completed(gelecek), 1):
            dosya.write(json.dumps(f.result(), ensure_ascii=False) + "\n")
            dosya.flush()
            if sayi % 20 == 0:
                print(f"{sayi}/{len(isler)} {time.time() - basla:.0f}s", flush=True)
    print("bitti", len(isler), f"{time.time() - basla:.0f}s")


if __name__ == "__main__":
    main()
