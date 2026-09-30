"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

type JsonRequest = <T>(path: string, method?: string, body?: unknown, signal?: AbortSignal) => Promise<T>;
type Workflow = { id: string; state: string; asset_version_id: string | null; research_version_id: string | null; qa_report_id: string | null };
type Block = { id: string; role: "HOOK" | "BODY" | "TAKEAWAY" | "CTA" | "DISCLOSURE"; kind: "FACT" | "CREATIVE"; text: string; fact_ids: string[] };
type Brief = { audience: string; objective: string; angle: string; language: string; target_duration_seconds: number; disclosure: string; uncertainty: string[]; opportunity_context: unknown };
type Plan = {
  id: string; version: number; status: string; plan_hash: string | null; current: boolean;
  asset_version_id: string; research_version_id: string; qa_report_id: string;
  payload: { schema_version: 1; brief: Brief; script: { schema_version: 2; text: string; language: string; disclosure: string; blocks: Block[]; shots: { block_id: string; kind: "PRESENTER" | "FACT_CARD"; purpose: string; overlay_text: string | null }[] }; validation: { status: "PASS" | "BLOCKED" | "REVISION_REQUIRED"; findings: { code: string; message: string; field?: string }[]; estimated_duration_seconds: number; creative_review_required: string[]; notice: string } } | null;
  model_attempt?: { status: string; error_category: string | null; expected_max_cost: string | number } | null;
  approvals: unknown[]; steps: unknown[];
};
export type VideoAllowance = { schema_version: 1; status: "UNENROLLED" | "ENROLLED" | "OWNER_EXEMPT"; plan: "FREE" | "PAID" | "OWNER" | null; max_duration_seconds: number; max_narration_characters: number | null; remaining: number | null; reservation_status: "RESERVED" | "SETTLED" | "RELEASED" | "UNKNOWN_OUTCOME" | null; can_plan: boolean; can_use_paid_model: boolean; can_generate: boolean; platform_managed: boolean; blockers: { code: string; message: string }[] };
type Collection = { schema_version: 1; defaults: Omit<Brief, "uncertainty" | "opportunity_context">; facts: { id: string; statement: string; fact_type: string; grant: unknown }[]; plans: Plan[]; allowance: VideoAllowance; generation: { mode: "mock" | "model-opt-in"; notice: string; configured: boolean; policy_id: string | null; policy_limit_usd: string | null } };
export type VideoEstimate = { schema_version: 1; characters: number; estimated_duration_seconds: number; measured_duration_seconds: number | null; speech_usd: string; presenter_usd: string; total_usd: string; profile_id: string | null; policy_id: string | null; eligible: boolean; blockers: string[]; notice: string; execution_enabled?: boolean };
type Props = { run: Workflow; operator: boolean; approver: boolean; json: JsonRequest; profileId: string; configurationKey: string; onPrepared: (mediaId: string) => Promise<void>; onPlansChanged?: (hasPlans: boolean) => Promise<void> };
const emptyChecks = () => ({ evidence: false, story: false, shot_plan: false, disclosure: false });
const emptyFields = { audience: "", objective: "", angle: "", target_duration_seconds: "30" };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const stringList = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === "string");
const nonempty = (value: unknown): value is string => typeof value === "string" && !!value.trim();

