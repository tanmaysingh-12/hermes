// Where the frontend sends API requests.
//
// In production the Flask backend serves this frontend itself, so the API is
// on the same origin and relative URLs ("") just work.
//
// For local development you can either:
//   - open http://localhost:8000 (Flask serves the frontend too), or
//   - serve this folder separately on :5500 (python -m http.server 5500),
//     in which case requests go to the backend on :8000.
const API_BASE_URL = window.location.port === "5500" ? "http://localhost:8000" : "";
