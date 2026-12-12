import httpx
import pytest
from app.config import Settings
from app.services.map_tiles import MapTiles
from app.domain.errors import DomainError


def test_provider_tile_is_cached_and_secret_stays_on_server(monkeypatch):
    real = httpx.Client
    requests = []
    png = b"\x89PNG\r\n\x1a\n" + b"test-image"

    def reply(request):
        requests.append(request)
        assert request.url.host == "maps.geoapify.com"
        assert request.url.params["apiKey"] == "private-key"
        return httpx.Response(200, content=png)

    monkeypatch.setattr(
        "app.services.map_tiles.httpx.Client",
        lambda **kwargs: real(transport=httpx.MockTransport(reply), **kwargs),
    )
    settings = Settings(_env_file=None, app_env="test", geoapify_api_key="private-key")
    service = MapTiles()
    assert service.image(settings, 1, 1, 1) == png
    assert service.image(settings, 1, 1, 1) == png
    assert len(requests) == 1
    with pytest.raises(DomainError) as caught:
        service.image(settings, 2, 4, 1)
    assert caught.value.status == 422


def test_missing_key_and_blocked_provider_return_clear_errors(monkeypatch):
    settings = Settings(_env_file=None, app_env="test", geoapify_api_key=None)
    with pytest.raises(DomainError) as caught:
        MapTiles().image(settings, 1, 1, 1)
    assert caught.value.code == "MAP_NOT_CONFIGURED"
    real = httpx.Client
    monkeypatch.setattr(
        "app.services.map_tiles.httpx.Client",
        lambda **kwargs: real(
            transport=httpx.MockTransport(lambda request: httpx.Response(403, text="private-key")), **kwargs
        ),
    )
    from pydantic import SecretStr

    settings.geoapify_api_key = SecretStr("private-key")
    with pytest.raises(DomainError) as caught:
        MapTiles().image(settings, 1, 1, 1)
    assert caught.value.code == "MAP_UNAVAILABLE"
    assert "private-key" not in caught.value.message


def test_tile_endpoint_requires_session_and_returns_private_cache_headers(client, monkeypatch):
    png = b"\x89PNG\r\n\x1a\n" + b"test-image"
    monkeypatch.setattr(client.app.state.map_tiles, "image", lambda *args: png)
    response = client.get("/api/v1/locations/tiles/1/1/1.png")
    assert response.status_code == 200
    assert response.content == png and response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == "private, max-age=3600"
    client.cookies.clear()
    assert client.get("/api/v1/locations/tiles/1/1/1.png").status_code == 401
