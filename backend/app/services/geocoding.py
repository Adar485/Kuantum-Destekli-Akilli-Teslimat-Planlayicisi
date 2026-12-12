"""Bounded, tenant-scoped geocoding cache; provider secrets never leave the API."""

from collections import OrderedDict, deque
from threading import Lock
from time import monotonic
import math
import httpx
from app.domain.errors import DomainError


class Geocoder:
    def __init__(self):
        self.lock = Lock()
        self.cache = OrderedDict()
        self.recent = deque()

    def lookup(self, settings, tenant, user, kind, params):
        secret = settings.geoapify_api_key
        if not secret or not secret.get_secret_value().strip():
            raise DomainError(
                503,
                "GEOCODING_NOT_CONFIGURED",
                "Adres arama servisi yapılandırılmamış. Haritadan nokta seçebilirsiniz.",
            )
        key = (tenant, kind, tuple(sorted(params.items())))
        now = monotonic()
        with self.lock:
            cached = self.cache.get(key)
            if cached and now - cached[0] < 600:
                self.cache.move_to_end(key)
                return cached[1]
            while self.recent and now - self.recent[0][0] >= 60:
                self.recent.popleft()
            if sum(t > now - 1 for t, _ in self.recent) >= 4 or sum(u == user for _, u in self.recent) >= 20:
                raise DomainError(
                    429, "GEOCODING_RATE_LIMIT", "Çok sık adres arandı. Biraz bekleyip yeniden deneyin."
                )
            self.recent.append((now, user))
        try:
            with httpx.Client(timeout=8, follow_redirects=False) as client:
                response = client.get(
                    f"https://api.geoapify.com/v1/geocode/{kind}",
                    params={**params, "apiKey": secret.get_secret_value(), "format": "json", "lang": "tr"},
                )
                response.raise_for_status()
                payload = response.json()
            results = []
            for item in payload.get("results", [])[:5]:
                lat, lng = float(item["lat"]), float(item["lon"])
                if not (
                    math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180
                ):
                    continue
                results.append(
                    {
                        "lat": lat,
                        "lng": lng,
                        "label": str(item.get("formatted", ""))[:500],
                        "district": str(item.get("district") or item.get("suburb") or item.get("city") or "")[
                            :80
                        ],
                    }
                )
        except httpx.HTTPStatusError as exc:
            code = "GEOCODING_QUOTA" if exc.response.status_code == 429 else "GEOCODING_UNAVAILABLE"
            raise DomainError(
                503,
                code,
                "Adres arama servisi şu anda kullanılamıyor. Haritadan nokta seçebilir veya daha sonra deneyebilirsiniz.",
            ) from None
        except (httpx.RequestError, ValueError, TypeError, KeyError, AttributeError):
            raise DomainError(
                503,
                "GEOCODING_UNAVAILABLE",
                "Adres aranamadı. Haritadan nokta seçebilir veya yeniden deneyebilirsiniz.",
            ) from None
        with self.lock:
            self.cache[key] = (monotonic(), results)
            self.cache.move_to_end(key)
            while len(self.cache) > 256:
                self.cache.popitem(last=False)
        return results
