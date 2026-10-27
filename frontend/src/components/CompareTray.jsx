import { useLocation, useNavigate } from "react-router-dom";
import { photoUrl } from "../api.js";
import { useCompare } from "../context/CompareContext.jsx";
import { CloseIcon } from "./Icons.jsx";

// Floating bar at the bottom when the user picks restaurants to compare.
export default function CompareTray() {
  const { picked, toggle, clear } = useCompare();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  if (!picked.length || pathname === "/compare") return null;

  const ready = picked.length === 2;
  return (
    <div className="compare-tray" role="region" aria-label="Compare">
      <div className="tray-items">
        {picked.map((r) => (
          <div key={r.id} className="tray-item">
            {r.photo && <img src={photoUrl(r.photo, 120)} alt="" />}
            <span>{r.name}</span>
            <button onClick={() => toggle(r)} aria-label={`Remove ${r.name}`}>
              <CloseIcon width={14} height={14} />
            </button>
          </div>
        ))}
        {!ready && <div className="tray-hint">Pick one more place</div>}
      </div>
      <div className="tray-actions">
        <button className="link-button" onClick={clear}>
          Clear
        </button>
        <button
          className="btn btn-orange"
          disabled={!ready}
          onClick={() => navigate(`/compare?left=${picked[0].id}&right=${picked[1].id}`)}
        >
          Compare
        </button>
      </div>
    </div>
  );
}
