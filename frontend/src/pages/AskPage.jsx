import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, askStream, photoUrl } from "../api.js";
import AskMap from "../components/AskMap.jsx";
import {
  BookmarkIcon,
  CloseIcon,
  CompareIcon,
  HeartIcon,
  SendIcon,
  SparkleIcon,
  WalkIcon,
} from "../components/Icons.jsx";
import Stars from "../components/Stars.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useCompare } from "../context/CompareContext.jsx";

// "Ask DineWise": write what you want in plain words, get real places on a map.
// Each question is one "turn". The answer arrives in steps (see backend ai_search.py):
//   stage -> filters (chips) -> candidates (dots on the map) -> result (cards + pins).

const ORIGIN = { latitude: 40.6942, longitude: -73.9866 }; // NYU Tandon
const LATER_KEY = "dinewise_ask_later";
const EXAMPLES = [
  "Cheap lunch within a 10 minute walk",
  "4 of us, one is vegetarian, under $20 each",
  "A quiet café to study, with Wi-Fi",
  "Good Thai food that is open now",
];
const STAGES = [
  ["understanding", "Understanding what you want"],
  ["searching", "Searching places near Tandon"],
  ["picking", "Picking the best ones"],
];

function loadLater() {
  try {
    return JSON.parse(localStorage.getItem(LATER_KEY)) || [];
  } catch {
    return [];
  }
}

function saveLater(list) {
  try {
    localStorage.setItem(LATER_KEY, JSON.stringify(list));
  } catch {
    // Private mode: the list just lasts until the page is closed.
  }
}

// Pins for the map from a turn's picks.
function pickPins(turn) {
  return (turn?.result?.picks || []).map((p) => ({
    id: p.restaurant.id,
    name: p.restaurant.name,
    latitude: p.restaurant.latitude,
    longitude: p.restaurant.longitude,
    walk: p.walk_minutes,
  }));
}

