import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatLocalDate, formatLocalTime, todayInNewYork } from "../api.js";
import { useAuth } from "../context/AuthContext.jsx";
import { CalendarIcon } from "./Icons.jsx";

// Times people can pick: 11:00 AM to 10:00 PM, every 15 minutes.
const TIMES = [];
for (let minutes = 11 * 60; minutes <= 22 * 60; minutes += 15) {
  const h = String(Math.floor(minutes / 60)).padStart(2, "0");
  const m = String(minutes % 60).padStart(2, "0");
  TIMES.push(`${h}:${m}`);
}
const PARTY_SIZES = Array.from({ length: 20 }, (_, i) => i + 1);

// "Reserve a table" box on the restaurant page.
export default function ReservationCard({ restaurantId }) {
  const { user } = useAuth();
  const [date, setDate] = useState(todayInNewYork(1));
  const [time, setTime] = useState("19:00");
  const [party, setParty] = useState(2);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(null);
  const [mine, setMine] = useState([]);

  // The user's upcoming requests at this restaurant, shown above the form.
  function loadMine() {
    if (!user) return;
    api
      .myReservations()
      .then((list) =>
        setMine(
          list.filter(
            (r) => r.restaurant.id === restaurantId && r.status === "requested" && !r.is_past,
          ),
        ),
      )
      .catch(() => setMine([]));
  }

  useEffect(() => {
    setMine([]);
    loadMine();
  }, [user, restaurantId]);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const made = await api.reserve(restaurantId, { date, time, party_size: party, note });
      setDone(made);
      setNote("");
      loadMine();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="reserve-card">
      <h2>
        <CalendarIcon /> Reserve a table
      </h2>
      {user && mine.length > 0 && !done && (
        <div className="reserve-mine">
          <strong>Your requests here</strong>
          <ul>
            {mine.map((r) => (
              <li key={r.id}>
                {formatLocalDate(r.date)} at {formatLocalTime(r.time)} · {r.party_size}{" "}
                {r.party_size === 1 ? "person" : "people"}
              </li>
            ))}
          </ul>
          <Link to="/me#reservations">Manage in My account</Link>
        </div>
      )}
      {!user ? (
        <Link className="btn btn-orange full" to="/login" state={{ from: `/restaurant/${restaurantId}` }}>
          Log in to reserve
        </Link>
      ) : done ? (
        <div className="reserve-done">
          <strong>Request saved</strong>
          <p>
            {formatLocalDate(done.date)} at {formatLocalTime(done.time)}, {done.party_size}{" "}
            {done.party_size === 1 ? "person" : "people"}.
          </p>
          <div className="row-gap left">
            <Link to="/me">See my reservations</Link>
            <button className="link-button" onClick={() => setDone(null)}>
              Make another
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit} className="reserve-form">
          <label>
            Date
            <input
              type="date"
              value={date}
              min={todayInNewYork()}
              max={todayInNewYork(60)}
              onChange={(e) => setDate(e.target.value)}
              required
            />
          </label>
          <label>
            Time
            <select value={time} onChange={(e) => setTime(e.target.value)}>
              {TIMES.map((t) => (
                <option key={t} value={t}>
                  {formatLocalTime(t)}
                </option>
              ))}
            </select>
          </label>
          <label>
            People
            <select value={party} onChange={(e) => setParty(Number(e.target.value))}>
              {PARTY_SIZES.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label className="reserve-note">
            Note (optional)
            <input
              type="text"
              value={note}
              maxLength={300}
              placeholder="Birthday, high chair, ..."
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          {error && <p className="error reserve-error">{error}</p>}
          <button className="btn btn-green full" disabled={busy}>
            {busy ? "Sending..." : "Request a table"}
          </button>
        </form>
      )}
      <p className="muted small">
        Class project: the restaurant does not get this request. Call them to book for real.
      </p>
    </div>
  );
}
