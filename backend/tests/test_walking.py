"""Tests for walking routes. The real router is never called."""

from app.services import walking

# Google's example from the "encoded polyline" docs.
EXAMPLE = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"


def test_decode_polyline():
    assert walking.decode_polyline(EXAMPLE) == [
        [38.5, -120.2],
        [40.7, -120.95],
        [43.252, -126.453],
    ]


def test_estimate_is_longer_than_a_straight_line():
    route = walking.estimate(walking.TANDON, 40.6942, -73.9746)  # about 1 km east
    assert route.exact is False and route.path is None
    assert 1200 < route.meters < 1300  # 1 km * 1.25
    assert route.minutes == round(route.meters / walking.METERS_PER_MINUTE)


def test_saved_routes_from_tandon(monkeypatch):
    saved = {"r1": {"m": 400, "s": 290, "p": EXAMPLE}}
    monkeypatch.setattr(walking, "saved_routes", lambda: saved)
    quick = walking.quick_minutes(walking.TANDON, "r1", 40.69, -73.98)
    assert (quick.minutes, quick.meters, quick.exact) == (5, 400, True)
    route = walking.routes(walking.TANDON, [("r1", 40.69, -73.98)])["r1"]
    assert route.path[0] == [38.5, -120.2]
    # From somewhere else the saved route does not apply.
    other = walking.quick_minutes((40.70, -73.99), "r1", 40.69, -73.98)
    assert other.exact is False


def test_live_routes_and_fallback(monkeypatch):
    asked = []

    def fake_router(origin, lat, lon):
        asked.append((lat, lon))
        if lat > 40.7:
            return None  # the router failed for this one
        return {"m": 800, "s": 600, "p": EXAMPLE}

    monkeypatch.setattr(walking, "ask_router", fake_router)
    walking._live_cache.clear()
    start = (40.6890, -73.9800)
    result = walking.routes(start, [("a", 40.69, -73.98), ("b", 40.71, -73.98)])
    assert result["a"].exact and result["a"].minutes == 10
    assert result["b"].exact is False  # estimated
    walking.routes(start, [("a", 40.69, -73.98)])
    assert len(asked) == 2  # the good route came from the cache the second time
    walking._live_cache.clear()
