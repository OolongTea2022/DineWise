import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, PRICE_LEVELS } from "../api.js";
import { SearchIcon, SparkleIcon } from "../components/Icons.jsx";
import { ForkMark } from "../components/Logo.jsx";
import PriceLegend from "../components/PriceLegend.jsx";
import { CardGrid, CardSkeletons } from "../components/RestaurantCard.jsx";
import ReviewCarousel from "../components/ReviewCarousel.jsx";

const PAGE_SIZE = 12;
const RATINGS = [
  { value: "", label: "Any rating" },
  { value: "4.5", label: "4.5+ stars" },
  { value: "4", label: "4+ stars" },
  { value: "3.5", label: "3.5+ stars" },
];
const SORTS = [
  { value: "default", label: "Recommended" },
  { value: "rating", label: "Top rated" },
  { value: "distance", label: "Closest" },
  { value: "price_asc", label: "Price ↑" },
  { value: "price_desc", label: "Price ↓" },
];

export default function HomePage() {
  // Filters live in the URL, so "Back" and shared links keep them.
  const [params, setParams] = useSearchParams();
  const q = params.get("q") || "";
  const cuisine = params.get("cuisine") || "";
  const minRating = params.get("min_rating") || "";
  const maxPrice = params.get("max_price") || "";
  const sortBy = params.get("sort_by") || "default";

  const [text, setText] = useState(q);
  const [categories, setCategories] = useState([]);
  const [highlights, setHighlights] = useState([]);
  const [results, setResults] = useState({ items: [], total: 0 });
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setText(q);
  }, [q]);

  useEffect(() => {
    api.categories().then(setCategories).catch(() => {});
    api.highlights().then(setHighlights).catch(() => {});
  }, []);

  useEffect(() => {
    let stale = false;
    setLoading(true);
    setError("");
    api
      .search({
        q,
        cuisine,
        min_rating: minRating,
        max_price: maxPrice,
        sort_by: sortBy,
        limit: PAGE_SIZE,
      })
      .then((data) => !stale && setResults(data))
      .catch((e) => !stale && setError(e.message))
      .finally(() => !stale && setLoading(false));
    return () => {
      stale = true;
    };
  }, [q, cuisine, minRating, maxPrice, sortBy]);

  function update(key, value) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: key !== "q" });
  }

  function onSubmit(event) {
    event.preventDefault();
    update("q", text.trim());
    document.getElementById("explore")?.scrollIntoView({ behavior: "smooth" });
  }

  function loadMore() {
    setLoadingMore(true);
    api
      .search({
        q,
        cuisine,
        min_rating: minRating,
        max_price: maxPrice,
        sort_by: sortBy,
        limit: PAGE_SIZE,
        offset: results.items.length,
      })
      .then((data) => setResults((old) => ({ ...data, items: [...old.items, ...data.items] })))
      .catch((e) => setError(e.message))
      .finally(() => setLoadingMore(false));
  }

  const hasFilters = q || cuisine || minRating || maxPrice || sortBy !== "default";

  return (
    <div className="home">
      <p className="tagline">
        Explore honest reviews, compare local favorites, and find a table worth gathering around.
      </p>

      <section className="hero">
        <h1 className="hero-title">
          <span>Dine</span>
          <span>
            Wise<span className="dot">.</span>
          </span>
        </h1>
        <ForkMark size={170} className="hero-fork" />
      </section>

      <form className="search" onSubmit={onSubmit} role="search">
        <input
          className="search-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Search restaurants or cuisines"
          aria-label="Search restaurants or cuisines"
        />
        <button className="search-button" type="submit" aria-label="Search">
          <SearchIcon width={22} height={22} strokeWidth={2.6} />
        </button>
      </form>

      <Link className="ask-entry" to={text.trim() ? `/ask?q=${encodeURIComponent(text.trim())}` : "/ask"}>
        <SparkleIcon width={16} height={16} />
        <span className="ask-entry-long">Not sure what to eat?</span>
        <strong>Ask DineWise in your own words</strong>
      </Link>

      <div className="chips">
        <label className="chip">
          <span className="sr-only">Cuisine</span>
          <select value={cuisine} onChange={(e) => update("cuisine", e.target.value)}>
            <option value="">Cuisine</option>
            {categories.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name} ({c.count})
              </option>
            ))}
          </select>
        </label>
        <label className="chip">
          <span className="sr-only">Rating</span>
          <select value={minRating} onChange={(e) => update("min_rating", e.target.value)}>
            <option value="">Rating</option>
            {RATINGS.slice(1).map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
        </label>
        <div className="chip chip-wide">
          <div className="price-toggle" role="group" aria-label="Max price">
            {[1, 2, 3, 4].map((level) => (
              <button
                type="button"
                key={level}
                className={maxPrice === String(level) ? "on" : ""}
                onClick={() => update("max_price", maxPrice === String(level) ? "" : String(level))}
                title={`Up to ${PRICE_LEVELS[level - 1].signs}: ${PRICE_LEVELS[level - 1].range} per person`}
              >
                {/* The amount is shown right on the button, so nobody has to guess what $$ means. */}
                <span className="price-signs">{PRICE_LEVELS[level - 1].signs}</span>
                <span className="price-range">{PRICE_LEVELS[level - 1].short}</span>
              </button>
            ))}
            <PriceLegend light />
          </div>
          <label className="sort-select">
            <span className="sr-only">Sort</span>
            <select value={sortBy} onChange={(e) => update("sort_by", e.target.value)}>
              {SORTS.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <ReviewCarousel reviews={highlights} />

      <section className="explore" id="explore">
        <div className="section-head">
          <h2>{q ? `Results for “${q}”` : "Explore restaurant"}</h2>
          <div className="section-tools">
            {!loading && <span className="muted">{results.total} places</span>}
            {hasFilters && (
              <button className="link-button" onClick={() => setParams({})}>
                Clear filters
              </button>
            )}
          </div>
        </div>
        {error && <p className="error">{error}</p>}
        {loading ? (
          <CardSkeletons />
        ) : (
          <CardGrid
            restaurants={results.items}
            emptyText="No restaurants match. Try another word or remove a filter."
          />
        )}
        {!loading && results.items.length < results.total && (
          <div className="center">
            <button className="btn btn-outline" onClick={loadMore} disabled={loadingMore}>
              {loadingMore ? "Loading..." : "Show more"}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
