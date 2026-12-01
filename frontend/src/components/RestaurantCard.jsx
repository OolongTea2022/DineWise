import { Link } from "react-router-dom";
import { formatDistance, photoUrl, priceText } from "../api.js";
import { useCompare } from "../context/CompareContext.jsx";
import { CompareIcon } from "./Icons.jsx";
import Stars from "./Stars.jsx";

export default function RestaurantCard({ restaurant }) {
  const { toggle, isPicked } = useCompare();
  const picked = isPicked(restaurant.id);

  return (
    <article className="card">
      <Link to={`/restaurant/${restaurant.id}`} className="card-link">
        <div className="card-photo">
          {restaurant.photo ? (
            <img src={photoUrl(restaurant.photo, 600)} alt="" loading="lazy" />
          ) : (
            <div className="photo-fallback" />
          )}
          <div className="card-tags">
            {restaurant.price && (
              <span
                className="tag"
                title={
                  restaurant.price_per_person
                    ? "What reviewers paid per person"
                    : "No price reports yet: a guess from the type of food"
                }
              >
                {priceText(restaurant)}
              </span>
            )}
            {restaurant.distance_km !== null && restaurant.distance_km !== undefined && (
              <span className="tag">{formatDistance(restaurant.distance_km)}</span>
            )}
          </div>
        </div>
        <div className="card-body">
          <div className="card-row">
            <h3 className="card-name">{restaurant.name}</h3>
            <Stars value={restaurant.rating} size={14} />
          </div>
          <div className="card-meta">
            {restaurant.categories.join(" · ")}
            <span className="muted"> · {restaurant.review_count} reviews</span>
          </div>
        </div>
      </Link>
      <button
        className={`card-compare ${picked ? "on" : ""}`}
        onClick={() => toggle(restaurant)}
        aria-pressed={picked}
        title={picked ? "Remove from compare" : "Add to compare"}
      >
        <CompareIcon width={15} height={15} />
        {picked ? "Added" : "Compare"}
      </button>
    </article>
  );
}

export function CardGrid({ restaurants, emptyText = "No restaurants found." }) {
  if (!restaurants.length) return <p className="empty">{emptyText}</p>;
  return (
    <div className="card-grid">
      {restaurants.map((r) => (
        <RestaurantCard key={r.id} restaurant={r} />
      ))}
    </div>
  );
}

export function CardSkeletons({ count = 6 }) {
  return (
    <div className="card-grid">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="card skeleton" />
      ))}
    </div>
  );
}