function checkedPlan(value: unknown): Plan {
  if (!object(value) || !nonempty(value.id) || !Number.isSafeInteger(value.version) || Number(value.version) < 1 || !["CREATED", "AWAITING_APPROVAL", "BLOCKED", "REVISION_REQUIRED", "APPROVED", "REJECTED", "FAILED"].includes(String(value.status)) || typeof value.current !== "boolean" || ![value.asset_version_id, value.research_version_id, value.qa_report_id].every(nonempty) || !Array.isArray(value.approvals) || !Array.isArray(value.steps)) throw new Error("The saved video plan could not be validated. Refresh before reviewing it.");
  if (value.model_attempt !== undefined && value.model_attempt !== null && (!object(value.model_attempt) || !nonempty(value.model_attempt.status) || !(value.model_attempt.error_category === null || typeof value.model_attempt.error_category === "string") || !/^(?:\d+)(?:\.\d+)?$/.test(String(value.model_attempt.expected_max_cost)))) throw new Error("The saved script model attempt could not be verified.");
  if (value.payload === null && value.plan_hash === null && ["CREATED", "FAILED"].includes(String(value.status))) return value as Plan;
  if (!/^[0-9a-f]{64}$/.test(String(value.plan_hash)) || ["CREATED", "FAILED"].includes(String(value.status)) || !object(value.payload) || value.payload.schema_version !== 1 || !object(value.payload.brief) || !object(value.payload.script) || !object(value.payload.validation)) throw new Error("The saved video plan could not be validated. Refresh before reviewing it.");
  const { brief, script, validation } = value.payload;
  if (![brief.audience, brief.objective, brief.language, brief.disclosure].every(nonempty) || !stringList(brief.uncertainty) || typeof brief.angle !== "string" || !Number.isSafeInteger(brief.target_duration_seconds) || Number(brief.target_duration_seconds) < 5 || Number(brief.target_duration_seconds) > 60 || script.schema_version !== 2 || ![script.text, script.language, script.disclosure].every(nonempty) || !Array.isArray(script.blocks) || !script.blocks.length || !Array.isArray(script.shots) || !["PASS", "BLOCKED", "REVISION_REQUIRED"].includes(String(validation.status)) || !Number.isFinite(validation.estimated_duration_seconds) || !stringList(validation.creative_review_required) || typeof validation.notice !== "string" || !Array.isArray(validation.findings) || !validation.findings.every(item => object(item) && nonempty(item.code) && nonempty(item.message))) throw new Error("The video script or validation result is incomplete.");
  const ids = new Set<string>();
  for (const block of script.blocks) {
    if (!object(block) || !nonempty(block.id) || ids.has(block.id) || !["HOOK", "BODY", "TAKEAWAY", "CTA", "DISCLOSURE"].includes(String(block.role)) || !["FACT", "CREATIVE"].includes(String(block.kind)) || !nonempty(block.text) || !stringList(block.fact_ids)) throw new Error("The exact spoken blocks could not be validated.");
    ids.add(block.id);
  }
  if (!script.shots.every(shot => object(shot) && typeof shot.block_id === "string" && ids.has(shot.block_id) && ["PRESENTER", "FACT_CARD"].includes(String(shot.kind)) && nonempty(shot.purpose) && (shot.overlay_text === null || typeof shot.overlay_text === "string")) || validation.creative_review_required.some(id => !ids.has(id))) throw new Error("The shot plan or creative review is incomplete.");
  const orderedBlocks = script.blocks;
  if (script.text !== orderedBlocks.map(block => block.text).join("\n") || script.shots.length !== orderedBlocks.length || script.shots.some((shot, index) => shot.block_id !== orderedBlocks[index].id) || orderedBlocks.at(-1)?.role !== "DISCLOSURE" || orderedBlocks.at(-1)?.text !== script.disclosure || script.disclosure !== brief.disclosure) throw new Error("The exact narration, disclosure and ordered shots do not match. Refresh the plan before review.");
  return value as Plan;
}

