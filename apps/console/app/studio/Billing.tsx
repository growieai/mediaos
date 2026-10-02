"use client";
import { useEffect, useRef, useState } from "react";
import Icon from "./Icons";
import { closePaddleCheckout, openPaddleCheckout } from "./paddleCheckout";
import { label, request, type Influencer, type Session } from "./types";

type Slot = { influencer_id: string; plan: "FREE" | "PAID" | "OWNER"; active: boolean; carousel_used: number; video_used: number; carousel_limit: number | null; video_limit: number | null; video_seconds: number | null; resets_at: string | null };
type Summary = { schema_version: 1; status: "UNENROLLED" | "ENROLLED" | "OWNER_EXEMPT"; checkout_ready: boolean; checkout_client_token: string | null; environment: "sandbox" | "live"; reason: string | null; plan: { monthly_price_cents: number; currency: "USD"; free_carousels: number; free_video_trial: number; free_video_seconds: number; paid_carousels: number; paid_videos: number; paid_video_seconds: number }; influencers: Slot[] };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const count = (value: unknown) => typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
export function checkedBilling(value: unknown): Summary {
  if (!object(value) || value.schema_version !== 1 || !["UNENROLLED", "ENROLLED", "OWNER_EXEMPT"].includes(String(value.status)) || typeof value.checkout_ready !== "boolean" || !(value.checkout_client_token === null || typeof value.checkout_client_token === "string") || value.checkout_ready && typeof value.checkout_client_token !== "string" || !["sandbox", "live"].includes(String(value.environment)) || !(value.reason === null || typeof value.reason === "string") || !object(value.plan) || value.plan.monthly_price_cents !== 4900 || value.plan.currency !== "USD" || !["free_carousels", "free_video_trial", "free_video_seconds", "paid_carousels", "paid_videos", "paid_video_seconds"].every(key => count(value.plan && (value.plan as Record<string, unknown>)[key])) || !Array.isArray(value.influencers)) throw new Error("The plan response could not be validated.");
  for (const slot of value.influencers) if (!object(slot) || typeof slot.influencer_id !== "string" || !["FREE", "PAID", "OWNER"].includes(String(slot.plan)) || typeof slot.active !== "boolean" || !count(slot.carousel_used) || !count(slot.video_used) || !["carousel_limit", "video_limit", "video_seconds"].every(key => slot[key] === null || count(slot[key])) || !(slot.resets_at === null || typeof slot.resets_at === "string" && Number.isFinite(Date.parse(slot.resets_at)))) throw new Error("The usage response could not be validated.");
  return value as Summary;
}

