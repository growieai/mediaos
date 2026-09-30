"use client";
import { useEffect, useRef, useState } from "react";
import Icon from "./Icons";
import Modal from "./Modal";
import { label, request, stateTone, type Category, type Influencer, type Session, type Workflow } from "./types";

type Preferences = { schema_version: 1; category_ids: string[]; audience_segment_ids: string[]; geography: string[]; topics: string[] };
type Profile = { schema_version: 1; id: string | null; version: number; influencer_id: string; profile: Preferences; mission_policy_ready: boolean; research_default?: { ready: boolean; binding_id: string | null; country: string | null; reason: string | null }; coverage: { category_id: string; source: string; country: string; enabled: boolean }[]; audiences: { id: string; code: string }[]; policy_templates: { mission_id: string; policy_id: string; name: string }[] };
type Proposal = { id: string; status: string; expires_at: string | null; workflow_run_id: string | null; payload: { title: string; reasons: string[]; next_action: string; source_urls: string[]; score: number | null; verification: string; notice: string } };
type Cycle = { schema_version: 1; cycle: { id: string; influencer_id: string; state: string; retry_at: string | null; error_category: string | null }; proposals: Proposal[]; attempts: { id: string; skill_id: string; result?: { status: string } | null }[]; audit: unknown[] };
type StoryGeneration = { schema_version: 1; status: "READY_FOR_REVIEW" | "NEEDS_INPUT" | "RETRY_WAIT" | "FAILED"; execution_mode: "DETERMINISTIC"; cycle: Cycle | null; selected_proposal_id: string | null; workflow: (Workflow & { tenant_id: string }) | null; blockers: { code: string; message: string; action: string; retry_at: string | null }[] };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === "string");
const uuid = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
export function safeSourceURL(value: string) { try { const url = new URL(value); return url.protocol === "https:" && !url.username && !url.password ? url.href : null; } catch { return null; } }
export function checkedProfile(value: unknown, influencerId: string): Profile {
  if (!object(value) || value.schema_version !== 1 || value.influencer_id !== influencerId || !(value.id === null || uuid(value.id)) || !Number.isSafeInteger(value.version) || Number(value.version) < 0 || typeof value.mission_policy_ready !== "boolean" || !object(value.profile) || value.profile.schema_version !== 1 || !["category_ids", "audience_segment_ids", "geography", "topics"].every(key => strings((value.profile as Record<string, unknown>)[key])) || !(value.profile.category_ids as string[]).length || !Array.isArray(value.coverage) || !value.coverage.every(item => object(item) && typeof item.category_id === "string" && typeof item.source === "string" && typeof item.country === "string" && typeof item.enabled === "boolean") || !Array.isArray(value.policy_templates) || !value.policy_templates.every(item => object(item) && uuid(item.mission_id) && uuid(item.policy_id) && typeof item.name === "string") || !Array.isArray(value.audiences) || !value.audiences.every(item => object(item) && uuid(item.id) && typeof item.code === "string")) throw new Error("The influencer's research preferences could not be validated.");
  if (value.research_default !== undefined && (!object(value.research_default) || typeof value.research_default.ready !== "boolean" || !(value.research_default.binding_id === null || uuid(value.research_default.binding_id)) || !(value.research_default.country === null || typeof value.research_default.country === "string") || !(value.research_default.reason === null || typeof value.research_default.reason === "string") || value.research_default.ready && (!uuid(value.research_default.binding_id) || !value.research_default.country))) throw new Error("The workspace's research default could not be validated.");
  return value as Profile;
}
export function checkedCycle(value: unknown, influencerId: string): Cycle {
  if (!object(value) || value.schema_version !== 1 || !object(value.cycle) || !uuid(value.cycle.id) || value.cycle.influencer_id !== influencerId || typeof value.cycle.state !== "string" || !(value.cycle.retry_at === null || typeof value.cycle.retry_at === "string" && Number.isFinite(Date.parse(value.cycle.retry_at))) || !Array.isArray(value.proposals) || !Array.isArray(value.attempts) || !Array.isArray(value.audit)) throw new Error("The story cycle could not be validated.");
  for (const item of value.proposals) if (!object(item) || !uuid(item.id) || typeof item.status !== "string" || !(typeof item.expires_at === "string" && Number.isFinite(Date.parse(item.expires_at)) || item.expires_at === null && item.status !== "VERIFIED") || !(item.workflow_run_id === null || uuid(item.workflow_run_id)) || !object(item.payload) || typeof item.payload.title !== "string" || !strings(item.payload.reasons) || !strings(item.payload.source_urls) || !["CREATE_DRAFT", "ADD_TRUSTED_SOURCE", "REVIEW_EVIDENCE", "WAIT", "SKIP"].includes(String(item.payload.next_action)) || !["VERIFIED", "BLOCKED", "NEEDS_INPUT"].includes(String(item.payload.verification)) || typeof item.payload.notice !== "string" || !(item.payload.score === null || typeof item.payload.score === "number" && Number.isFinite(item.payload.score))) throw new Error("The story recommendations could not be validated.");
  return value as Cycle;
}
export function canDraft(proposal: Proposal, now = Date.now()) { return proposal.status === "VERIFIED" && proposal.payload.verification === "VERIFIED" && proposal.payload.next_action === "CREATE_DRAFT" && typeof proposal.expires_at === "string" && Date.parse(proposal.expires_at) > now; }
export function checkedGeneration(value: unknown, session: Session, influencerId: string): StoryGeneration {
  if (!object(value) || value.schema_version !== 1 || !["READY_FOR_REVIEW", "NEEDS_INPUT", "RETRY_WAIT", "FAILED"].includes(String(value.status)) || value.execution_mode !== "DETERMINISTIC" || !(value.selected_proposal_id === null || uuid(value.selected_proposal_id)) || !Array.isArray(value.blockers) || !value.blockers.every(item => object(item) && typeof item.code === "string" && typeof item.message === "string" && ["ADD_SOURCE", "CONFIGURE_RESEARCH", "START_NEW_SEARCH", "RETRY", "REVIEW_CONTENT", "CONTACT_ADMIN", "CHECK_PLAN"].includes(String(item.action)) && (item.retry_at === null || typeof item.retry_at === "string" && Number.isFinite(Date.parse(item.retry_at))))) throw new Error("The generated story result could not be validated.");
  const savedCycle = value.cycle === null ? null : checkedCycle(value.cycle, influencerId);
  if (value.workflow !== null) {
    const run = value.workflow;
    if (!object(run) || !uuid(run.id) || run.tenant_id !== session.tenant || run.influencer_id !== influencerId || !uuid(run.mission_id) || !["CREATED", "SOURCE_CAPTURED", "RESEARCHING", "RESEARCH_COMPLETE", "BRIEFING", "BRIEF_COMPLETE", "CONTENT_GENERATING", "CONTENT_COMPLETE", "QA_RUNNING", "REVISION_REQUIRED", "BLOCKED", "AWAITING_APPROVAL", "APPROVED", "FAILED"].includes(String(run.state)) || !["source_snapshot_id", "research_version_id", "asset_version_id", "qa_report_id"].every(key => run[key] === null || uuid(run[key]))) throw new Error("The generated draft does not belong to this workspace.");
    if (!savedCycle || !savedCycle.proposals.some(item => item.id === value.selected_proposal_id && item.workflow_run_id === run.id)) throw new Error("The generated draft is not linked to the selected story.");
  }
  if (value.status === "READY_FOR_REVIEW" && (!object(value.workflow) || value.workflow.state !== "AWAITING_APPROVAL" || !uuid(value.workflow.asset_version_id) || !uuid(value.workflow.research_version_id) || !uuid(value.workflow.qa_report_id) || value.blockers.length)) throw new Error("This story is not ready for approval yet.");
  return value as StoryGeneration;
}
const list = (value: string) => [...new Set(value.split(",").map(item => item.trim()).filter(Boolean))];
export function discoveryReady(profile: Profile | null, preferences: Preferences | null, geography: string) {
  if (profile?.research_default?.ready && preferences && JSON.stringify(preferences) === JSON.stringify(profile.profile) && JSON.stringify(list(geography)) === JSON.stringify(profile.profile.geography)) return true;
  if (!profile?.mission_policy_ready || !preferences?.audience_segment_ids.length) return false;
  const countries = list(geography);
  return profile.coverage.some(item => item.enabled && preferences.category_ids.includes(item.category_id) && (!countries.length || countries.includes(item.country)));
}
export function storyRecovery(proposal: Proposal) {
  if (proposal.status === "VERIFIED" && !canDraft(proposal)) return "This source review has expired. Find fresh stories before creating a draft.";
  if (proposal.payload.next_action === "ADD_TRUSTED_SOURCE") return "Your team needs an original source before it can draft this story.";
  if (proposal.payload.next_action === "WAIT") return "Your team is watching this story. It is not ready for a draft yet.";
  if (proposal.payload.next_action === "SKIP") return "This story does not meet the current editorial requirements.";
  return "Evidence is incomplete or conflicting. This story cannot become a draft yet.";
}

