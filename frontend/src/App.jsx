import { useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import CompareTray from "./components/CompareTray.jsx";
import Footer from "./components/Footer.jsx";
import Header from "./components/Header.jsx";
import AccountPage from "./pages/AccountPage.jsx";
import AskPage from "./pages/AskPage.jsx";
import CollectionPage from "./pages/CollectionPage.jsx";
import ComparePage from "./pages/ComparePage.jsx";
import DiscoverPage from "./pages/DiscoverPage.jsx";
import HomePage from "./pages/HomePage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import NotFoundPage from "./pages/NotFoundPage.jsx";
import RestaurantPage from "./pages/RestaurantPage.jsx";
import ReviewsPage from "./pages/ReviewsPage.jsx";

export default function App() {
  const { pathname } = useLocation();
  // Start each new page at the top
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <div className="app">
      <Header />
      <main className="main">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/discover" element={<DiscoverPage />} />
          <Route path="/collection" element={<CollectionPage />} />
          <Route path="/review" element={<ReviewsPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/restaurant/:id" element={<RestaurantPage />} />
          <Route path="/me" element={<AccountPage />} />
          <Route path="/ask" element={<AskPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>
      <CompareTray />
      <Footer />
    </div>
  );
}
