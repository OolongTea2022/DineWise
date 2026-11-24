import { useEffect, useState } from "react";
import { api } from "../api.js";
import Stars from "./Stars.jsx";

// Live data from Google (rating, hours, reviews, one photo). It is never stored.
// Google's rules: show "Google Maps" near the data, credit every review and photo
// author, and link each review to Google Maps.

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

export default function GooglePanel({ restaurantId }) {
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

  if (!google || google.status === "off" || google.status === "no_match") return null;

  if (google.status !== "ok") {
    return (
      <section className="google-panel">
        <GoogleHeader />
        <p className="muted small">Google info is not available right now.</p>
      </section>
    );
  }

  return (
    <section className="google-panel">
      <GoogleHeader />
      {google.is_mock && (
        <p className="google-mock">Mock data for development. No real Google calls were made.</p>
      )}

      {google.photo && (
        <figure className="google-photo">
          <img src={google.photo.url} alt="" loading="lazy" referrerPolicy="no-referrer" />
          {google.photo.authors.length > 0 && (
            <figcaption>
              Photo:{" "}
              {google.photo.authors.map((a, i) => (
                <span key={i}>
                  {i > 0 && ", "}
                  <AuthorLink author={a} />
                </span>
              ))}
            </figcaption>
          )}
        </figure>
      )}

      <div className="google-summary">
        <Stars value={google.rating} size={17} showNumber count={google.rating_count} />
        {google.price && <span className="dot-sep">{google.price}</span>}
        {google.maps_url && (
          <a className="dot-sep" href={google.maps_url} target="_blank" rel="noreferrer">
            Open in Google Maps
          </a>
        )}
      </div>

      {google.hours.length > 0 && (
        <details className="google-hours">
          <summary>Opening hours</summary>
          <ul>
            {google.hours.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </details>
      )}

      {google.reviews.length > 0 && (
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
      )}
    </section>
  );
}

function GoogleHeader() {
  return (
    <div className="google-head">
      <h2>From Google</h2>
      <span className="google-attrib" translate="no">
        Google Maps
      </span>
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
