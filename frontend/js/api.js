const TOKEN_KEY = "hermes_token";

const Auth = {
  getToken() {
    return localStorage.getItem(TOKEN_KEY);
  },
  setToken(token) {
    localStorage.setItem(TOKEN_KEY, token);
  },
  clearToken() {
    localStorage.removeItem(TOKEN_KEY);
  },
  isLoggedIn() {
    return !!this.getToken();
  },
};

/**
 * Core request helper. Adds the JWT automatically, parses JSON responses,
 * and throws an Error with a readable message on failure so callers can just
 * try/catch and show err.message to the user.
 */
async function apiRequest(path, { method = "GET", body, isForm = false } = {}) {
  const headers = {};
  const token = Auth.getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!isForm && body !== undefined) headers["Content-Type"] = "application/json";

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 401) {
    Auth.clearToken();
    if (window.onAuthExpired) window.onAuthExpired();
    throw new Error("Your session expired. Please log in again.");
  }

  if (res.status === 204) return null;

  const contentType = res.headers.get("content-type") || "";
  const payload = contentType.includes("application/json") ? await res.json() : await res.text();

  if (!res.ok) {
    const message = (payload && payload.error) || "Something went wrong. Please try again.";
    throw new Error(message);
  }

  return payload;
}

const Api = {
  register: (email, password) => apiRequest("/api/auth/register", { method: "POST", body: { email, password } }),
  login: (email, password) => apiRequest("/api/auth/login", { method: "POST", body: { email, password } }),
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
    const token = Auth.getToken();
    const res = await fetch(`${API_BASE_URL}/api/transactions/export`, {
      headers: { Authorization: `Bearer ${token}` },
    });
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
