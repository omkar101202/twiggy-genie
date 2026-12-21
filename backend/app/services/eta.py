"""ETA = longest prep time + travel time, rounded up to whole minutes.

Travel = straight-line distance x 1.3 (road factor) at 25 km/h.
"""
import math

from app.services.geo import distance_km

ROAD_FACTOR = 1.3
SPEED_KMH = 25.0


def travel_minutes(km: float) -> float:
    return km * ROAD_FACTOR / SPEED_KMH * 60


def eta_minutes(prep_minutes: int, restaurant_lat, restaurant_lng, user_lat, user_lng) -> int:
    km = distance_km(float(restaurant_lat), float(restaurant_lng), float(user_lat), float(user_lng))
    # round() first, so float noise such as 20.0000000001 is not rounded up to 21.
    return max(1, math.ceil(round(prep_minutes + travel_minutes(km), 6)))
