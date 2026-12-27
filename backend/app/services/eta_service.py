"""Delivery ETA calculation using the Haversine formula.

ETA = prep_minutes + ceil(distance_km / delivery_speed_kmph * 60)

When user coordinates (lat/lng) are missing, a documented fallback is used:
1. If the user's city matches one of the 6 dataset cities, we use that city's
   mean restaurant coordinates as an approximate anchor.
2. Otherwise (or if city is unknown), we use `settings.fallback_distance_km`.
In both fallback cases `eta_is_estimated=True` and `eta_note` explicitly states
that the ETA is an estimate due to missing user coordinates.
"""

import math
from dataclasses import dataclass

from app.config import get_settings

EARTH_RADIUS_KM = 6371.0

# Approximate city centers derived from the dataset's restaurant coordinates
CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.96801, 77.58710),
    "chennai": (13.06893, 80.27467),
    "delhi": (28.62248, 77.21457),
    "hyderabad": (17.38923, 78.48036),
    "mumbai": (19.05897, 72.87822),
    "pune": (18.51159, 73.87447),
}


@dataclass(frozen=True)
class EtaResult:
    eta_minutes: int
    distance_km: float
    travel_minutes: int
    prep_minutes: int
    is_estimated: bool
    note: str


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two WGS-84 coordinates in kilometres."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def calculate_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    prep_minutes: int,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    restaurant_city: str | None = None,
) -> EtaResult:
    settings = get_settings()
    speed_kmph = max(settings.delivery_speed_kmph, 1.0)

    if user_lat is not None and user_lng is not None:
        dist_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
        is_estimated = False
        note = f"Distance-based ETA using Haversine formula at {speed_kmph:g} km/h."
    elif user_city and user_city.strip().lower() in CITY_CENTERS and (
        restaurant_city is None or restaurant_city.strip().lower() == user_city.strip().lower()
    ):
        anchor_lat, anchor_lng = CITY_CENTERS[user_city.strip().lower()]
        dist_km = haversine_km(restaurant_lat, restaurant_lng, anchor_lat, anchor_lng)
        is_estimated = True
        note = (
            f"Estimated ETA: user address coordinates not provided; "
            f"used approximate {user_city} city center at {speed_kmph:g} km/h."
        )
    else:
        dist_km = settings.fallback_distance_km
        is_estimated = True
        note = (
            f"Estimated ETA: user address coordinates not provided; "
            f"used fallback distance of {dist_km:g} km at {speed_kmph:g} km/h."
        )

    travel_minutes = max(1, math.ceil((dist_km / speed_kmph) * 60.0))
    return EtaResult(
        eta_minutes=int(prep_minutes) + travel_minutes,
        distance_km=round(dist_km, 2),
        travel_minutes=travel_minutes,
        prep_minutes=int(prep_minutes),
        is_estimated=is_estimated,
        note=note,
    )
