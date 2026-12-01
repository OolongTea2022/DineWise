import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  api,
  formatLocalDate,
  formatLocalTime,
  photoUrl,
  priceText,
  promotionWhen,
  timeAgo,
} from "../api.js";
import ConfirmButton from "../components/ConfirmButton.jsx";
import DeepDive from "../components/DeepDive.jsx";
import Stars from "../components/Stars.jsx";
import { useAuth } from "../context/AuthContext.jsx";

// "My account": reservations, reviews, "Maybe later" places, deep dive reports, and events/deals.
export default function AccountPage() {
  const { user, checking } = useAuth();
  const location = useLocation();
  const [reservations, setReservations] = useState(null);
  const [reviews, setReviews] = useState(null);
  const [notifications, setNotifications] = useState(null);
  const [dives, setDives] = useState(null); // "My deep dives"
  const [later, setLater] = useState(null); // "Maybe later" places from Ask DineWise
  const [openDive, setOpenDive] = useState(null); // the report shown in the panel
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) return;
    Promise.all([api.myReservations(), api.myReviews(), api.notifications()])
      .then(([r, v, n]) => {
        setReservations(r);
        setReviews(v);
        setNotifications(n);
      })
      .catch((e) => setError(e.message));
    api
      .myDeepDives()
      .then(setDives)
      .catch(() => setDives([]));
    api
      .laterPlaces()
      .then(setLater)
      .catch(() => setLater([]));
  }, [user]);

  // Jump to a section when the address has #notifications, #reservations or #reviews.
  useEffect(() => {
    if (!location.hash || reservations === null) return;
    document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }, [location.hash, reservations]);

  if (checking) return <div className="page loading-page">Loading...</div>;
  if (!user) {
    return (
      <div className="page narrow center-text">
        <h1>My account</h1>
        <p className="muted">See your reservations and reviews in one place.</p>
        <Link className="btn btn-orange" to="/login" state={{ from: "/me" }}>
          Log in
        </Link>
      </div>
    );
  }

  const upcomingCount = (reservations || []).filter(
    (r) => r.status === "requested" && !r.is_past,
  ).length;

  async function cancel(id) {
    try {
      const updated = await api.cancelReservation(id);
      setReservations((list) => list.map((r) => (r.id === id ? updated : r)));
    } catch (e) {
      setError(e.message);
    }
  }

  async function removeReview(restaurantId) {
    try {
      await api.deleteReview(restaurantId);
      setReviews((list) => list.filter((r) => r.restaurant_id !== restaurantId));
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="page account">
      <div className="page-head">
        <h1>My account</h1>
        <p className="muted">
          {user.display_name} · {user.email}
        </p>
      </div>
      {error && <p className="error">{error}</p>}

      <section className="account-section" id="reservations">
        <h2>
          Reservations
          {upcomingCount > 0 && <span className="count-pill">{upcomingCount} upcoming</span>}
        </h2>
        <p className="muted small">
          Requests stay in DineWise (class project): the restaurant does not get them.
        </p>
        {reservations === null ? (
          <p className="muted">Loading...</p>
        ) : reservations.length === 0 ? (
          <p className="empty">
            No reservations yet. Open a restaurant and use "Reserve a table".
          </p>
        ) : (
          <ul className="account-list">
            {reservations.map((r) => (
              <li key={r.id} className={r.status === "cancelled" || r.is_past ? "faded" : ""}>
                <div className="account-row-main">
                  <Link to={`/restaurant/${r.restaurant.id}`} className="account-place">
                    {r.restaurant.name}
                  </Link>
                  <div>
                    {formatLocalDate(r.date)} at {formatLocalTime(r.time)} · {r.party_size}{" "}
                    {r.party_size === 1 ? "person" : "people"}
                  </div>
                  {r.note && <div className="muted small">"{r.note}"</div>}
                </div>
                <div className="account-row-side">
                  <span className={`status status-${statusOf(r)}`}>{STATUS_LABELS[statusOf(r)]}</span>
                  {statusOf(r) === "upcoming" && (
                    <ConfirmButton label="Cancel" confirmLabel="Yes, cancel" onConfirm={() => cancel(r.id)} />
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="account-section" id="reviews">
        <h2>Your reviews</h2>
        {reviews === null ? (
          <p className="muted">Loading...</p>
        ) : reviews.length === 0 ? (
          <p className="empty">You have not written a review yet.</p>
        ) : (
          <ul className="account-list">
            {reviews.map((r) => (
              <li key={r.id}>
                <div className="account-row-main">
                  <Link to={`/restaurant/${r.restaurant_id}`} className="account-place">
                    {r.restaurant_name}
                  </Link>
                  <div className="review-meta">
                    <Stars value={r.rating} size={14} />
                    {r.price_per_person && (
                      <span className="review-price">${r.price_per_person} per person</span>
                    )}
                    <span className="muted small">
                      {new Date(r.created_at).toLocaleDateString()}
                    </span>
                  </div>
                  <p className="account-review-text">{r.text}</p>
                </div>
                <div className="account-row-side">
                  <Link className="small" to={`/restaurant/${r.restaurant_id}#write-review`}>
                    Edit
                  </Link>
                  <ConfirmButton
                    label="Delete"
                    confirmLabel="Yes, delete"
                    onConfirm={() => removeReview(r.restaurant_id)}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="account-section" id="later">
        <h2>Maybe later</h2>
        <p className="muted small">
          Places you marked &quot;Maybe later&quot; in Ask DineWise. Open the search to change the
          list.
        </p>
        {later === null ? (
          <p className="muted">Loading...</p>
        ) : later.length === 0 ? (
          <p className="empty">
            Nothing here yet. In <Link to="/ask">Ask DineWise</Link>, press &quot;Maybe later&quot;
            on a place you want to keep in mind.
          </p>
        ) : (
          <ul className="dive-list">
            {later.map(
              ({ restaurant: r, photo_url, conversation_id, conversation_title, updated_at }) => (
                <li key={r.id} className="dive-list-item later-item">
                  <Link to={`/restaurant/${r.id}`} className="dive-list-photo">
                    {(photo_url || r.photo) && (
                      <img src={photoUrl(photo_url || r.photo, 200)} alt="" loading="lazy" />
                    )}
                  </Link>
                  <span className="dive-list-main">
                    <Link to={`/restaurant/${r.id}`} className="dive-list-name later-name">
                      {r.name}
                    </Link>
                    <span className="dive-list-meta">
                      {r.categories.join(" · ")}
                      {r.price ? ` · ${priceText(r)}` : ""}
                    </span>
                    <span className="dive-list-meta">
                      From your search{" "}
                      <Link to={`/ask?c=${conversation_id}`} className="later-search">
                        &ldquo;{conversation_title}&rdquo;
                      </Link>{" "}
                      · {timeAgo(updated_at)}
                    </span>
                  </span>
                </li>
              ),
            )}
          </ul>
        )}
      </section>

      <section className="account-section" id="deep-dives">
        <h2>My deep dives</h2>
        <p className="muted small">
          Web research reports you opened. Opening one again is free. Reports older than 7 days may be
          out of date; you can search again from the report.
        </p>
        {dives === null ? (
          <p className="muted">Loading...</p>
        ) : dives.length === 0 ? (
          <p className="empty">
            No deep dives yet. Try &quot;Deep dive&quot; on a restaurant page or in{" "}
            <Link to="/ask">Ask DineWise</Link>.
          </p>
        ) : (
          <ul className="dive-list">
            {dives.map((d) => (
              <li key={d.restaurant_id}>
                <button
                  className="dive-list-item"
                  onClick={() =>
                    setOpenDive({ id: d.restaurant_id, name: d.name, meta: d.categories[0] })
                  }
                >
                  <span className="dive-list-photo">
                    {d.photo_url && <img src={photoUrl(d.photo_url, 200)} alt="" loading="lazy" />}
                  </span>
                  <span className="dive-list-main">
                    <span className="dive-list-name">{d.name}</span>
                    <span className="dive-list-meta">
                      {d.is_mock ? "Demo report" : "Researched"} {timeAgo(d.created_at)}
                      {d.stale && <span className="dive-list-stale"> · may be out of date</span>}
                    </span>
                    {(d.red_flags.length > 0 || d.must_try.length > 0) && (
                      <span className="dive-list-tags">
                        {d.red_flags.map((f) => (
                          <span key={f} className="dive-flag small">
                            ⚠ {f}
                          </span>
                        ))}
                        {d.must_try.slice(0, 2).map((t) => (
                          <span key={t} className="dive-tag dish">
                            {t}
                          </span>
                        ))}
                      </span>
                    )}
                    <span className="dive-list-summary">{d.summary}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {openDive && <DeepDive places={[openDive]} onClose={() => setOpenDive(null)} />}
      </section>

      <section className="account-section" id="notifications">
        <h2>Events &amp; deals at your places</h2>
        <p className="muted small">
          From restaurants you saved or reviewed. These are samples for this class project.
        </p>
        {notifications === null ? (
          <p className="muted">Loading...</p>
        ) : notifications.items.length === 0 ? (
          <p className="empty">Nothing yet. Save a restaurant to follow its events and deals.</p>
        ) : (
          <ul className="account-list">
            {notifications.items.map((n) => (
              <li key={n.promotion.id}>
                <div className="account-row-main">
                  <Link to={`/restaurant/${n.promotion.restaurant_id}`} className="account-place">
                    {n.restaurant_name}
                  </Link>
                  <div>
                    <span className="promo-kind">
                      {n.promotion.kind === "event" ? "Event" : "Deal"}
                    </span>{" "}
                    <strong>{n.promotion.title}</strong>
                  </div>
                  <div className="muted small">{promotionWhen(n.promotion)}</div>
                </div>
                <div className="account-row-side muted small">
                  {n.reason === "saved" ? "You saved it" : "You reviewed it"}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

const STATUS_LABELS = { upcoming: "Requested", past: "Past", cancelled: "Cancelled" };

function statusOf(reservation) {
  if (reservation.status === "cancelled") return "cancelled";
  return reservation.is_past ? "past" : "upcoming";
}
