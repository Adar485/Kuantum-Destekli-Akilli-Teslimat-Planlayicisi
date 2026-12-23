"""Gerçek IBM cihazında tek gruplu (4 siparişlik, 16 kübit) pilot.

Varsayılan çalıştırma HİÇBİR İŞ GÖNDERMEZ: parametreleri yerelde eniyiler, devreyi cihaz için derler ve
derinlik / iki kübit kapı sayısını raporlar. Cihaza tek iş göndermek için --gonder verilmelidir.

.env dosyasına dokunmaz; QPU ayarları yalnızca bu süreç için bellekte uygulanır.
Kullanım:  py -3.10 gercek_cihaz_pilot.py [--gonder] [--cihaz ibm_fez] [--sure 60]
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK / "backend"))
os.chdir(KOK / "backend")  # .env burada okunur

import numpy as np
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.optimization import initial_planning as ip
from app.optimization.initial_qubo import InitialQubo
from app.optimization.qaoa import circuit, solve_configured_qaoa

ap = argparse.ArgumentParser()
ap.add_argument("--gonder", action="store_true", help="cihaza gerçekten iş gönder")
ap.add_argument("--cihaz", default="ibm_fez")
ap.add_argument("--sure", type=float, default=60, help="bu çalıştırmada izin verilen QPU saniyesi")
ap.add_argument("--run", default="294a69c1", help="anlık görüntünün alınacağı çalıştırma")
args = ap.parse_args()

settings = get_settings().model_copy(
    update={
        "enable_qpu": True,
        "ibm_quantum_backend": args.cihaz,
        "ibm_quantum_optimizer": "simulator",
        "ibm_quantum_max_seconds": args.sure,
    }
)
with create_engine(settings.database_url.get_secret_value()).connect() as c:
    c.execute(text("set transaction read only"))
    snap = c.execute(text("select snapshot from optimization_runs where id::text like :r"), {"r": args.run + "%"}).scalar()

# İlk grup: planlayıcının kurduğu ilk 4'lü, tek araç.
group = ip.partition_orders(snap, 16)[0]
vehicle = ip._fleet(snap, group, {}, 16)[0:1]
index = [0] + [i + 1 for i, o in enumerate(snap["orders"]) if o["id"] in group]
small = {**snap, "orders": [o for o in snap["orders"] if o["id"] in group], "vehicles": [v for v in snap["vehicles"] if v["id"] in vehicle]}
small["matrix"] = {
    **snap["matrix"],
    "distances_m": np.asarray(snap["matrix"]["distances_m"])[np.ix_(index, index)].tolist(),
    "durations_s": np.asarray(snap["matrix"]["durations_s"])[np.ix_(index, index)].tolist(),
}
ids = [o["id"] for o in small["orders"]]
model = InitialQubo(small, 16, ids, {}, vehicle)
print(f"grup: {len(ids)} sipariş, araç {vehicle[0][:8]}, {model.n} kübit", flush=True)

config = {"backend": "qpu", "p": 2, "warm_start": False, "maxiter": 30, "restarts": 1, "seed": 11, "shots": 1024, "final_shots": 4096}

if not args.gonder:
    # Gönderme yok: yalnızca yerel eniyileme + cihaz için derleme.
    from app.optimization.qaoa import solve_qaoa

    local = solve_qaoa(model, {**config, "backend": "statevector"}, 45056, 600)
    qc = circuit(model, np.asarray(local["quantum"]["optimal_params"]), False)
    qc.measure_all()
    from qiskit import transpile
    from qiskit_ibm_runtime import QiskitRuntimeService

    service = QiskitRuntimeService(
        channel="ibm_quantum_platform",
        token=settings.ibm_quantum_token.get_secret_value(),
        instance=settings.ibm_quantum_instance,
    )
    backend = service.backend(args.cihaz)
    st = backend.status()
    t = transpile(qc, backend, optimization_level=3, seed_transpiler=11)
    two = sum(i.operation.num_qubits == 2 for i in t.data)
    print(f"cihaz {args.cihaz}: çalışıyor={st.operational}, kuyrukta iş={st.pending_jobs}")
    print(f"yerel ideal: optimum olasılığı={local['quantum']['prob_optimal']}, uygulanabilir oran={local['quantum']['raw_feasible_rate']:.4f}")
    print(f"derlenmiş devre: derinlik={t.depth()}, iki kübit kapı={two}, kullanılan fiziksel kübit={len(set(q for i in t.data for q in [t.find_bit(x).index for x in i.qubits]))}")
    print("İŞ GÖNDERİLMEDİ (--gonder verilmedi).")
    sys.exit(0)

baslangic = time.time()
res = solve_configured_qaoa(model, config, 45056, 3600, lambda: None, settings)
sure = time.time() - baslangic
q, m = res["quantum"], res["metrics"]
cikti = {
    "cihaz": m.get("qpu_device"),
    "is_kimlikleri": m.get("provider_job_ids"),
    "duvar_saati_sn": round(sure, 1),
    "qpu_saniyesi": m.get("qpu_quantum_seconds"),
    "hata_bastirma": m.get("qpu_error_suppression"),
    "derinlik": m.get("circuit_depth"),
    "iki_kubit_kapi": m.get("two_qubit_gate_count"),
    "atis": sum(q["counts"].values()),
    "uygulanabilir_oran": q["raw_feasible_rate"],
    "olculen_optimum_olasiligi": q["prob_optimal"],
    "ideal_optimum_olasiligi": m.get("ideal_prob_optimal"),
    "secilen_cozum": res["bits"],
    "amac": res["objective"],
    "parametreler": q["optimal_params"],
    "sayim": q["counts"],
}
(Path(__file__).parent / "sonuclar" / "gercek_cihaz_pilot.json").write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in cikti.items() if k not in ("sayim", "parametreler")}, ensure_ascii=False, indent=1))
