from types import SimpleNamespace
from contextlib import nullcontext
import httpx
import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.auth.dependencies import ReadIdentity, get_read_identity
from app.domain.enums import Role
from app.domain.errors import DomainError
from app.services.geocoding import Geocoder


@pytest.fixture
def geo_settings():
    return Settings(_env_file=None, app_env="test", geoapify_api_key="private-test-key", auto_migrate=False)


def provider(monkeypatch, handler):
    real_client = httpx.Client
    monkeypatch.setattr(
        "app.services.geocoding.httpx.Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )


def test_geocoding_is_bounded_cached_and_tenant_scoped(geo_settings, monkeypatch):
    calls = []

    def handle(request):
        calls.append(request)
        assert request.url.params["apiKey"] == "private-test-key"
        assert request.url.params["lang"] == "tr"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "lat": 38.67,
                        "lon": 39.17,
                        "formatted": "Kampüs",
                        "city": "Elazığ",
                        "private_provider_field": "not returned",
                    },
                    {"lat": 999, "lon": 39},
                ]
            },
        )

    provider(monkeypatch, handle)
    service = Geocoder()
    params = {"text": "Kampüs", "limit": 5}
    first = service.lookup(geo_settings, "org-1", "admin-1", "search", params)
    assert first == [{"lat": 38.67, "lng": 39.17, "label": "Kampüs", "district": "Elazığ"}]
    assert service.lookup(geo_settings, "org-1", "admin-1", "search", params) == first
    assert len(calls) == 1
    service.lookup(geo_settings, "org-2", "admin-2", "search", params)
    assert len(calls) == 2


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_provider_failure_does_not_expose_secret(geo_settings, monkeypatch, status):
    provider(monkeypatch, lambda request: httpx.Response(status, text="private-test-key"))
    with pytest.raises(DomainError) as caught:
        Geocoder().lookup(geo_settings, "org", "admin", "search", {"text": "Kampüs"})
    assert caught.value.status == 503
    assert "private-test-key" not in str(caught.value) + caught.value.message


def test_request_timeout_and_missing_key_are_safe(geo_settings, monkeypatch):
    def timeout(request):
        raise httpx.ReadTimeout("private-test-key", request=request)

    provider(monkeypatch, timeout)
    with pytest.raises(DomainError) as caught:
        Geocoder().lookup(geo_settings, "org", "admin", "reverse", {"lat": 38, "lon": 39})
    assert caught.value.code == "GEOCODING_UNAVAILABLE"
    with pytest.raises(DomainError) as caught:
        Geocoder().lookup(
            geo_settings.model_copy(update={"geoapify_api_key": None}), "org", "admin", "search", {}
        )
    assert caught.value.code == "GEOCODING_NOT_CONFIGURED"


def test_rate_limit_covers_search_and_reverse(geo_settings, monkeypatch):
    provider(monkeypatch, lambda request: httpx.Response(200, json={"results": []}))
    monkeypatch.setattr("app.services.geocoding.monotonic", lambda: 100)
    service = Geocoder()
    for i in range(4):
        service.lookup(geo_settings, "org", "admin", "search", {"text": str(i)})
    with pytest.raises(DomainError) as caught:
        service.lookup(geo_settings, "org", "admin", "reverse", {"lat": 38, "lon": 39})
    assert caught.value.status == 429


def test_location_endpoints_require_admin_and_validate_inputs(geo_settings, monkeypatch):
    from app.main import create_app

    database = SimpleNamespace(
        engine=SimpleNamespace(dispose=lambda: None), session_factory=lambda: nullcontext(None)
    )
    app = create_app(geo_settings, database)
    principal = SimpleNamespace(role=Role.ADMIN, org_id="org", user=SimpleNamespace(id="admin"))
    app.dependency_overrides[get_read_identity] = lambda: ReadIdentity(
        user_id=principal.user.id, org_id=principal.org_id, session_id="test-session", role=principal.role
    )
    calls = []

    def lookup(*args):
        calls.append(args)
        return [{"lat": 38.67, "lng": 39.17, "label": "Kampüs", "district": "Elazığ"}]

    monkeypatch.setattr(app.state.geocoder, "lookup", lookup)
    with TestClient(app) as client:
        assert client.get("/api/v1/locations/search?q=kampüs").status_code == 200
        assert calls[-1][-1]["filter"] == "countrycode:tr"
        assert client.get("/api/v1/locations/search?q=%20%20%20").status_code == 422
        assert client.get("/api/v1/locations/reverse?lat=91&lng=39").status_code == 422
        assert client.get("/api/v1/locations/reverse?lat=38&lng=39").status_code == 200
        principal.role = Role.DRIVER
        assert client.get("/api/v1/locations/search?q=kampüs").status_code == 403
        assert client.get("/api/v1/locations/reverse?lat=38&lng=39").status_code == 403
        app.dependency_overrides.pop(get_read_identity)
        assert client.get("/api/v1/locations/search?q=kampüs").status_code == 401
