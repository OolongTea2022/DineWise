import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, DEFAULT_PLACE, formatDistance, photoUrl, PLACES, priceText } from "../api.js";
import { PinIcon } from "../components/Icons.jsx";
import MapView from "../components/MapView.jsx";
import Stars from "../components/Stars.jsx";

const RADII = [0.25, 0.5, 1, 1.5];

// Store locator: pick a place and a distance, see restaurants on a map.
export default function DiscoverPage() {
  const [center, setCenter] = useState(DEFAULT_PLACE);
  const [radius, setRadius] = useState(0.5);
  const [cuisine, setCuisine] = useState("");
  const [items, setItems] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [locating, setLocating] = useState(false);

  useEffect(() => {
    let stale = false;
    setLoading(true);
    setError("");
    api
      .nearby({ lat: center.latitude, lon: center.longitude, radius_km: radius, limit: 1000 })
      .then((data) => !stale && setItems(data))
      .catch((e) => !stale && setError(e.message))
      .finally(() => !stale && setLoading(false));
    return () => {
      stale = true;
    };
  }, [center, radius]);

  const cuisines = useMemo(() => {
    const counts = {};
    items.forEach((r) => r.categories.forEach((c) => (counts[c] = (counts[c] || 0) + 1)));
    return Object.entries(counts).sort((a, b) => b[1] - a[1]);
  }, [items]);

  const shown = cuisine ? items.filter((r) => r.categories.includes(cuisine)) : items;

  function locateMe() {
    if (!navigator.geolocation) {
      setError("This browser cannot share your location.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCenter({
          name: "My location",
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
        });
        setLocating(false);
      },
      () => {
        setError("Could not get your location. Pick a place from the list instead.");
        setLocating(false);
      },
      { timeout: 10000 },
    );
  }

  return (
    <div className="page discover">
      <div className="page-head">
        <h1>Nearby restaurants</h1>
        <p className="muted">
          Pick a starting point and a distance. We measure the straight-line distance with the
          Haversine formula.
        </p>
      </div>

      <div className="locator-controls">
        <div className="control-group">
          <span className="control-label">Start from</span>
          <div className="pill-row">
            {PLACES.map((p) => (
              <button
                key={p.name}
                className={`pill ${center.name === p.name ? "on" : ""}`}
                onClick={() => setCenter(p)}
              >
                {p.name}
              </button>
            ))}
            <button
              className={`pill ${center.name === "My location" ? "on" : ""}`}
              onClick={locateMe}
              disabled={locating}
            >
              <PinIcon width={14} height={14} /> {locating ? "Finding you..." : "My location"}
            </button>
          </div>
        </div>
        <div className="control-row">
          <div className="control-group">
            <span className="control-label">Within</span>
            <div className="pill-row">
              {RADII.map((r) => (
                <button
                  key={r}
                  className={`pill ${radius === r ? "on" : ""}`}
                  onClick={() => setRadius(r)}
                >
                  {r < 1 ? `${r * 1000} m` : `${r} km`}
                </button>
              ))}
            </div>
          </div>
          <label className="control-group">
            <span className="control-label">Cuisine</span>
            <select className="select" value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
              <option value="">All ({items.length})</option>
              {cuisines.map(([name, count]) => (
                <option key={name} value={name}>
                  {name} ({count})
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {error && <p className="error">{error}</p>}

      <div className="locator">
        <div className="locator-map">
          <MapView
            center={center}
            radiusKm={radius}
            restaurants={shown}
            activeId={activeId}
            onSelect={(id) => {
              setActiveId(id);
              document.getElementById(`row-${id}`)?.scrollIntoView({ block: "nearest" });
            }}
            height="100%"
          />
        </div>
        <div className="locator-list">
          <div className="locator-count">
            {loading
              ? "Loading..."
              : `${shown.length} places within ${formatDistance(radius)} of ${center.name}`}
          </div>
          {!loading && shown.length === 0 && (
            <p className="empty">Nothing here. Try a bigger distance.</p>
          )}
          {shown.map((r) => (
            <div
              key={r.id}
              id={`row-${r.id}`}
              className={`locator-row ${r.id === activeId ? "active" : ""}`}
              onMouseEnter={() => setActiveId(r.id)}
            >
              {r.photo ? <img src={photoUrl(r.photo, 160)} alt="" loading="lazy" /> : <div />}
              <div className="locator-info">
                <Link to={`/restaurant/${r.id}`} className="locator-name">
                  {r.name}
                </Link>
                <div className="locator-meta">
                  <Stars value={r.rating} size={12} />
                  <span>{priceText(r)}</span>
                  <span>{r.categories[0]}</span>
                </div>
              </div>
              <div className="locator-distance">{formatDistance(r.distance_km)}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
