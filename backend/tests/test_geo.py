"""Address search. Nominatim is never really called."""

import io
import json

from app.services import geocoding
from tests.test_api_restaurants import register

ANSWER = [
    {
        "lat": "40.6825",
        "lon": "-73.9752",
        "name": "Barclays Center",
        "display_name": "Barclays Center, 620, Atlantic Avenue, Brooklyn, New York",
        "address": {"house_number": "620", "road": "Atlantic Avenue", "suburb": "Brooklyn"},
    }
]


def test_search_address(client, monkeypatch):
    asked = []

    def fake_urlopen(request, timeout):
        asked.append(request.full_url)
        return io.BytesIO(json.dumps(ANSWER).encode())

    monkeypatch.setattr(geocoding.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(geocoding.time, "sleep", lambda s: None)
    geocoding._cache.clear()
    headers = register(client)
    assert client.get("/api/geo/search", params={"q": "barclays"}).status_code == 401
    response = client.get("/api/geo/search", params={"q": "Barclays  Center"}, headers=headers)
    assert response.json() == [
        {
            "label": "Barclays Center, 620 Atlantic Avenue, Brooklyn",
            "latitude": 40.6825,
            "longitude": -73.9752,
        }
    ]
    assert "bounded=1" in asked[0]
    client.get("/api/geo/search", params={"q": "barclays center"}, headers=headers)
    assert len(asked) == 1  # the same search again comes from memory
    assert client.get("/api/geo/search", params={"q": "ab"}, headers=headers).status_code == 400
    geocoding._cache.clear()
