import { createContext, useCallback, useContext, useMemo, useState } from "react";

// Holds up to 2 restaurants the user picked for "Compare".
const CompareContext = createContext(null);

export function CompareProvider({ children }) {
  const [picked, setPicked] = useState([]); // [{id, name, photo}]

  const toggle = useCallback((restaurant) => {
    setPicked((current) => {
      if (current.some((r) => r.id === restaurant.id)) {
        return current.filter((r) => r.id !== restaurant.id);
      }
      const item = { id: restaurant.id, name: restaurant.name, photo: restaurant.photo };
      // Keep the newest two
      return [...current, item].slice(-2);
    });
  }, []);

  const clear = useCallback(() => setPicked([]), []);
  const isPicked = useCallback((id) => picked.some((r) => r.id === id), [picked]);

  const value = useMemo(() => ({ picked, toggle, clear, isPicked }), [picked, toggle, clear, isPicked]);
  return <CompareContext.Provider value={value}>{children}</CompareContext.Provider>;
}

export function useCompare() {
  return useContext(CompareContext);
}
