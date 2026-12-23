"""Road matrices larger than the public OSRM table limit are assembled from sub-requests."""

import httpx
import numpy as np
import pytest

from app.optimization import routing


def road_cost(a, b):
    # Deterministic, asymmetric stand-in for a road network.
    return round(abs(a[0] - b[0]) * 90000 + abs(a[1] - b[1]) * 111000 + (a[0] > b[0]) * 7)


def fake_osrm(monkeypatch, limit=100):
    calls = []

    def handler(request: httpx.Request):
        points = [tuple(map(float, part.split(","))) for part in request.url.path.rsplit("/", 1)[1].split(";")]
        calls.append(len(points))
        if len(points) > limit:
            return httpx.Response(400, json={"message": "Too many table coordinates", "code": "TooBig"})
        d = [[road_cost(a, b) if a != b else 0 for b in points] for a in points]
        t = [[value / 10 for value in row] for row in d]
        return httpx.Response(200, json={"code": "Ok", "distances": d, "durations": t})

    transport = httpx.MockTransport(handler)
    real = httpx.Client
    monkeypatch.setattr(routing.httpx, "Client", lambda **kw: real(transport=transport, **kw))
    return calls


def snapshot(n):
    rng = np.random.default_rng(3)
    points = [{"lng": round(39.1 + rng.random() * 0.2, 6), "lat": round(38.6 + rng.random() * 0.1, 6)} for _ in range(n)]
    return {
        "depot": {"location": points[0]},
        "orders": [{"location": point} for point in points[1:]],
        "settings": {"osrm_enabled": True, "osrm_base_url": "https://osrm.test"},
    }


@pytest.mark.parametrize("n", [5, 100, 101, 130, 251])
def test_matrix_matches_the_full_road_matrix_for_any_size(monkeypatch, n):
    calls = fake_osrm(monkeypatch)
    source = snapshot(n)
    result = routing.fetch_matrix(source, fallback=lambda: pytest.fail("straight-line fallback used"))
    points = [(p["lng"], p["lat"]) for p in routing.coordinate_list(source)]
    expected = [[road_cost(a, b) if a != b else 0 for b in points] for a in points]
    assert result["provider"] == "OSRM"
    assert result["distances_m"] == expected
    assert result["durations_s"] == [[round(v / 10) for v in row] for row in expected]
    assert max(calls) <= 100


def test_failure_of_any_sub_request_uses_the_fallback_instead_of_a_partial_matrix(monkeypatch):
    fake_osrm(monkeypatch, limit=40)  # server refuses even the sub-requests
    used = []
    result = routing.fetch_matrix(snapshot(101), fallback=lambda: used.append(1) or {"provider": "FALLBACK_POSTGIS"})
    assert used and result["provider"] == "FALLBACK_POSTGIS"
