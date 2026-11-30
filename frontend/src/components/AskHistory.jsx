import { useEffect, useState } from "react";
import { api, timeAgo } from "../api.js";
import { CloseIcon, PlusIcon, TrashIcon } from "./Icons.jsx";

// The list of saved "Ask DineWise" conversations (newest first).
export default function AskHistory({ currentId, onOpen, onNew, onClose, onDeleted }) {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .conversations()
      .then(setItems)
      .catch((e) => setError(e.message));
  }, []);

  async function remove(id) {
    try {
      await api.deleteConversation(id);
      setItems((list) => list.filter((c) => c.id !== id));
      onDeleted(id);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="ask-history" role="dialog" aria-label="Your AI searches">
      <div className="ask-history-head">
        <strong>Your searches</strong>
        <button className="ask-history-new" onClick={onNew}>
          <PlusIcon width={14} height={14} /> New
        </button>
        <button onClick={onClose} aria-label="Close history">
          <CloseIcon width={15} height={15} />
        </button>
      </div>
      {error && <p className="ask-error">{error}</p>}
      {items === null && !error && <p className="muted small">Loading...</p>}
      {items && items.length === 0 && (
        <p className="muted small">No saved searches yet. Every answer is saved here automatically.</p>
      )}
      {items && items.length > 0 && (
        <ul>
          {items.map((c) => (
            <li key={c.id} className={c.id === currentId ? "current" : ""}>
              <button className="ask-history-open" onClick={() => onOpen(c.id)}>
                <span className="ask-history-title">{c.title}</span>
                <span className="ask-history-meta">
                  {timeAgo(c.updated_at)} · {c.turn_count} {c.turn_count === 1 ? "question" : "questions"}
                </span>
                {c.places.length > 0 && <span className="ask-history-places">{c.places.join(" · ")}</span>}
              </button>
              <button
                className="ask-history-delete"
                onClick={() => remove(c.id)}
                aria-label={`Delete ${c.title}`}
              >
                <TrashIcon width={15} height={15} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
