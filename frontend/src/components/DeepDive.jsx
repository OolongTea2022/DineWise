import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, deepDiveStream, photoUrl, timeAgo } from "../api.js";
import { CloseIcon, ExternalIcon, SearchIcon, SparkleIcon } from "./Icons.jsx";

// "Deep dive": the AI searches the web about one or two places and writes a short,
// sourced report (see backend deep_dive.py). The top part ("At a glance") is made for
// people who will not read the rest: warnings, dishes, who it suits, the overall tone,
// prices seen online, and where the information comes from.
// The research keeps running on the server if this panel is closed.

const SECTIONS = [
  ["known_for", "Known for", "known"],
  ["praise", "People love", "good"],
  ["complaints", "Watch out for", "bad"],
  ["tips", "Good to know", "tip"],
  ["buzz", "Buzz online", "buzz"],
];

const MATCH_TEXT = {
  high: "Sources are about this exact place",
  medium: "Some sources may be about the chain or a similar place",
  low: "Not sure every source is about this place",
};

const TONES = {
  mostly_negative: { step: 0, label: "Mostly negative" },
  mixed: { step: 1, label: "Mixed" },
  mostly_positive: { step: 2, label: "Mostly positive" },
  very_positive: { step: 3, label: "Very positive" },
};

const KINDS = {
  reddit: ["Reddit", "#ff5700"],
  yelp: ["Yelp", "#d32323"],
  social: ["Social media", "#7b6cd9"],
  maps: ["Maps & guides", "#3c8fd6"],
  delivery: ["Delivery apps", "#2e9e6a"],
  official: ["Official site", "#c9a227"],
  web: ["News & blogs", "#8a7d70"],
};

function favicon(site) {
  return `https://icons.duckduckgo.com/ip3/${site}.ico`;
}

// "The **green curry** is great" -> The <mark>green curry</mark> is great
export function Marked({ text }) {
  return text
    .split("**")
    .map((part, i) => (i % 2 === 1 ? <mark key={i}>{part}</mark> : <span key={i}>{part}</span>));
}

// Which places already have a report (free to open) or one running now: { id: info }.
export function useSavedDives(ids, refreshKey = 0) {
  const [saved, setSaved] = useState({});
  const key = ids.filter(Boolean).join(",");
  useEffect(() => {
    if (!key) return undefined;
    let alive = true;
    api
      .savedDeepDives(key.split(","))
      .then((list) => alive && setSaved(Object.fromEntries(list.map((s) => [s.restaurant_id, s]))))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [key, refreshKey]);
  return saved;
}

// The button text: "Deep dive", "Report ready · 2 h ago" or "Researching...".
export function diveLabel(ids, saved, base = "Deep dive") {
  const infos = ids.map((id) => saved[id]);
  if (infos.some((s) => s?.running)) return "Researching...";
  if (infos.length && infos.every((s) => s?.created_at)) {
    const newest = infos.map((s) => s.created_at).sort()[0];
    return ids.length > 1 ? `${base} · ready` : `Report ready · ${timeAgo(newest)}`;
  }
  return base;
}

export default function DeepDive({ places, onClose }) {
  const [tab, setTab] = useState(0);
  const [status, setStatus] = useState(null);
  const [reports, setReports] = useState({});

  const loadStatus = useCallback(() => {
    api
      .deepDiveStatus()
      .then(setStatus)
      .catch(() => {});
  }, []);

  const onReport = useCallback((id, report) => {
    setReports((old) => ({ ...old, [id]: report }));
  }, []);

  useEffect(() => {
    loadStatus();
    const onKey = (event) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    // Lock the page behind, and keep its width the same when its scrollbar goes away.
    const gap = window.innerWidth - document.documentElement.clientWidth;
    document.body.style.paddingRight = gap > 0 ? `${gap}px` : "";
    document.body.classList.add("no-scroll");
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.classList.remove("no-scroll");
      document.body.style.paddingRight = "";
    };
  }, [loadStatus, onClose]);

  const both = places.length > 1 && places.every((p) => reports[p.id]);

  return (
    <div className="dive-backdrop" onPointerDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="dive-sheet" role="dialog" aria-label="Deep dive">
        <div className="dive-head">
          <h2>
            <SparkleIcon width={20} height={20} /> Deep dive
          </h2>
          {status && (
            <span className="dive-status">
              {status.mode === "mock" && <span className="badge">mock AI</span>}
              {status.used_today}/{status.daily_limit} today
            </span>
          )}
          <button className="dive-close" onClick={onClose} aria-label="Close deep dive">
            <CloseIcon width={18} height={18} />
          </button>
        </div>
        <p className="dive-intro muted">
          The AI searches the web (Reddit, Yelp, blogs, social media) and sums up what people say. Every point
          links to its source. You can close this panel: the research keeps going and is saved.
        </p>

        {both && <SideBySide places={places} reports={reports} />}

        {places.length > 1 && (
          <div className="dive-tabs" role="tablist">
            {places.map((p, i) => (
              <button
                key={p.id}
                role="tab"
                aria-selected={tab === i}
                className={tab === i ? "on" : ""}
                onClick={() => setTab(i)}
              >
                {p.name}
              </button>
            ))}
          </div>
        )}
        <div className={`dive-columns n${places.length}`}>
          {places.map((p, i) => (
            <DiveColumn key={p.id} place={p} hidden={tab !== i} onDone={loadStatus} onReport={onReport} />
          ))}
        </div>
      </div>
    </div>
  );
}

