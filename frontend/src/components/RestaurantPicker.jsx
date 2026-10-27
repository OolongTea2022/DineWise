import { useEffect, useState } from "react";
import { api, photoUrl } from "../api.js";
import { SearchIcon } from "./Icons.jsx";

// A small search box that lets the user pick one restaurant.
export default function RestaurantPicker({ label, onPick, excludeId }) {
  const [text, setText] = useState("");
  const [results, setResults] = useState([]);

  useEffect(() => {
    if (text.trim().length < 2) {
      setResults([]);
      return undefined;
    }
    const timer = setTimeout(() => {
      api
        .search({ q: text.trim(), limit: 6 })
        .then((data) => setResults(data.items.filter((r) => r.id !== excludeId)))
        .catch(() => setResults([]));
    }, 250);
    return () => clearTimeout(timer);
  }, [text, excludeId]);

  return (
    <div className="picker">
      <label className="picker-label">{label}</label>
      <div className="picker-input">
        <SearchIcon width={16} height={16} />
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Type a name or cuisine"
        />
      </div>
      {results.length > 0 && (
        <ul className="picker-results">
          {results.map((r) => (
            <li key={r.id}>
              <button
                onClick={() => {
                  onPick(r);
                  setText("");
                  setResults([]);
                }}
              >
                {r.photo && <img src={photoUrl(r.photo, 100)} alt="" />}
                <span>
                  <strong>{r.name}</strong>
                  <small>{r.categories.join(" · ")}</small>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
