"""Deney 1b: Ayrıştırmanın payı. Aynı gruplama (solve_initial), her grup QAOA yerine tam sayımla çözülür.

QAOA sonucunun optimuma uzaklığı = gruplamadan gelen kayıp (bu betik) + QAOA örneklemesinden gelen kayıp.
Çalıştırma: py -3.10 deney1b_ayristirma.py   (sonuç: sonuclar/deney1b.jsonl)
"""

import json
import os
from concurrent.futures import ProcessPoolExecutor

import ortak
from app.optimization.initial_planning import solve_initial
from app.optimization.qubo import all_energies


def tam_sayim(model, cfg, shots, seconds, check):
    bits, _ = all_energies(model)
    gecerli = [b for b in bits if model.feasible(b)]
    secim = min(gecerli, key=model.objective).tolist() if gecerli else None
    return {
        "bits": secim,
        "quantum": {"n_qubits": model.n, "n_evaluations": 0, "counts": {}, "qubo": {}},
        "metrics": {"total_shots": 0},
    }


def calistir(is_):
    ad, snapshot = is_
    sonuc = solve_initial(snapshot, {"backend": "statevector"}, 16, 10**9, 3600, lambda: None, tam_sayim)
    routes = sonuc["routes"]
    n, k = map(int, ad.split("-"))
    return {
        "n": n,
        "ornek": k,
        "feasible": bool(routes),
        "distance_m": sum(r["distance_m"] for r in routes) if routes else None,
        "partitions": sonuc["metrics"].get("partition_count"),
        "waves": len(routes),
    }


def main():
    ornekler = json.loads((ortak.SONUC / "deney1_ornekler.json").read_text(encoding="utf-8"))
    with ProcessPoolExecutor(int(os.environ.get("ISCI", "5"))) as havuz:
        sonuc = list(havuz.map(calistir, ornekler.items()))
    with open(ortak.SONUC / "deney1b.jsonl", "w", encoding="utf-8") as dosya:
        for satir in sonuc:
            dosya.write(json.dumps(satir) + "\n")
    print("bitti", len(sonuc))


if __name__ == "__main__":
    main()
