// Thin API client. Uses relative URLs so the same build works in dev (Vite
// proxy) and in production (nginx proxies /api to the backend container).

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const text = await res.text();
  let body;
  try {
    body = text ? JSON.parse(text) : {};
  } catch {
    body = { detail: text };
  }
  if (!res.ok) {
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return body;
}

export const api = {
  connect: (payload) =>
    request("/api/connect", { method: "POST", body: JSON.stringify(payload) }),
  query: (payload) =>
    request("/api/query", { method: "POST", body: JSON.stringify(payload) }),
  execute: (payload) =>
    request("/api/execute", { method: "POST", body: JSON.stringify(payload) }),
  teach: (payload) =>
    request("/api/examples", { method: "POST", body: JSON.stringify(payload) }),
  sync: (payload) =>
    request("/api/sync", { method: "POST", body: JSON.stringify(payload) }),
  settings: (payload) =>
    request("/api/settings", { method: "POST", body: JSON.stringify(payload) }),
  disconnect: (sessionId) =>
    request(`/api/session/${sessionId}`, { method: "DELETE" }),
};
