import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { CloseIcon, PinIcon, SearchIcon, TargetIcon, WalkIcon } from "./Icons.jsx";

// Where the walking routes start: NYU Tandon, the user's location, an address, or a map click.

export const TANDON = { latitude: 40.6942, longitude: -73.9866, label: "NYU Tandon" };

export default function StartPicker({ origin, onChange, picking, onStartPicking }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const boxRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (boxRef.current && !boxRef.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);

  function choose(place) {
    onChange(place);
    setOpen(false);
    setResults(null);
    setQuery("");
    setMessage("");
  }

  function useMyLocation() {
    if (!navigator.geolocation) {
      setMessage("Your browser cannot share your location.");
      return;
    }
    setLoading(true);
    setMessage("Finding you...");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLoading(false);
        choose({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          label: "My location",
        });
      },
      () => {
        setLoading(false);
        setMessage("We could not get your location. Allow it in the browser, or search an address.");
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    );
  }

  async function searchAddress(event) {
    event.preventDefault();
    if (query.trim().length < 3) {
      setMessage("Type at least 3 letters.");
      return;
    }
    setLoading(true);
    setMessage("");
    try {
      const found = await api.searchAddress(query.trim());
      setResults(found);
      if (!found.length) setMessage("No place in New York City matches that. Try a street address.");
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  const isTandon = origin.label === TANDON.label;

  return (
    <div className="start-picker" ref={boxRef}>
      <button
        type="button"
        className={`start-button${picking ? " picking" : ""}`}
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        <WalkIcon width={15} height={15} />
        <span className="start-from">From</span>
        <strong>{picking ? "tap the map..." : origin.label}</strong>
        <span className="start-caret">▾</span>
      </button>

      {open && (
        <div className="start-menu" role="dialog" aria-label="Choose where you start walking">
          <div className="start-menu-head">
            <span>Start walking from</span>
            <button type="button" onClick={() => setOpen(false)} aria-label="Close">
              <CloseIcon width={14} height={14} />
            </button>
          </div>
          <button type="button" className={isTandon ? "on" : ""} onClick={() => choose(TANDON)}>
            <PinIcon width={16} height={16} /> NYU Tandon <small>370 Jay St</small>
          </button>
          <button type="button" onClick={useMyLocation} disabled={loading}>
            <TargetIcon width={16} height={16} /> My location
          </button>
          <button
            type="button"
            onClick={() => {
              setOpen(false);
              onStartPicking();
            }}
          >
            <PinIcon width={16} height={16} /> Pick a point on the map
          </button>
          <form className="start-search" onSubmit={searchAddress}>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Address or place, then Enter"
              aria-label="Search an address"
            />
            <button type="submit" disabled={loading} aria-label="Search">
              <SearchIcon width={15} height={15} />
            </button>
          </form>
          {results && results.length > 0 && (
            <ul className="start-results">
              {results.map((r) => (
                <li key={`${r.latitude},${r.longitude}`}>
                  <button type="button" onClick={() => choose({ ...r, label: r.label.split(",")[0] })}>
                    {r.label}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {message && <p className="start-message">{message}</p>}
          <p className="start-credit">Addresses: © OpenStreetMap (Nominatim)</p>
        </div>
      )}
    </div>
  );
}
