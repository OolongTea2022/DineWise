import L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import { MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";

// The map on the "Ask DineWise" page.
// - numbered pins for the AI's picks (they drop in one by one),
// - the real walking route on streets to each pick (drawn like a pen line, once per answer),
//   or a dashed straight line when we only have an estimate,
// - the walking minutes under every pin; the hovered pick gets a dark pin and a bold orange route,
// - small dots for the other matches while the AI is still picking,
// - star pins for the "Maybe later" list,
// - the start point, which the user can move ("pick on the map" mode).

const originIcon = L.divIcon({ className: "map-me", iconSize: [20, 20] });

function pickIcon(number, delay, walk) {
  const minutes = walk
    ? `<span class="ask-pin-min" style="animation-delay:${delay}ms">${walk} min</span>`
    : "";
  return L.divIcon({
    className: "ask-pin-wrap",
    html: `<span class="ask-pin" style="animation-delay:${delay}ms">${number}</span>${minutes}`,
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
  // A new key per turn, so pins drop in and routes draw again only when the picks change.
  const turnKey = picks.map((p) => p.id).join("|");
  const start = [origin.latitude, origin.longitude];
  // One icon per pick for the whole turn: a new icon object would make Leaflet redraw
  // the pin (and play its drop animation again) on every hover.
  const icons = useMemo(
    () => picks.map((p, i) => pickIcon(i + 1, i * 140, p.walk)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [turnKey],
  );
  // The hovered pin is marked with a CSS class and raised above the others.
  const markers = useRef({});
  useEffect(() => {
    Object.entries(markers.current).forEach(([id, { marker, z }]) => {
      const element = marker.getElement?.();
      if (!element) return;
      element.classList.toggle("is-active", id === activeId);
      marker.setZIndexOffset(id === activeId ? 1500 : z);
    });
  }, [activeId, turnKey]);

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

      {/* All routes stay on the map. They draw once per answer and do not change on hover. */}
      {picks.map((p) =>
        p.route ? (
          <Polyline
            key={`route-${turnKey}-${p.id}`}
            positions={p.route}
            eventHandlers={{ add: drawLine }}
            pathOptions={{
              className: "ask-route",
              color: "#5f7a4c",
              weight: 3.5,
              opacity: 0.7,
              lineCap: "round",
              lineJoin: "round",
            }}
          />
        ) : (
          <Polyline
            key={`line-${turnKey}-${p.id}`}
            positions={[p.from ? [p.from.latitude, p.from.longitude] : start, [p.latitude, p.longitude]]}
            pathOptions={{
              className: "ask-line",
              color: "#6b8158",
              weight: 2,
              dashArray: "4 7",
              opacity: 0.6,
            }}
          />
        ),
      )}

      {/* The hovered pick: the same route again on top, bold and orange. */}
      {active &&
        (active.route ? (
          <Polyline
            key={`highlight-${active.id}`}
            positions={active.route}
            interactive={false}
            pathOptions={{
              className: "ask-route-highlight",
              color: "#d0612b",
              weight: 6,
              opacity: 0.95,
              lineCap: "round",
              lineJoin: "round",
            }}
          />
        ) : (
          <Polyline
            key={`highlight-${active.id}`}
            positions={[
              active.from ? [active.from.latitude, active.from.longitude] : start,
              [active.latitude, active.longitude],
            ]}
            interactive={false}
            pathOptions={{
              className: "ask-line ask-route-highlight",
              color: "#d0612b",
              weight: 3,
              dashArray: "4 7",
              opacity: 0.95,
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
          icon={icons[i]}
          zIndexOffset={1000 - i}
          ref={(marker) => {
            if (marker) markers.current[p.id] = { marker, z: 1000 - i };
          }}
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
