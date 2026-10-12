export type Session = { tenant: string; token: string; email?: string; expiresAt?: string };
export type Category = { id: string; name: string; description: string; accent: string };
export type Influencer = { id: string; name: string; category_id: string | null; target_country?: string | null; character_presentation?: "MASCULINE" | "FEMININE" | "NEUTRAL" | null; language: string; tone: string; audience: string[]; objective: string; mission_id: string; influencer_version_id: string; character_config_version_id: string; visual_config_version_id: string | null; opportunity_discovery: boolean; portrait_available?: boolean; created_at: string };
export type ProductionIntent = { creation_mode: "AUTO" | "CEO"; preferred_output_format: "VIDEO" | "CAROUSEL"; profile_id: string; profile_version: number };
export type Workflow = { id: string; influencer_id: string; mission_id: string; state: string; title?: string; source_snapshot_id: string; asset_version_id: string | null; research_version_id: string | null; qa_report_id: string | null; created_at: string; updated_at: string; production_intent?: ProductionIntent | null; output_purpose?: "VIDEO_OUTLINE" | null };
export type Identity = { tenant_id: string; memberships: { roles: string[] }[] };
export type Overview = { tenant_id: string; tenant_name?: string; counts: { influencers: number; workflow_runs: number; awaiting_approval: number }; workflows: Workflow[]; capabilities?: { ai_mode: "mock" | "configured" } };
export type Artifact = { id: string; payload?: Record<string, unknown>; [key: string]: unknown };
export type Artifacts = Record<string, Artifact[]>;
export type TextBlock = { text: string; kind: string; fact_ids: string[] };
export type Carousel = { slides: { index: number; headline: TextBlock; body: TextBlock }[]; caption: TextBlock; cta: TextBlock; disclosure: string; language: string };
export type Readiness = { current_ids: { asset_version_id: string | null; research_version_id: string | null; qa_report_id: string | null; render_run_id: string | null }; score: number | null; gate: string; summary: string; disclaimer: string; components: { id: string; label: string; score: number | null; max_points: number; status: string; reason: string; suggestion: string | null }[]; blockers: { code: string; message: string }[] };
export type Connection = { id: string; influencer_id: string; username: string; account_id: string; version: number; api_version: string };
export type Accounts = { connections: Connection[]; revocations: { connection_id: string }[] };
export type StudioData = { identity: Identity; overview: Overview; influencers: Influencer[]; categories: Category[]; creationEnabled: boolean; accounts: Accounts; dependencies: Record<string, boolean> };
export type AccountIdentity = { email: string; tenant_id: string; tenant_name: string; roles: string[]; expires_at: string };
export class SignInRequired extends Error {}

export function workflowOutputFormat(run: Workflow): "VIDEO" | "CAROUSEL" {
  if (run.output_purpose != null && run.output_purpose !== "VIDEO_OUTLINE") throw new Error("The saved output purpose could not be verified. Refresh before continuing.");
  const intent = run.production_intent;
  if (intent === null || intent === undefined) {
    if (run.output_purpose === "VIDEO_OUTLINE") throw new Error("The video story is missing its saved creation mode. Refresh before continuing.");
    return "CAROUSEL";
  }
  if (typeof intent !== "object" || Array.isArray(intent) || Object.keys(intent).length !== 4 ||
    !["AUTO", "CEO"].includes(intent.creation_mode) || !["VIDEO", "CAROUSEL"].includes(intent.preferred_output_format) ||
    typeof intent.profile_id !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(intent.profile_id) ||
    !Number.isSafeInteger(intent.profile_version) || intent.profile_version < 1) throw new Error("The saved creation mode could not be verified. Refresh before continuing.");
  if (run.output_purpose === "VIDEO_OUTLINE" && intent.preferred_output_format !== "VIDEO") throw new Error("The video story does not match its saved creation mode. Refresh before continuing.");
  return intent.preferred_output_format;
}

export async function accountRequest(action: "login" | "setup" | "logout" | "session", body?: unknown, signal?: AbortSignal): Promise<AccountIdentity | null> {
  const response = await fetch(`/api/internal/auth/${action}`, { method: action === "session" ? "GET" : "POST", credentials: "same-origin", cache: "no-store", signal, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  if ([401, 403].includes(response.status) && action === "session") throw new SignInRequired("Please sign in to continue.");
  if (response.headers.get("content-type")?.split(";")[0] !== "application/json") throw new Error("Sign-in is temporarily unavailable. Please try again.");
  const value: unknown = await response.json();
  if (!response.ok) {
    const detail = value && typeof value === "object" && "detail" in value && typeof value.detail === "string" ? value.detail : "Could not sign in. Please try again.";
    throw new Error(detail);
  }
  if (action === "logout") return null;
  if (!value || typeof value !== "object" || !("email" in value) || typeof value.email !== "string" || !("tenant_id" in value) || typeof value.tenant_id !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value.tenant_id) || !("tenant_name" in value) || typeof value.tenant_name !== "string" || !("roles" in value) || !Array.isArray(value.roles) || !value.roles.every(role => typeof role === "string") || !("expires_at" in value) || typeof value.expires_at !== "string" || !Number.isFinite(Date.parse(value.expires_at)) || Date.parse(value.expires_at) <= Date.now()) throw new Error("The workspace returned an invalid sign-in response.");
  return value as AccountIdentity;
}

export function accountSession(identity: AccountIdentity): Session {
  return { tenant: identity.tenant_id, token: "", email: identity.email, expiresAt: identity.expires_at };
}

export function currentConnections(accounts: Accounts) {
  return accounts.connections.filter(row => !accounts.revocations.some(revoked => revoked.connection_id === row.id) && !accounts.connections.some(other => other.account_id === row.account_id && other.version > row.version));
}
export function label(value: string) { return value.toLowerCase().replaceAll("_", " ").replace(/^./, first => first.toUpperCase()); }
export function stateTone(state: string) { return ["BLOCKED", "FAILED", "REJECTED"].includes(state) ? "danger" : state === "APPROVED" || state === "PUBLISHED" ? "success" : state.includes("AWAITING") || state === "REVISION_REQUIRED" ? "warning" : "neutral"; }
export function initials(name: string) { return name.trim().split(/\s+/).slice(0, 2).map(part => part[0] ?? "").join("").toUpperCase(); }

export async function request<T>(session: Session, path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api/internal/${path}`, { method, cache: "no-store", signal,
    credentials: "same-origin", headers: { ...(session.token ? { Authorization: `Bearer ${session.token}` } : {}), "X-Tenant-ID": session.tenant, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body) });
  if (response.status === 401 && !session.token) {
    if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent("mediaos:session-expired", { detail: { tenant: session.tenant } }));
    throw new SignInRequired("Your session expired. Sign in again to continue.");
  }
  if (response.headers.get("content-type")?.split(";")[0] !== "application/json") throw new Error("The workspace returned an unreadable response. Please refresh.");
  const data = await response.json();
  if (!response.ok) throw new Error(data && typeof data === "object" && typeof data.detail === "string" ? data.detail : `Request failed (${response.status}).`);
  return data as T;
}

export function carouselFrom(artifacts: Artifacts, run: Workflow): Carousel | null {
  const payload = artifacts.content_asset_versions?.find(row => row.id === run.asset_version_id)?.payload;
  return payload && Array.isArray(payload.slides) ? payload as unknown as Carousel : null;
}
