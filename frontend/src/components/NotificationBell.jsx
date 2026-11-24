import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api, promotionWhen } from "../api.js";
import { BellIcon } from "./Icons.jsx";

// The bell in the header: events and deals at places the user saved or reviewed.
export default function NotificationBell() {
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(false);
  const boxRef = useRef(null);
  const location = useLocation();

  function load() {
    api
      .notifications()
      .then(setData)
      .catch(() => setData(null));
  }

  // Load again on every page change, and when another part of the page asks for it.
  useEffect(() => {
    load();
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    window.addEventListener("dinewise:notifications", load);
    const close = (event) => {
      if (boxRef.current && !boxRef.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener("click", close);
    return () => {
      window.removeEventListener("dinewise:notifications", load);
      document.removeEventListener("click", close);
    };
  }, []);

  async function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    // Opening the list marks everything as seen. The "new" dots stay until the next load.
    if (data?.unread) {
      setData((d) => ({ ...d, unread: 0 }));
      api.markNotificationsSeen().catch(() => {});
    }
  }

  const unread = data?.unread || 0;

  return (
    <div className="bell" ref={boxRef}>
      <button
        className="bell-button"
        onClick={toggle}
        aria-label={unread ? `Notifications, ${unread} new` : "Notifications"}
        aria-expanded={open}
      >
        <BellIcon />
        {unread > 0 && <span className="bell-count">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && (
        <div className="bell-panel">
          <div className="bell-head">Events &amp; deals at your places</div>
          {!data || data.items.length === 0 ? (
            <p className="bell-empty">
              Nothing yet. Save a restaurant, and its events and deals show up here.
            </p>
          ) : (
            <ul className="bell-list">
              {data.items.map((n) => (
                <li key={n.promotion.id} className={n.is_new ? "is-new" : ""}>
                  <Link to={`/restaurant/${n.promotion.restaurant_id}`} onClick={() => setOpen(false)}>
                    <span className="promo-kind">
                      {n.promotion.kind === "event" ? "Event" : "Deal"}
                    </span>
                    <strong>{n.promotion.title}</strong>
                    <span className="bell-place">{n.restaurant_name}</span>
                    <span className="bell-when">{promotionWhen(n.promotion)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <Link className="bell-all" to="/me#notifications" onClick={() => setOpen(false)}>
            See all in My account
          </Link>
        </div>
      )}
    </div>
  );
}
