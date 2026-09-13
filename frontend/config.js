// Points the frontend at the backend API.
//
// Local dev: leave as-is (Flask runs on :8000 by default — see backend/README).
// Production: set this to your deployed Render/Railway backend URL, e.g.
//   const API_BASE_URL = "https://hermes-api.onrender.com";
// If you serve the frontend from the same Flask app / same domain as the
// backend, you can instead set this to "" (empty string) to use relative URLs.
const API_BASE_URL = (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1")
  ? "http://localhost:8000"
  : "https://YOUR-BACKEND-URL.onrender.com";
