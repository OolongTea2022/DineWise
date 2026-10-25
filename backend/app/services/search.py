VALID_SORT_OPTIONS = {
        "default",
        "rating",
        "distance",
        "price_asc",
        "price_desc",
}

def search_restaurants(
    restaurants: list[dict],
    query: str = "",
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
    sort_by: str = "default",
) -> list[dict]:
    if sort_by not in VALID_SORT_OPTIONS:
        raise ValueError(f"{sort_by} is not an available sorting option.")
    
    results = []
    query = query.strip().casefold()
    if cuisine is not None:
        cuisine = cuisine.strip().casefold() 

    for restaurant in restaurants:
        # Filter by name
        name = restaurant.get("name") or ""
        if query not in name.casefold():
            continue

        # Filter by cuisine
        categories = restaurant.get("categories") or []

        if cuisine:
            normalized_categories = [category.casefold() for category in categories]

            if cuisine not in normalized_categories:
                continue

        # Filter by minimum ratings
        rating = restaurant.get("rating")

        if min_rating is not None:
            if rating is None or rating < min_rating:
                continue

        # Filter by maximum prices: return restaurants up to max_price
        price = restaurant.get("price_level")

        if max_price is not None:
            if price is None or price > max_price:
                continue

        results.append(restaurant)

    # Sorting
    if sort_by == "rating":
        results.sort(key=lambda restaurant: (
            restaurant.get("rating") is None, 
            -(restaurant.get("rating") or 0))
        )
    elif sort_by == "distance":
        results.sort(key=lambda restaurant: (
            restaurant.get("distance_km") is None, 
            restaurant.get("distance_km") or 0)
        )
    elif sort_by == "price_asc":
        results.sort(key=lambda restaurant: (
            restaurant.get("price_level") is None, 
            restaurant.get("price_level") or 0)
        )
    elif sort_by == "price_desc":
        results.sort(key=lambda restaurant: (
            restaurant.get("price_level") is None, 
            -(restaurant.get("price_level") or 0))
        )
    return results