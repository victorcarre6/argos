export type WatchMode = "ai" | "cyber";

const query = new URLSearchParams(window.location.search);
export const WATCH_MODE: WatchMode = query.get("mode") === "cyber" ? "cyber" : "ai";
const API_PREFIX = WATCH_MODE === "cyber" ? "/api/cyber" : "/api";

export function apiUrl(path: string): string {
  return API_PREFIX + path;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.error ?? `Erreur HTTP ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function jsonRequest(
  method: "POST" | "PUT" | "PATCH",
  body: unknown,
): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}
