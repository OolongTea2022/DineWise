// Five stars. "value" can be a decimal like 4.3 (the 5th star is partly filled).
export default function Stars({ value, size = 15, showNumber = false, count }) {
  const rating = value ?? 0;
  return (
    <span className="stars" title={value ? `${value.toFixed(1)} stars` : "No rating yet"}>
      <span className="stars-row" aria-hidden="true">
        {[0, 1, 2, 3, 4].map((i) => {
          const fill = Math.max(0, Math.min(1, rating - i));
          return (
            <svg key={i} width={size} height={size} viewBox="0 0 24 24">
              <defs>
                <linearGradient id={`g${i}-${Math.round(fill * 100)}`}>
                  <stop offset={`${fill * 100}%`} style={{ stopColor: "var(--star)" }} />
                  <stop offset={`${fill * 100}%`} style={{ stopColor: "var(--star-empty)" }} />
                </linearGradient>
              </defs>
              <path
                fill={`url(#g${i}-${Math.round(fill * 100)})`}
                d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z"
              />
            </svg>
          );
        })}
      </span>
      {showNumber && (
        <span className="stars-number">
          {value ? value.toFixed(1) : "New"}
          {count !== undefined && <span className="muted"> ({count})</span>}
        </span>
      )}
    </span>
  );
}

export function StarPicker({ value, onChange }) {
  return (
    <div className="star-picker" role="radiogroup" aria-label="Your rating">
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          type="button"
          key={n}
          role="radio"
          aria-checked={value === n}
          aria-label={`${n} star${n > 1 ? "s" : ""}`}
          className={n <= value ? "on" : ""}
          onClick={() => onChange(n)}
        >
          <svg width="30" height="30" viewBox="0 0 24 24">
            <path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z" />
          </svg>
        </button>
      ))}
    </div>
  );
}
