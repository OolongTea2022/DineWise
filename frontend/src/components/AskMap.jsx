import L from "leaflet";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";

// The map on the "Ask DineWise" page.
// - numbered pins for the AI's picks (they drop in one by one),
// - the real walking route on streets to each pick (drawn like a pen line),
//   or a dashed straight line when we only have an estimate,
// - small dots for the other matches while the AI is still picking,
// - star pins for the "Maybe later" list,
// - the start point, which the user can move ("pick on the map" mode).

const originIcon = L.divIcon({ className: "map-me", iconSize: [20, 20] });

function pickIcon(number, isTop, delay) {
  return L.divIcon({
    className: "ask-pin-wrap",
    html: `<span class="ask-pin${isTop ? " top" : ""}" style="animation-delay:${delay}ms">${number}</span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

function minutesIcon(text) {
  return L.divIcon({
    className: "ask-route-label-wrap",
    html: `<span class="ask-route-label">${text}</span>`,
    iconSize: [0, 0],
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

// Fly to show all pins whenever the set of pins (or the start point) changes.
function FitPins({ points, origin }) {
  const map = useMap();
  const key = points.map((p) => p.join(",")).join("|") + `|${origin.latitude},${origin.longitude}`;
  useEffect(() => {
    const all = [[origin.latitude, origin.longitude], ...points];
    if (all.length < 2) {
      map.flyTo(all[0], 15, { duration: 0.6 });
      return;
    }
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

// "Pick on the map" mode: the next click sets the start point.
function ClickToPick({ active, onPick }) {
  const map = useMapEvents({
    click: (event) => {
      if (active) onPick(event.latlng.lat, event.latlng.lng);
    },
  });
  useEffect(() => {
    map.getContainer().classList.toggle("picking", active);
  }, [map, active]);
  return null;
}

// Give the SVG path a length of 1, so CSS can "draw" it from start to end.
function drawLine(event) {
  const path = event.target.getElement?.();
  if (path) path.setAttribute("pathLength", "1");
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
  picking = false,
  onPickOrigin,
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
  // A new key per turn, so pins drop in and routes draw again when the picks change.
  const turnKey = picks.map((p) => p.id).join("|");
  const start = [origin.latitude, origin.longitude];
  const activeMiddle = active?.route ? active.route[Math.floor(active.route.length / 2)] : null;

  return (
    <MapContainer center={start} zoom={15} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Marker position={start} icon={originIcon} zIndexOffset={2000}>
        <Tooltip direction="top" offset={[0, -8]} permanent={picking}>
          Start: {origin.label || "NYU Tandon"}
        </Tooltip>
      </Marker>

      {picks.map((p) => {
        const isActive = p.id === activeId;
        if (p.route) {
          return (
            <Polyline
              key={`route-${turnKey}-${p.id}-${isActive}`}
              positions={p.route}
              eventHandlers={{ add: drawLine }}
              pathOptions={{
                className: `ask-route${isActive ? " active" : ""}`,
                color: isActive ? "#d0612b" : "#5f7a4c",
                weight: isActive ? 5 : 3,
                opacity: isActive ? 0.95 : 0.6,
                lineCap: "round",
                lineJoin: "round",
              }}
            />
          );
        }
        return (
          <Polyline
            key={`line-${turnKey}-${p.id}`}
            positions={[p.from ? [p.from.latitude, p.from.longitude] : start, [p.latitude, p.longitude]]}
            pathOptions={{
              className: "ask-line",
              color: isActive ? "#d0612b" : "#6b8158",
              weight: isActive ? 3 : 2,
              dashArray: "4 7",
              opacity: isActive ? 0.95 : 0.55,
            }}
          />
        );
      })}

      {activeMiddle && (
        <Marker
          key={`label-${active.id}`}
          position={activeMiddle}
          icon={minutesIcon(`${active.walk} min walk`)}
          interactive={false}
        />
      )}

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
      <ClickToPick active={picking} onPick={onPickOrigin} />
    </MapContainer>
  );
}
