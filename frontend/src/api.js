export const baseUrl = import.meta.env?.VITE_API_BASE_URL || "http://127.0.0.1:8000";
export const apiUrl = path => baseUrl + "/api/v1" + path;
export function errorMessage(data, fallback = "Request failed") {
  const errors = data?.details?.errors ?? (Array.isArray(data?.detail) ? data.detail : []);
  if (errors.length) return errors.map(e => {
    const field = e.field || (Array.isArray(e.loc) ? e.loc.filter(x => x !== "body").join(" · ") : "");
    return (field ? readable(field) + ": " : "") + (e.message || e.msg || "Invalid value");
  }).join("\n");
  const detail = data?.detail ?? data?.message;
  return typeof detail === "string" ? detail : fallback;
}
export async function request(path, options = {}) {
  const headers = options.body instanceof FormData ? {} : { "Content-Type": "application/json" };
  const response = await fetch(apiUrl(path), { ...options, headers: { ...headers, ...options.headers } });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(errorMessage(data, response.statusText));
  }
  return data;
}
export const send = (path, body, method = "POST") =>
  request(path, { method, body: JSON.stringify(body) });
export const validReason = value => typeof value === "string" && value.trim().length >= 10;
export const readable = value => String(value ?? "—").replaceAll("_", " ");
