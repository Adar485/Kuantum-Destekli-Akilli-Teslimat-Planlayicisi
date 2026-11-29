import httpx


def road_geometry(snapshot, route, timeout=2):
    if snapshot["matrix"]["provider"] != "OSRM":
        return None
    coordinates = [s["location"] for s in route["stops"]]
    url = (
        snapshot["settings"]["osrm_base_url"].rstrip("/")
        + "/route/v1/driving/"
        + ";".join(str(p["lng"]) + "," + str(p["lat"]) for p in coordinates)
    )
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            response = client.get(url, params={"overview": "full", "geometries": "geojson", "steps": "false"})
            response.raise_for_status()
            body = response.json()
        result = body["routes"][0]["geometry"]
        if body["code"] != "Ok" or result["type"] != "LineString" or len(result["coordinates"]) < 2:
            return None
        return result
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return None


def line_wkt(geometry):
    if not geometry:
        return None
    return (
        "SRID=4326;LINESTRING("
        + ",".join(str(float(p[0])) + " " + str(float(p[1])) for p in geometry["coordinates"])
        + ")"
    )
