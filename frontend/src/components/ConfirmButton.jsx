import { useState } from "react";

// A small button that asks "are you sure?" in place, instead of a pop-up.
export default function ConfirmButton({ label, confirmLabel, onConfirm }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!asking) {
    return (
      <button className="link-button small" onClick={() => setAsking(true)}>
        {label}
      </button>
    );
  }
  return (
    <span className="confirm">
      <button
        className="link-button small danger"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          await onConfirm();
          setBusy(false);
          setAsking(false);
        }}
      >
        {confirmLabel}
      </button>
      <button className="link-button small muted-link" onClick={() => setAsking(false)}>
        No
      </button>
    </span>
  );
}