export default function Billing({ session, creators, admin }: { session: Session; creators: Influencer[]; admin: boolean }) {
  const [summary, setSummary] = useState<Summary | null>(null); const [error, setError] = useState("");
  const [busy, setBusy] = useState(false); const [notice, setNotice] = useState(""); const [revision, setRevision] = useState(0); const operation = useRef<string | null>(null); const lock = useRef(false);
  const scope = useRef<AbortController | null>(null); const identity = `${session.tenant}:${session.token}`;
  useEffect(() => { const controller = new AbortController(); scope.current = controller; setSummary(null); setError(""); setBusy(false); lock.current = false;
    void request<unknown>(session, "billing/summary", "GET", undefined, controller.signal).then(value => { if (!controller.signal.aborted && scope.current === controller) setSummary(checkedBilling(value)); }).catch(cause => { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not load the plan."); });
    return () => { controller.abort(); closePaddleCheckout(); };
  }, [identity, revision]);
  useEffect(() => { operation.current = null; setNotice(""); }, [identity]);
  async function checkout() {
    const controller = scope.current; if (!controller || controller.signal.aborted || lock.current || !summary?.checkout_ready || !summary.checkout_client_token || !admin) return;
    const active = () => scope.current === controller && !controller.signal.aborted;
    lock.current = true; setBusy(true); setError(""); setNotice(""); operation.current ??= crypto.randomUUID();
    try {
      const result = await request<{ status: string; transaction_id: string | null; amount_cents: number; currency: string; interval: string; quantity: number }>(session, "billing/checkout", "POST", { idempotency_key: operation.current }, controller.signal);
      if (!active()) return;
      if (result.amount_cents !== 4900 || result.currency !== "USD" || result.interval !== "month" || result.quantity !== 1) throw new Error("Checkout terms could not be validated.");
      if (result.status === "COMPLETED") { operation.current = null; setNotice("The previous payment was confirmed. Refresh usage before adding another influencer."); return; }
      if (result.status === "FAILED") { operation.current = null; throw new Error("Checkout failed before a payment could start. You can try again."); }
      if (result.status !== "READY" || !result.transaction_id) throw new Error(result.status === "UNKNOWN_OUTCOME" ? "Paddle could not confirm this checkout. Contact the administrator before starting another payment." : "This checkout is not ready. No payment was confirmed.");
      await openPaddleCheckout(summary.environment, summary.checkout_client_token, result.transaction_id, active);
      if (active()) setNotice("Complete payment in Paddle. Allowances update only after a verified server notification; refresh usage afterward.");
    } catch (cause) { if (active()) setError(cause instanceof Error ? cause.message : "Could not open checkout."); }
    finally { if (active()) { lock.current = false; setBusy(false); } }
  }
  const enrolled = summary?.status === "ENROLLED";
  return <><div className="page-heading"><div><span className="eyebrow">ROOM FOR YOUR NEXT CREATOR</span><h1>Plan & usage</h1><p>{enrolled ? "Your workspace allowances and subscription terms." : "Your pilot workspace allowances. Public launch pricing is under review."}</p></div><button className="button secondary" disabled={busy} onClick={() => setRevision(value => value + 1)}>Refresh usage</button></div>
    {notice && <p className="notice" role="status">{notice}</p>}{error && <p className="notice error" role="alert">{error}</p>}{!summary && !error && <p role="status">Loading your plan…</p>}
    {summary && <><div className="notice"><Icon name="shield"/><div><strong>{summary.status === "OWNER_EXEMPT" ? "Platform owner · subscription included" : summary.status === "UNENROLLED" ? "Internal workspace · billing not enrolled" : "Your influencer allowances"}</strong><p>{summary.status === "OWNER_EXEMPT" ? "Your subscription is included. Generation availability and approval requirements still apply." : summary.status === "UNENROLLED" ? "This internal workspace is not enrolled in a customer plan." : "Usage is checked on the server before generation starts."}</p></div></div>
      <div className="agent-grid plan-grid"><section className="surface agent-card"><span className="eyebrow">YOUR FIRST INFLUENCER</span><h2>Free</h2><p>{summary.plan.free_carousels} carousels each month</p><p>One {summary.plan.free_video_seconds}-second trial video</p><small>Proposed starter allowance · the video trial does not renew monthly.</small></section><section className="surface agent-card"><span className="eyebrow">EACH ADDITIONAL INFLUENCER</span><h2>{enrolled ? <>$49 <small>/ month</small></> : "Pricing in review"}</h2><p>{summary.plan.paid_carousels} carousels + {summary.plan.paid_videos} videos each month</p><p>Videos up to {summary.plan.paid_video_seconds} seconds</p><small>{enrolled ? "Allowances do not roll over. Taxes appear before payment. Provider and platform availability still apply." : "Pilot allowance proposal, not a paid offer. Final prices and limits will be shown before enrollment."}</small></section></div>
      <p className="notice" role="status">{summary.checkout_ready ? "Paddle checkout is configured. Review the monthly subscription and any tax in the secure payment window." : "Payments are not enabled for this workspace. Drafting cannot initiate a subscription charge."} {summary.environment === "sandbox" && "Paddle is in sandbox mode."}{!admin && " Subscription changes require the billing account owner."}</p>
      {summary.checkout_ready && admin && <button className="button primary" disabled={busy} onClick={() => void checkout()}>{busy ? "Preparing checkout..." : "Add a paid influencer - $49 / month"}</button>}
      <div className="section-heading"><h2>Influencer usage</h2></div><div className="agent-grid">{summary.influencers.map(slot => <article key={slot.influencer_id} className="surface agent-card"><span className={`pill ${slot.active ? "success" : "warning"}`}>{label(slot.plan)} · {slot.active ? "Active" : "Subscription required"}</span><h3>{creators.find(creator => creator.id === slot.influencer_id)?.name ?? "Workspace influencer"}</h3><p>{slot.carousel_used} / {slot.carousel_limit ?? "unlimited"} carousels</p><p>{slot.video_used} / {slot.video_limit ?? "unlimited"} videos</p>{slot.resets_at && <small>Monthly period ends {new Date(slot.resets_at).toLocaleDateString()}. The free video trial is lifetime.</small>}</article>)}</div>
      {!summary.influencers.length && <p className="muted">No enrolled influencer allowances yet.</p>}
    </>}
  </>;
}
