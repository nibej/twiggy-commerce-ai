
import math


# Approximate city-centre coordinates for the six dataset cities.
CITY_CENTRES = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

ROAD_DISTANCE_FACTOR = 1.3
AVERAGE_DELIVERY_SPEED_KMPH = 25


def get_origin_coordinates(
    city: str,
    latitude: float | None = None,
    longitude: float | None = None,
) -> tuple[float, float]:
    """
    Use saved customer coordinates when available.
    Otherwise, use the configured city-centre coordinates.
    """

    if latitude is not None and longitude is not None:
        return latitude, longitude

    normalized_city = city.strip().lower()

    coordinates = CITY_CENTRES.get(normalized_city)

    if coordinates is None:
        raise ValueError(
            f"Delivery estimation is not configured for city: {city}"
        )

    return coordinates


def calculate_distance_km(
    origin_lat: float,
    origin_lng: float,
    destination_lat: float,
    destination_lng: float,
) -> float:
    """
    Calculate straight-line distance using the Haversine formula.
    """

    earth_radius_km = 6371.0

    lat1 = math.radians(origin_lat)
    lat2 = math.radians(destination_lat)

    delta_lat = math.radians(destination_lat - origin_lat)
    delta_lng = math.radians(destination_lng - origin_lng)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lng / 2) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a),
    )

    return earth_radius_km * c


def calculate_delivery_estimate(
    restaurant_lat: float,
    restaurant_lng: float,
    customer_city: str,
    prep_minutes: int,
    customer_lat: float | None = None,
    customer_lng: float | None = None,
) -> dict:
    """
    Calculate estimated distance, travel time and total delivery ETA.
    """

    origin_lat, origin_lng = get_origin_coordinates(
        customer_city,
        customer_lat,
        customer_lng,
    )

    straight_distance = calculate_distance_km(
        origin_lat,
        origin_lng,
        restaurant_lat,
        restaurant_lng,
    )

    road_distance = straight_distance * ROAD_DISTANCE_FACTOR

    travel_minutes = math.ceil(
        (road_distance / AVERAGE_DELIVERY_SPEED_KMPH) * 60
    )

    total_eta = prep_minutes + travel_minutes

    return {
        "distance_km": round(road_distance, 2),
        "prep_minutes": prep_minutes,
        "travel_minutes": travel_minutes,
        "delivery_eta_minutes": total_eta,
    }
