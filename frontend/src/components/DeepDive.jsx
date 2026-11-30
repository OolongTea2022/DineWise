import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, deepDiveStream, timeAgo } from "../api.js";
import { CloseIcon, ExternalIcon, SearchIcon, SparkleIcon } from "./Icons.jsx";

// "Deep dive": the AI searches the web about one or two places and writes a short,
// sourced report. Every point links to the pages it came from (see backend deep_dive.py).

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

function favicon(site) {
  return `https://icons.duckduckgo.com/ip3/${site}.ico`;
}

export default function DeepDive({ places, onClose }) {
  const [tab, setTab] = useState(0);
  const [status, setStatus] = useState(null);

  const loadStatus = useCallback(() => {
    api
      .deepDiveStatus()
      .then(setStatus)
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadStatus();
    const onKey = (event) => event.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.classList.add("no-scroll");
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.classList.remove("no-scroll");
    };
  }, [loadStatus, onClose]);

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
          The AI searches the web (Reddit, blogs, food sites, social media) and sums up what people say. Every
          point links to its source.
        </p>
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
            <DiveColumn key={p.id} place={p} hidden={tab !== i} onDone={loadStatus} />
          ))}
        </div>
      </div>
    </div>
  );
}

function DiveColumn({ place, hidden, onDone }) {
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
    [place.id, onDone],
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
      <div className="dive-place">
        <Link to={`/restaurant/${place.id}`}>{place.name}</Link>
        {place.meta && <span className="muted small"> · {place.meta}</span>}
      </div>

      {state === "loading" && (
        <div className="dive-progress">
          <p className="dive-stage">
            <span className="dive-spinner" />
            {stage === "writing" ? "Reading the pages and writing the report..." : "Searching the web..."}
          </p>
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

      {state === "done" && report && <Report report={report} onRefresh={() => start(true)} />}
    </section>
  );
}

function Report({ report, onRefresh }) {
  const byNumber = Object.fromEntries(report.sources.map((s) => [s.number, s]));
  const empty = SECTIONS.every(([key]) => !report[key].length);
  return (
    <div className="dive-report">
      <p className="dive-summary">{report.summary}</p>
      {!report.is_mock && !empty && (
        <p className={`dive-match ${report.match}`}>
          {MATCH_TEXT[report.match]}
          {report.match_note ? `: ${report.match_note}` : ""}
        </p>
      )}
      {SECTIONS.map(([key, title, tone], index) =>
        report[key].length ? (
          <div key={key} className={`dive-section ${tone}`} style={{ animationDelay: `${index * 90}ms` }}>
            <h3>{title}</h3>
            <ul>
              {report[key].map((point) => (
                <li key={point.text}>
                  {point.text}
                  {point.sources.map((n) =>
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
                  )}
                </li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
      {report.sources.length > 0 && (
        <details className="dive-sources">
          <summary>Sources ({report.sources.length})</summary>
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
      )}
      <p className="dive-foot muted small">
        {report.searches.length > 0 && <>Searched: {report.searches.map((q) => `“${q}”`).join(", ")}. </>}
        Researched by AI {timeAgo(report.created_at)}
        {report.from_cache ? " (saved report, free to open)" : ""}. AI can make mistakes, so check the
        sources.{" "}
        {!report.is_mock && (
          <button className="link-button small" onClick={onRefresh}>
            Search again (uses 1 deep dive)
          </button>
        )}
      </p>
    </div>
  );
}
