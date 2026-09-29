import type { AccountIdentity } from "../studio/types";

export type SessionCheck = { status: "authenticated"; identity: AccountIdentity } | { status: "anonymous" } | { status: "unavailable" };

// This helper is used only by the server page. Never trust a cookie's presence.
export async function verifyServerSession(cookieHeader: string, fetcher: typeof fetch = fetch): Promise<SessionCheck> {
  const configured = process.env.AUTH_PUBLIC_ORIGIN || (process.env.NODE_ENV !== "production" ? "http://127.0.0.1:3000" : "");
  let name: string;
  try {
    const origin = new URL(configured);
    if (origin.origin !== configured || origin.username || origin.password || !["http:", "https:"].includes(origin.protocol) || (origin.protocol === "http:" && !["127.0.0.1", "localhost", "[::1]"].includes(origin.hostname))) return { status: "unavailable" };
    name = origin.protocol === "https:" ? "__Host-mediaos_session" : "mediaos_session";
  } catch { return { status: "unavailable" }; }
  const candidates = cookieHeader.split(";").map(value => value.trim()).filter(value => value.startsWith(`${name}=`));
  if (candidates.length !== 1 || !new RegExp(`^${name}=[a-zA-Z0-9_-]{20,512}$`).test(candidates[0])) return { status: "anonymous" };
  try {
    const response = await fetcher((process.env.INTERNAL_API_URL || "http://127.0.0.1:8000") + "/v1/auth/session", {
      headers: { Cookie: candidates[0], Accept: "application/json" }, cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(10000),
    });
    if (response.status === 401 || response.status === 403) return { status: "anonymous" };
    if (!response.ok || response.headers.get("content-type")?.split(";")[0] !== "application/json") return { status: "unavailable" };
    const reader = response.body?.getReader(); if (!reader) return { status: "unavailable" };
    const chunks: Uint8Array[] = []; let length = 0;
    while (true) {
      const part = await reader.read(); if (part.done) break; length += part.value.length;
      if (length > 32768) { await reader.cancel(); return { status: "unavailable" }; } chunks.push(part.value);
    }
    const bytes = new Uint8Array(length); let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
    const value: unknown = JSON.parse(new TextDecoder().decode(bytes));
    if (!value || typeof value !== "object" || Object.keys(value).sort().join(",") !== "email,expires_at,roles,tenant_id,tenant_name" || !("email" in value) || typeof value.email !== "string" || value.email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.email) || !("tenant_id" in value) || typeof value.tenant_id !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value.tenant_id) || !("tenant_name" in value) || typeof value.tenant_name !== "string" || !value.tenant_name.trim() || value.tenant_name.length > 200 || /[\u0000-\u001f\u007f]/.test(value.tenant_name) || !("roles" in value) || !Array.isArray(value.roles) || !value.roles.length || value.roles.length > 3 || new Set(value.roles).size !== value.roles.length || !value.roles.every(role => ["OPERATOR", "APPROVER", "ADMIN"].includes(role)) || !("expires_at" in value) || typeof value.expires_at !== "string" || value.expires_at.length > 64 || !Number.isFinite(Date.parse(value.expires_at)) || Date.parse(value.expires_at) <= Date.now()) return { status: "unavailable" };
    return { status: "authenticated", identity: value as AccountIdentity };
  } catch { return { status: "unavailable" }; }
}
