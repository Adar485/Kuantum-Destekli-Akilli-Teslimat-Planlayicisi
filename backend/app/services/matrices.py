import math
import json
from sqlalchemy import select, text
from app.database.models import TravelMatrix
from app.optimization.patches import canonical_hash
from app.optimization.routing import coordinate_list, fetch_matrix


def matrix_for(database, org_id, snapshot):
    coordinates = coordinate_list(snapshot)
    n = len(coordinates)
    key = canonical_hash({"coordinates": coordinates, "settings": snapshot["settings"]})
    osrm_enabled = snapshot["settings"].get("osrm_enabled", True)
    with database.transaction() as db:
        # A straight-line fallback is only a stand-in for an unavailable road service. While OSRM is
        # enabled it must never be reused, otherwise one outage would pin the estimate for these points.
        cached = db.scalar(
            select(TravelMatrix).where(
                TravelMatrix.org_id == org_id,
                TravelMatrix.locations_hash == key,
                TravelMatrix.provider == "OSRM",
            )
        )
        if cached is None and not osrm_enabled:
            cached = db.scalar(
                select(TravelMatrix).where(
                    TravelMatrix.org_id == org_id,
                    TravelMatrix.locations_hash == key,
                    TravelMatrix.provider == "FALLBACK_POSTGIS",
                )
            )
        if cached:
            return {
                "provider": cached.provider,
                "distances_m": [cached.distances_m[i * n : (i + 1) * n] for i in range(n)],
                "durations_s": [cached.durations_s[i * n : (i + 1) * n] for i in range(n)],
            }

    def fallback():
        with database.transaction() as db:
            rows = db.execute(
                text("""
                WITH p AS (SELECT ordinality-1 AS i,
                  ST_SetSRID(ST_MakePoint((v->>'lng')::float,(v->>'lat')::float),4326)::geography AS g
                  FROM jsonb_array_elements(CAST(:coordinates AS jsonb)) WITH ORDINALITY AS t(v,ordinality))
                SELECT a.i,b.i,ST_Distance(a.g,b.g) FROM p a CROSS JOIN p b ORDER BY a.i,b.i
            """),
                {"coordinates": json.dumps(coordinates)},
            ).all()
        factor = float(snapshot["settings"].get("road_factor", 1.3))
        speed = float(snapshot["settings"].get("avg_speed_kmh", 30)) / 3.6
        d = [[0] * n for _ in range(n)]
        t = [[0] * n for _ in range(n)]
        for i, j, distance in rows:
            d[i][j] = round(distance * factor)
            t[i][j] = math.ceil(d[i][j] / speed)
        return {"provider": "FALLBACK_POSTGIS", "distances_m": d, "durations_s": t}

    result = fetch_matrix(snapshot, fallback)
    with database.transaction() as db:
        # Serialize cache insertion for simultaneous runs in the same organization.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": org_id + key})
        if not db.scalar(
            select(TravelMatrix.id).where(
                TravelMatrix.org_id == org_id,
                TravelMatrix.locations_hash == key,
                TravelMatrix.provider == result["provider"],
            )
        ):
            db.add(
                TravelMatrix(
                    org_id=org_id,
                    provider=result["provider"],
                    locations_hash=key,
                    size=n,
                    distances_m=sum(result["distances_m"], []),
                    durations_s=sum(result["durations_s"], []),
                )
            )
    return result