export default function AskPage() {
  const { user, checking } = useAuth();
  const [params, setParams] = useSearchParams();
  const [turns, setTurns] = useState([]);
  const [later, setLater] = useState(loadLater);
  const [input, setInput] = useState("");
  const [status, setStatus] = useState(null);
  const [activeId, setActiveId] = useState(null); // hovered card or pin
  const [focusId, setFocusId] = useState(null); // clicked: the map pans to it
  const [mapOpen, setMapOpen] = useState(false); // phone only
  const abortRef = useRef(null);
  const threadEnd = useRef(null);

  const busy = turns.some((t) => t.state === "streaming");
  const lastDone = [...turns].reverse().find((t) => t.state === "done");
  const current = turns[turns.length - 1];

  useEffect(() => {
    if (user) api.aiStatus().then(setStatus).catch(() => {});
  }, [user]);

  useEffect(() => saveLater(later), [later]);
  useEffect(() => () => abortRef.current?.abort(), []);

  const updateTurn = useCallback((key, change) => {
    setTurns((list) => list.map((t) => (t.key === key ? { ...t, ...change(t) } : t)));
  }, []);

  const run = useCallback(
    async (message, editedFilters = null, label = null) => {
      if (busy) return;
      const history = turns
        .filter((t) => t.state === "done")
        .slice(-3)
        .flatMap((t) => [
          { role: "user", text: t.message },
          { role: "assistant", text: t.result.intro || "" },
        ]);
      const body = {
        message,
        history,
        filters: lastDone?.filters || null,
        edited_filters: editedFilters,
        previous_ids: lastDone ? lastDone.result.picks.map((p) => p.restaurant.id) : [],
        later_ids: later.map((p) => p.id),
      };
      const key = Date.now();
      setTurns((list) => [
        ...list,
        { key, message: label || message, state: "streaming", stage: "understanding", candidates: [] },
      ]);
      setInput("");
      setActiveId(null);
      const controller = new AbortController();
      abortRef.current = controller;
      setTimeout(() => threadEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" }), 50);

      try {
        await askStream(
          body,
          (name, data) => {
            if (name === "stage") updateTurn(key, () => ({ stage: data.stage }));
            if (name === "filters") {
              updateTurn(key, () => ({
                filters: data.filters,
                chips: data.chips,
                understood: data.understood,
              }));
            }
            if (name === "candidates") updateTurn(key, () => ({ candidates: data.places, found: data.count }));
            if (name === "result") {
              updateTurn(key, () => ({ state: "done", result: data }));
              // Bring the new answer into view (its top, below the header and the phone map).
              setTimeout(
                () => document.getElementById(`ask-turn-${key}`)?.scrollIntoView({ behavior: "smooth", block: "start" }),
                80,
              );
              setLater((old) => {
                const known = Object.fromEntries(old.map((p) => [p.id, p]));
                return data.later.map((p) => known[p.id] || p);
              });
              setStatus((s) => (s ? { ...s, used_today: data.used_today } : s));
            }
            if (name === "error") updateTurn(key, () => ({ state: "error", error: data.message }));
          },
          controller.signal,
        );
        updateTurn(key, (t) =>
          t.state === "streaming" ? { state: "error", error: "The answer stopped early. Please try again." } : {},
        );
      } catch (error) {
        if (error.name !== "AbortError") updateTurn(key, () => ({ state: "error", error: error.message }));
      }
    },
    [busy, turns, lastDone, later, updateTurn],
  );

  // /ask?q=... (from the home page) starts right away. The short timer matters in development:
  // React mounts the page twice there, and the first mount's timer is cleared, so we ask once.
  useEffect(() => {
    const q = params.get("q");
    if (!q || !user) return undefined;
    const timer = setTimeout(() => {
      setParams({}, { replace: true });
      run(q);
    }, 0);
    return () => clearTimeout(timer);
  }, [params, user, run, setParams]);

  function submit(event) {
    event.preventDefault();
    const text = input.trim();
    if (text) run(text);
  }

  // Remove one chip: search again with that filter gone (no AI call for understanding).
  function removeChip(turn, chip) {
    const f = { ...turn.filters, cuisines: [...turn.filters.cuisines], features: [...turn.filters.features] };
    if (chip.key.startsWith("cuisine:")) f.cuisines = f.cuisines.filter((c) => `cuisine:${c}` !== chip.key);
    if (chip.key.startsWith("feature:")) f.features = f.features.filter((x) => `feature:${x}` !== chip.key);
    if (chip.key === "price") f.max_price = null;
    if (chip.key === "rating") f.min_rating = null;
    if (chip.key === "walk") f.max_walk_minutes = null;
    if (chip.key === "open") f.open_now = false;
    if (chip.key === "name") f.name = "";
    if (chip.key === "party") f.party_size = null;
    run("", f, `Without “${chip.label}”`);
  }

  function toggleLater(place) {
    setLater((old) =>
      old.some((p) => p.id === place.id)
        ? old.filter((p) => p.id !== place.id)
        : [...old, { id: place.id, name: place.name, latitude: place.latitude, longitude: place.longitude }],
    );
  }

  function select(id) {
    setActiveId(id);
    setFocusId(id);
    document.getElementById(`ask-card-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // The map shows the newest answer. While a new answer is coming, it shows its matches as dots.
  const mapTurn = current?.state === "done" ? current : current?.state === "error" ? lastDone : null;
  const mapPicks = useMemo(() => pickPins(mapTurn), [mapTurn]);
  const mapCandidates = current?.state === "streaming" ? current.candidates || [] : [];

  if (checking) return <div className="page loading-page">Loading...</div>;
  if (!user) {
    return (
      <div className="page narrow center-text ask-login">
        <SparkleIcon width={36} height={36} />
        <h1>Ask DineWise</h1>
        <p className="muted">
          Tell us what you feel like eating, in your own words. AI features need an account.
        </p>
        <Link className="btn btn-orange" to="/login" state={{ from: "/ask" }}>
          Log in to ask
        </Link>
      </div>
    );
  }

  return (
    <div className={`ask-page${mapOpen ? " map-open" : ""}`}>
      <div className="ask-thread">
        <div className="ask-head">
          <h1>
            <SparkleIcon /> Ask DineWise
          </h1>
          {status && (
            <span className="ask-status">
              {status.mode === "mock" && <span className="badge">mock AI</span>}
              {status.used_today}/{status.daily_limit} today
            </span>
          )}
        </div>

        {later.length > 0 && (
          <div className="ask-later">
            <span className="ask-later-title">
              <BookmarkIcon filled width={15} height={15} /> Maybe later
            </span>
            {later.map((p) => (
              <span key={p.id} className="ask-later-item">
                <Link to={`/restaurant/${p.id}`}>{p.name}</Link>
                <button onClick={() => toggleLater(p)} aria-label={`Remove ${p.name}`}>
                  <CloseIcon width={12} height={12} />
                </button>
              </span>
            ))}
          </div>
        )}

        {turns.length === 0 && (
          <div className="ask-empty">
            <p className="ask-empty-title">What are you in the mood for?</p>
            <p className="muted">
              Say it like you would to a friend: who is coming, budget, how far you want to walk, diet
              needs, or "open now". You can keep refining after the first answer.
            </p>
            <div className="ask-examples">
              {EXAMPLES.map((e) => (
                <button key={e} onClick={() => run(e)}>
                  {e}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn, index) => (
          <Turn
            key={turn.key}
            turn={turn}
            isLatest={index === turns.length - 1}
            isFirst={index === 0}
            busy={busy}
            activeId={activeId}
            later={later}
            onHover={setActiveId}
            onSelect={select}
            onRemoveChip={removeChip}
            onToggleLater={toggleLater}
            onRetry={() => run(turn.message)}
          />
        ))}
        <div ref={threadEnd} />

        <form className="ask-composer" onSubmit={submit}>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={turns.length ? "Refine: cheaper, closer, open now, no pizza..." : "What do you feel like?"}
            maxLength={500}
            disabled={busy}
          />
          <button className="ask-send" disabled={busy || !input.trim()} aria-label="Ask">
            <SendIcon />
          </button>
        </form>
      </div>

      <aside className="ask-map">
        <AskMap
          origin={ORIGIN}
          picks={mapPicks}
          candidates={mapCandidates}
          later={later}
          activeId={activeId}
          focusId={focusId}
          onSelect={select}
          onHover={setActiveId}
          size={mapOpen}
        />
        <button className="ask-map-toggle" onClick={() => setMapOpen((o) => !o)}>
          {mapOpen ? "Smaller map" : "Bigger map"}
        </button>
      </aside>
    </div>
  );
}

function Turn({
  turn,
  isLatest,
  isFirst,
  busy,
  activeId,
  later,
  onHover,
  onSelect,
  onRemoveChip,
  onToggleLater,
  onRetry,
}) {
  const [open, setOpen] = useState(false);
  const result = turn.result;
  const collapsed = !isLatest && !open && turn.state === "done";

  return (
    <section id={`ask-turn-${turn.key}`} className={`ask-turn${isLatest ? " latest" : ""}`}>
      <div className="ask-user">{turn.message}</div>
      <div className="ask-answer">
        {turn.state === "streaming" && <Stages stage={turn.stage} found={turn.found} />}

        {turn.chips && (
          <div className="ask-understood">
            {turn.understood && <p>{turn.understood}</p>}
            <div className="ask-chips">
              {turn.chips.map((chip, i) => (
                <span key={chip.key} className="ask-chip" style={{ animationDelay: `${i * 60}ms` }}>
                  {chip.label}
                  {isLatest && !busy && turn.state === "done" && (
                    <button onClick={() => onRemoveChip(turn, chip)} aria-label={`Remove ${chip.label}`}>
                      <CloseIcon width={11} height={11} />
                    </button>
                  )}
                </span>
              ))}
            </div>
          </div>
        )}

        {turn.state === "error" && (
          <div className="ask-error">
            {turn.error}{" "}
            {isLatest && (
              <button className="link-button" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        )}

        {result && collapsed && (
          <button className="ask-collapsed" onClick={() => setOpen(true)}>
            {result.picks.length} places: {result.picks.map((p) => p.restaurant.name).join(", ")}
            <span> · show</span>
          </button>
        )}

        {result && !collapsed && (
          <>
            {result.fallback && (
              <p className="ask-note">The AI is not available right now, so these come from simple rules.</p>
            )}
            <Typewriter text={result.intro} animate={isLatest} className="ask-intro" />
            {result.notice && <p className="ask-note">{result.notice}</p>}
            <div className="ask-cards">
              {result.picks.map((pick, i) => (
                <PickCard
                  key={pick.restaurant.id}
                  pick={pick}
                  number={i + 1}
                  delay={i * 120}
                  showNew={!isFirst}
                  active={activeId === pick.restaurant.id}
                  isLater={later.some((p) => p.id === pick.restaurant.id)}
                  onHover={onHover}
                  onSelect={onSelect}
                  onToggleLater={onToggleLater}
                />
              ))}
            </div>
            {result.picks.length >= 2 && <CompareStrip a={result.picks[0]} b={result.picks[1]} />}
            {result.tip && (
              <p className="ask-tip">
                <SparkleIcon width={15} height={15} /> {result.tip}
              </p>
            )}
            {result.dropped.length > 0 && (
              <details className="ask-dropped">
                <summary>Not this time ({result.dropped.length})</summary>
                <ul>
                  {result.dropped.map((p) => (
                    <li key={p.id}>
                      <Link to={`/restaurant/${p.id}`}>{p.name}</Link>
                      {!later.some((x) => x.id === p.id) && (
                        <button className="link-button small" onClick={() => onToggleLater(p)}>
                          Keep for later
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {!isLatest && (
              <button className="link-button small" onClick={() => setOpen(false)}>
                Hide
              </button>
            )}
          </>
        )}
      </div>
    </section>
  );
}

function Stages({ stage, found }) {
  const index = STAGES.findIndex(([key]) => key === stage);
  return (
    <ol className="ask-stages">
      {STAGES.map(([key, label], i) => (
        <li key={key} className={i < index ? "done" : i === index ? "now" : ""}>
          <span className="ask-stage-dot" />
          {label}
          {key === "searching" && i < index && found !== undefined && <em> · {found} matches</em>}
        </li>
      ))}
    </ol>
  );
}

// Shows the text letter by letter, once.
function Typewriter({ text, animate, className }) {
  const [shown, setShown] = useState(animate ? 0 : text.length);
  useEffect(() => {
    if (!animate) return undefined;
    setShown(0);
    const step = Math.max(1, Math.round(text.length / 60));
    const timer = setInterval(() => {
      setShown((n) => {
        if (n >= text.length) {
          clearInterval(timer);
          return n;
        }
        return n + step;
      });
    }, 18);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);
  return <p className={className}>{text.slice(0, shown)}</p>;
}

function PickCard({ pick, number, delay, showNew, active, isLater, onHover, onSelect, onToggleLater }) {
  const { restaurant: r } = pick;
  const compare = useCompare();
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const photo = pick.photo_url || photoUrl(r.photo, pick.is_top ? 900 : 500);

  async function toggleSave() {
    setSaving(true);
    try {
      if (saved) await api.unsave(r.id);
      else await api.save(r.id);
      setSaved(!saved);
    } catch {
      // keep the old state
    } finally {
      setSaving(false);
    }
  }

  return (
    <article
      id={`ask-card-${r.id}`}
      className={`ask-card${pick.is_top ? " top" : ""}${active ? " active" : ""}`}
      style={{ animationDelay: `${delay}ms` }}
      onMouseEnter={() => onHover(r.id)}
      onMouseLeave={() => onHover(null)}
    >
      <button className="ask-card-photo" onClick={() => onSelect(r.id)} aria-label={`Show ${r.name} on the map`}>
        {photo ? <img src={photo} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <div className="photo-fallback" />}
        <span className="ask-num">{number}</span>
        {pick.is_top && <span className="ask-top">Top pick</span>}
        {showNew && pick.is_new && <span className="ask-new">New</span>}
        {pick.photo_url && <span className="ask-photo-credit">Google Maps photo</span>}
      </button>
      <div className="ask-card-body">
        <div className="ask-card-title">
          <Link to={`/restaurant/${r.id}`}>{r.name}</Link>
        </div>
        <div className="ask-card-meta">
          <Stars value={r.rating} size={13} showNumber />
          {r.price && <span>{r.price}</span>}
          <span className="ask-walk">
            <WalkIcon width={14} height={14} /> {pick.walk_minutes} min
          </span>
          {pick.open_now === true && <span className="ask-open">Open now</span>}
          {pick.open_now === false && <span className="ask-closed">Closed now</span>}
          {pick.deal && <span className="ask-deal">{pick.deal}</span>}
        </div>
        <p className="ask-reason">{pick.reason}</p>
        {pick.quote && (
          <blockquote className="ask-quote">
            “{pick.quote.text}”<cite>— {pick.quote.author}</cite>
          </blockquote>
        )}
        <div className="ask-actions">
          <button onClick={toggleSave} disabled={saving} className={saved ? "on" : ""}>
            <HeartIcon filled={saved} width={15} height={15} /> {saved ? "Saved" : "Save"}
          </button>
          <button onClick={() => onToggleLater(r)} className={isLater ? "on" : ""}>
            <BookmarkIcon filled={isLater} width={15} height={15} /> {isLater ? "On later list" : "Maybe later"}
          </button>
          <button onClick={() => compare.toggle(r)} className={compare.isPicked(r.id) ? "on" : ""}>
            <CompareIcon width={15} height={15} /> Compare
          </button>
        </div>
      </div>
    </article>
  );
}

// The first two picks side by side.
function CompareStrip({ a, b }) {
  const rows = [
    ["Rating", (p) => (p.restaurant.rating ? `${p.restaurant.rating}★` : "–")],
    ["Price", (p) => p.restaurant.price || "–"],
    ["Walk", (p) => `${p.walk_minutes} min`],
    ["Now", (p) => (p.open_now === true ? "Open" : p.open_now === false ? "Closed" : "?")],
  ];
  return (
    <div className="ask-compare">
      <div className="ask-compare-head">
        <span>Top two</span>
        <Link to={`/compare?left=${a.restaurant.id}&right=${b.restaurant.id}`}>Full compare →</Link>
      </div>
      <table>
        <thead>
          <tr>
            <th />
            <th>{a.restaurant.name}</th>
            <th>{b.restaurant.name}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label}>
              <td>{label}</td>
              <td>{value(a)}</td>
              <td>{value(b)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
