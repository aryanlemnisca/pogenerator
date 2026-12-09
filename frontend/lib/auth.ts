// Shared-password session: the API's signed token, kept in localStorage.
// (The API lives on another domain, so a cookie would be third-party.)

const KEY = "po_token";
const EVENT = "po-auth-change";

export function getToken(): string | null {
  const t = window.localStorage.getItem(KEY);
  if (!t) return null;
  // token = "<expiry unix seconds>.<signature>"; drop it locally once expired
  const expires = Number(t.split(".")[0]);
  if (t !== "none" && (!Number.isFinite(expires) || expires * 1000 < Date.now())) {
    window.localStorage.removeItem(KEY);
    return null;
  }
  return t;
}

export function setToken(token: string) {
  window.localStorage.setItem(KEY, token || "none"); // "" = auth disabled (local dev)
  window.dispatchEvent(new Event(EVENT));
}

export function clearToken() {
  window.localStorage.removeItem(KEY);
  window.dispatchEvent(new Event(EVENT));
}

export function subscribeToken(onChange: () => void) {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange); // other tabs
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}