export default function AgentWorkspace({ session, creators, categories, initialCreatorId, operator, admin = false, onClose, onManual, onCreated, onPlan }: { session: Session; creators: Influencer[]; categories: Category[]; initialCreatorId: string; operator: boolean; admin?: boolean; onClose: () => void; onManual: (creatorId: string) => void; onCreated: (run: Workflow) => Promise<void>; onPlan?: () => void }) {
  const [creatorId, setCreatorId] = useState(initialCreatorId || creators[0]?.id || "");
  const [profile, setProfile] = useState<Profile | null>(null); const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [policyId, setPolicyId] = useState("");
  const [geography, setGeography] = useState(""); const [topics, setTopics] = useState(""); const [topic, setTopic] = useState("");
  const [cycle, setCycle] = useState<Cycle | null>(null); const [error, setError] = useState(""); const [notice, setNotice] = useState(""); const [busy, setBusy] = useState(false);
  const [generated, setGenerated] = useState<StoryGeneration | null>(null);
  const [clock, setClock] = useState(Date.now);
  const generation = useRef(0);
  const scope = useRef<AbortController | null>(null); const lock = useRef(false); const operations = useRef(new Map<string, { key: string; id?: string }>());
  const identity = `${session.tenant}:${session.token}:${creatorId}:${operator}`; const currentIdentity = useRef(identity); currentIdentity.current = identity;
  const direction = JSON.stringify([preferences ? { ...preferences, geography: list(geography), topics: list(topics) } : null, topic]); const currentDirection = useRef(direction); currentDirection.current = direction;
  const active = (controller: AbortController) => scope.current === controller && currentIdentity.current === identity && !controller.signal.aborted;
  useEffect(() => {
    const now = Date.now(); setClock(now);
    const retryAt = cycle?.cycle.retry_at ? Date.parse(cycle.cycle.retry_at) : 0;
    if (retryAt > now) { const timer = setTimeout(() => setClock(Date.now()), Math.min(retryAt - now + 50, 2147483647)); return () => clearTimeout(timer); }
  }, [cycle?.cycle.retry_at, identity]);
  useEffect(() => {
    const controller = new AbortController(); scope.current = controller; const initialGeneration = ++generation.current; lock.current = false; operations.current.clear(); setProfile(null); setPreferences(null); setCycle(null); setGenerated(null); setError(""); setNotice(""); setBusy(false); setTopic("");
    if (creatorId) void (async () => {
      const saved = checkedProfile(await request<unknown>(session, `organization/influencers/${creatorId}/profile`, "GET", undefined, controller.signal), creatorId);
      if (!active(controller)) return; setProfile(saved); setPreferences(saved.profile); setGeography(saved.profile.geography.join(", ")); setTopics(saved.profile.topics.join(", ")); setPolicyId(saved.policy_templates[0]?.policy_id ?? "");
      const dashboard = await request<{ cycles: { id: string; influencer_id: string }[] }>(session, "organization/dashboard", "GET", undefined, controller.signal);
      if (!active(controller)) return;
      if (!Array.isArray(dashboard.cycles)) throw new Error("Saved research cycles could not be read.");
      const latest = dashboard.cycles.find(item => item.influencer_id === creatorId && uuid(item.id));
      if (latest) { const detail = checkedCycle(await request(session, `organization/research-cycles/${latest.id}`, "GET", undefined, controller.signal), creatorId); if (active(controller) && generation.current === initialGeneration) setCycle(detail); }
    })().catch(cause => { if (active(controller)) setError(cause instanceof Error ? cause.message : "Could not load the story workspace."); });
    return () => controller.abort();
  }, [identity]);
  async function act(work: (controller: AbortController) => Promise<void>) {
    const controller = scope.current; if (!controller || !active(controller) || lock.current || !operator) return;
    generation.current += 1; lock.current = true; setBusy(true); setError(""); setNotice("");
    try { await work(controller); } catch (cause) { if (active(controller)) setError(cause instanceof Error ? cause.message : "Could not complete the request. Saved work can be resumed."); }
    finally { if (active(controller)) { lock.current = false; setBusy(false); } }
  }
  async function save(controller: AbortController) {
    if (!profile || !preferences) throw new Error("Wait for the influencer's preferences to load.");
    const next = { ...preferences, geography: list(geography), topics: list(topics) };
    if (!next.category_ids.length) throw new Error("Select at least one content category.");
    if (next.geography.length > 10 || next.topics.length > 10 || [...next.geography, ...next.topics].some(item => Array.from(item).length > 150 || /[\u0000-\u001f\u007f]/.test(item))) throw new Error("Use up to 10 places and 10 topics, each under 150 characters.");
    if (JSON.stringify(next) === JSON.stringify(profile.profile)) return profile;
    const saved = checkedProfile(await request(session, `organization/influencers/${creatorId}/profile`, "PUT", { expected_version: profile.version, profile: next }, controller.signal), creatorId);
    if (active(controller)) { setProfile(saved); setPreferences(saved.profile); setCycle(null); setGenerated(null); setNotice("Editorial preferences saved. New research will use this version."); }
    return saved;
  }
  async function enableResearch(controller: AbortController) {
    if (!admin) return;
    const saved = await save(controller); if (!active(controller)) return;
    const template = saved.policy_templates.find(item => item.policy_id === policyId);
    if (!template) throw new Error("Select an available verified workspace research policy.");
    const updated = checkedProfile(await request(session, `organization/influencers/${creatorId}/research-policy`, "POST", { template_mission_id: template.mission_id, template_policy_id: template.policy_id, expected_profile_version: saved.version }, controller.signal), creatorId);
    if (active(controller)) { setProfile(updated); setPreferences(updated.profile); setGeography(updated.profile.geography.join(", ")); setTopics(updated.profile.topics.join(", ")); setCycle(null); operations.current.clear(); setNotice("Verified workspace research policy applied. Your next research cycle will use these saved preferences."); }
  }
  async function findStories(controller: AbortController) {
    if (!discoveryReady(profile, preferences, geography)) throw new Error("Automatic research is not ready for this direction. Paste an original source to start your story.");
    const saved = await save(controller); if (!active(controller)) return;
    const input = { influencer_id: creatorId, topic: topic.trim(), lookback_days: 7, max_stories: 5 };
    if (Array.from(input.topic).length > 150 || /[\u0000-\u001f\u007f]/.test(input.topic)) throw new Error("Use a topic of up to 150 characters on one line.");
    const signature = JSON.stringify([saved.version, input]); let operation = operations.current.get(signature);
    if (!operation) { operation = { key: crypto.randomUUID() }; operations.current.set(signature, operation); }
    if (!operation.id) { const started = checkedCycle(await request(session, "organization/research-cycles", "POST", { ...input, idempotency_key: operation.key }, controller.signal), creatorId); operation.id = started.cycle.id; if (active(controller)) setCycle(started); }
    if (!active(controller)) return;
    const result = checkedCycle(await request(session, `organization/research-cycles/${operation.id}/execute`, "POST", {}, controller.signal), creatorId); if (active(controller)) { setCycle(result); if (["COMPLETED", "NEEDS_INPUT", "FAILED"].includes(result.cycle.state)) operations.current.delete(signature); }
  }
  async function resume(controller: AbortController) { if (!cycle) return; const result = checkedCycle(await request(session, `organization/research-cycles/${cycle.cycle.id}/execute`, "POST", {}, controller.signal), creatorId); if (active(controller)) setCycle(result); }
  async function draft(proposal: Proposal, controller: AbortController) {
    if (dirty) throw new Error("Save the new editorial direction and find fresh stories before drafting.");
    if (!cycle?.proposals.some(item => item.id === proposal.id) || !canDraft(proposal)) throw new Error("This story needs a fresh evidence review before drafting.");
    const run = await request<Workflow>(session, `organization/proposals/${proposal.id}/workflow`, "POST", {}, controller.signal);
    if (!uuid(run.id) || run.influencer_id !== creatorId || typeof run.state !== "string") throw new Error("The saved draft could not be validated.");
    if (active(controller)) await onCreated(run);
  }
  const dirty = !!profile && !!preferences && JSON.stringify({ ...preferences, geography: list(geography), topics: list(topics) }) !== JSON.stringify(profile.profile);
  const creator = creators.find(item => item.id === creatorId);
  const ready = discoveryReady(profile, preferences, geography);
  const qualified = cycle?.proposals.filter(proposal => canDraft(proposal)) ?? [];
  const held = cycle?.proposals.filter(proposal => !canDraft(proposal)) ?? [];
  const pending = !!cycle && ["QUEUED", "RUNNING", "RETRY_WAIT"].includes(cycle.cycle.state);
  function recommendation(proposal: Proposal) {
    const available = canDraft(proposal);
    return <article className="opportunity-card" key={proposal.id}>
      <span className={`pill ${available ? "success" : proposal.status === "BLOCKED" ? "danger" : "warning"}`}>{available ? "Ready to draft" : "Needs evidence"}</span>
      <h3>{proposal.payload.title}</h3>
      <p>{available ? proposal.payload.reasons.join(" ") : storyRecovery(proposal)}</p>
      <div className="source-links">{proposal.payload.source_urls.map((url, index) => { const safe = safeSourceURL(url); return safe ? <a key={index} href={safe} target="_blank" rel="noopener noreferrer">Official source {index + 1} ↗</a> : <span key={index}>Source link unavailable</span>; })}</div>
      {available && <button className="button primary compact" disabled={busy || !operator || dirty} onClick={() => void act(controller => draft(proposal, controller))}>{proposal.workflow_run_id ? "Open / resume draft" : "Create sourced draft"}<Icon name="arrow" size={15}/></button>}
      <details className="agent-preferences"><summary>Evidence and selection details</summary>{!available && <p>{proposal.payload.reasons.join(" ")}</p>}<p className="small muted">{proposal.payload.notice}</p>{proposal.payload.score !== null && <p className="small">Audience relevance: {proposal.payload.score.toFixed(1)} · this is not a prediction of reach.</p>}</details>
    </article>;
  }
  async function generateStories(controller: AbortController) {
    if (currentDirection.current !== direction) return;
    if (!discoveryReady(profile, preferences, geography)) throw new Error("Your team needs a connected source for this direction. Add original source text to start now.");
    const saved = await save(controller); if (!active(controller)) return;
    const input = { creator_id: creatorId, topic: topic.trim() };
    if (Array.from(input.topic).length > 150 || /[\u0000-\u001f\u007f]/.test(input.topic)) throw new Error("Use a topic of up to 150 characters on one line.");
    const signature = JSON.stringify(["generate", saved.version, input]); let operation = operations.current.get(signature);
    if (!operation) { operation = { key: crypto.randomUUID() }; operations.current.set(signature, operation); }
    const result = checkedGeneration(await request(session, "organization/story-generations", "POST", { ...input, idempotency_key: operation.key }, controller.signal), session, creatorId);
    if (!active(controller) || currentDirection.current !== direction) return;
    setGenerated(result); setCycle(result.cycle);
    // Keep the same key after interruption or backoff so the server resumes persisted work.
    if (["READY_FOR_REVIEW", "NEEDS_INPUT", "FAILED"].includes(result.status)) operations.current.delete(signature);
    if (result.status === "READY_FOR_REVIEW" && result.workflow) { await onCreated(result.workflow); return; }
    // Applying a workspace default can advance the saved profile during this request.
    const refreshed = checkedProfile(await request(session, `organization/influencers/${creatorId}/profile`, "GET", undefined, controller.signal), creatorId);
    if (!active(controller) || currentDirection.current !== direction) return;
    if (result.status === "RETRY_WAIT") operations.current.set(JSON.stringify(["generate", refreshed.version, input]), operation);
    setProfile(refreshed); setPreferences(refreshed.profile); setGeography(refreshed.profile.geography.join(", ")); setTopics(refreshed.profile.topics.join(", "));
  }
  return <Modal title="Generate stories" onClose={onClose} wide><div className="composer-heading"><span className="eyebrow">YOUR INFLUENCER → YOUR NEXT STORY</span><h2>Let {creator?.name ?? "your influencer"} take the lead.</h2><p className="muted">Your team chooses a qualified story, checks its sources, writes the carousel and runs QA. You review the finished draft.</p></div>
    <fieldset className="plain-fieldset form-stack" disabled={busy}>
      <section className="onboarding-assistant"><strong>{creator?.name ?? "Your influencer"}’s next story</strong><p>{creator?.objective || "Your saved mission guides the story."}</p><p className="small muted">{preferences?.category_ids.map(id => categories.find(item => item.id === id)?.name ?? label(id)).join(" · ") || "Loading editorial direction…"} · no topic or source form required when connected research is available.</p>
        {ready ? <button className="button primary" disabled={busy || !operator} onClick={() => void act(generateStories)}><Icon name="spark" size={17}/>{busy ? "Choosing, writing and checking…" : "Generate stories"}</button> : <button className="button primary" disabled={busy || !operator || !profile} onClick={() => onManual(creatorId)}>Paste a source to start<Icon name="arrow" size={17}/></button>}
        <p className="small muted">This uses the current zero-cost draft mode. It does not start a subscription, approve content or post to social media.</p>
      </section>
      {profile && !ready && <p className="notice">Your team needs connected research for this category. You can use the manual source review while an administrator configures coverage.</p>}
      <details className="agent-preferences"><summary>Customize · optional</summary><div className="form-two"><label>Influencer<select value={creatorId} onChange={event => setCreatorId(event.target.value)}>{creators.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>What should we explore?<input value={topic} onChange={event => setTopic(event.target.value)} maxLength={150} placeholder="Optional — let the saved mission decide"/></label></div>
      {profile && preferences && <details className="agent-preferences"><summary>Editorial direction · {preferences.category_ids.map(id => categories.find(item => item.id === id)?.name ?? label(id)).join(" + ")}</summary><p className="small muted">Edit {creator?.name ?? "your creator"}’s categories and topics at any time. Changing this direction requires fresh recommendations.</p><div className="category-choices">{categories.map(item => <label key={item.id}><input type="checkbox" checked={preferences.category_ids.includes(item.id)} disabled={!operator} onChange={event => setPreferences({ ...preferences, category_ids: event.target.checked ? [...preferences.category_ids, item.id] : preferences.category_ids.filter(id => id !== item.id) })}/>{item.name}</label>)}</div><div className="form-two"><label>Countries or places<input value={geography} onChange={event => setGeography(event.target.value)} placeholder="Comma separated, e.g. ES" disabled={!operator}/></label><label>Content pillars<input value={topics} onChange={event => setTopics(event.target.value)} placeholder="Comma separated topics" disabled={!operator}/></label></div>{profile.audiences.length > 0 && <div className="category-choices">{profile.audiences.map(item => <label key={item.id}><input type="checkbox" checked={preferences.audience_segment_ids.includes(item.id)} disabled={!operator} onChange={event => setPreferences({ ...preferences, audience_segment_ids: event.target.checked ? [...preferences.audience_segment_ids, item.id] : preferences.audience_segment_ids.filter(id => id !== item.id) })}/>{label(item.code)}</label>)}</div>}<button className="button secondary compact" disabled={!operator} onClick={() => void act(async controller => { await save(controller); })}>Save editorial direction</button><p className="small muted">Connected source coverage: {profile.coverage.filter(item => item.enabled && preferences.category_ids.includes(item.category_id)).map(item => `${item.source} (${item.country})`).join(" · ") || "No verified discovery connector for these categories yet"}. {!profile.mission_policy_ready && "A reviewed mission policy is required for automated factual discovery."}</p></details>}
      {profile && !profile.mission_policy_ready && <details className="agent-preferences"><summary>Research setup · administrator required</summary><p className="small muted">A reviewed mission policy is required before automatic discovery. Applying a policy is a separate choice; it does not start research.</p>{admin && profile.policy_templates.length > 0 ? <><label>Workspace research policy<select value={policyId} onChange={event => setPolicyId(event.target.value)}>{profile.policy_templates.map(item => <option key={item.policy_id} value={item.policy_id}>{item.name}</option>)}</select></label><button className="button secondary compact" onClick={() => void act(enableResearch)}>Use verified workspace research policy</button></> : <p className="small muted">Ask a workspace administrator to configure the research policy.</p>}</details>}
      <div className="opportunity-actions">{ready && <button className="button secondary" disabled={busy || !operator} onClick={() => void act(findStories)}><Icon name="spark" size={17}/>Find stories for me</button>}<button className="button secondary" disabled={busy || !operator || !profile} onClick={() => onManual(creatorId)}>I have my own source</button></div><p className="small muted">Use “Find stories for me” to choose the story yourself instead of letting the team select it.</p></details>
    </fieldset>
    {error && <p className="notice error" role="alert">{error}</p>}{notice && <p className="notice" role="status">{notice}</p>}{dirty && <p className="notice">Editorial direction changed. Find stories again to use your updated preferences.</p>}
    {generated && generated.status !== "READY_FOR_REVIEW" && <section className="onboarding-assistant" role="status"><strong>{generated.status === "RETRY_WAIT" ? "Resume your saved story after the retry time" : "Your team needs one next step"}</strong>{generated.blockers.map((blocker, index) => <p key={index}>{blocker.message}{blocker.retry_at && <> Retry after {new Date(blocker.retry_at).toLocaleString()}.</>}</p>)}{onPlan && generated.blockers.some(item => item.action === "CHECK_PLAN") && <button className="button secondary compact" disabled={busy} onClick={() => { const controller = scope.current; if (controller && active(controller)) onPlan(); }}>View plan and allowance</button>}{generated.workflow && <button className="button secondary compact" disabled={busy} onClick={() => { const controller = scope.current; if (controller && active(controller) && generated.workflow) void onCreated(generated.workflow); }}>Review saved draft</button>}</section>}
    {cycle && <><div className="section-heading"><div><span className={`pill ${stateTone(cycle.cycle.state)}`}>{label(cycle.cycle.state)}</span><h3>{qualified.length ? `Ready for ${creator?.name}` : pending ? "Research in progress" : "No story is ready to draft yet"}</h3></div>{pending && <button className="button secondary compact" disabled={busy || !operator || !!cycle.cycle.retry_at && Date.parse(cycle.cycle.retry_at) > clock} onClick={() => void act(resume)}>Resume saved research</button>}</div>{cycle.cycle.retry_at && <p className="small muted">Retry available after {new Date(cycle.cycle.retry_at).toLocaleString()}.</p>}
      {!qualified.length && !pending && <section className="onboarding-assistant"><strong>Start with a source you trust.</strong><p>Your team could not verify a usable story from this research. Paste an original source and choose the passages to use, or try a different topic above.</p><button className="button primary compact" disabled={busy || !operator} onClick={() => onManual(creatorId)}>Add a trusted source<Icon name="arrow" size={15}/></button></section>}
      {!!qualified.length && <div className="opportunity-list">{qualified.map(recommendation)}</div>}
      {!!held.length && <details className="agent-preferences"><summary>{held.length} {held.length === 1 ? "story needs" : "stories need"} more evidence · see why</summary><div className="opportunity-list">{held.map(recommendation)}</div>{!!qualified.length && <button className="button secondary compact" disabled={busy || !operator} onClick={() => onManual(creatorId)}>Add a trusted source</button>}</details>}
      <details className="agent-preferences"><summary>Research activity</summary><p className="small muted">{cycle.attempts.length} recorded skill attempts · {cycle.audit.length} audit events · human approval is required before publication.</p></details>
    </>}
    {!cycle && <p className="small muted">A sourced draft comes first. You review it before design, video or publishing.</p>}
  </Modal>;
}