function DiveColumn({ place, hidden, onDone, onReport }) {
  const [state, setState] = useState("loading"); // loading | done | error
  const [stage, setStage] = useState("searching");
  const [searches, setSearches] = useState([]);
  const [sources, setSources] = useState([]);
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const abortRef = useRef(null);

  const start = useCallback(
    async (refresh = false) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setState("loading");
      setStage("searching");
      setSearches([]);
      setSources([]);
      setReport(null);
      setError("");
      try {
        await deepDiveStream(
          { restaurant_id: place.id, refresh },
          (name, data) => {
            if (name === "stage") setStage(data.stage);
            if (name === "search") setSearches((list) => [...list, data.query]);
            if (name === "sources") {
              setSources((list) => {
                const known = new Set(list.map((s) => s.url));
                return [...list, ...data.items.filter((s) => !known.has(s.url))];
              });
            }
            if (name === "result") {
              setReport(data);
              setState("done");
              onReport(place.id, data);
            }
            if (name === "error") {
              setError(data.message);
              setState("error");
            }
          },
          controller.signal,
        );
      } catch (e) {
        if (e.name === "AbortError") return;
        setError(e.message);
        setState("error");
      }
      onDone();
    },
    [place.id, onDone, onReport],
  );

  useEffect(() => {
    // A short timer, so React's double mount in development starts only one search.
    const timer = setTimeout(() => start(false), 0);
    return () => {
      clearTimeout(timer);
      abortRef.current?.abort();
    };
  }, [start]);

  return (
    <section className={`dive-col${hidden ? " tab-hidden" : ""}`}>
      {state !== "done" && (
        <div className="dive-place">
          <Link to={`/restaurant/${place.id}`}>{place.name}</Link>
          {place.meta && <span className="muted small"> · {place.meta}</span>}
        </div>
      )}

      {state === "loading" && (
        <div className="dive-progress">
          <p className="dive-stage">
            <span className="dive-spinner" />
            {stage === "writing" ? "Reading the pages and writing the report..." : "Searching the web..."}
          </p>
          <p className="dive-wait muted small">This usually takes 10 to 20 seconds.</p>
          <ul className="dive-searches">
            {searches.map((q, i) => (
              <li key={`${q}-${i}`}>
                <SearchIcon width={13} height={13} /> {q}
              </li>
            ))}
          </ul>
          {sources.length > 0 && (
            <>
              <p className="dive-found">{sources.length} pages found</p>
              <div className="dive-sites">
                {sources.slice(0, 18).map((s, i) => (
                  <span
                    key={s.url}
                    className="dive-site"
                    style={{ animationDelay: `${(i % 6) * 70}ms` }}
                    title={s.title}
                  >
                    <img src={favicon(s.site)} alt="" loading="lazy" referrerPolicy="no-referrer" />
                    {s.site}
                  </span>
                ))}
              </div>
            </>
          )}
          <div className="dive-skeleton">
            <span />
            <span />
            <span />
          </div>
        </div>
      )}

      {state === "error" && (
        <div className="ask-error">
          {error}{" "}
          {!/used all/.test(error) && (
            <button className="link-button" onClick={() => start(false)}>
              Try again
            </button>
          )}
        </div>
      )}

      {state === "done" && report && <Report report={report} place={place} onRefresh={() => start(true)} />}
    </section>
  );
}

