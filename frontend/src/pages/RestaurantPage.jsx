import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { api, formatDistance, photoUrl, refreshNotifications } from "../api.js";
import {
  ClockIcon,
  CompareIcon,
  GlobeIcon,
  HeartIcon,
  PhoneIcon,
  PinIcon,
  ShieldIcon,
  SparkleIcon,
} from "../components/Icons.jsx";
import DeepDive, { diveLabel, useSavedDives } from "../components/DeepDive.jsx";
import PriceLegend from "../components/PriceLegend.jsx";
import MapView from "../components/MapView.jsx";
import Stars, { StarPicker } from "../components/Stars.jsx";
import {
  GoogleMapsLabel,
  GooglePhotoGallery,
  GoogleRatingChip,
  GoogleReviews,
  useGoogle,
} from "../components/Google.jsx";
import ConfirmButton from "../components/ConfirmButton.jsx";
import PromotionList from "../components/PromotionList.jsx";
import ReservationCard from "../components/ReservationCard.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useCompare } from "../context/CompareContext.jsx";

export default function RestaurantPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const { toggle, isPicked, picked } = useCompare();
  const navigate = useNavigate();
  const location = useLocation();

  const [restaurant, setRestaurant] = useState(null);
  const [reviews, setReviews] = useState([]);
  const [promotions, setPromotions] = useState([]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [reviewTab, setReviewTab] = useState("ours");
  const [diving, setDiving] = useState(false); // the AI "Deep dive" panel
  const [diveRefresh, setDiveRefresh] = useState(0);
  const savedDives = useSavedDives(user ? [id] : [], diveRefresh);
  const google = useGoogle(id);
  const googleOk = google?.status === "ok";

  // Wait a little for Google's real photos before showing example photos, so the top of
  // the page does not jump from one to the other. After 2.5 seconds we stop waiting.
  const [stopWaiting, setStopWaiting] = useState(false);
  useEffect(() => {
    setStopWaiting(false);
    setReviewTab("ours");
    const timer = setTimeout(() => setStopWaiting(true), 2500);
    return () => clearTimeout(timer);
  }, [id]);

  function loadAll() {
    // Events and deals are extra: if they fail, the page still shows.
    const promos = api.promotions(id).catch(() => []);
    return Promise.all([api.restaurant(id), api.reviews(id), promos])
      .then(([r, list, promoList]) => {
        setRestaurant(r);
        setReviews(list);
        setPromotions(promoList);
      })
      .catch((e) => setError(e.message));
  }

  // "Edit" on My account links here with #write-review: scroll to the form.
  const hasPage = restaurant !== null;
  useEffect(() => {
    if (hasPage && location.hash === "#write-review") {
      document.getElementById("write-review")?.scrollIntoView({ block: "center" });
    }
  }, [hasPage, location.hash]);

  useEffect(() => {
    setRestaurant(null);
    setError("");
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, user]);

  async function toggleSave() {
    if (!user) {
      navigate("/login", { state: { from: `/restaurant/${id}` } });
      return;
    }
    setSaving(true);
    try {
      if (restaurant.is_saved) await api.unsave(id);
      else await api.save(id);
      setRestaurant((r) => ({ ...r, is_saved: !r.is_saved }));
      refreshNotifications();
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  if (error && !restaurant) {
    return (
      <div className="page">
        <p className="error">{error}</p>
        <Link to="/">Back to search</Link>
      </div>
    );
  }
  if (!restaurant) return <div className="page loading-page">Loading...</div>;

  const photos = restaurant.photos.length ? restaurant.photos : [null];
  const picked2 = isPicked(restaurant.id);
  const other = picked.find((p) => p.id !== restaurant.id);
  const myReview = user ? reviews.find((r) => r.author.id === user.id) : null;
  const googlePhotos = googleOk ? google.photos || [] : [];
  const googleReviews = googleOk ? google.reviews : [];
  const showGoogleTab = googleReviews.length > 0 && reviewTab === "google";
  // Hours from OpenStreetMap first; if it has none, Google's hours (live, not stored).
  const googleHours = !restaurant.opening_hours && googleOk ? google.hours : [];

  return (
    <div className="page restaurant">
      {googlePhotos.length > 0 ? (
        <GooglePhotoGallery photos={googlePhotos} google={google} />
      ) : google === null && !stopWaiting ? (
        <>
          <div className="gallery count-3 loading-gallery">
            <div className="photo-fallback" />
            <div className="photo-fallback" />
            <div className="photo-fallback" />
          </div>
          <p className="photo-note">&nbsp;</p>
        </>
      ) : (
        <>
          <div className={`gallery count-${Math.min(photos.length, 3)}`}>
            {photos.slice(0, 3).map((p, i) =>
              p ? (
                <img key={p} src={photoUrl(p, i === 0 ? 1200 : 700)} alt="" />
              ) : (
                <div key={i} className="photo-fallback" />
              ),
            )}
          </div>
          <p className="photo-note">Example photos for this cuisine (from Unsplash)</p>
        </>
      )}

      <div className="restaurant-layout">
        <div className="restaurant-main">
          <div className="restaurant-title">
            <div>
              <h1>{restaurant.name}</h1>
              <div className="restaurant-sub">
                <Stars value={restaurant.rating} size={18} showNumber count={restaurant.review_count} />
                <span className="dot-sep">{restaurant.price}</span>
                <span className="dot-sep">{restaurant.categories.join(", ")}</span>
              </div>
              <p className="price-note">
                {priceNote(restaurant)} <PriceLegend />
              </p>
              <GoogleRatingChip google={google} />
            </div>
            <div className="title-actions">
              <button
                className={`icon-btn ${restaurant.is_saved ? "saved" : ""}`}
                onClick={toggleSave}
                disabled={saving}
                aria-pressed={restaurant.is_saved}
              >
                <HeartIcon filled={restaurant.is_saved} />
                {restaurant.is_saved ? "Saved" : "Save"}
              </button>
              <button className={`icon-btn ${picked2 ? "on" : ""}`} onClick={() => toggle(restaurant)}>
                <CompareIcon />
                {picked2 ? "In compare" : "Compare"}
              </button>
              <button
                className={`icon-btn ai${savedDives[id] ? " ready" : ""}`}
                onClick={() =>
                  user ? setDiving(true) : navigate("/login", { state: { from: location.pathname } })
                }
                title="The AI searches the web and sums up what people say"
              >
                <SparkleIcon />
                {diveLabel([id], savedDives)}
              </button>
            </div>
          </div>

          {diving && (
            <DeepDive
              places={[{ id: restaurant.id, name: restaurant.name, meta: restaurant.categories[0] }]}
              onClose={() => {
                setDiving(false);
                setDiveRefresh((n) => n + 1);
              }}
            />
          )}

          {other && picked2 && (
            <div className="notice">
              Ready to compare with <strong>{other.name}</strong>.{" "}
              <Link to={`/compare?left=${other.id}&right=${restaurant.id}`}>Compare now →</Link>
            </div>
          )}

          <PromotionList promotions={promotions} />

          <section className="reviews-section">
            <div className="reviews-head">
              <h2>Reviews</h2>
              {googleReviews.length > 0 && (
                <div className="review-tabs" role="tablist" aria-label="Review source">
                  <button
                    role="tab"
                    aria-selected={!showGoogleTab}
                    className={!showGoogleTab ? "on" : ""}
                    onClick={() => setReviewTab("ours")}
                  >
                    DineWise <span className="tab-count">{reviews.length}</span>
                  </button>
                  <button
                    role="tab"
                    aria-selected={showGoogleTab}
                    className={showGoogleTab ? "on" : ""}
                    onClick={() => setReviewTab("google")}
                  >
                    Google <span className="tab-count">{googleReviews.length}</span>
                  </button>
                </div>
              )}
            </div>
            {showGoogleTab ? (
              <GoogleReviews google={google} />
            ) : (
              <>
                <ReviewForm
                  restaurantId={restaurant.id}
                  existing={myReview}
                  onSaved={loadAll}
                />
                {reviews.length === 0 && <p className="empty">No reviews yet. Be the first!</p>}
                <ul className="review-list">
                  {reviews.map((r) => (
                    <li key={r.id} className="review">
                      <div className="review-head">
                        <span className="mini-avatar">
                          {r.author.display_name
                            .split(" ")
                            .map((w) => w[0])
                            .join("")
                            .slice(0, 2)}
                        </span>
                        <strong>{r.author.display_name}</strong>
                        {r.is_demo && <span className="badge">sample</span>}
                        <span className="muted review-date">
                          {new Date(r.created_at).toLocaleDateString()}
                        </span>
                      </div>
                      <div className="review-meta">
                        <Stars value={r.rating} size={14} />
                        {r.price_per_person && (
                          <span className="review-price">${r.price_per_person} per person</span>
                        )}
                      </div>
                      <p>{r.text}</p>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
        </div>

        <aside className="restaurant-side">
          <ReservationCard restaurantId={restaurant.id} />
          <div className="info-card">
            <div className="info-line">
              <PinIcon />
              <div>
                {restaurant.address}
                {restaurant.distance_km != null && (
                  <div className="muted">{formatDistance(restaurant.distance_km)} away</div>
                )}
              </div>
            </div>
            {restaurant.phone && (
              <div className="info-line">
                <PhoneIcon />
                <a href={`tel:${restaurant.phone}`}>{restaurant.phone}</a>
              </div>
            )}
            {restaurant.opening_hours && (
              <div className="info-line">
                <ClockIcon />
                <ul className="hours-list">
                  {hoursLines(restaurant.opening_hours).map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </div>
            )}
            {googleHours.length > 0 && (
              <div className="info-line">
                <ClockIcon />
                <div>
                  <ul className="hours-list">
                    {googleHours.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                  <div className="muted small">
                    Hours: <GoogleMapsLabel />
                  </div>
                </div>
              </div>
            )}
            {restaurant.website && (
              <div className="info-line">
                <GlobeIcon />
                <a href={restaurant.website} target="_blank" rel="noreferrer" className="website-link">
                  {websiteLabel(restaurant.website)}
                </a>
              </div>
            )}
            {restaurant.features?.length > 0 && (
              <div className="feature-chips">
                {restaurant.features.map((feature) => (
                  <span key={feature} className="feature-chip">
                    {FEATURE_LABELS[feature] || feature}
                  </span>
                ))}
              </div>
            )}
            {(restaurant.opening_hours || restaurant.website || restaurant.features?.length > 0) && (
              <div className="muted small">
                Hours and details: ©{" "}
                <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
                  OpenStreetMap contributors
                </a>
              </div>
            )}
            {restaurant.health_grade && (
              <div className="info-line">
                <ShieldIcon />
                <div>
                  <span className={`grade grade-${restaurant.health_grade}`}>
                    {restaurant.health_grade}
                  </span>{" "}
                  NYC health grade
                  {restaurant.inspection_date && (
                    <div className="muted">
                      Inspected {new Date(restaurant.inspection_date).toLocaleDateString()}
                    </div>
                  )}
                </div>
              </div>
            )}
            <MapView
              center={{ latitude: restaurant.latitude, longitude: restaurant.longitude }}
              restaurants={[restaurant]}
              activeId={restaurant.id}
              height={220}
              zoom={16}
            />
            <a
              className="btn btn-outline full"
              href={(googleOk && google.maps_url) || restaurant.map_url}
              target="_blank"
              rel="noreferrer"
            >
              Open in Google Maps
            </a>
          </div>
        </aside>
      </div>
    </div>
  );
}

const FEATURE_LABELS = {
  vegetarian: "Vegetarian options",
  vegan: "Vegan options",
  outdoor_seating: "Outdoor seating",
  takeout: "Takeout",
  delivery: "Delivery",
  wheelchair: "Wheelchair access",
  wifi: "Wi-Fi",
};

const DAY_NAMES = { Mo: "Mon", Tu: "Tue", We: "Wed", Th: "Thu", Fr: "Fri", Sa: "Sat", Su: "Sun", PH: "Holidays" };

// OSM hours look like "Mo-Fr 11:00-22:00; Sa,Su 12:00-23:00".
// Show one line per group of days, with easy day names.
function hoursLines(text) {
  return text
    .split(/;\s*|,\s+(?=(?:Mo|Tu|We|Th|Fr|Sa|Su|PH)\b)/)
    .map((part) =>
      part
        .trim()
        .replace(/\b(Mo|Tu|We|Th|Fr|Sa|Su|PH)\b/g, (day) => DAY_NAMES[day])
        .replace(/\boff\b/g, "closed")
        .replace(/,(?=\d)/g, ", ")
    )
    .filter(Boolean);
}

// "https://www.example.com/menu" -> "example.com"
function websiteLabel(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

// Explains where the "$" level comes from: what reviewers paid, or a guess from the cuisine.
function priceNote(restaurant) {
  const count = restaurant.price_report_count;
  if (restaurant.price_per_person) {
    return `About $${restaurant.price_per_person} per person (from ${count} ${
      count === 1 ? "review" : "reviews"
    })`;
  }
  return "No price reports yet, so the level is only a guess from the type of food.";
}

function ReviewForm({ restaurantId, existing, onSaved }) {
  const { user } = useAuth();
  const [rating, setRating] = useState(existing?.rating || 0);
  const [text, setText] = useState(existing?.text || "");
  const [price, setPrice] = useState(existing?.price_per_person ?? "");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    setRating(existing?.rating || 0);
    setText(existing?.text || "");
    setPrice(existing?.price_per_person ?? "");
  }, [existing]);

  if (!user) {
    return (
      <div className="review-form login-hint">
        <Link to="/login" state={{ from: `/restaurant/${restaurantId}` }} id="write-review">
          Log in
        </Link>{" "}
        to write a review.
      </div>
    );
  }

  async function remove() {
    setMessage("");
    try {
      await api.deleteReview(restaurantId);
      setMessage("Your review is deleted.");
      await onSaved();
    } catch (e) {
      setMessage(e.message);
    }
  }

  async function submit(event) {
    event.preventDefault();
    if (!rating) {
      setMessage("Please pick 1 to 5 stars.");
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const price_per_person = price === "" ? null : Number(price);
      await api.writeReview(restaurantId, { rating, text, price_per_person });
      setMessage("Thanks! Your review is saved.");
      refreshNotifications();
      await onSaved();
    } catch (e) {
      setMessage(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="review-form" id="write-review" onSubmit={submit}>
      <div className="review-form-head">
        <strong>{existing ? "Update your review" : "Write a review"}</strong>
        <StarPicker value={rating} onChange={setRating} />
      </div>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="What did you eat? How was the service?"
        rows={3}
        minLength={3}
        maxLength={2000}
        required
      />
      <label className="price-input">
        Price per person
        <span className="price-field">
          <span aria-hidden="true">$</span>
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={500}
            step={1}
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            placeholder="optional"
          />
        </span>
        <span className="muted small">What did you pay, with tax and tip?</span>
      </label>
      <div className="review-form-foot">
        <span className="muted">{message}</span>
        {existing && <ConfirmButton label="Delete review" confirmLabel="Yes, delete it" onConfirm={remove} />}
        <button className="btn btn-green" disabled={busy}>
          {busy ? "Saving..." : existing ? "Update" : "Post review"}
        </button>
      </div>
    </form>
  );
}
