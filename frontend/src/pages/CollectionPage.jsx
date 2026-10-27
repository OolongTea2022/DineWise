import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { CardGrid, CardSkeletons } from "../components/RestaurantCard.jsx";
import { useAuth } from "../context/AuthContext.jsx";

// The wishlist: restaurants the user saved with the heart button.
export default function CollectionPage() {
  const { user, checking } = useAuth();
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) return;
    api
      .collection()
      .then(setItems)
      .catch((e) => setError(e.message));
  }, [user]);

  if (checking) return <div className="page loading-page">Loading...</div>;
  if (!user) {
    return (
      <div className="page narrow center-text">
        <h1>Your collection</h1>
        <p className="muted">Save the places you want to try, and find them here later.</p>
        <Link className="btn btn-orange" to="/login" state={{ from: "/collection" }}>
          Log in to see your collection
        </Link>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-head">
        <h1>Your collection</h1>
        <p className="muted">Places you saved. Tap the heart on a restaurant page to add more.</p>
      </div>
      {error && <p className="error">{error}</p>}
      {items === null ? (
        <CardSkeletons count={3} />
      ) : (
        <CardGrid
          restaurants={items.map((i) => i.restaurant)}
          emptyText="Nothing saved yet. Open a restaurant and press Save."
        />
      )}
    </div>
  );
}
