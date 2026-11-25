import { useEffect, useState } from "react";
import { api } from "../api.js";
import Stars from "./Stars.jsx";

// Live data from Google (rating, reviews, photos, hours). It is never stored: Google's
// terms only let us keep the Place ID. Google's rules for showing it:
// - keep it visually apart from our own content (a border or box),
// - show "Google Maps" near it,
// - credit every review and photo author, and link reviews and photos to Google Maps.

// Requests that are still waiting for an answer. In development React runs effects
// twice; sharing the waiting request means one page view = one Google call, not two.
// Each entry is removed as soon as the answer arrives, so nothing is kept.
const pending = new Map();

function loadGoogle(restaurantId) {
  if (!pending.has(restaurantId)) {
    const request = api.google(restaurantId).finally(() => pending.delete(restaurantId));
    pending.set(restaurantId, request);
  }
  return pending.get(restaurantId);
}

// null while loading, then the answer ({status: "ok" | "off" | "no_match" | "limit" | "error"}).
export function useGoogle(restaurantId) {
  const [google, setGoogle] = useState(null);

  useEffect(() => {
    let active = true;
    setGoogle(null);
    loadGoogle(restaurantId)
      .then((data) => active && setGoogle(data))
      .catch(() => active && setGoogle({ status: "error" }));
    return () => {
      active = false;
    };
  }, [restaurantId]);

  return google;
}

// "3 hours ago" when the backend sent a saved copy (GOOGLE_CACHE_ENABLED), else "".
function savedAgo(google) {
  if (!google?.cached_at) return "";
  const minutes = Math.max(0, Math.round((Date.now() - new Date(google.cached_at)) / 60000));
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  return `${hours} ${hours === 1 ? "hour" : "hours"} ago`;
}

// "Google Maps" text in the style Google asks for.
export function GoogleMapsLabel() {
  return (
    <span className="google-attrib" translate="no">
      Google Maps
    </span>
  );
}

// Small box under the restaurant name: the Google rating.
export function GoogleRatingChip({ google }) {
  if (google?.status !== "ok" || google.rating == null) return null;
  const content = (
    <>
      <GoogleMapsLabel />
      <Stars value={google.rating} size={14} showNumber count={google.rating_count} />
      {google.is_mock && <span className="badge">mock</span>}
    </>
  );
  if (!google.maps_url) return <span className="google-chip">{content}</span>;
  return (
    <a className="google-chip" href={google.maps_url} target="_blank" rel="noreferrer">
      {content}
    </a>
  );
}

// Real photos at the top of the page. Each photo links to Google Maps and credits its author.
export function GooglePhotoGallery({ photos, google }) {
  const shown = photos.slice(0, 3);
  return (
    <>
      <div className={`gallery count-${shown.length}`}>
        {shown.map((photo, i) => (
          <figure key={photo.url} className="gphoto">
            <a href={photo.maps_url || undefined} target="_blank" rel="noreferrer">
              <img
                src={photo.url}
                alt=""
                referrerPolicy="no-referrer"
                loading={i === 0 ? "eager" : "lazy"}
              />
            </a>
            {photo.authors.length > 0 && (
              <figcaption>
                {photo.authors.map((a, j) => (
                  <span key={j}>
                    {j > 0 && ", "}
                    <AuthorLink author={a} />
                  </span>
                ))}
              </figcaption>
            )}
          </figure>
        ))}
      </div>
      <p className="photo-note">
        Photos from <GoogleMapsLabel />. Click a photo to see it on Google Maps.
        {google?.cached_at && ` Saved ${savedAgo(google)}.`}
      </p>
    </>
  );
}

// The "Google" tab of the reviews section.
export function GoogleReviews({ google }) {
  return (
    <div className="google-box">
      <div className="google-head">
        <strong>Reviews from Google</strong>
        <GoogleMapsLabel />
      </div>
      {google.cached_at && <p className="muted small">Saved copy from {savedAgo(google)}.</p>}
      {google.is_mock && (
        <p className="google-mock">Mock data for development. No real Google calls were made.</p>
      )}
      <ul className="google-reviews">
        {google.reviews.map((r, i) => (
          <li key={i}>
            <div className="google-review-head">
              <Avatar author={r.author} />
              <AuthorLink author={r.author} />
              <Stars value={r.rating} size={13} />
              {r.time && <span className="muted small">{r.time}</span>}
            </div>
            <p>{r.text}</p>
            {r.maps_url && (
              <a className="small" href={r.maps_url} target="_blank" rel="noreferrer">
                See this review on Google Maps
              </a>
            )}
          </li>
        ))}
      </ul>
      {google.maps_url && (
        <a className="google-all" href={google.maps_url} target="_blank" rel="noreferrer">
          Read all {google.rating_count ? google.rating_count.toLocaleString() : ""} reviews on
          Google Maps
        </a>
      )}
    </div>
  );
}

// Google's avatar images often refuse requests that send our page address,
// so we send none ("no-referrer"). If it still fails, show the first letter.
function Avatar({ author }) {
  const [broken, setBroken] = useState(false);
  if (!author.photo_url || broken) {
    return <span className="google-avatar fallback">{author.name[0]}</span>;
  }
  return (
    <img
      className="google-avatar"
      src={author.photo_url}
      alt=""
      referrerPolicy="no-referrer"
      onError={() => setBroken(true)}
    />
  );
}

function AuthorLink({ author }) {
  if (!author.url) return <span className="google-author">{author.name}</span>;
  return (
    <a className="google-author" href={author.url} target="_blank" rel="noreferrer">
      {author.name}
    </a>
  );
}
