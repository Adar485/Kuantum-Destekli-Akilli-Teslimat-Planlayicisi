"""Authenticated map tile proxy. Keeps the Geoapify key on the server."""

from collections import OrderedDict
from threading import Lock
from time import monotonic, sleep
import httpx
from app.domain.errors import DomainError


class MapTiles:
    def __init__(self):
        self.cache = OrderedDict()
        self.lock = Lock()
        self.next_request = 0.0

    def image(self, settings, z, x, y):
        if not (0 <= z <= 19 and 0 <= x < 2**z and 0 <= y < 2**z):
            raise DomainError(422, "INVALID_MAP_TILE", "Harita parçası geçersiz.")
        secret = settings.geoapify_api_key
        if not secret or not secret.get_secret_value().strip():
            raise DomainError(503, "MAP_NOT_CONFIGURED", "Harita servisi için GEOAPIFY_API_KEY gerekli.")
        key = (z, x, y)
        with self.lock:
            cached = self.cache.get(key)
            if cached and monotonic() - cached[0] < 3600:
                self.cache.move_to_end(key)
                return cached[1]
            # Schedule at most ~3 upstream tile requests/second, leaving room for address search.
            wait = max(0, self.next_request - monotonic())
            if wait > 12:
                raise DomainError(503, "MAP_BUSY", "Harita yoğun. Biraz bekleyip tekrar deneyin.")
            self.next_request = monotonic() + wait + 0.34
        if wait:
            sleep(wait)
        try:
            with httpx.Client(timeout=12, follow_redirects=False) as client:
                result = client.get(
                    f"https://maps.geoapify.com/v1/tile/osm-carto/{z}/{x}/{y}.png",
                    params={"apiKey": secret.get_secret_value()},
                )
                result.raise_for_status()
                image = result.content
                if not image.startswith(b"\x89PNG\r\n\x1a\n") or len(image) > 512_000:
                    raise ValueError("Invalid image")
        except (httpx.HTTPError, ValueError):
            raise DomainError(
                503,
                "MAP_UNAVAILABLE",
                "Harita sağlayıcısına erişilemedi. API anahtarını ve kotayı kontrol edin.",
            ) from None
        with self.lock:
            self.cache[key] = (monotonic(), image)
            self.cache.move_to_end(key)
            while len(self.cache) > 128:
                self.cache.popitem(last=False)
        return image
