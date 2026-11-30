import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, askStream, directionsUrl, photoUrl, priceText } from "../api.js";
import AskHistory from "../components/AskHistory.jsx";
import AskMap from "../components/AskMap.jsx";
import DeepDive, { diveLabel, useSavedDives } from "../components/DeepDive.jsx";
import {
  BookmarkIcon,
  CloseIcon,
  CompareIcon,
  ExternalIcon,
  HeartIcon,
  HistoryIcon,
  PinIcon,
  PlusIcon,
  SendIcon,
  SparkleIcon,
  WalkIcon,
} from "../components/Icons.jsx";
import StartPicker, { TANDON } from "../components/StartPicker.jsx";
import Stars from "../components/Stars.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useCompare } from "../context/CompareContext.jsx";

// "Ask DineWise": write what you want in plain words, get real places on a map.
// Each question is one "turn". The answer arrives in steps (see backend ai_search.py):
//   stage -> filters (chips) -> candidates (dots on the map) -> result (cards + routes).
// Every answer is saved in a conversation on the server, so the user can leave and come
// back (?c=<id> in the address, and the last one is opened again automatically).

const LAST_KEY = "dinewise_ask_conversation";
const EXAMPLES = [
  "Cheap lunch within a 10 minute walk",
  "4 of us, one is vegetarian, under $20 each",
  "A quiet café to study, with Wi-Fi",
  "Good Thai food that is open now",
];
const STAGES = [
  ["understanding", "Understanding what you want"],
  ["searching", "Finding places and walking routes"],
  ["picking", "Picking the best ones"],
];

function readLast() {
  try {
    return localStorage.getItem(LAST_KEY);
  } catch {
    return null;
  }
}

function writeLast(id) {
  try {
    if (id) localStorage.setItem(LAST_KEY, String(id));
    else localStorage.removeItem(LAST_KEY);
  } catch {
    // Private mode: we just do not reopen it next time.
  }
}

function samePoint(a, b) {
  return a && b && Math.abs(a.latitude - b.latitude) < 0.0005 && Math.abs(a.longitude - b.longitude) < 0.0005;
}

// Pins (and routes) for the map from a turn's picks.
function pickPins(turn) {
  const from = turn?.result?.origin || null;
  return (turn?.result?.picks || []).map((p) => ({
    id: p.restaurant.id,
    name: p.restaurant.name,
    latitude: p.restaurant.latitude,
    longitude: p.restaurant.longitude,
    walk: p.walk_minutes,
    route: p.route,
    from,
  }));
}

// A saved turn from the server, in the shape the page uses.
function fromSaved(turn, index) {
  return {
    key: `saved-${index}-${turn.asked_at}`,
    message: turn.message || turn.understood || "Search",
    state: "done",
    filters: turn.filters,
    chips: turn.chips,
    understood: turn.understood,
    result: turn.result,
    candidates: [],
    restored: true, // no typing animation for old answers
  };
}

