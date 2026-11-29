import L from "leaflet";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";

// The map on the "Ask DineWise" page.
// - numbered pins for the AI's picks (they drop in one by one),
// - small dots for the other matches while the AI is still picking,
// - grey pins for the "Maybe later" list,
// - a dashed walking line from the start point to each pick.

const originIcon = L.divIcon({ className: "map-me", iconSize: [20, 20] });

function pickIcon(number, isTop, delay) {
  return L.divIcon({
    className: "ask-pin-wrap",
    html: `<span class="ask-pin${isTop ? " top" : ""}" style="animation-delay:${delay}ms">${number}</span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

const candidateIcon = L.divIcon({ className: "ask-dot", iconSize: [10, 10] });
const laterIcon = L.divIcon({
  className: "ask-pin-wrap",
  html: '<span class="ask-pin later">★</span>',
  iconSize: [24, 24],
  iconAnchor: [12, 12],
});
const pulseIcon = L.divIcon({ className: "ask-pulse", iconSize: [46, 46] });

// Fly to show all pins whenever the set of pins changes.
function FitPins({ points, origin }) {
  const map = useMap();
  const key = points.map((p) => p.join(",")).join("|");
  useEffect(() => {
    const all = [[origin.latitude, origin.longitude], ...points];
    if (all.length < 2) return;
    map.flyToBounds(L.latLngBounds(all), { padding: [40, 40], maxZoom: 16, duration: 0.8 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key]);
  return null;
}

// Leaflet needs to measure again when the map box changes size (phone: open/close).
function Resize({ size }) {
  const map = useMap();
  useEffect(() => {
    const timer = setTimeout(() => map.invalidateSize(), 250);
    return () => clearTimeout(timer);
  }, [map, size]);
  return null;
}

function PanTo({ point }) {
  const map = useMap();
  useEffect(() => {
    if (point) map.panTo(point, { animate: true, duration: 0.4 });
  }, [map, point]);
  return null;
}

export default function AskMap({
  origin,
  picks = [],
  candidates = [],
  later = [],
  activeId,
  focusId,
  onSelect,
  onHover,
  size,
}) {
  const pickIds = new Set(picks.map((p) => p.id));
  const laterOnly = later.filter((p) => !pickIds.has(p.id));
  const dots = picks.length ? [] : candidates;
  const shown = picks.length ? picks : candidates;
  const points = useMemo(() => shown.map((p) => [p.latitude, p.longitude]), [shown]);
  const active = picks.find((p) => p.id === activeId);
  const focus = picks.find((p) => p.id === focusId);
  const focusPoint = useMemo(
    () => (focus ? [focus.latitude, focus.longitude] : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [focusId],
  );
  // A new icon per turn, so pins drop in again when the picks change.
  const turnKey = picks.map((p) => p.id).join("|");

  return (
    <MapContainer
      center={[origin.latitude, origin.longitude]}
      zoom={15}
      scrollWheelZoom={false}
      style={{ height: "100%", width: "100%" }}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Marker position={[origin.latitude, origin.longitude]} icon={originIcon}>
        <Tooltip direction="top" offset={[0, -8]}>
          Start: NYU Tandon
        </Tooltip>
      </Marker>

      {picks.map((p) => (
        <Polyline
          key={`line-${turnKey}-${p.id}`}
          positions={[
            [origin.latitude, origin.longitude],
            [p.latitude, p.longitude],
          ]}
          pathOptions={{
            className: "ask-line",
            color: p.id === activeId ? "#d0612b" : "#6b8158",
            weight: p.id === activeId ? 3 : 2,
            dashArray: "4 7",
            opacity: p.id === activeId ? 0.95 : 0.55,
          }}
        />
      ))}

      {dots.map((p) => (
        <Marker key={`dot-${p.id}`} position={[p.latitude, p.longitude]} icon={candidateIcon} />
      ))}

      {laterOnly.map((p) => (
        <Marker key={`later-${p.id}`} position={[p.latitude, p.longitude]} icon={laterIcon}>
          <Tooltip direction="top" offset={[0, -10]}>
            Maybe later: {p.name}
          </Tooltip>
        </Marker>
      ))}

      {picks.map((p, i) => (
        <Marker
          key={`pick-${turnKey}-${p.id}`}
          position={[p.latitude, p.longitude]}
          icon={pickIcon(i + 1, i === 0, i * 140)}
          zIndexOffset={1000 - i}
          eventHandlers={{
            click: () => onSelect && onSelect(p.id),
            mouseover: () => onHover && onHover(p.id),
            mouseout: () => onHover && onHover(null),
          }}
        >
          <Tooltip direction="top" offset={[0, -14]}>
            {p.name} · {p.walk} min walk
          </Tooltip>
        </Marker>
      ))}

      {active && (
        <Marker
          key={`pulse-${active.id}`}
          position={[active.latitude, active.longitude]}
          icon={pulseIcon}
          interactive={false}
          zIndexOffset={-100}
        />
      )}

      <FitPins points={points} origin={origin} />
      <PanTo point={focusPoint} />
      <Resize size={size} />
    </MapContainer>
  );
}
