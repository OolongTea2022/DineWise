import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ForkMark } from "../components/Logo.jsx";
import { useAuth } from "../context/AuthContext.jsx";

const DEMO = { email: "demo@dinewise.app", password: "dinewise123" };

export default function LoginPage() {
  const { login, register, user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const goBackTo = location.state?.from || "/";

  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) {
    return (
      <div className="page narrow center-text">
        <h1>Hi, {user.display_name}</h1>
        <p className="muted">You are logged in as {user.email}.</p>
        <div className="row-gap">
          <button className="btn btn-orange" onClick={() => navigate("/")}>
            Find restaurants
          </button>
          <button className="btn btn-outline" onClick={logout}>
            Log out
          </button>
        </div>
      </div>
    );
  }

  async function submit(event, values = { email, password }) {
    event?.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "register" && !values.demo) await register(values.email, values.password, name);
      else await login(values.email, values.password);
      navigate(goBackTo, { replace: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page auth-page">
      <div className="auth-card">
        <ForkMark size={56} />
        <h1>{mode === "login" ? "Welcome back" : "Create an account"}</h1>
        <div className="tabs">
          <button className={mode === "login" ? "on" : ""} onClick={() => setMode("login")}>
            Log in
          </button>
          <button className={mode === "register" ? "on" : ""} onClick={() => setMode("register")}>
            Sign up
          </button>
        </div>
        <form onSubmit={submit} className="auth-form">
          {mode === "register" && (
            <label>
              Name
              <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} />
            </label>
          )}
          <label>
            Email
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={6}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
            />
          </label>
          {error && <p className="error">{error}</p>}
          <button className="btn btn-orange full" disabled={busy}>
            {busy ? "Please wait..." : mode === "login" ? "Log in" : "Sign up"}
          </button>
        </form>
        <div className="demo-login">
          <span className="muted">For the class demo:</span>
          <button
            className="link-button"
            disabled={busy}
            onClick={() => submit(null, { ...DEMO, demo: true })}
          >
            Use the demo account
          </button>
        </div>
      </div>
    </div>
  );
}