export default function AskPage() {
  const { user, checking } = useAuth();
  const [params, setParams] = useSearchParams();
  const [turns, setTurns] = useState([]);
  const [later, setLater] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [origin, setOrigin] = useState(TANDON);
  const [picking, setPicking] = useState(false); // "pick a point on the map" mode
  const [historyOpen, setHistoryOpen] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [dive, setDive] = useState(null); // places for the deep dive panel
  const [diveRefresh, setDiveRefresh] = useState(0); // ask again which reports are ready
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
    if (user)
      api
        .aiStatus()
        .then(setStatus)
        .catch(() => {});
  }, [user]);

  useEffect(() => () => abortRef.current?.abort(), []);

  // Show a saved conversation (from ?c=, the history list, or the last one used).
  const openConversation = useCallback(
    async (id, { quiet = false } = {}) => {
      abortRef.current?.abort();
      setRestoring(true);
      try {
        const saved = await api.conversation(id);
        setTurns(saved.turns.map(fromSaved));
        setLater(saved.later);
        setOrigin(saved.origin || TANDON);
        setConversationId(saved.id);
        writeLast(saved.id);
        setParams({ c: String(saved.id) }, { replace: true });
        setHistoryOpen(false);
        setTimeout(() => threadEnd.current?.scrollIntoView({ block: "end" }), 60);
      } catch {
        writeLast(null);
        if (!quiet) setParams({}, { replace: true });
      } finally {
        setRestoring(false);
      }
    },
    [setParams],
  );

  function newConversation() {
    abortRef.current?.abort();
    setTurns([]);
    setLater([]);
    setConversationId(null);
    setOrigin(TANDON);
    setPicking(false);
    setHistoryOpen(false);
    writeLast(null);
    setParams({}, { replace: true });
  }

  // On first load: open ?c=<id>, or the last conversation (unless ?q= starts a new one).
  const restoredRef = useRef(false);
  useEffect(() => {
    if (!user || restoredRef.current) return;
    restoredRef.current = true;
    if (params.get("q")) return;
    const id = params.get("c") || readLast();
    if (id) openConversation(id, { quiet: true });
  }, [user, params, openConversation]);

  // Keep the server's copy of the "Maybe later" list and start point up to date.
  function saveToConversation(change) {
    if (conversationId) api.updateConversation(conversationId, change).catch(() => {});
  }
  const updateTurn = useCallback((key, change) => {
    setTurns((list) => list.map((t) => (t.key === key ? { ...t, ...change(t) } : t)));
  }, []);

  const run = useCallback(
    async (message, editedFilters = null, label = null, startFrom = null) => {
      if (busy) return;
      const history = turns
        .filter((t) => t.state === "done")
        .slice(-3)
        .flatMap((t) => [
          { role: "user", text: t.message },
          { role: "assistant", text: t.result.intro || "" },
        ]);
      const from = startFrom || origin;
      const body = {
        message,
        history,
        filters: lastDone?.filters || null,
        edited_filters: editedFilters,
        previous_ids: lastDone ? lastDone.result.picks.map((p) => p.restaurant.id) : [],
        later_ids: later.map((p) => p.id),
        lat: from.latitude,
        lon: from.longitude,
        origin_label: from.label,
        conversation_id: conversationId,
        label: label || "",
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
            if (name === "candidates")
              updateTurn(key, () => ({ candidates: data.places, found: data.count }));
            if (name === "result") {
              updateTurn(key, () => ({ state: "done", result: data }));
              // Bring the new answer into view (its top, below the header and the phone map).
              setTimeout(
                () =>
                  document
                    .getElementById(`ask-turn-${key}`)
                    ?.scrollIntoView({ behavior: "smooth", block: "start" }),
                80,
              );
              setLater((old) => {
                const known = Object.fromEntries(old.map((p) => [p.id, p]));
                return data.later.map((p) => known[p.id] || p);
              });
              setStatus((s) => (s ? { ...s, used_today: data.used_today } : s));
              if (data.origin) setOrigin(data.origin);
              if (data.conversation_id) {
                setConversationId(data.conversation_id);
                writeLast(data.conversation_id);
                setParams({ c: String(data.conversation_id) }, { replace: true });
              }
            }
            if (name === "error") updateTurn(key, () => ({ state: "error", error: data.message }));
          },
          controller.signal,
        );
        updateTurn(key, (t) =>
          t.state === "streaming"
            ? { state: "error", error: "The answer stopped early. Please try again." }
            : {},
        );
      } catch (error) {
        if (error.name !== "AbortError") updateTurn(key, () => ({ state: "error", error: error.message }));
      }
    },
    [busy, turns, lastDone, later, updateTurn, origin, conversationId, setParams],
  );

  // /ask?q=... (from the home page) starts right away. The short timer matters in development:
  // React mounts the page twice there, and the first mount's timer is cleared, so we ask once.
  useEffect(() => {
    const q = params.get("q");
    if (!q || !user) return undefined;
    const timer = setTimeout(() => {
      setParams({}, { replace: true });
      // A question from the home page starts a new conversation.
      setTurns([]);
      setLater([]);
      setConversationId(null);
      writeLast(null);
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
    const next = later.some((p) => p.id === place.id)
      ? later.filter((p) => p.id !== place.id)
      : [...later, { id: place.id, name: place.name, latitude: place.latitude, longitude: place.longitude }];
    setLater(next);
    saveToConversation({ later_ids: next.map((p) => p.id) });
  }

  function changeOrigin(place) {
    setOrigin(place);
    setPicking(false);
    saveToConversation({ origin: place });
  }

  function startPicking() {
    setPicking(true);
    setMapOpen(true); // phone: a bigger map is easier to tap
  }

  // "Search again from here": walk from this place instead (same filters, no AI call to understand).
  function searchFrom(pick) {
    const r = pick.restaurant;
    const place = { latitude: r.latitude, longitude: r.longitude, label: r.name.slice(0, 80) };
    setOrigin(place);
    if (lastDone) run("", lastDone.filters, `From ${r.name}: same search`, place);
  }

  function openDive(picks) {
    setDive(
      picks.map((p) => ({
        id: p.restaurant.id,
        name: p.restaurant.name,
        meta: [p.restaurant.categories?.[0], p.restaurant.price].filter(Boolean).join(" · "),
      })),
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
  // Which picks already have a deep dive report (the button then says "Report ready").
  const diveIds = [...new Set(turns.flatMap((t) => (t.result?.picks || []).map((p) => p.restaurant.id)))];
  const savedDives = useSavedDives(diveIds, diveRefresh);
  // The start point moved since the last answer: offer to search again from there.
  const originChanged = lastDone?.result?.origin && !samePoint(lastDone.result.origin, origin) && !busy;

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
          <div className="ask-head-actions">
            <button onClick={() => setHistoryOpen((o) => !o)} aria-expanded={historyOpen}>
              <HistoryIcon width={16} height={16} /> History
            </button>
            {turns.length > 0 && (
              <button onClick={newConversation} disabled={busy}>
                <PlusIcon width={16} height={16} /> New
              </button>
            )}
          </div>
          {historyOpen && (
            <AskHistory
              currentId={conversationId}
              onOpen={(id) => openConversation(id)}
              onNew={newConversation}
              onClose={() => setHistoryOpen(false)}
              onDeleted={(id) => id === conversationId && newConversation()}
            />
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

        {restoring && turns.length === 0 && <p className="muted">Opening your last search...</p>}

        {turns.length === 0 && !restoring && (
          <div className="ask-empty">
            <p className="ask-empty-title">What are you in the mood for?</p>
            <p className="muted">
              Say it like you would to a friend: who is coming, budget, how far you want to walk, diet needs,
              or "open now". You can keep refining after the first answer.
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
            onDive={openDive}
            onSearchFrom={searchFrom}
            savedDives={savedDives}
          />
        ))}
        <div ref={threadEnd} />

        <div className="ask-dock">
          {originChanged && (
            <div className="ask-origin-changed">
              <PinIcon width={15} height={15} />
              <span>
                Start point is now <strong>{origin.label}</strong>.
              </span>
              <button
                className="btn btn-small btn-orange"
                onClick={() => run("", lastDone.filters, `From ${origin.label}: same search`)}
              >
                Update walking times
              </button>
            </div>
          )}

          <div className="ask-composer-bar">
            <StartPicker
              origin={origin}
              onChange={changeOrigin}
              picking={picking}
              onStartPicking={startPicking}
            />
            {picking && (
              <button className="link-button small" onClick={() => setPicking(false)}>
                Cancel
              </button>
            )}
          </div>
          <form className="ask-composer" onSubmit={submit}>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                turns.length ? "Refine: cheaper, closer, open now, no pizza..." : "What do you feel like?"
              }
              maxLength={500}
              disabled={busy}
            />
            <button className="ask-send" disabled={busy || !input.trim()} aria-label="Ask">
              <SendIcon />
            </button>
          </form>
        </div>
      </div>

      <aside className="ask-map">
        {picking && <div className="ask-map-hint">Tap the map where you start walking</div>}
        <AskMap
          origin={origin}
          picking={picking}
          onPickOrigin={(lat, lon) => changeOrigin({ latitude: lat, longitude: lon, label: "Pinned point" })}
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

      {dive && (
        <DeepDive
          places={dive}
          onClose={() => {
            setDive(null);
            setDiveRefresh((n) => n + 1);
          }}
        />
      )}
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
  onDive,
  onSearchFrom,
  savedDives,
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
            <Typewriter text={result.intro} animate={isLatest && !turn.restored} className="ask-intro" />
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
                  onDive={() => onDive([pick])}
                  diveText={diveLabel([pick.restaurant.id], savedDives)}
                  onSearchFrom={isLatest && !busy ? () => onSearchFrom(pick) : null}
                  origin={result.origin}
                />
              ))}
            </div>
            {result.picks.length >= 2 && (
              <CompareStrip
                a={result.picks[0]}
                b={result.picks[1]}
                onDive={() => onDive(result.picks.slice(0, 2))}
                diveText={diveLabel(
                  result.picks.slice(0, 2).map((p) => p.restaurant.id),
                  savedDives,
                  "Deep dive both",
                )}
              />
            )}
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

function PickCard({
  pick,
  number,
  delay,
  showNew,
  active,
  isLater,
  onHover,
  onSelect,
  onToggleLater,
  onDive,
  onSearchFrom,
  origin,
  diveText,
}) {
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
      <button
        className="ask-card-photo"
        onClick={() => onSelect(r.id)}
        aria-label={`Show ${r.name} on the map`}
      >
        {photo ? (
          <img src={photo} alt="" loading="lazy" referrerPolicy="no-referrer" />
        ) : (
          <div className="photo-fallback" />
        )}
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
          {r.price && <span>{priceText(r)}</span>}
          {pick.open_now === true && <span className="ask-open">Open now</span>}
          {pick.open_now === false && <span className="ask-closed">Closed now</span>}
          {pick.deal && <span className="ask-deal">{pick.deal}</span>}
        </div>
        <TimePlan pick={pick} origin={origin} onShow={() => onSelect(r.id)} />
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
            <BookmarkIcon filled={isLater} width={15} height={15} />{" "}
            {isLater ? "On later list" : "Maybe later"}
          </button>
          <button onClick={() => compare.toggle(r)} className={compare.isPicked(r.id) ? "on" : ""}>
            <CompareIcon width={15} height={15} /> Compare
          </button>
          <button onClick={onDive} className={`ask-dive-button${diveText !== "Deep dive" ? " ready" : ""}`}>
            <SparkleIcon width={15} height={15} /> {diveText}
          </button>
        </div>
        {onSearchFrom && (
          <button className="link-button small ask-from-here" onClick={onSearchFrom}>
            <PinIcon width={13} height={13} /> Eat here first? Search again from this place
          </button>
        )}
      </div>
    </article>
  );
}

// Walking time, distance, arrival time and what the hours mean when you get there.
function TimePlan({ pick, origin, onShow }) {
  const r = pick.restaurant;
  const from = origin || TANDON;
  const meters = pick.walk_meters;
  const distance = meters ? (meters < 1000 ? `${meters} m` : `${(meters / 1000).toFixed(1)} km`) : null;
  const warn = pick.hours_note && /Closes at|Closed/.test(pick.hours_note);
  return (
    <div className="ask-plan">
      <button className="ask-plan-walk" onClick={onShow} title="Show the route on the map">
        <WalkIcon width={15} height={15} />
        <strong>
          {pick.route_exact ? "" : "~"}
          {pick.walk_minutes} min
        </strong>
        {distance && <span>{distance}</span>}
        {pick.arrive_at && <span>· leave now, arrive {pick.arrive_at}</span>}
      </button>
      {pick.hours_note && <div className={`ask-plan-hours${warn ? " warn" : ""}`}>{pick.hours_note}</div>}
      <div className="ask-plan-links">
        <span className="muted">From {from.label}:</span>
        <a href={directionsUrl(from, r, "walking")} target="_blank" rel="noreferrer">
          Walking directions <ExternalIcon width={11} height={11} />
        </a>
        <a href={directionsUrl(from, r, "transit")} target="_blank" rel="noreferrer">
          Subway / bus <ExternalIcon width={11} height={11} />
        </a>
      </div>
      {!pick.route_exact && (
        <div className="ask-plan-note">Estimated time (the route service did not answer)</div>
      )}
    </div>
  );
}

// The first two picks side by side.
function CompareStrip({ a, b, onDive, diveText }) {
  const rows = [
    ["Rating", (p) => (p.restaurant.rating ? `${p.restaurant.rating}★` : "–")],
    ["Price", (p) => priceText(p.restaurant) || "–"],
    ["Walk", (p) => `${p.walk_minutes} min`],
    ["Arrive", (p) => p.arrive_at || "–"],
    ["Now", (p) => (p.open_now === true ? "Open" : p.open_now === false ? "Closed" : "?")],
    ["Deal", (p) => p.deal || "–"],
  ];
  return (
    <div className="ask-compare">
      <div className="ask-compare-head">
        <span>Top two</span>
        <button className="btn btn-small btn-orange" onClick={onDive}>
          <SparkleIcon width={14} height={14} /> {diveText}
        </button>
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
