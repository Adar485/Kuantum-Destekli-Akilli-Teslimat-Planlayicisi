from uuid import uuid4
from datetime import timedelta
from sqlalchemy import select
from app.database.models import PatchPool, PlanVersion, QuantumExecution
from app.services.common import today
from app.worker import Worker
from test_api import order_payload


def test_shared_immutable_pool_and_sample_matched_controls(client, database):
    day = today() + timedelta(days=1)
    orders = []
    for index in range(2):
        row = order_payload("SOURCE-" + str(index))
        row.update(
            {
                "id": str(uuid4()),
                "status": "PENDING",
                "window_start": str(day) + "T09:00:00+03:00",
                "window_end": str(day) + "T17:00:00+03:00",
            }
        )
        orders.append(row)
    dataset = {
        "name": "Synthetic research input",
        "snapshot": {
            "plan_date": str(day),
            "depot": {
                "name": "Private original depot",
                "address_text": "Private original address",
                "location": {"lat": 41, "lng": 29},
            },
            "vehicles": [
                {
                    "id": str(uuid4()),
                    "code": "PRIVATE-PLATE",
                    "name": "Private original vehicle",
                    "capacity_weight_g": 100000,
                    "capacity_volume_cm3": 1000000,
                }
            ],
            "orders": orders,
            "base_routes": [],
        },
    }
    response = client.post("/api/datasets", json=dataset)
    assert response.status_code == 201, response.text
    did = response.json()["id"]
    stored = client.get("/api/datasets/" + did).json()["snapshot"]
    assert "customer_name" not in stored["orders"][0]
    assert stored["orders"][0]["id"] != orders[0]["id"]
    assert stored["vehicles"][0]["code"] == "VEHICLE-1"
    experiment = client.post(
        "/api/experiments",
        json={
            "name": "Controlled comparison",
            "dataset_id": did,
            "solver_modes": ["EXACT", "QAOA", "SIMULATED_ANNEALING", "RANDOM_SAMPLING"],
            "change_budget": 1,
            "quantum_configs": [{"backend": "statevector", "p": 1, "maxiter": 8, "final_shots": 128}],
            "seeds": [11],
        },
    )
    assert experiment.status_code == 202, experiment.text
    eid = experiment.json()["id"]
    worker = Worker(database)
    for _ in range(4):
        assert worker.once()
    response = client.get("/api/experiments/" + eid)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "COMPLETED", result
    runs = result["runs"]
    assert len({r["metrics"]["pool_hash"] for r in runs}) == 1
    assert all(r["status"] == "COMPLETED" for r in runs), runs
    assert result["candidate_pool_hash"] == runs[0]["metrics"]["pool_hash"]
    for run in runs:
        if run["solver_mode"] in {"SIMULATED_ANNEALING", "RANDOM_SAMPLING"}:
            assert run["metrics"]["requested_samples"] == 128
            assert run["metrics"]["sample_count"] == 128
            assert run["metrics"]["sampling_reference_run_id"]
    with database.transaction() as db:
        assert len(db.scalars(select(PatchPool)).all()) == 1
        assert not db.scalars(select(PlanVersion)).all()
        assert len(db.scalars(select(QuantumExecution)).all()) == 1
    assert all(
        r["config"]["purpose"] == "experiment" for r in client.get("/api/frontend-state").json()["runs"]
    )


def test_dataset_rejects_nested_untyped_fields(client):
    response = client.post(
        "/api/datasets",
        json={
            "name": "Invalid source",
            "snapshot": {"private_customer_records": [{"name": "must not be stored"}]},
        },
    )
    assert response.status_code == 422, response.text
