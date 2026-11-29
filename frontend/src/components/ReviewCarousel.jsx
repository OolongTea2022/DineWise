import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Stars from "./Stars.jsx";

// The quote slider under the search bar (from the Figma design).
export default function ReviewCarousel({ reviews }) {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    if (reviews.length < 2) return undefined;
    const timer = setInterval(() => setIndex((i) => (i + 1) % reviews.length), 5000);
    return () => clearInterval(timer);
  }, [reviews.length]);

  if (!reviews.length) return <div className="quote-box quote-empty" />;
  const review = reviews[index % reviews.length];
  const initials = review.author.display_name
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2);

  return (
    <section className="quote-box" aria-label="Review highlights">
      <div className="quote-card" key={review.id}>
        <p className="quote-text">“{review.text}”</p>
        <div className="quote-footer">
          <Link to={`/restaurant/${review.restaurant_id}`} className="quote-place">
            {review.restaurant_name} <Stars value={review.rating} size={12} />
          </Link>
          <span className="quote-author">
            <span className="mini-avatar">{initials}</span>
            {review.author.display_name}
            {review.is_demo && <span className="badge">sample</span>}
          </span>
        </div>
      </div>
      <div className="dots">
        {reviews.map((r, i) => (
          <button
            key={r.id}
            className={i === index % reviews.length ? "on" : ""}
            onClick={() => setIndex(i)}
            aria-label={`Show review ${i + 1}`}
          />
        ))}
      </div>
    </section>
  );
}
