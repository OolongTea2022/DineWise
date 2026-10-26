from math import radians, sin, cos, sqrt, asin

def calculate_distance(lat1, lon1, lat2, lon2):
    # Return the geographic distance in kilometers

    R = 6371.0  # Earth's Approximate radius in km

    lat1 = radians(lat1)
    lon1 = radians(lon1)
    lat2 = radians(lat2)
    lon2 = radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = pow(sin(dlat / 2), 2) + cos(lat1) * cos(lat2) * pow(sin(dlon / 2), 2)

    a = min(1.0, max(0.0, a))

    c = 2 * asin(sqrt(a))

    return R * c

def find_nearby(restaurants, user_lat, user_lon, radius_km=5):
    if radius_km < 0:
        raise ValueError("Radius cannot be negative")
    
    nearby = []

    for restaurant in restaurants:
        lat = restaurant.get("latitude")
        lon = restaurant.get("longitude")

        if lat is None or lon is None:
            continue
            
        distance = calculate_distance(user_lat, user_lon, lat, lon)

        if distance <= radius_km:
            nearby.append({
                **restaurant, "distance_km": distance
            })
    nearby.sort(key=lambda r: r["distance_km"])

    return nearby