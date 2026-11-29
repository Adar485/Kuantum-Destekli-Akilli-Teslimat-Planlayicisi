def test_openapi_documents_all_canonical_contracts(client):
    document = client.get("/openapi.json").json()
    assert len(document["paths"]) >= 52
    for path in [
        "/users",
        "/depot",
        "/settings",
        "/vehicles/states",
        "/orders/import",
        "/plans/active",
        "/events",
        "/runs",
        "/runs/{identity}/patches",
        "/runs/{identity}/quantum",
        "/experiments",
        "/driver/route",
        "/driver/delay",
    ]:
        assert "/api/v1" + path in document["paths"]
    for path, operations in document["paths"].items():
        for method, operation in operations.items():
            if method not in {"get", "post", "patch", "put", "delete"}:
                continue
            assert operation["responses"]
            if method == "post" and path == "/api/v1/orders":
                assert {h["name"] for h in operation["parameters"]} >= {"Idempotency-Key", "X-CSRF-Token"}
    # Cached OpenAPI calls must not accumulate duplicate headers.
    second = client.get("/openapi.json").json()
    assert second == document


def test_versioned_and_compatibility_auth_routes(client):
    assert client.get("/api/v1/auth/me").status_code == 200
    state = client.get("/api/v1/frontend-state")
    assert state.status_code == 200, state.text
    assert state.json()["schemaVersion"] == 1
