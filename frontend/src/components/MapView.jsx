import L from "leaflet";
import { useEffect } from "react";
import { Circle, MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import { Link } from "react-router-dom";
import { priceText } from "../api.js";

// Round CSS markers (Leaflet's default marker images do not work well with Vite).
const placeIcon = L.divIcon({ className: "map-dot", iconSize: [16, 16] });
const activeIcon = L.divIcon({ className: "map-dot active", iconSize: [22, 22] });
const meIcon = L.divIcon({ className: "map-me", iconSize: [20, 20] });

function FitTo({ center, radiusKm }) {
  const map = useMap();
  useEffect(() => {
    if (!center) return;
    const bounds = L.latLng(center.latitude, center.longitude).toBounds(radiusKm * 2000);
    map.fitBounds(bounds, { padding: [20, 20] });
  }, [map, center, radiusKm]);
  return null;
}

function FlyTo({ restaurant }) {
  const map = useMap();
  useEffect(() => {
    if (restaurant) map.panTo([restaurant.latitude, restaurant.longitude]);
  }, [map, restaurant]);
  return null;
}

export default function MapView({
  center,
  radiusKm,
  restaurants = [],
  activeId,
  onSelect,
  height = 420,
  zoom = 15,
}) {
  const active = restaurants.find((r) => r.id === activeId);
  return (
    <div className="map-wrap" style={{ height }}>
      <MapContainer
        center={[center.latitude, center.longitude]}
        zoom={zoom}
        scrollWheelZoom={false}
        style={{ height: "100%", width: "100%" }}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {radiusKm ? (
          <>
            <Circle
              center={[center.latitude, center.longitude]}
              radius={radiusKm * 1000}
              pathOptions={{ color: "#6b8158", weight: 1.5, fillOpacity: 0.06 }}
            />
            <FitTo center={center} radiusKm={radiusKm} />
          </>
        ) : null}
        <Marker position={[center.latitude, center.longitude]} icon={meIcon} />
        {restaurants.map((r) => (
          <Marker
            key={r.id}
            position={[r.latitude, r.longitude]}
            icon={r.id === activeId ? activeIcon : placeIcon}
            eventHandlers={{ click: () => onSelect && onSelect(r.id) }}
          >
            <Popup>
              <Link to={`/restaurant/${r.id}`}>
                <strong>{r.name}</strong>
              </Link>
              <br />
              {r.categories.join(" · ")} {r.price ? `· ${priceText(r)}` : ""}
            </Popup>
          </Marker>
        ))}
        <FlyTo restaurant={active} />
      </MapContainer>
    </div>
  );
}
