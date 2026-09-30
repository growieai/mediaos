"use client";
import { useEffect, useRef, useState } from "react";
import Icon from "./Icons";
import Modal from "./Modal";
import { label, request, stateTone, type Category, type Influencer, type Session, type Workflow } from "./types";

type Preferences = { schema_version: 1; category_ids: string[]; audience_segment_ids: string[]; geography: string[]; topics: string[] };
type Profile = { schema_version: 1; id: string | null; version: number; influencer_id: string; profile: Preferences; mission_policy_ready: boolean; coverage: { category_id: string; source: string; country: string; enabled: boolean }[]; audiences: { id: string; code: string }[]; policy_templates: { mission_id: string; policy_id: string; name: string }[] };
type Proposal = { id: string; status: string; expires_at: string | null; workflow_run_id: string | null; payload: { title: string; reasons: string[]; next_action: string; source_urls: string[]; score: number | null; verification: string; notice: string } };
type Cycle = { schema_version: 1; cycle: { id: string; influencer_id: string; state: string; retry_at: string | null; error_category: string | null }; proposals: Proposal[]; attempts: { id: string; skill_id: string; result?: { status: string } | null }[]; audit: unknown[] };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === "string");
const uuid = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
export function safeSourceURL(value: string) { try { const url = new URL(value); return url.protocol === "https:" && !url.username && !url.password ? url.href : null; } catch { return null; } }
export function checkedProfile(value: unknown, influencerId: string): Profile {
  if (!object(value) || value.schema_version !== 1 || value.influencer_id !== influencerId || !(value.id === null || uuid(value.id)) || !Number.isSafeInteger(value.version) || Number(value.version) < 0 || typeof value.mission_policy_ready !== "boolean" || !object(value.profile) || value.profile.schema_version !== 1 || !["category_ids", "audience_segment_ids", "geography", "topics"].every(key => strings((value.profile as Record<string, unknown>)[key])) || !(value.profile.category_ids as string[]).length || !Array.isArray(value.coverage) || !value.coverage.every(item => object(item) && typeof item.category_id === "string" && typeof item.source === "string" && typeof item.country === "string" && typeof item.enabled === "boolean") || !Array.isArray(value.policy_templates) || !value.policy_templates.every(item => object(item) && uuid(item.mission_id) && uuid(item.policy_id) && typeof item.name === "string") || !Array.isArray(value.audiences) || !value.audiences.every(item => object(item) && uuid(item.id) && typeof item.code === "string")) throw new Error("The influencer's research preferences could not be validated.");
  return value as Profile;
}
export function checkedCycle(value: unknown, influencerId: string): Cycle {
  if (!object(value) || value.schema_version !== 1 || !object(value.cycle) || !uuid(value.cycle.id) || value.cycle.influencer_id !== influencerId || typeof value.cycle.state !== "string" || !(value.cycle.retry_at === null || typeof value.cycle.retry_at === "string" && Number.isFinite(Date.parse(value.cycle.retry_at))) || !Array.isArray(value.proposals) || !Array.isArray(value.attempts) || !Array.isArray(value.audit)) throw new Error("The story cycle could not be validated.");
  for (const item of value.proposals) if (!object(item) || !uuid(item.id) || typeof item.status !== "string" || !(typeof item.expires_at === "string" && Number.isFinite(Date.parse(item.expires_at)) || item.expires_at === null && item.status !== "VERIFIED") || !(item.workflow_run_id === null || uuid(item.workflow_run_id)) || !object(item.payload) || typeof item.payload.title !== "string" || !strings(item.payload.reasons) || !strings(item.payload.source_urls) || !["CREATE_DRAFT", "ADD_TRUSTED_SOURCE", "REVIEW_EVIDENCE", "WAIT", "SKIP"].includes(String(item.payload.next_action)) || !["VERIFIED", "BLOCKED", "NEEDS_INPUT"].includes(String(item.payload.verification)) || typeof item.payload.notice !== "string" || !(item.payload.score === null || typeof item.payload.score === "number" && Number.isFinite(item.payload.score))) throw new Error("The story recommendations could not be validated.");
  return value as Cycle;
}
export function canDraft(proposal: Proposal, now = Date.now()) { return proposal.status === "VERIFIED" && proposal.payload.verification === "VERIFIED" && proposal.payload.next_action === "CREATE_DRAFT" && typeof proposal.expires_at === "string" && Date.parse(proposal.expires_at) > now; }
const list = (value: string) => [...new Set(value.split(",").map(item => item.trim()).filter(Boolean))];
export function discoveryReady(profile: Profile | null, preferences: Preferences | null, geography: string) {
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

export default function AgentWorkspace({ session, creators, categories, initialCreatorId, operator, admin = false, onClose, onManual, onCreated }: { session: Session; creators: Influencer[]; categories: Category[]; initialCreatorId: string; operator: boolean; admin?: boolean; onClose: () => void; onManual: (creatorId: string) => void; onCreated: (run: Workflow) => Promise<void> }) {
  const [creatorId, setCreatorId] = useState(initialCreatorId || creators[0]?.id || "");
  const [profile, setProfile] = useState<Profile | null>(null); const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [policyId, setPolicyId] = useState("");
  const [geography, setGeography] = useState(""); const [topics, setTopics] = useState(""); const [topic, setTopic] = useState("");
  const [cycle, setCycle] = useState<Cycle | null>(null); const [error, setError] = useState(""); const [notice, setNotice] = useState(""); const [busy, setBusy] = useState(false);
  const [clock, setClock] = useState(Date.now);
  const generation = useRef(0);
  const scope = useRef<AbortController | null>(null); const lock = useRef(false); const operations = useRef(new Map<string, { key: string; id?: string }>());
  const identity = `${session.tenant}:${session.token}:${creatorId}:${operator}`; const currentIdentity = useRef(identity); currentIdentity.current = identity;
  const active = (controller: AbortController) => scope.current === controller && currentIdentity.current === identity && !controller.signal.aborted;
  useEffect(() => {
    const now = Date.now(); setClock(now);
    const retryAt = cycle?.cycle.retry_at ? Date.parse(cycle.cycle.retry_at) : 0;
    if (retryAt > now) { const timer = setTimeout(() => setClock(Date.now()), Math.min(retryAt - now + 50, 2147483647)); return () => clearTimeout(timer); }
  }, [cycle?.cycle.retry_at, identity]);
  useEffect(() => {
    const controller = new AbortController(); scope.current = controller; const initialGeneration = ++generation.current; lock.current = false; operations.current.clear(); setProfile(null); setPreferences(null); setCycle(null); setError(""); setNotice(""); setBusy(false); setTopic("");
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
    if (active(controller)) { setProfile(saved); setPreferences(saved.profile); setCycle(null); setNotice("Editorial preferences saved. New research will use this version."); }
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
  return <Modal title="Your story team" onClose={onClose} wide><div className="composer-heading"><span className="eyebrow">IDEA → SOURCED DRAFT → YOUR REVIEW</span><h2>What should we create?</h2><p className="muted">Pick your influencer and an optional topic. Your team checks sources and brings back stories you can turn into a draft.</p></div>
    <fieldset className="plain-fieldset form-stack" disabled={busy}><div className="form-two"><label>Influencer<select value={creatorId} onChange={event => setCreatorId(event.target.value)}>{creators.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>What should we explore?<input value={topic} onChange={event => setTopic(event.target.value)} maxLength={150} placeholder="Optional topic — or let the mission guide us"/></label></div>
      {profile && preferences && <details className="agent-preferences"><summary>Editorial direction · {preferences.category_ids.map(id => categories.find(item => item.id === id)?.name ?? label(id)).join(" + ")}</summary><p className="small muted">Edit {creator?.name ?? "your creator"}’s categories and topics at any time. Changing this direction requires fresh recommendations.</p><div className="category-choices">{categories.map(item => <label key={item.id}><input type="checkbox" checked={preferences.category_ids.includes(item.id)} disabled={!operator} onChange={event => setPreferences({ ...preferences, category_ids: event.target.checked ? [...preferences.category_ids, item.id] : preferences.category_ids.filter(id => id !== item.id) })}/>{item.name}</label>)}</div><div className="form-two"><label>Countries or places<input value={geography} onChange={event => setGeography(event.target.value)} placeholder="Comma separated, e.g. ES" disabled={!operator}/></label><label>Content pillars<input value={topics} onChange={event => setTopics(event.target.value)} placeholder="Comma separated topics" disabled={!operator}/></label></div>{profile.audiences.length > 0 && <div className="category-choices">{profile.audiences.map(item => <label key={item.id}><input type="checkbox" checked={preferences.audience_segment_ids.includes(item.id)} disabled={!operator} onChange={event => setPreferences({ ...preferences, audience_segment_ids: event.target.checked ? [...preferences.audience_segment_ids, item.id] : preferences.audience_segment_ids.filter(id => id !== item.id) })}/>{label(item.code)}</label>)}</div>}<button className="button secondary compact" disabled={!operator} onClick={() => void act(async controller => { await save(controller); })}>Save editorial direction</button><p className="small muted">Connected source coverage: {profile.coverage.filter(item => item.enabled && preferences.category_ids.includes(item.category_id)).map(item => `${item.source} (${item.country})`).join(" · ") || "No verified discovery connector for these categories yet"}. {!profile.mission_policy_ready && "A reviewed mission policy is required for automated factual discovery."}</p></details>}
      {profile && !ready && <p className="notice">Automatic research is not configured for this direction yet. Paste an original source to start now.</p>}
      {profile && !profile.mission_policy_ready && <details className="agent-preferences"><summary>Research setup · administrator required</summary><p className="small muted">A reviewed mission policy is required before automatic discovery. Applying a policy is a separate choice; it does not start research.</p>{admin && profile.policy_templates.length > 0 ? <><label>Workspace research policy<select value={policyId} onChange={event => setPolicyId(event.target.value)}>{profile.policy_templates.map(item => <option key={item.policy_id} value={item.policy_id}>{item.name}</option>)}</select></label><button className="button secondary compact" onClick={() => void act(enableResearch)}>Use verified workspace research policy</button></> : <p className="small muted">Ask a workspace administrator to configure the research policy.</p>}</details>}
      <div className="opportunity-actions">{ready ? <><button className="button primary" disabled={busy || !operator} onClick={() => void act(findStories)}><Icon name="spark" size={17}/>{busy ? "Your team is working…" : "Find stories for me"}</button><button className="button secondary" disabled={busy || !operator} onClick={() => onManual(creatorId)}>I have my own source</button></> : <button className="button primary" disabled={busy || !operator || !profile} onClick={() => onManual(creatorId)}>Paste a source to start<Icon name="arrow" size={17}/></button>}</div>
    </fieldset>
    {error && <p className="notice error" role="alert">{error}</p>}{notice && <p className="notice" role="status">{notice}</p>}{dirty && <p className="notice">Editorial direction changed. Find stories again to use your updated preferences.</p>}
    {cycle && <><div className="section-heading"><div><span className={`pill ${stateTone(cycle.cycle.state)}`}>{label(cycle.cycle.state)}</span><h3>{qualified.length ? `Ready for ${creator?.name}` : pending ? "Research in progress" : "No story is ready to draft yet"}</h3></div>{pending && <button className="button secondary compact" disabled={busy || !operator || !!cycle.cycle.retry_at && Date.parse(cycle.cycle.retry_at) > clock} onClick={() => void act(resume)}>Resume saved research</button>}</div>{cycle.cycle.retry_at && <p className="small muted">Retry available after {new Date(cycle.cycle.retry_at).toLocaleString()}.</p>}
      {!qualified.length && !pending && <section className="onboarding-assistant"><strong>Start with a source you trust.</strong><p>Your team could not verify a usable story from this research. Paste an original source and choose the passages to use, or try a different topic above.</p><button className="button primary compact" disabled={busy || !operator} onClick={() => onManual(creatorId)}>Add a trusted source<Icon name="arrow" size={15}/></button></section>}
      {!!qualified.length && <div className="opportunity-list">{qualified.map(recommendation)}</div>}
      {!!held.length && <details className="agent-preferences"><summary>{held.length} {held.length === 1 ? "story needs" : "stories need"} more evidence · see why</summary><div className="opportunity-list">{held.map(recommendation)}</div>{!!qualified.length && <button className="button secondary compact" disabled={busy || !operator} onClick={() => onManual(creatorId)}>Add a trusted source</button>}</details>}
      <details className="agent-preferences"><summary>Research activity</summary><p className="small muted">{cycle.attempts.length} recorded skill attempts · {cycle.audit.length} audit events · human approval is required before publication.</p></details>
    </>}
    {!cycle && <p className="small muted">A sourced draft comes first. You review it before design, video or publishing.</p>}
  </Modal>;
}