function checkedCollection(value: unknown): Collection {
  if (!object(value) || value.schema_version !== 1 || !object(value.defaults) || ![value.defaults.audience, value.defaults.objective, value.defaults.language, value.defaults.disclosure].every(nonempty) || typeof value.defaults.angle !== "string" || typeof value.defaults.target_duration_seconds !== "number" || !Array.isArray(value.plans) || !Array.isArray(value.facts) || !value.facts.every(fact => object(fact) && nonempty(fact.id) && nonempty(fact.statement) && typeof fact.fact_type === "string") || !object(value.generation) || !nonempty(value.generation.mode) || typeof value.generation.notice !== "string") throw new Error("Video planning is unavailable. Refresh the approved story before continuing.");
  if (!["mock", "model-opt-in"].includes(value.generation.mode) || typeof value.generation.configured !== "boolean" || !(value.generation.policy_id === null || typeof value.generation.policy_id === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value.generation.policy_id)) || !(value.generation.policy_limit_usd === null || typeof value.generation.policy_limit_usd === "string" && /^\d+(?:\.\d+)?$/.test(value.generation.policy_limit_usd))) throw new Error("The script generation policy could not be verified. Refresh before drafting.");
  const allowance = value.allowance;
  if (!object(allowance) || allowance.schema_version !== 1 || !["UNENROLLED", "ENROLLED", "OWNER_EXEMPT"].includes(String(allowance.status)) || !(allowance.plan === null || ["FREE", "PAID", "OWNER"].includes(String(allowance.plan))) || !Number.isSafeInteger(allowance.max_duration_seconds) || Number(allowance.max_duration_seconds) < 5 || Number(allowance.max_duration_seconds) > 60 || ![allowance.max_narration_characters, allowance.remaining].every(item => item === null || Number.isSafeInteger(item) && Number(item) >= 0) || !(allowance.reservation_status === null || ["RESERVED", "SETTLED", "RELEASED", "UNKNOWN_OUTCOME"].includes(String(allowance.reservation_status))) || ![allowance.can_plan, allowance.can_use_paid_model, allowance.can_generate, allowance.platform_managed].every(item => typeof item === "boolean") || !Array.isArray(allowance.blockers) || !allowance.blockers.every(item => object(item) && nonempty(item.code) && nonempty(item.message)) || !Number.isSafeInteger(value.defaults.target_duration_seconds) || Number(value.defaults.target_duration_seconds) < 5 || Number(value.defaults.target_duration_seconds) > Number(allowance.max_duration_seconds)) throw new Error("The current video allowance could not be verified. Refresh before drafting.");
  return { ...value, plans: value.plans.map(checkedPlan).sort((a, b) => b.version - a.version) } as Collection;
}

function checkedEstimate(value: unknown, profileId: string): VideoEstimate {
  if (!object(value) || value.schema_version !== 1 || value.profile_id !== profileId || !Number.isSafeInteger(value.characters) || Number(value.characters) < 0 || !Number.isFinite(value.estimated_duration_seconds) || !(value.measured_duration_seconds === null || typeof value.measured_duration_seconds === "number" && Number.isFinite(value.measured_duration_seconds)) || ![value.speech_usd, value.presenter_usd, value.total_usd].every(amount => typeof amount === "string" && /^\d+(?:\.\d+)?$/.test(amount)) || typeof value.eligible !== "boolean" || !stringList(value.blockers) || typeof value.notice !== "string") throw new Error("A current cost estimate is unavailable.");
  return value as VideoEstimate;
}