// Small numbered links to the sources: [1] [2]
function Cites({ numbers, byNumber }) {
  return numbers.map((n) =>
    byNumber[n] ? (
      <a
        key={n}
        className="dive-cite"
        href={byNumber[n].url}
        target="_blank"
        rel="noreferrer"
        title={`${byNumber[n].site}: ${byNumber[n].title}`}
      >
        {n}
      </a>
    ) : null,
  );
}

function ToneMeter({ tone }) {
  const info = TONES[tone.level];
  return (
    <div className={`dive-tone step${info.step}`}>
      <div className="dive-tone-bar" aria-hidden="true">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className={i === info.step ? "on" : ""} />
        ))}
      </div>
      <strong>{info.label}</strong>
    </div>
  );
}

// "Where this comes from": one bar split by kind of site.
function SourceMix({ sources }) {
  const counts = {};
  for (const s of sources) counts[s.kind || "web"] = (counts[s.kind || "web"] || 0) + 1;
  const kinds = Object.keys(KINDS).filter((k) => counts[k]);
  if (!kinds.length) return null;
  return (
    <div className="dive-mix">
      <div className="dive-mix-bar">
        {kinds.map((k) => (
          <span key={k} style={{ flex: counts[k], background: KINDS[k][1] }} title={KINDS[k][0]} />
        ))}
      </div>
      <div className="dive-mix-legend">
        {kinds.map((k) => (
          <span key={k}>
            <i style={{ background: KINDS[k][1] }} /> {KINDS[k][0]} {counts[k]}
          </span>
        ))}
      </div>
    </div>
  );
}

function Glance({ report, byNumber }) {
  const hasAny =
    report.red_flags.length ||
    report.must_try.length ||
    report.best_for.length ||
    report.tone ||
    report.web_price;
  if (!hasAny) return null;
  return (
    <div className="dive-glance">
      {report.red_flags.length > 0 && (
        <div className="dive-flags">
          {report.red_flags.map((t) => (
            <span key={t.label} className="dive-flag">
              <span aria-hidden="true">⚠</span> {t.label}
              <Cites numbers={t.sources} byNumber={byNumber} />
            </span>
          ))}
        </div>
      )}
      <div className="dive-glance-grid">
        {report.tone && (
          <div className="dive-glance-cell">
            <span className="dive-glance-label">Overall tone</span>
            <ToneMeter tone={report.tone} />
            <span className="dive-glance-why">
              {report.tone.why} <Cites numbers={report.tone.sources} byNumber={byNumber} />
            </span>
          </div>
        )}
        {report.must_try.length > 0 && (
          <div className="dive-glance-cell">
            <span className="dive-glance-label">Must try</span>
            <div className="dive-tags">
              {report.must_try.map((t) => (
                <span key={t.label} className="dive-tag dish">
                  {t.label}
                  <Cites numbers={t.sources} byNumber={byNumber} />
                </span>
              ))}
            </div>
          </div>
        )}
        {report.best_for.length > 0 && (
          <div className="dive-glance-cell">
            <span className="dive-glance-label">Good for</span>
            <div className="dive-tags">
              {report.best_for.map((t) => (
                <span key={t.label} className="dive-tag fit">
                  {t.label}
                </span>
              ))}
            </div>
          </div>
        )}
        {report.web_price && (
          <div className="dive-glance-cell">
            <span className="dive-glance-label">Prices seen online</span>
            <span className="dive-price">
              {report.web_price.text}
              <Cites numbers={report.web_price.sources} byNumber={byNumber} />
            </span>
          </div>
        )}
      </div>
    </div>
  );
}

