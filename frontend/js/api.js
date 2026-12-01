/**
 * Hermes API client.
 *
 * The session token is kept in an HttpOnly cookie set by the server, so this
 * code never sees it (and neither would an injected script). Browsers send
 * that cookie automatically, which is what makes CSRF possible, so every
 * state-changing request also copies the readable csrf_access_token cookie
 * into an X-CSRF-TOKEN header. Another website can't read our cookies, so it
 * can't produce that header.
 */

function readCookie(name) {
  const match = document.cookie.split("; ").find((c) => c.startsWith(name + "="));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

// 401s from these mean "wrong password" / "not logged in yet", not "session expired".
const AUTH_CHECK_PATHS = ["/api/auth/login", "/api/auth/register", "/api/auth/me", "/api/auth/logout"];

/**
 * Core request helper. Parses JSON responses and throws an Error with a
 * readable message on failure so callers can just try/catch and show
 * err.message to the user.
 */
async function apiRequest(path, { method = "GET", body, isForm = false } = {}) {
  const headers = {};
  if (!isForm && body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    const csrf = readCookie("csrf_access_token");
    if (csrf) headers["X-CSRF-TOKEN"] = csrf;
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 204) return null;

  const contentType = res.headers.get("content-type") || "";
  const payload = contentType.includes("application/json") ? await res.json() : await res.text();

  if (res.status === 401 && !AUTH_CHECK_PATHS.some((p) => path.startsWith(p))) {
    if (window.onAuthExpired) window.onAuthExpired();
    throw new Error("Your session expired. Please log in again.");
  }

  if (!res.ok) {
    const message = (payload && payload.error) || "Something went wrong. Please try again.";
    throw new Error(message);
  }

  return payload;
}

const Api = {
  register: (email, password) => apiRequest("/api/auth/register", { method: "POST", body: { email, password } }),
  login: (email, password) => apiRequest("/api/auth/login", { method: "POST", body: { email, password } }),
  logout: () => apiRequest("/api/auth/logout", { method: "POST" }),
  me: () => apiRequest("/api/auth/me"),
  updateMe: (data) => apiRequest("/api/auth/me", { method: "PUT", body: data }),

  listTransactions: (year, month) => apiRequest(`/api/transactions?year=${year}&month=${month + 1}`),
  createTransaction: (data) => apiRequest("/api/transactions", { method: "POST", body: data }),
  updateTransaction: (id, data) => apiRequest(`/api/transactions/${id}`, { method: "PUT", body: data }),
  deleteTransaction: (id) => apiRequest(`/api/transactions/${id}`, { method: "DELETE" }),
  summary: (year, month) => apiRequest(`/api/transactions/summary?year=${year}&month=${month + 1}`),
  trend: (year, month, months = 6) =>
    apiRequest(`/api/transactions/trend?year=${year}&month=${month + 1}&months=${months}`),

  listRecurring: () => apiRequest("/api/recurring"),
  createRecurring: (data) => apiRequest("/api/recurring", { method: "POST", body: data }),
  updateRecurring: (id, data) => apiRequest(`/api/recurring/${id}`, { method: "PUT", body: data }),
  deleteRecurring: (id) => apiRequest(`/api/recurring/${id}`, { method: "DELETE" }),

  async exportCsv() {
    const res = await fetch(`${API_BASE_URL}/api/transactions/export`, { credentials: "same-origin" });
    if (!res.ok) throw new Error("Export failed.");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "hermes_transactions.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  async importCsv(file) {
    const form = new FormData();
    form.append("file", file);
    return apiRequest("/api/transactions/import", { method: "POST", body: form, isForm: true });
  },
};
