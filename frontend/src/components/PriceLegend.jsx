import { useEffect, useRef, useState } from "react";
import { PRICE_LEVELS } from "../api.js";

// A small "?" button that explains what $ to $$$$ mean on DineWise.
export default function PriceLegend({ light = false }) {
  const [open, setOpen] = useState(false);
  const boxRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (boxRef.current && !boxRef.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);

  return (
    <span className={`price-legend${light ? " light" : ""}`} ref={boxRef}>
      <button
        type="button"
        className="price-legend-button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label="What do the $ signs mean?"
        title="What do the $ signs mean?"
      >
        ?
      </button>
      {open && (
        <span className="price-legend-box" role="dialog">
          <strong>What the $ signs mean</strong>
          <span className="price-legend-rows">
            {PRICE_LEVELS.map((p) => (
              <span key={p.level}>
                <b>{p.signs}</b> {p.range} per person
              </span>
            ))}
          </span>
          <span className="price-legend-note">
            The level comes from what our reviewers paid (the middle value). &quot;~$22&quot; is that amount.
            A place with no price reports yet shows a level guessed from the type of food, marked
            &quot;est.&quot;. Add what you paid when you write a review.
          </span>
        </span>
      )}
    </span>
  );
}