function Section({ title, tone, points, byNumber, delay }) {
  const [open, setOpen] = useState(false);
  const shown = open ? points : points.slice(0, 2);
  return (
    <div className={`dive-section ${tone}`} style={{ animationDelay: `${delay}ms` }}>
      <h3>{title}</h3>
      <ul>
        {shown.map((point) => (
          <li key={point.text}>
            <Marked text={point.text} />
            <Cites numbers={point.sources} byNumber={byNumber} />
          </li>
        ))}
      </ul>
      {points.length > 2 && (
        <button className="link-button small" onClick={() => setOpen((o) => !o)}>
          {open ? "Show less" : `Show ${points.length - 2} more`}
        </button>
      )}
    </div>
  );
}

function Report({ report, place, onRefresh }) {
  const byNumber = Object.fromEntries(report.sources.map((s) => [s.number, s]));
  const empty = SECTIONS.every(([key]) => !report[key].length);
  return (
    <div className="dive-report">
      <div className="dive-banner">
        {report.photo_url && <img src={photoUrl(report.photo_url, 900)} alt="" />}
        <div className="dive-banner-text">
          <Link to={`/restaurant/${report.restaurant_id}`}>{report.name}</Link>
          {place.meta && <span>{place.meta}</span>}
        </div>
        <span className={`dive-when${report.stale ? " stale" : ""}`}>
          {report.is_mock ? "Demo" : "Researched"} {timeAgo(report.created_at)}
          {report.stale ? " · may be out of date" : ""}
        </span>
      </div>

      <Glance report={report} byNumber={byNumber} />

      <p className="dive-summary">
        <Marked text={report.summary} />
      </p>
      {!report.is_mock && !empty && report.match !== "high" && (
        <p className={`dive-match ${report.match}`}>
          {MATCH_TEXT[report.match]}
          {report.match_note ? `: ${report.match_note}` : ""}
        </p>
      )}
      {SECTIONS.map(([key, title, tone], index) =>
        report[key].length ? (
          <Section
            key={key}
            title={title}
            tone={tone}
            points={report[key]}
            byNumber={byNumber}
            delay={index * 90}
          />
        ) : null,
      )}
      {report.sources.length > 0 && (
        <>
          <p className="dive-glance-label dive-mix-title">Where this comes from</p>
          <SourceMix sources={report.sources} />
          <details className="dive-sources">
            <summary>All sources ({report.sources.length})</summary>
            <ol>
              {report.sources.map((s) => (
                <li key={s.number} value={s.number}>
                  <a href={s.url} target="_blank" rel="noreferrer">
                    <img src={favicon(s.site)} alt="" loading="lazy" referrerPolicy="no-referrer" />
                    <span>{s.title}</span>
                    <ExternalIcon width={12} height={12} />
                  </a>
                  <span className="muted small">{s.site}</span>
                </li>
              ))}
            </ol>
          </details>
        </>
      )}
      <p className="dive-foot muted small">
        {report.searches.length > 0 && <>Searched: {report.searches.map((q) => `“${q}”`).join(", ")}. </>}
        {report.from_cache ? "Saved report, free to open. " : ""}AI can make mistakes, so check the sources.{" "}
        {!report.is_mock && (
          <button className="link-button small" onClick={onRefresh}>
            Search again (uses 1 deep dive)
          </button>
        )}
      </p>
    </div>
  );
}

// Two places: the "At a glance" facts next to each other.
function SideBySide({ places, reports }) {
  const [a, b] = places.map((p) => reports[p.id]);
  const rows = [
    ["Overall tone", (r) => (r.tone ? TONES[r.tone.level].label : "–")],
    ["Must try", (r) => r.must_try.map((t) => t.label).join(", ") || "–"],
    [
      "Warnings",
      (r) =>
        r.red_flags.length ? (
          <span className="dive-side-flag">⚠ {r.red_flags.map((t) => t.label).join(", ")}</span>
        ) : (
          "None found"
        ),
    ],
    ["Good for", (r) => r.best_for.map((t) => t.label).join(", ") || "–"],
    ["Prices online", (r) => r.web_price?.text || "–"],
    ["Sources", (r) => `${r.sources.length} pages`],
  ];
  return (
    <div className="dive-side">
      <table>
        <thead>
          <tr>
            <th />
            <th>{a.name}</th>
            <th>{b.name}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{value(a)}</td>
              <td>{value(b)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
