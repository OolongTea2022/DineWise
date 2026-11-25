import { Link } from "react-router-dom";

export default function Footer() {
  return (
    <footer className="site-footer">
      <div className="footer-inner">
        <div className="footer-brand">
          <div className="footer-logo">DineWise.</div>
          <p>Search, compare and review places to eat around NYU Tandon.</p>
        </div>
        <div className="footer-col">
          <h4>Discover</h4>
          <Link to="/">Search restaurants</Link>
          <Link to="/discover">Nearby map</Link>
          <Link to="/compare">Compare two places</Link>
          <Link to="/?sort_by=rating">Top rated</Link>
        </div>
        <div className="footer-col">
          <h4>DineWise for business</h4>
          <a href="/api/docs" onClick={(e) => openDocs(e)}>
            API docs
          </a>
          <a
            href="https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j"
            target="_blank"
            rel="noreferrer"
          >
            Data: NYC Open Data
          </a>
          <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
            Hours: © OpenStreetMap contributors
          </a>
          <a href="https://unsplash.com" target="_blank" rel="noreferrer">
            Photos: Unsplash
          </a>
        </div>
        <div className="footer-col">
          <h4>About</h4>
          <span>Team Five Guys</span>
          <span>NYU Tandon LeetCode Bootcamp</span>
          <a href="https://github.com/OolongTea2022/DineWise" target="_blank" rel="noreferrer">
            GitHub
          </a>
        </div>
        <div className="footer-col">
          <h4>Support</h4>
          <Link to="/me">Account</Link>
          <Link to="/review">Recent reviews</Link>
        </div>
      </div>
      <div className="footer-note">
        Restaurant names, addresses and health grades are real (NYC Open Data). Opening hours,
        websites and features are real where OpenStreetMap has them. Anything marked "Google Maps"
        is live Google data. Our star ratings and prices come from our users' reviews; sample
        reviews are demo data for this class project. A price with no reviews behind it is a guess
        from the cuisine. Photos not from Google are stock photos that match the cuisine.
      </div>
    </footer>
  );
}

// FastAPI serves its docs at :8000/docs (not behind /api), so open that directly.
function openDocs(event) {
  event.preventDefault();
  const url = `${window.location.protocol}//${window.location.hostname}:8000/docs`;
  window.open(url, "_blank", "noreferrer");
}
