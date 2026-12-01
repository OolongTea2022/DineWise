import { useEffect, useRef, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { SparkleIcon } from "./Icons.jsx";
import { ForkMark } from "./Logo.jsx";
import NotificationBell from "./NotificationBell.jsx";

export default function Header() {
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const close = (event) => {
      if (menuRef.current && !menuRef.current.contains(event.target)) setMenuOpen(false);
    };
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, []);

  const initials = user
    ? user.display_name
        .split(" ")
        .map((w) => w[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    : "";

  return (
    <header className="site-header">
      <div className="header-inner">
        <Link to="/" className="header-logo" aria-label="DineWise home">
          <ForkMark size={34} />
        </Link>
        <nav className="header-nav">
          <NavLink to="/discover">discover</NavLink>
          <NavLink to="/collection">collection</NavLink>
          <NavLink to="/review">review</NavLink>
          <NavLink to="/ask" className="nav-ask">
            ask AI
          </NavLink>
        </nav>
        <div className="header-user" ref={menuRef}>
          {/* Phones hide the "ask AI" text link, so they get this round button instead. */}
          <NavLink to="/ask" className="header-ask" aria-label="Ask DineWise (AI)" title="Ask DineWise (AI)">
            <SparkleIcon width={18} height={18} />
          </NavLink>
          {user && <NotificationBell />}
          <button
            className={`avatar ${user ? "signed-in" : ""}`}
            onClick={() => (user ? setMenuOpen((o) => !o) : navigate("/login"))}
            aria-label={user ? "Account menu" : "Log in"}
            title={user ? user.display_name : "Log in"}
          >
            {initials}
          </button>
          {menuOpen && user && (
            <div className="user-menu">
              <div className="user-menu-name">{user.display_name}</div>
              <div className="user-menu-email">{user.email}</div>
              <Link to="/ask" onClick={() => setMenuOpen(false)}>
                Ask DineWise (AI)
              </Link>
              <Link to="/me" onClick={() => setMenuOpen(false)}>
                My account
              </Link>
              <Link to="/me#reservations" onClick={() => setMenuOpen(false)}>
                My reservations
              </Link>
              <Link to="/me#later" onClick={() => setMenuOpen(false)}>
                Maybe later
              </Link>
              <Link to="/me#deep-dives" onClick={() => setMenuOpen(false)}>
                My deep dives
              </Link>
              <Link to="/collection" onClick={() => setMenuOpen(false)}>
                My collection
              </Link>
              <button
                onClick={() => {
                  logout();
                  setMenuOpen(false);
                }}
              >
                Log out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
