from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pymupdf

from app.domain.enums import SolverMode
from app.services.route_report import collect, render_pdf


def route(stops, edges):
    depot = {"kind": "depot", "label": "D", "address": "Merkez Depo, Şişli, İstanbul", "time": "08:00",
             "lat": 41.0, "lng": 29.0}
    nodes = [depot]
    for i in range(stops):
        nodes.append({
            "kind": "stop", "label": str(i + 1), "address": f"Gül Sokak No {i + 1}, Kadıköy, İstanbul",
            "time": f"09:{i % 60:02d}", "lat": 41.0 + i / 100, "lng": 29.0 + i / 90,
        })
    nodes.append(dict(depot, time="10:30"))
    return {"wave": 1, "nodes": nodes, "edges": edges, "distance_m": sum(edges), "duration_s": 1800}


def section(label, solver, **extra):
    base = {"label": label, "solver": solver, "qubits": None, "shots": None}
    return base | extra | {"routes": [route(2, [1500, 2300, 900])]}


def test_pdf_has_both_solutions_with_road_lengths_and_addresses():
    pdf = render_pdf(
        "2026-12-15",
        [section("Klasik çözüm", "PYVRP"), section("Kuantum çözüm", "QAOA", qubits=16, shots=4096)],
    )
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    assert len(doc) == 3  # summary + one page per route and solution
    text = [page.get_text() for page in doc]
    assert "Klasik çözüm" in text[1] and "Kuantum çözüm" in text[2]
    for page in text[1:]:
        assert "1,5" in page and "2,3" in page and "0,9" in page  # every road carries its length
        assert "Gül Sokak No 2, Kadıköy, İstanbul" in page  # addresses, Turkish characters intact
        assert "Merkez Depo" in page
    assert "4,7" in text[0]  # summary total: 1500 + 2300 + 900 m
    assert "4.096" in text[0] and "16" in text[0]
    joined = "".join(text)
    assert "sürüm" not in joined.lower() and "OSRM" not in joined  # no plan version, no distance source


def test_long_routes_list_every_stop():
    long = section("Klasik çözüm", "PYVRP") | {"routes": [route(40, [1000] * 41)]}
    pdf = render_pdf("2026-12-15", [long, long])
    text = "".join(page.get_text() for page in pymupdf.open(stream=pdf, filetype="pdf"))
    assert "Gül Sokak No 40, Kadıköy" in text


class FakeDb:
    """Just enough of a Session for collect(): get() returns the plan, scalars() the orders, scalar() the depot."""

    def __init__(self, plan, orders, depot):
        self.plan, self.orders, self.depot = plan, orders, depot

    def get(self, model, identity):
        return self.plan

    def scalars(self, statement):
        return NS(all=lambda: self.orders)

    def scalar(self, statement):
        return self.depot


def test_collect_takes_edge_lengths_from_the_solver_matrix_and_shows_addresses():
    def stop(sequence, kind, order_id=None, lat=41.0, lng=29.0, minute=0):
        at = datetime(2026, 12, 15, 7, minute, tzinfo=timezone.utc)
        return NS(sequence=sequence, stop_type=kind, order_id=order_id, lat=lat, lng=lng,
                  arrival_at=at, departure_at=at)

    route_row = NS(
        wave_no=1,
        duration_s=2400,
        stops=[  # deliberately out of order: collect must sort by sequence
            stop(2, "DELIVERY", "o1", 41.02, 29.02, 40),
            stop(0, "DEPOT_START"),
            stop(1, "DELIVERY", "o2", 41.01, 29.01, 20),
            stop(3, "DEPOT_RETURN", minute=55),
        ],
    )
    run = NS(
        org_id="org",
        result_plan_version_id="plan",
        solver_mode=SolverMode.QAOA,
        metrics={"logical_qubits": 12, "total_shots": 2048},
        snapshot={
            "orders": [{"id": "o1"}, {"id": "o2"}],  # matrix rows: 0 depot, 1 o1, 2 o2
            "settings": {},
            "matrix": {"distances_m": [[0, 1100, 2200], [1300, 0, 4400], [2500, 3300, 0]]},
        },
    )
    db = FakeDb(
        NS(routes=[route_row]),
        [NS(id="o1", address_text="Bağdat Cad. 1", district="Kadıköy", city="İstanbul"),
         NS(id="o2", address_text="Halaskargazi Cad. 5", district="Şişli", city="İstanbul")],
        NS(address_text="Lojistik Merkezi", district="Ümraniye", city="İstanbul"),
    )
    section = collect(db, run, "Kuantum çözüm")
    (route,) = section["routes"]
    stops = [n for n in route["nodes"] if n["kind"] == "stop"]
    assert [n["address"] for n in stops] == ["Halaskargazi Cad. 5, Şişli, İstanbul", "Bağdat Cad. 1, Kadıköy, İstanbul"]
    assert route["nodes"][0]["address"] == "Lojistik Merkezi, Ümraniye, İstanbul"
    assert [n["time"] for n in route["nodes"]] == ["10:00", "10:20", "10:40", "10:55"]  # Istanbul local time
    # depot -> o2 -> o1 -> depot, each from the matrix the solver used
    assert route["edges"] == [2200, 3300, 1300] and route["distance_m"] == 6800
    assert section["qubits"] == 12 and section["shots"] == 2048
    assert not {"vehicle", "plan_version", "provider"} & (set(section) | set(route))