export default function VideoPlanning({ run, operator, approver, json, profileId, configurationKey, onPrepared, onPlansChanged }: Props) {
  const [collection, setCollection] = useState<Collection | null>(null);
  const [fields, setFields] = useState(emptyFields);
  const [planId, setPlanId] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [checks, setChecks] = useState(emptyChecks);
  const [creativeChecked, setCreativeChecked] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [estimate, setEstimate] = useState<{ identity: string; data: VideoEstimate } | null>(null);
  const [estimateError, setEstimateError] = useState("");
  const [estimateRevision, setEstimateRevision] = useState(0);
  const [modelSpendAcknowledgement, setModelSpendAcknowledgement] = useState<string | null>(null);
  const scope = useMemo(() => ({}), [run.id, run.state, run.asset_version_id, run.research_version_id, run.qa_report_id, operator, approver, json]);
  const active = useRef<object | null>(scope); active.current = scope;
  const abort = useRef<AbortController | null>(null);
  const inFlight = useRef<object | null>(null);
  const keys = useRef(new Map<string, string>());
  const prepared = useRef(onPrepared); prepared.current = onPrepared;
  const plansChanged = useRef(onPlansChanged); plansChanged.current = onPlansChanged;
  const validScope = () => active.current === scope && !!abort.current && !abort.current.signal.aborted;
  const keyFor = (signature: string) => { if (!keys.current.has(signature)) keys.current.set(signature, crypto.randomUUID()); return keys.current.get(signature)!; };

  const load = useCallback(async (preferred?: string, initialize = false, signal?: AbortSignal) => {
    let data: Collection;
    try { data = checkedCollection(await json(`workflow-runs/${run.id}/video-plans`, "GET", undefined, signal ?? abort.current?.signal)); }
    catch (error) { if (active.current === scope && !(signal ?? abort.current?.signal)?.aborted) { setCollection(null); setModelSpendAcknowledgement(null); } throw error; }
    if (active.current !== scope || (signal ?? abort.current?.signal)?.aborted) return;
    setCollection(data); setEstimateRevision(old => old + 1); setPlanId(old => data.plans.some(plan => plan.id === preferred) ? preferred! : data.plans.some(plan => plan.id === old) ? old : data.plans[0]?.id ?? "");
    if (initialize) setFields({ audience: data.defaults.audience, objective: data.defaults.objective, angle: data.defaults.angle, target_duration_seconds: String(data.defaults.target_duration_seconds) });
    await plansChanged.current?.(data.plans.length > 0);
  }, [json, run.id, scope]);

  useEffect(() => {
    const controller = new AbortController(); abort.current = controller; active.current = scope;
    inFlight.current = null; keys.current.clear(); setCollection(null); setPlanId(""); setFields(emptyFields); setLoading(true); setBusy(false); setMessage(""); setChecks(emptyChecks()); setCreativeChecked([]); setComment(""); setEstimate(null); setEstimateError(""); setModelSpendAcknowledgement(null);
    load(undefined, true, controller.signal).catch(error => { if (active.current === scope && !controller.signal.aborted) setMessage(error instanceof Error ? error.message : "Could not load video plans."); }).finally(() => { if (active.current === scope && !controller.signal.aborted) setLoading(false); });
    return () => { controller.abort(); if (active.current === scope) active.current = null; };
  }, [load, scope]);

  const plan = collection?.plans.find(item => item.id === planId);
  const exact = !!plan && plan.current && plan.version === collection?.plans[0]?.version && run.state === "APPROVED" && plan.asset_version_id === run.asset_version_id && plan.research_version_id === run.research_version_id && plan.qa_report_id === run.qa_report_id;
  const planIdentity = plan ? `${plan.id}:${plan.plan_hash}:${plan.status}:${exact}` : "";
  const estimateIdentity = plan ? `${plan.id}:${plan.plan_hash}:${profileId}:${configurationKey}` : "";
  const currentEstimate = estimate?.identity === estimateIdentity ? estimate.data : null;
  const creativeBlocks = plan?.payload?.script.blocks.filter(block => block.kind === "CREATIVE" && block.role !== "DISCLOSURE") ?? [];
  const allCreative = creativeBlocks.every(block => creativeChecked.includes(block.id));
  const passed = plan?.payload?.validation.status === "PASS";
  const canReview = approver && exact && plan?.status === "AWAITING_APPROVAL";
  const canApprove = canReview && passed && Object.values(checks).every(Boolean) && allCreative && !!comment.trim();
  const canPrepare = operator && exact && passed && plan?.status === "APPROVED" && !!profileId;
  const generationIdentity = collection ? `${collection.generation.mode}:${collection.generation.configured}:${collection.generation.policy_id}:${collection.generation.policy_limit_usd}` : "";
  const allowanceIdentity = JSON.stringify(collection?.allowance ?? null);
  const draftIdentity = `${generationIdentity}:${allowanceIdentity}:${JSON.stringify(fields)}`;
  const modelMode = collection?.generation.mode === "model-opt-in";
  const modelConfigured = collection?.generation.configured === true && collection.generation.policy_id !== null && collection.generation.policy_limit_usd !== null && Number(collection.generation.policy_limit_usd) > 0;
  const modelAllowed = collection?.allowance.can_use_paid_model === true;
  const allowModelSpend = modelMode && modelConfigured && modelAllowed && modelSpendAcknowledgement === draftIdentity;
  const view = useMemo(() => ({}), [scope, planIdentity, profileId, configurationKey, canApprove, canPrepare, JSON.stringify(checks), JSON.stringify(creativeChecked), comment, JSON.stringify(fields), generationIdentity, allowanceIdentity, modelSpendAcknowledgement]);
  const activeView = useRef(view); activeView.current = view;

  useEffect(() => { setChecks(emptyChecks()); setCreativeChecked([]); setComment(""); }, [planIdentity]);
  useEffect(() => { setModelSpendAcknowledgement(null); }, [draftIdentity]);
  useEffect(() => {
    const controller = new AbortController(); setEstimate(null); setEstimateError("");
    if (plan?.payload && profileId) void json(`video-plans/${plan.id}/estimates/${profileId}`, "GET", undefined, controller.signal).then(value => {
      const data = checkedEstimate(value, profileId);
      if (active.current === scope && !controller.signal.aborted) setEstimate({ identity: estimateIdentity, data });
    }).catch(error => { if (active.current === scope && !controller.signal.aborted) setEstimateError(error instanceof Error ? error.message : "Could not estimate this plan."); });
    return () => controller.abort();
  }, [json, scope, estimateIdentity, estimateRevision, plan?.id, profileId]);

  async function action(work: () => Promise<void>) {
    if (!validScope() || activeView.current !== view || inFlight.current || loading) return;
    const task = {}; inFlight.current = task; setBusy(true); setMessage("");
    try { await work(); } catch (error) { if (validScope()) setMessage(error instanceof Error ? error.message : "Could not confirm the saved action. Refresh before retrying."); }
    finally { if (inFlight.current === task) { inFlight.current = null; if (validScope()) setBusy(false); } }
  }
  const input = { audience: fields.audience.trim(), objective: fields.objective.trim(), angle: fields.angle.trim(), target_duration_seconds: Number(fields.target_duration_seconds) };
  const plainFields = ![input.audience, input.objective, input.angle].some(value => /[\u0000-\u001f\u007f]/.test(value));
  const durationReady = !!collection && Number.isInteger(input.target_duration_seconds) && input.target_duration_seconds >= 5 && input.target_duration_seconds <= collection.allowance.max_duration_seconds;
  const draftReady = operator && run.state === "APPROVED" && collection?.allowance.can_plan === true && (!modelMode || allowModelSpend) && plainFields && input.audience.length > 0 && input.audience.length <= 250 && input.objective.length > 0 && input.objective.length <= 250 && input.angle.length <= 500 && durationReady;

  return <section aria-label="Video story planning">
    <h3>1. Plan and approve the story</h3>
    <p>Your approved audience, purpose and source evidence are ready. Draft a short speaking script, review it, then prepare the voice preview.</p>
    {collection && <p className="notice" role="status">{collection.generation.mode === "mock" ? "Template drafting · no live AI writing call. " : "Drafting mode: " + collection.generation.mode + ". "}{collection.generation.notice}</p>}
    {loading && <p role="status">Loading saved video plans…</p>}
    {collection && <section aria-label="Current video allowance"><p>Current video limit: {collection.allowance.max_duration_seconds} seconds{collection.allowance.max_narration_characters !== null ? ` · up to ${collection.allowance.max_narration_characters} narration characters` : ""}.{collection.allowance.remaining !== null ? ` Remaining generation units: ${collection.allowance.remaining}.` : ""} Planning does not reserve audio or video generation.</p>{collection.allowance.blockers.map(blocker => <p className="notice" key={blocker.code}>{blocker.message}</p>)}</section>}
    {message && <p className="notice" role="status">{message}</p>}
    <button disabled={busy || loading} onClick={() => action(() => load())}>Refresh video plans</button>
    {operator && <details open={!collection?.plans.length}><summary>Draft a new video story</summary><form onSubmit={event => { event.preventDefault(); if (!draftReady) return; void action(async () => {
      const body = { ...input, allow_model_spend: allowModelSpend, model_policy_id: allowModelSpend ? collection!.generation.policy_id : null, model_policy_limit_usd: allowModelSpend ? collection!.generation.policy_limit_usd : null };
      setModelSpendAcknowledgement(null);
      const saved = checkedPlan(await json(`workflow-runs/${run.id}/video-plans`, "POST", { ...body, idempotency_key: keyFor(`draft:${JSON.stringify(body)}`) }, abort.current?.signal));
      if (!validScope()) return; await load(saved.id); if (validScope()) setMessage(saved.payload ? "Video plan saved with independent validation. Review the exact script and shots before approving." : "Draft attempt saved without a complete script. Inspect its status and refresh before any recovery.");
    }); }}><fieldset disabled={busy || loading || run.state !== "APPROVED"}>
      <p><strong>{fields.target_duration_seconds}-second story for {fields.audience || "your audience"}</strong><br/>{fields.objective}</p>
      <details><summary>Customize video direction · optional</summary>
      <label>Who is this video for?<input maxLength={250} required value={fields.audience} onChange={event => setFields(old => ({ ...old, audience: event.target.value }))}/></label>
      <label>What should the viewer understand or do?<input maxLength={250} required value={fields.objective} onChange={event => setFields(old => ({ ...old, objective: event.target.value }))}/></label>
      <label>Story angle (optional)<input maxLength={500} value={fields.angle} onChange={event => setFields(old => ({ ...old, angle: event.target.value }))}/></label>
      <label>Target length in seconds<input type="number" min={5} max={collection?.allowance.max_duration_seconds ?? 60} step={1} required value={fields.target_duration_seconds} onChange={event => setFields(old => ({ ...old, target_duration_seconds: event.target.value }))}/></label>
      </details>
      <p>Planning uses the approved source evidence and does not generate audio or video.</p>
      {modelMode ? <><p>The administrator policy caps one script model call at {collection?.generation.policy_limit_usd === null ? "an unavailable amount" : `US$${collection?.generation.policy_limit_usd}`}. This is a spending cap, not an estimated price. A failed draft can still incur a provider charge.</p>{!modelConfigured && <p className="notice">An administrator must enable model execution and a current script spending policy before drafting.</p>}{!modelAllowed && <p className="notice">The current workspace allowance does not permit a paid script model call.</p>}<label><input type="checkbox" disabled={!modelConfigured || !modelAllowed} checked={allowModelSpend} onChange={event => setModelSpendAcknowledgement(event.target.checked ? draftIdentity : null)}/>Authorize one script model call under the current administrator policy</label></> : <p>Template drafting makes no paid model call.</p>}
      {!!collection?.plans.length && <p>A new plan version needs fresh review. Media tied to an earlier plan becomes historical; prior provider spend is not refunded.</p>}
      {!plainFields && <p className="notice">Keep the audience, objective and angle on one line without control characters.</p>}
      {collection && !durationReady && <p className="notice">Choose a target from 5 to {collection.allowance.max_duration_seconds} seconds. Source facts and disclosure must remain complete; shorter timing never removes their qualifications.</p>}
      <button disabled={!draftReady}>Draft video plan</button>
      {!!collection?.plans.length && <button type="button" onClick={() => { if (!validScope() || activeView.current !== view || inFlight.current) return; for (const key of keys.current.keys()) if (key.startsWith("draft:")) keys.current.delete(key); setModelSpendAcknowledgement(null); setMessage("The next draft will create a fresh version and require new review. In model mode, it also needs a new spending acknowledgment and may incur another charge."); }}>Start a fresh draft attempt</button>}
    </fieldset></form></details>}
    {run.state !== "APPROVED" && <p>Approve the exact sourced content before preparing its video story.</p>}
    {!!collection?.facts.length && <details><summary>Source facts available to this story</summary>{collection.facts.map(fact => <p key={fact.id}><strong>{fact.id} · {fact.fact_type}</strong><br/>{fact.statement}</p>)}</details>}
    <label>Saved video plan<select disabled={busy || loading} value={planId} onChange={event => setPlanId(event.target.value)}><option value="">Choose a saved plan</option>{collection?.plans.map(item => <option key={item.id} value={item.id}>Version {item.version} · {item.status}{!item.current ? " · Historical" : ""}</option>)}</select></label>
    {plan && !plan.payload && <article><h4>Version {plan.version} · {plan.status}</h4><p>This draft has no complete, validated script. Script approval and media preparation are unavailable.</p>{plan.model_attempt && <p>Script model attempt: {plan.model_attempt.status}{plan.model_attempt.error_category ? ` · ${plan.model_attempt.error_category}` : ""}. Reserved cap: US${plan.model_attempt.expected_max_cost}.</p>}<p>Refresh to inspect saved progress before retrying. An uncertain provider outcome requires administrator reconciliation; a new draft may incur another charge.</p><details><summary>Saved draft progress</summary><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify({ steps: plan.steps, model_attempt: plan.model_attempt }, null, 2)}</pre></details></article>}
    {plan?.payload && <article>
      <h4>Version {plan.version} · {plan.status}</h4>
      {!exact && <p className="notice">Historical or unapproved parent revisions. Create and review a current video plan before preparing media.</p>}
      <p><strong>{plan.payload.brief.angle}</strong><br/>{plan.payload.brief.objective}</p>
      <p>For {plan.payload.brief.audience} · {plan.payload.script.language.toUpperCase()} · target {plan.payload.brief.target_duration_seconds}s · estimated {plan.payload.validation.estimated_duration_seconds.toFixed(1)}s. Actual speech duration is checked after audition.</p>
      {!!plan.payload.brief.uncertainty.length && <><h4>Source qualifications and uncertainty</h4><ul>{plan.payload.brief.uncertainty.map((item, index) => <li key={index}>{item}</li>)}</ul></>}
      <ol aria-label="Exact spoken script">{plan.payload.script.blocks.map(block => <li key={block.id}><strong>{block.role} · {block.kind === "FACT" ? "Source-backed fact" : "Creative wording"}</strong><p style={{ whiteSpace: "pre-wrap" }}>{block.text}</p>{!!block.fact_ids.length && <small>Evidence: {block.fact_ids.join(", ")}</small>}</li>)}</ol>
      <details><summary>Complete narration including AI disclosure</summary><p style={{ whiteSpace: "pre-wrap" }}>{plan.payload.script.text}</p></details>
      <h4>Shot plan</h4><ol>{plan.payload.script.shots.map((shot, index) => <li key={`${shot.block_id}:${index}`}><strong>{shot.kind === "FACT_CARD" ? "Factual cutaway" : "Presenter"}</strong> · {shot.purpose}{shot.overlay_text !== null && <p>{shot.overlay_text}</p>}</li>)}</ol>
      <h4>Independent validation: {plan.payload.validation.status}</h4><p>{plan.payload.validation.notice}</p>
      {plan.payload.validation.findings.map((finding, index) => <p className="notice" key={`${finding.code}:${index}`}><strong>{finding.code}</strong>{finding.field ? ` · ${finding.field}` : ""}: {finding.message}</p>)}
      {!passed && <p>Resolve the findings in a new plan before approval or media preparation. No audio or video has been generated.</p>}
      {approver && exact && ["AWAITING_APPROVAL", "BLOCKED", "REVISION_REQUIRED"].includes(plan.status) && <fieldset disabled={busy || loading}><legend>Review this exact script and shot plan</legend>
        {creativeBlocks.map(block => <label key={block.id}><input type="checkbox" disabled={!canReview || !passed} checked={creativeChecked.includes(block.id)} onChange={event => setCreativeChecked(old => event.target.checked ? [...old, block.id] : old.filter(id => id !== block.id))}/>I checked that this creative line adds no factual claim: “{block.text}”</label>)}
        {([["evidence", "I checked the facts, qualifications and source evidence."], ["story", "The opening, takeaway and action are useful and coherent."], ["shot_plan", "Each planned shot has a purpose and its text can be read."], ["disclosure", "The exact narration includes clear AI disclosure."]] as const).map(([key, label]) => <label key={key}><input type="checkbox" disabled={!canReview || !passed} checked={checks[key]} onChange={event => setChecks(old => ({ ...old, [key]: event.target.checked }))}/>{label}</label>)}
        <label>Script review note<textarea rows={2} maxLength={2000} value={comment} onChange={event => setComment(event.target.value)}/></label>
        <button disabled={!canApprove} onClick={() => action(async () => { if (!canApprove || !plan) return; await json(`video-plans/${plan.id}/review`, "POST", { plan_hash: plan.plan_hash, decision: "APPROVE", checks: { ...checks, creative_is_non_factual: allCreative }, comment: comment.trim() }, abort.current?.signal); await load(plan.id); })}>Approve exact script and shots</button>{" "}
        <button disabled={!canReview || !comment.trim()} onClick={() => action(async () => { if (!canReview || !plan) return; await json(`video-plans/${plan.id}/review`, "POST", { plan_hash: plan.plan_hash, decision: "REJECT", checks: { ...checks, creative_is_non_factual: allCreative }, comment: comment.trim() }, abort.current?.signal); await load(plan.id); })}>Request a new video plan</button>
      </fieldset>}
      {!approver && exact && plan.status === "AWAITING_APPROVAL" && <p>An authorized reviewer must approve the exact script and shots before media preparation.</p>}
      <h4>Estimate before generation</h4>
      {!profileId ? <p>Configure a current voice profile to estimate provider cost.</p> : estimateError ? <p className="notice">{estimateError}</p> : !currentEstimate ? <p>Loading the current estimate…</p> : <><p>{currentEstimate.characters} characters · estimated {currentEstimate.estimated_duration_seconds.toFixed(1)}s. Speech: US${currentEstimate.speech_usd}; presenter: US${currentEstimate.presenter_usd}; total: US${currentEstimate.total_usd}.</p><p>{currentEstimate.notice} This is a planning estimate, not spending authorization or a provider quote.</p>{currentEstimate.blockers.map((blocker, index) => <p className="notice" key={index}>{blocker}</p>)}</>}
      {operator && <p><button disabled={busy || loading || !canPrepare} onClick={() => action(async () => {
        if (!canPrepare || !plan) return;
        const body = { plan_hash: plan.plan_hash, profile_id: profileId };
        const saved = await json<{ id: string }>(`video-plans/${plan.id}/media-runs`, "POST", { ...body, idempotency_key: keyFor(`media:${plan.id}:${JSON.stringify(body)}`) }, abort.current?.signal);
        if (!nonempty(saved.id)) throw new Error("Could not confirm the prepared media request. Refresh saved videos.");
        if (!validScope() || activeView.current !== view) return; await prepared.current(saved.id); if (validScope()) setMessage("Approved script prepared. Review the saved estimate below, then explicitly generate the voice audition.");
      })}>Prepare approved video (no paid calls)</button></p>}
      <details><summary>Exact plan reference and review history</summary><p>Plan hash: <code>{plan.plan_hash}</code></p><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify({ approvals: plan.approvals, steps: plan.steps, uncertainty: plan.payload.brief.uncertainty, opportunity_context: plan.payload.brief.opportunity_context }, null, 2)}</pre></details>
    </article>}
  </section>;
}
