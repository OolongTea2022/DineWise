import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, formatDistance, photoUrl, priceText } from "../api.js";
import DeepDive, { diveLabel, useSavedDives } from "../components/DeepDive.jsx";
import { SparkleIcon } from "../components/Icons.jsx";
import RestaurantPicker from "../components/RestaurantPicker.jsx";
import Stars from "../components/Stars.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useCompare } from "../context/CompareContext.jsx";

const ROWS = [
  { key: "rating", label: "Rating", better: "Higher is better" },
  { key: "price_level", label: "Price", better: "Cheaper is better" },
  { key: "review_count", label: "Reviews", better: "More is better" },
  { key: "distance_m", label: "Distance from NYU Tandon", better: "Closer is better" },
];

// detail: the full summary (it has price_per_person), when the page has it.
function showValue(key, restaurant, detail) {
  if (key === "rating") {
    return restaurant.rating == null ? "—" : <Stars value={restaurant.rating} size={15} showNumber />;
  }
  if (key === "price_level") return priceText(detail || restaurant) || "—";
  if (key === "review_count") return restaurant.review_count ?? "—";
  if (key === "distance_m") {
    return restaurant.distance_m == null ? "—" : formatDistance(restaurant.distance_m / 1000);
  }
  return "—";
}

export default function ComparePage() {
  const [params, setParams] = useSearchParams();
  const left = params.get("left");
  const right = params.get("right");
  const { clear } = useCompare();
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [diving, setDiving] = useState(false); // the AI "Deep dive" panel
  const { user } = useAuth();
  const navigate = useNavigate();
  const [diveRefresh, setDiveRefresh] = useState(0);
  const savedDives = useSavedDives(user && left && right ? [left, right] : [], diveRefresh);

  useEffect(() => {
    if (!left || !right) {
      setResult(null);
      return;
    }
    setLoading(true);
    setError("");
    api
      .compare({ left, right })
      .then((data) => {
        setResult(data);
        clear();
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [left, right, clear]);

  function pick(side, restaurant) {
    const next = new URLSearchParams(params);
    next.set(side, restaurant.id);
    setParams(next);
  }

  const details = result ? Object.fromEntries(result.details.map((d) => [d.id, d])) : {};
  const sides = result ? result.restaurants : [];
  const winner = result?.overall_preferred_id;
  const winnerName = winner ? sides.find((s) => s.id === winner)?.name : null;

  return (
    <div className="page compare">
      <div className="page-head">
        <h1>Compare two places</h1>
        <p className="muted">
          Side by side: rating, price, number of reviews and distance. Tip: press “Compare” on any
          restaurant card.
        </p>
      </div>

      <div className="pickers">
        <RestaurantPicker label="First place" onPick={(r) => pick("left", r)} excludeId={right} />
        <RestaurantPicker label="Second place" onPick={(r) => pick("right", r)} excludeId={left} />
      </div>

      {error && <p className="error">{error}</p>}
      {loading && <p className="muted">Comparing...</p>}
      {!result && !loading && (
        <p className="empty">Pick two restaurants above to see who wins.</p>
      )}

      {result && !loading && (
        <>
          <div className={`verdict ${winner ? "" : "tie"}`}>
            {winner ? (
              <>
                <span className="verdict-label">Our pick</span>
                <strong>{winnerName}</strong>
                <span>
                  wins {result.wins[winner]} of {ROWS.length}
                </span>
              </>
            ) : (
              <>
                <span className="verdict-label">It is a tie</span>
                <strong>Both are good choices</strong>
              </>
            )}
          </div>

          <div className="compare-ai">
            <span>
              <SparkleIcon width={18} height={18} /> Want more than numbers? The AI reads what people say
              about both places on the web.
            </span>
            <button
              className="btn btn-small btn-orange"
              onClick={() =>
                user ? setDiving(true) : navigate("/login", { state: { from: `/compare?${params}` } })
              }
            >
              {diveLabel([left, right], savedDives, "Deep dive both")}
            </button>
          </div>
          {diving && (
            <DeepDive
              places={sides.map((s) => ({ id: s.id, name: s.name, meta: details[s.id]?.categories?.[0] }))}
              onClose={() => {
                setDiving(false);
                setDiveRefresh((n) => n + 1);
              }}
            />
          )}

          <div className="compare-table">
            <div className="compare-heads">
              <div />
              {sides.map((s) => {
                const d = details[s.id];
                return (
                  <Link
                    to={`/restaurant/${s.id}`}
                    key={s.id}
                    className={`compare-head ${s.id === winner ? "winner" : ""}`}
                  >
                    {d?.photo ? <img src={photoUrl(d.photo, 500)} alt="" /> : <div className="photo-fallback" />}
                    <strong>{s.name}</strong>
                    <span className="muted">{d?.categories.join(" · ")}</span>
                  </Link>
                );
              })}
            </div>
            {ROWS.map((row) => {
              const metric = result.metrics[row.key];
              return (
                <div className="compare-row" key={row.key}>
                  <div className="compare-label">
                    {row.label}
                    <small>{row.better}</small>
                  </div>
                  {sides.map((s) => {
                    const wins = metric.preferred_id === s.id;
                    return (
                      <div
                        key={s.id}
                        className={`compare-cell ${wins ? "wins" : ""} ${metric.status === "equal" ? "equal" : ""}`}
                      >
                        {showValue(row.key, s, details[s.id])}
                        {wins && <span className="win-badge">Better</span>}
                        {metric.status === "equal" && <span className="tie-badge">Same</span>}
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
