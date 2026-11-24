import { promotionWhen } from "../api.js";
import { CalendarIcon, TagIcon } from "./Icons.jsx";

// Events and deals at one restaurant (restaurant page).
export default function PromotionList({ promotions }) {
  if (!promotions || promotions.length === 0) return null;
  const allDemo = promotions.every((p) => p.is_demo);

  return (
    <section className="promo-section">
      <h2>Events &amp; deals</h2>
      <ul className="promo-list">
        {promotions.map((p) => (
          <li key={p.id} className={`promo promo-${p.kind}`}>
            <span className="promo-icon">{p.kind === "event" ? <CalendarIcon /> : <TagIcon />}</span>
            <div>
              <div className="promo-title">
                <strong>{p.title}</strong>
                <span className="promo-kind">{p.kind === "event" ? "Event" : "Deal"}</span>
              </div>
              <div className="promo-when">{promotionWhen(p)}</div>
              {p.description && <p>{p.description}</p>}
            </div>
          </li>
        ))}
      </ul>
      <p className="muted small">
        {allDemo ? "These are samples for this class project, not real offers. " : ""}
        Save this place to get a notification when it adds a new event or deal.
      </p>
    </section>
  );
}
