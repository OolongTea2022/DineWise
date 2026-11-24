import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, photoUrl } from "../api.js";
import RestaurantPicker from "../components/RestaurantPicker.jsx";
import Stars from "../components/Stars.jsx";

// Newest reviews from everyone, and a quick way to review a place.
export default function ReviewsPage() {
  const [reviews, setReviews] = useState(null);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    api
      .recentReviews(40)
      .then(setReviews)
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div className="page reviews-page">
      <div className="page-head">
        <h1>Reviews</h1>
        <p className="muted">What people are saying about places near campus.</p>
      </div>
      <div className="review-cta">
        <RestaurantPicker
          label="Where did you eat? Find the place to write a review"
          onPick={(r) => navigate(`/restaurant/${r.id}`)}
        />
      </div>
      {error && <p className="error">{error}</p>}
      {reviews === null && !error && <p className="muted">Loading...</p>}
      <div className="feed">
        {(reviews || []).map((r) => (
          <Link to={`/restaurant/${r.restaurant_id}`} key={r.id} className="feed-item">
            {r.restaurant_photo ? (
              <img src={photoUrl(r.restaurant_photo, 240)} alt="" loading="lazy" />
            ) : (
              <div className="photo-fallback" />
            )}
            <div>
              <div className="feed-top">
                <strong>{r.restaurant_name}</strong>
                <Stars value={r.rating} size={13} />
              </div>
              <p>“{r.text}”</p>
              <div className="muted small">
                {r.author.display_name} · {new Date(r.created_at).toLocaleDateString()}
                {r.is_demo && <span className="badge">sample</span>}
              </div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
