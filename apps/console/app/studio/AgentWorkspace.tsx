"use client";
import { useEffect, useRef, useState } from "react";
import Icon from "./Icons";
import Modal from "./Modal";
import { label, request, stateTone, type Category, type Influencer, type Session, type Workflow } from "./types";

export type CreationIntent = { creation_mode: "AUTO" | "CEO"; preferred_output_format: "VIDEO" | "CAROUSEL" };
type SavedCreationIntent = CreationIntent & { profile_id: string; profile_version: number };
type StoryInput = CreationIntent & { creator_id: string; topic: string; expected_profile_version: number };
type ResearchInput = CreationIntent & { influencer_id: string; topic: string; lookback_days: number; max_stories: number; expected_profile_version: number; topic_selection?: "SUGGESTIONS" };
type Operation = { key: string; id?: string; storyInput?: StoryInput; researchInput?: ResearchInput; researchIntent?: SavedCreationIntent };
type Preferences = { schema_version: 1; category_ids: string[]; audience_segment_ids: string[]; geography: string[]; topics: string[]; creation_mode?: CreationIntent["creation_mode"]; preferred_output_format?: CreationIntent["preferred_output_format"] };
type Profile = { schema_version: 1; id: string | null; version: number; influencer_id: string; profile: Preferences; mission_policy_ready: boolean; research_default?: { ready: boolean; binding_id: string | null; country: string | null; reason: string | null }; coverage: { category_id: string; source: string; country: string; enabled: boolean }[]; audiences: { id: string; code: string }[]; policy_templates: { mission_id: string; policy_id: string; name: string }[] };
type Proposal = { id: string; status: string; expires_at: string | null; workflow_run_id: string | null; payload: { title: string; reasons: string[]; next_action: string; source_urls: string[]; score: number | null; verification: string; notice: string } };
type Cycle = { schema_version: 1; cycle: { id: string; influencer_id: string; profile_id: string; state: string; retry_at: string | null; error_category: string | null; request?: Partial<CreationIntent>; intent?: SavedCreationIntent | null }; proposals: Proposal[]; attempts: { id: string; skill_id: string; result?: { status: string } | null }[]; audit: unknown[] };
type StoryGeneration = { schema_version: 1; status: "READY_FOR_REVIEW" | "NEEDS_INPUT" | "RETRY_WAIT" | "FAILED"; execution_mode: "DETERMINISTIC"; intent?: SavedCreationIntent | null; cycle: Cycle | null; selected_proposal_id: string | null; workflow: (Workflow & { tenant_id: string }) | null; blockers: { code: string; message: string; action: string; retry_at: string | null }[] };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === "string");
const uuid = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
export function checkedCreationIntent(value: unknown): CreationIntent | null {
  if (!object(value)) throw new Error("The saved creation mode could not be validated.");
  if (value.creation_mode == null && value.preferred_output_format == null) return null;
  if (typeof value.creation_mode !== "string" || typeof value.preferred_output_format !== "string" || !["AUTO", "CEO"].includes(value.creation_mode) || !["VIDEO", "CAROUSEL"].includes(value.preferred_output_format)) throw new Error("The saved creation mode could not be validated.");
  return { creation_mode: value.creation_mode as CreationIntent["creation_mode"], preferred_output_format: value.preferred_output_format as CreationIntent["preferred_output_format"] };
}
export function checkedSavedCreationIntent(value: unknown, profileId?: string): SavedCreationIntent | null {
  if (value === undefined || value === null) return null;
  const intent = checkedCreationIntent(value);
  if (!intent || !object(value) || !uuid(value.profile_id) || !Number.isSafeInteger(value.profile_version) || Number(value.profile_version) < 1 || profileId && value.profile_id !== profileId) throw new Error("The creation mode is not linked to its saved influencer preferences.");
  return { ...intent, profile_id: value.profile_id, profile_version: Number(value.profile_version) };
}
const suggestedIntent = (preferences: Preferences | null): CreationIntent => checkedCreationIntent(preferences ?? {}) ?? { creation_mode: "AUTO", preferred_output_format: "VIDEO" };
const editorialDirection = (preferences: Preferences, geography: string, topics: string) => ({ schema_version: preferences.schema_version, category_ids: preferences.category_ids, audience_segment_ids: preferences.audience_segment_ids, geography: list(geography), topics: list(topics), ...suggestedIntent(preferences) });
export function safeSourceURL(value: string) { try { const url = new URL(value); return url.protocol === "https:" && !url.username && !url.password ? url.href : null; } catch { return null; } }
export function checkedProfile(value: unknown, influencerId: string): Profile {
  if (!object(value) || value.schema_version !== 1 || value.influencer_id !== influencerId || !(value.id === null || uuid(value.id)) || !Number.isSafeInteger(value.version) || Number(value.version) < 0 || typeof value.mission_policy_ready !== "boolean" || !object(value.profile) || value.profile.schema_version !== 1 || !["category_ids", "audience_segment_ids", "geography", "topics"].every(key => strings((value.profile as Record<string, unknown>)[key])) || !(value.profile.category_ids as string[]).length || !Array.isArray(value.coverage) || !value.coverage.every(item => object(item) && typeof item.category_id === "string" && typeof item.source === "string" && typeof item.country === "string" && typeof item.enabled === "boolean") || !Array.isArray(value.policy_templates) || !value.policy_templates.every(item => object(item) && uuid(item.mission_id) && uuid(item.policy_id) && typeof item.name === "string") || !Array.isArray(value.audiences) || !value.audiences.every(item => object(item) && uuid(item.id) && typeof item.code === "string")) throw new Error("The influencer's research preferences could not be validated.");
  if (value.research_default !== undefined && (!object(value.research_default) || typeof value.research_default.ready !== "boolean" || !(value.research_default.binding_id === null || uuid(value.research_default.binding_id)) || !(value.research_default.country === null || typeof value.research_default.country === "string") || !(value.research_default.reason === null || typeof value.research_default.reason === "string") || value.research_default.ready && (!uuid(value.research_default.binding_id) || !value.research_default.country))) throw new Error("The workspace's research default could not be validated.");
  checkedCreationIntent(value.profile);
  return value as Profile;
}
export function checkedCycle(value: unknown, influencerId: string): Cycle {
  if (!object(value) || value.schema_version !== 1 || !object(value.cycle) || !uuid(value.cycle.id) || !uuid(value.cycle.profile_id) || value.cycle.influencer_id !== influencerId || typeof value.cycle.state !== "string" || !(value.cycle.retry_at === null || typeof value.cycle.retry_at === "string" && Number.isFinite(Date.parse(value.cycle.retry_at))) || !Array.isArray(value.proposals) || !Array.isArray(value.attempts) || !Array.isArray(value.audit)) throw new Error("The story cycle could not be validated.");
  for (const item of value.proposals) if (!object(item) || !uuid(item.id) || typeof item.status !== "string" || !(typeof item.expires_at === "string" && Number.isFinite(Date.parse(item.expires_at)) || item.expires_at === null && item.status !== "VERIFIED") || !(item.workflow_run_id === null || uuid(item.workflow_run_id)) || !object(item.payload) || typeof item.payload.title !== "string" || !strings(item.payload.reasons) || !strings(item.payload.source_urls) || !["CREATE_DRAFT", "ADD_TRUSTED_SOURCE", "REVIEW_EVIDENCE", "WAIT", "SKIP"].includes(String(item.payload.next_action)) || !["VERIFIED", "BLOCKED", "NEEDS_INPUT"].includes(String(item.payload.verification)) || typeof item.payload.notice !== "string" || !(item.payload.score === null || typeof item.payload.score === "number" && Number.isFinite(item.payload.score))) throw new Error("The story recommendations could not be validated.");
  const requestedIntent = value.cycle.request !== undefined ? checkedCreationIntent(value.cycle.request) : null;
  const savedIntent = checkedSavedCreationIntent(value.cycle.intent, value.cycle.profile_id);
  if (requestedIntent && (!savedIntent || requestedIntent.creation_mode !== savedIntent.creation_mode || requestedIntent.preferred_output_format !== savedIntent.preferred_output_format)) throw new Error("The saved cycle does not match its creation request.");
  return value as Cycle;
}
export function canDraft(proposal: Proposal, now = Date.now()) { return proposal.status === "VERIFIED" && proposal.payload.verification === "VERIFIED" && proposal.payload.next_action === "CREATE_DRAFT" && typeof proposal.expires_at === "string" && Date.parse(proposal.expires_at) > now; }
export function checkedProposalWorkflow(value: unknown, session: Session, influencerId: string, proposal: Proposal): Workflow {
  if (!object(value) || !uuid(value.id) || value.tenant_id !== session.tenant || value.influencer_id !== influencerId || !uuid(value.mission_id) || !["CREATED", "SOURCE_CAPTURED", "RESEARCHING", "RESEARCH_COMPLETE", "BRIEFING", "BRIEF_COMPLETE", "CONTENT_GENERATING", "CONTENT_COMPLETE", "QA_RUNNING", "REVISION_REQUIRED", "BLOCKED", "AWAITING_APPROVAL", "APPROVED", "FAILED"].includes(String(value.state)) || !["source_snapshot_id", "research_version_id", "asset_version_id", "qa_report_id"].every(key => value[key] === null || uuid(value[key])) || proposal.workflow_run_id !== null && proposal.workflow_run_id !== value.id) throw new Error("The saved story does not match this influencer and topic.");
  if (value.state === "AWAITING_APPROVAL" && !["source_snapshot_id", "research_version_id", "asset_version_id", "qa_report_id"].every(key => uuid(value[key]))) throw new Error("This draft does not have its current evidence and QA yet.");
  return value as Workflow;
}
export function suggestedTopics(cycle: Cycle | null, now = Date.now()) {
  return (cycle?.proposals.filter(proposal => canDraft(proposal, now)) ?? []).slice(0, 5);
}
export function currentTopicProfile(cycle: Cycle | null, profile: Profile | null) { return !!cycle && !!profile && profile.id === cycle.cycle.profile_id; }
export function checkedGeneration(value: unknown, session: Session, influencerId: string, expectedIntent?: CreationIntent): StoryGeneration {
  if (!object(value) || value.schema_version !== 1 || !["READY_FOR_REVIEW", "NEEDS_INPUT", "RETRY_WAIT", "FAILED"].includes(String(value.status)) || value.execution_mode !== "DETERMINISTIC" || !(value.selected_proposal_id === null || uuid(value.selected_proposal_id)) || !Array.isArray(value.blockers) || !value.blockers.every(item => object(item) && typeof item.code === "string" && typeof item.message === "string" && ["ADD_SOURCE", "CONFIGURE_RESEARCH", "START_NEW_SEARCH", "RETRY", "REVIEW_CONTENT", "CONTACT_ADMIN", "CHECK_PLAN"].includes(String(item.action)) && (item.retry_at === null || typeof item.retry_at === "string" && Number.isFinite(Date.parse(item.retry_at))))) throw new Error("The generated story result could not be validated.");
  const savedCycle = value.cycle === null ? null : checkedCycle(value.cycle, influencerId);
  const intent = checkedSavedCreationIntent(value.intent, savedCycle?.cycle.profile_id);
  if (expectedIntent && (!intent || intent.creation_mode !== expectedIntent.creation_mode || intent.preferred_output_format !== expectedIntent.preferred_output_format)) throw new Error("The story belongs to a different saved creation mode. Refresh before continuing.");
  const cycleIntent = savedCycle ? checkedSavedCreationIntent(savedCycle.cycle.intent, savedCycle.cycle.profile_id) : null;
  if (expectedIntent && !cycleIntent || cycleIntent && (!intent || cycleIntent.creation_mode !== intent.creation_mode || cycleIntent.preferred_output_format !== intent.preferred_output_format || cycleIntent.profile_version !== intent.profile_version)) throw new Error("The story result does not match its saved creation request.");
  if (value.workflow !== null) {
    const run = value.workflow;
    if (!object(run) || !uuid(run.id) || run.tenant_id !== session.tenant || run.influencer_id !== influencerId || !uuid(run.mission_id) || !["CREATED", "SOURCE_CAPTURED", "RESEARCHING", "RESEARCH_COMPLETE", "BRIEFING", "BRIEF_COMPLETE", "CONTENT_GENERATING", "CONTENT_COMPLETE", "QA_RUNNING", "REVISION_REQUIRED", "BLOCKED", "AWAITING_APPROVAL", "APPROVED", "FAILED"].includes(String(run.state)) || !["source_snapshot_id", "research_version_id", "asset_version_id", "qa_report_id"].every(key => run[key] === null || uuid(run[key]))) throw new Error("The generated draft does not belong to this workspace.");
    if (!savedCycle || !savedCycle.proposals.some(item => item.id === value.selected_proposal_id && item.workflow_run_id === run.id)) throw new Error("The generated draft is not linked to the selected story.");
  }
  if (value.status === "READY_FOR_REVIEW" && (!object(value.workflow) || value.workflow.state !== "AWAITING_APPROVAL" || !uuid(value.workflow.source_snapshot_id) || !uuid(value.workflow.asset_version_id) || !uuid(value.workflow.research_version_id) || !uuid(value.workflow.qa_report_id) || value.blockers.length)) throw new Error("This story is not ready for approval yet.");
  return value as StoryGeneration;
}
const list = (value: string) => [...new Set(value.split(",").map(item => item.trim()).filter(Boolean))];
export function discoveryReady(profile: Profile | null, preferences: Preferences | null, geography: string) {
  const researchPreferences = (value: Preferences) => ({ schema_version: value.schema_version, category_ids: value.category_ids, audience_segment_ids: value.audience_segment_ids, geography: value.geography, topics: value.topics });
  if (profile?.research_default?.ready && preferences && JSON.stringify(researchPreferences(preferences)) === JSON.stringify(researchPreferences(profile.profile)) && JSON.stringify(list(geography)) === JSON.stringify(profile.profile.geography)) return true;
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

export default function AgentWorkspace({ session, creators, categories, initialCreatorId, operator, admin = false, onClose, onManual, onCreated, onPlan }: { session: Session; creators: Influencer[]; categories: Category[]; initialCreatorId: string; operator: boolean; admin?: boolean; onClose: () => void; onManual: (creatorId: string) => void; onCreated: (run: Workflow, intent?: CreationIntent) => Promise<void>; onPlan?: () => void }) {
  const [creatorId, setCreatorId] = useState(initialCreatorId || creators[0]?.id || "");
  const [profile, setProfile] = useState<Profile | null>(null); const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [policyId, setPolicyId] = useState("");
  const [geography, setGeography] = useState(""); const [topics, setTopics] = useState(""); const [topic, setTopic] = useState("");
  const [cycle, setCycle] = useState<Cycle | null>(null); const [error, setError] = useState(""); const [notice, setNotice] = useState(""); const [busy, setBusy] = useState(false);
  const [generated, setGenerated] = useState<StoryGeneration | null>(null);
  const [clock, setClock] = useState(Date.now);
  const generation = useRef(0);
  const scope = useRef<AbortController | null>(null); const lock = useRef(false); const operations = useRef(new Map<string, Operation>());
  const selectedCreator = creators.find(item => item.id === creatorId);
  const identity = `${session.tenant}:${session.token}:${session.email}:${session.expiresAt}:${initialCreatorId}:${creatorId}:${selectedCreator?.character_config_version_id}:${selectedCreator?.visual_config_version_id}:${operator}:${admin}`; const currentIdentity = useRef(identity); currentIdentity.current = identity;
  const intent = suggestedIntent(preferences);
  const direction = JSON.stringify([preferences ? editorialDirection(preferences, geography, topics) : null, intent.creation_mode === "CEO" ? topic : ""]); const currentDirection = useRef(direction); currentDirection.current = direction;
  const active = (controller: AbortController) => scope.current === controller && currentIdentity.current === identity && !controller.signal.aborted;
  useEffect(() => { setCreatorId(initialCreatorId || creators[0]?.id || ""); }, [initialCreatorId]);
  useEffect(() => { setClock(Date.now()); }, [cycle, identity]);
  useEffect(() => {
    const now = Date.now();
    const dates = [cycle?.cycle.retry_at, ...(cycle?.proposals.map(item => item.expires_at) ?? [])].filter((item): item is string => !!item).map(Date.parse).filter(item => item > now);
    if (dates.length) { const timer = setTimeout(() => setClock(Date.now()), Math.min(Math.min(...dates) - now + 50, 2147483647)); return () => clearTimeout(timer); }
  }, [cycle, identity, clock]);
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
    try { await work(controller); } catch (cause) { if (active(controller) && currentDirection.current === direction) setError(cause instanceof Error ? cause.message : "Could not complete the request. Saved work can be resumed."); }
    finally { if (active(controller)) { lock.current = false; setBusy(false); } }
  }
  async function save(controller: AbortController, persistIntent = false) {
    if (!profile || !preferences) throw new Error("Wait for the influencer's preferences to load.");
    const next = { ...preferences, geography: list(geography), topics: list(topics), ...(persistIntent ? intent : {}) };
    if (!next.category_ids.length) throw new Error("Select at least one content category.");
    if (next.geography.length > 10 || next.topics.length > 10 || [...next.geography, ...next.topics].some(item => Array.from(item).length > 150 || /[\u0000-\u001f\u007f]/.test(item))) throw new Error("Use up to 10 places and 10 topics, each under 150 characters.");
    if (JSON.stringify(next) === JSON.stringify(profile.profile)) return profile;
    const saved = checkedProfile(await request(session, `organization/influencers/${creatorId}/profile`, "PUT", { expected_version: profile.version, profile: next }, controller.signal), creatorId);
    if (persistIntent) {
      const savedIntent = checkedCreationIntent(saved.profile);
      if (!savedIntent || savedIntent.creation_mode !== intent.creation_mode || savedIntent.preferred_output_format !== intent.preferred_output_format) throw new Error("The creation mode was not saved. Refresh before preparing content.");
    }
    if (active(controller) && currentDirection.current === direction) { setProfile(saved); setPreferences(saved.profile); setCycle(null); setGenerated(null); setNotice("Your content preferences are saved."); }
    return saved;
  }
  async function enableResearch(controller: AbortController) {
    if (!admin) return;
    const saved = await save(controller); if (!active(controller) || currentDirection.current !== direction) return;
    const template = saved.policy_templates.find(item => item.policy_id === policyId);
    if (!template) throw new Error("Select an available verified workspace research policy.");
    const updated = checkedProfile(await request(session, `organization/influencers/${creatorId}/research-policy`, "POST", { template_mission_id: template.mission_id, template_policy_id: template.policy_id, expected_profile_version: saved.version }, controller.signal), creatorId);
    if (active(controller)) { setProfile(updated); setPreferences(updated.profile); setGeography(updated.profile.geography.join(", ")); setTopics(updated.profile.topics.join(", ")); setCycle(null); operations.current.clear(); setNotice("Verified workspace research policy applied. Your next research cycle will use these saved preferences."); }
  }
  async function findStories(controller: AbortController) {
    if (currentDirection.current !== direction) return;
    if (!discoveryReady(profile, preferences, geography)) throw new Error("Automatic topic research is not configured for this category and country yet. Your influencer stays saved.");
    const saved = await save(controller, true); if (!active(controller) || currentDirection.current !== direction) return;
    // A new suggestion request pins its output purpose and exact saved profile.
    // Picking a proposal later preserves that identity instead of requerying its title.
    const input: ResearchInput = { influencer_id: creatorId, topic: intent.creation_mode === "CEO" ? topic.trim() : "", lookback_days: 7, max_stories: 5, ...intent, expected_profile_version: saved.version,
      ...(intent.creation_mode === "CEO" && !topic.trim() ? { topic_selection: "SUGGESTIONS" as const } : {}) };
    if (Array.from(input.topic).length > 150 || /[\u0000-\u001f\u007f]/.test(input.topic)) throw new Error("Use a topic of up to 150 characters on one line.");
    const { expected_profile_version: _expectedVersion, ...stableInput } = input;
    const signature = JSON.stringify(["research", saved.version, stableInput]); let operation = operations.current.get(signature);
    if (!operation) { operation = { key: crypto.randomUUID(), researchInput: input }; operations.current.set(signature, operation); }
    if (!operation.id) {
      const started = checkedCycle(await request(session, "organization/research-cycles", "POST", { ...operation.researchInput, idempotency_key: operation.key }, controller.signal), creatorId);
      const pinned = checkedSavedCreationIntent(started.cycle.intent, started.cycle.profile_id);
      if (!pinned || pinned.creation_mode !== intent.creation_mode || pinned.preferred_output_format !== intent.preferred_output_format) throw new Error("The saved topic search does not match your creation mode.");
      operation.id = started.cycle.id; operation.researchIntent = pinned;
      if (active(controller) && currentDirection.current === direction) setCycle(started);
    }
    if (!active(controller) || currentDirection.current !== direction) return;
    const result = checkedCycle(await request(session, `organization/research-cycles/${operation.id}/execute`, "POST", {}, controller.signal), creatorId);
    if (result.cycle.id !== operation.id || JSON.stringify(checkedSavedCreationIntent(result.cycle.intent, result.cycle.profile_id)) !== JSON.stringify(operation.researchIntent)) throw new Error("The research result does not match the saved topic search.");
    if (!active(controller) || currentDirection.current !== direction) return;
    setCycle(result); setGenerated(null); if (["COMPLETED", "NEEDS_INPUT", "FAILED"].includes(result.cycle.state)) operations.current.delete(signature);
    const refreshed = checkedProfile(await request(session, `organization/influencers/${creatorId}/profile`, "GET", undefined, controller.signal), creatorId);
    if (active(controller) && currentDirection.current === direction) {
      // Default adoption can advance the profile; retry must still execute the pinned cycle.
      if (currentTopicProfile(result, refreshed) && ["QUEUED", "RUNNING", "RETRY_WAIT"].includes(result.cycle.state)) {
        operations.current.delete(signature); operations.current.set(JSON.stringify(["research", refreshed.version, stableInput]), operation);
      }
      setProfile(refreshed); setPreferences(refreshed.profile); setGeography(refreshed.profile.geography.join(", ")); setTopics(refreshed.profile.topics.join(", "));
    }
  }
  async function resume(controller: AbortController) { if (!cycle || dirty || !currentTopicProfile(cycle, profile) || currentDirection.current !== direction) return; const result = checkedCycle(await request(session, `organization/research-cycles/${cycle.cycle.id}/execute`, "POST", {}, controller.signal), creatorId); if (result.cycle.id !== cycle.cycle.id) throw new Error("The research result does not match the saved topic search."); if (active(controller) && currentDirection.current === direction) setCycle(result); }
  async function draft(proposal: Proposal, controller: AbortController) {
    if (currentDirection.current !== direction) return;
    if (dirty || !currentTopicProfile(cycle, profile)) throw new Error("The editorial direction changed. Suggest fresh topics before creating a story.");
    if (!cycle?.proposals.some(item => item.id === proposal.id) || !canDraft(proposal)) throw new Error("This story needs a fresh evidence review before drafting.");
    const run = checkedProposalWorkflow(await request<unknown>(session, `organization/proposals/${proposal.id}/workflow`, "POST", {}, controller.signal), session, creatorId, proposal);
    if (!active(controller) || currentDirection.current !== direction) return;
    const linked = checkedCycle(await request<unknown>(session, `organization/research-cycles/${cycle.cycle.id}`, "GET", undefined, controller.signal), creatorId);
    if (linked.cycle.id !== cycle.cycle.id || linked.cycle.profile_id !== cycle.cycle.profile_id || JSON.stringify(checkedSavedCreationIntent(linked.cycle.intent)) !== JSON.stringify(checkedSavedCreationIntent(cycle.cycle.intent)) || !linked.proposals.some(item => item.id === proposal.id && item.workflow_run_id === run.id)) throw new Error("The saved draft is not linked to the topic you chose.");
    if (active(controller) && currentDirection.current === direction) { setCycle(linked); await onCreated(run, checkedSavedCreationIntent(cycle.cycle.intent, cycle.cycle.profile_id) ?? undefined); }
  }
  const dirty = !!profile && !!preferences && JSON.stringify({ ...preferences, geography: list(geography), topics: list(topics) }) !== JSON.stringify(profile.profile);
  const creator = creators.find(item => item.id === creatorId);
  const ready = discoveryReady(profile, preferences, geography);
  const qualified = suggestedTopics(cycle, clock);
  const held = cycle?.proposals.filter(proposal => !canDraft(proposal, clock)) ?? [];
  const staleTopics = !!cycle && !currentTopicProfile(cycle, profile);
  const pending = !!cycle && ["QUEUED", "RUNNING", "RETRY_WAIT"].includes(cycle.cycle.state);
  function recommendation(proposal: Proposal) {
    const available = canDraft(proposal, clock);
    return <article className="opportunity-card" key={proposal.id}>
      <span className={`pill ${available && !staleTopics ? "success" : proposal.status === "BLOCKED" ? "danger" : "warning"}`}>{available ? staleTopics ? "Needs fresh research" : "Ready to draft" : "Needs evidence"}</span>
      <h3>{proposal.payload.title}</h3>
      <p>{available ? proposal.payload.reasons.join(" ") : storyRecovery(proposal)}</p>
      <div className="source-links">{proposal.payload.source_urls.map((url, index) => { const safe = safeSourceURL(url); return safe ? <a key={index} href={safe} target="_blank" rel="noopener noreferrer">Official source {index + 1} ↗</a> : <span key={index}>Source link unavailable</span>; })}</div>
      {available && <><button className="button primary compact" disabled={busy || !operator || dirty || staleTopics} onClick={() => void act(controller => draft(proposal, controller))}>{proposal.workflow_run_id ? "Open / resume draft" : "Create story"}<Icon name="arrow" size={15}/></button><p className="small muted">{staleTopics ? "These topics belong to an older editorial direction. Suggest fresh topics to continue." : "Prepares a sourced story draft. Its script and final images or video are reviewed separately."}</p></>}
      <details className="agent-preferences"><summary>Evidence and selection details</summary>{!available && <p>{proposal.payload.reasons.join(" ")}</p>}<p className="small muted">{proposal.payload.notice}</p>{proposal.payload.score !== null && <p className="small">Audience relevance: {proposal.payload.score.toFixed(1)} · this is not a prediction of reach.</p>}</details>
    </article>;
  }
  async function generateStories(controller: AbortController) {
    if (currentDirection.current !== direction) return;
    if (intent.creation_mode === "CEO" && !topic.trim()) throw new Error("Choose a topic, or select one of the suggested topics below.");
    if (!discoveryReady(profile, preferences, geography)) throw new Error("Automatic topic research is not configured for this category and country yet. Your influencer stays saved.");
    const saved = await save(controller, true); if (!active(controller) || currentDirection.current !== direction) return;
    const input = { creator_id: creatorId, topic: intent.creation_mode === "CEO" ? topic.trim() : "", ...intent, expected_profile_version: saved.version };
    if (Array.from(input.topic).length > 150 || /[\u0000-\u001f\u007f]/.test(input.topic)) throw new Error("Use a topic of up to 150 characters on one line.");
    const stableInput = { creator_id: input.creator_id, topic: input.topic, creation_mode: input.creation_mode, preferred_output_format: input.preferred_output_format };
    const signature = JSON.stringify(["generate", saved.version, stableInput]); let operation = operations.current.get(signature);
    if (!operation) { operation = { key: crypto.randomUUID(), storyInput: input }; operations.current.set(signature, operation); }
    const result = checkedGeneration(await request(session, "organization/story-generations", "POST", { ...operation.storyInput, idempotency_key: operation.key }, controller.signal), session, creatorId, intent);
    if (!active(controller) || currentDirection.current !== direction) return;
    setGenerated(result); setCycle(result.cycle);
    // Keep the same key after interruption or backoff so the server resumes persisted work.
    if (["READY_FOR_REVIEW", "NEEDS_INPUT", "FAILED"].includes(result.status)) operations.current.delete(signature);
    if (result.status === "READY_FOR_REVIEW" && result.workflow) { await onCreated(result.workflow, checkedSavedCreationIntent(result.intent) ?? undefined); return; }
    // Applying a workspace default can advance the saved profile during this request.
    const refreshed = checkedProfile(await request(session, `organization/influencers/${creatorId}/profile`, "GET", undefined, controller.signal), creatorId);
    if (!active(controller) || currentDirection.current !== direction) return;
    if (result.status === "RETRY_WAIT") operations.current.set(JSON.stringify(["generate", refreshed.version, stableInput]), operation);
    setProfile(refreshed); setPreferences(refreshed.profile); setGeography(refreshed.profile.geography.join(", ")); setTopics(refreshed.profile.topics.join(", "));
  }
  function chooseMode(mode: CreationIntent["creation_mode"]) {
    const controller = scope.current;
    if (!preferences || !controller || !active(controller) || !operator || currentDirection.current !== direction) return;
    if (checkedCreationIntent(preferences)?.creation_mode === mode) return;
    operations.current.clear(); generation.current += 1; setCycle(null); setGenerated(null); setError(""); setNotice(""); setTopic("");
    setPreferences({ ...preferences, creation_mode: mode, preferred_output_format: intent.preferred_output_format });
  }
  const topicValid = intent.creation_mode === "AUTO" || !!topic.trim() && Array.from(topic.trim()).length <= 150 && !/[\u0000-\u001f\u007f]/.test(topic);
  return <Modal title="Create content" onClose={onClose} wide><div className="composer-heading"><span className="eyebrow">YOUR INFLUENCER → STORY → {intent.preferred_output_format === "VIDEO" ? "VIDEO" : "CAROUSEL"}</span><h2>Let {creator?.name ?? "your influencer"} create the next story.</h2><p className="muted">Choose how you want to work. Your saved category, appearance and voice guide the journey to content you can review.</p></div>
    <fieldset className="plain-fieldset form-stack" disabled={busy}>
      <section className="onboarding-assistant" aria-label="Choose your creation mode"><strong>{creator?.name ?? "Your influencer"} · {preferences?.category_ids.map(id => categories.find(item => item.id === id)?.name ?? label(id)).join(" · ") || "Loading category…"}</strong><p>{creator?.objective || "Your saved mission guides the story."}</p>
        <div className="form-two"><button type="button" className={`button ${intent.creation_mode === "AUTO" ? "lime" : "secondary"}`} aria-pressed={intent.creation_mode === "AUTO"} disabled={busy || !operator || !preferences} onClick={() => chooseMode("AUTO")}>Auto mode</button><button type="button" className={`button ${intent.creation_mode === "CEO" ? "lime" : "secondary"}`} aria-pressed={intent.creation_mode === "CEO"} disabled={busy || !operator || !preferences} onClick={() => chooseMode("CEO")}>CEO mode</button></div>
        <p>{intent.creation_mode === "AUTO" ? "AI chooses a supported topic for your category and prepares the story draft. You review before creating the final video and posting." : "You choose the topic. AI checks its sources and prepares the story draft, then you continue to its script and video."}</p>
        {!profile?.profile.creation_mode && <p className="small muted">Auto mode is suggested. Your choice is saved when you prepare content or save your preferences.</p>}
        {intent.creation_mode === "CEO" && <label>Your topic<input value={topic} onChange={event => { const controller = scope.current; if (controller && active(controller) && operator && currentDirection.current === direction) { operations.current.clear(); setGenerated(null); setTopic(event.target.value); } }} maxLength={150} placeholder="What should your influencer talk about?"/></label>}
        {ready && <button className="button primary" disabled={busy || !operator || !profile || !topicValid} onClick={() => void act(generateStories)}><Icon name="spark" size={17}/>{busy ? "Preparing your story…" : intent.creation_mode === "AUTO" ? "Prepare my next story" : "Prepare this topic"}</button>}
        {ready && intent.creation_mode === "CEO" && <button className="button secondary compact" disabled={busy || !operator} onClick={() => void act(findStories)}>Suggest topics</button>}
        <p className="small muted">{intent.preferred_output_format === "VIDEO" ? "Preparing for video" : "Preparing a carousel"} · topic research does not use your content allowance. Nothing is posted without your approval. A saved story draft is not a finished video.</p>
      </section>
      {profile && !ready && <section className="notice" role="status"><strong>Your influencer is saved. Topic research needs setup.</strong><p>Automatic source coverage is not configured for this category and country yet. An administrator needs to connect reviewed research before your agents can suggest factual stories. You can keep setting up the character and voice; adding your own source is optional below.</p></section>}
      <details className="agent-preferences"><summary>Customize · optional</summary><div className="form-two"><label>Influencer<select value={creatorId} onChange={event => { const controller = scope.current; if (controller && active(controller) && !lock.current && creators.some(item => item.id === event.target.value)) setCreatorId(event.target.value); }}>{creators.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Content format<select value={intent.preferred_output_format} onChange={event => { const controller = scope.current; if (!preferences || !controller || !active(controller) || !operator || lock.current || currentDirection.current !== direction || !["VIDEO", "CAROUSEL"].includes(event.target.value)) return; operations.current.clear(); generation.current += 1; setGenerated(null); setCycle(null); setPreferences({ ...preferences, creation_mode: intent.creation_mode, preferred_output_format: event.target.value as CreationIntent["preferred_output_format"] }); }}><option value="VIDEO">Speaking video</option><option value="CAROUSEL">Carousel</option></select></label></div>
      {profile && preferences && <details className="agent-preferences"><summary>Editorial direction · {preferences.category_ids.map(id => categories.find(item => item.id === id)?.name ?? label(id)).join(" + ")}</summary><p className="small muted">Edit {creator?.name ?? "your creator"}’s categories and topics at any time. Changing this direction requires fresh recommendations.</p><div className="category-choices">{categories.map(item => <label key={item.id}><input type="checkbox" checked={preferences.category_ids.includes(item.id)} disabled={!operator} onChange={event => setPreferences({ ...preferences, category_ids: event.target.checked ? [...preferences.category_ids, item.id] : preferences.category_ids.filter(id => id !== item.id) })}/>{item.name}</label>)}</div><div className="form-two"><label>Countries or places<input value={geography} onChange={event => setGeography(event.target.value)} placeholder="Comma separated, e.g. ES" disabled={!operator}/></label><label>Content pillars<input value={topics} onChange={event => setTopics(event.target.value)} placeholder="Comma separated topics" disabled={!operator}/></label></div>{profile.audiences.length > 0 && <div className="category-choices">{profile.audiences.map(item => <label key={item.id}><input type="checkbox" checked={preferences.audience_segment_ids.includes(item.id)} disabled={!operator} onChange={event => setPreferences({ ...preferences, audience_segment_ids: event.target.checked ? [...preferences.audience_segment_ids, item.id] : preferences.audience_segment_ids.filter(id => id !== item.id) })}/>{label(item.code)}</label>)}</div>}<button className="button secondary compact" disabled={!operator} onClick={() => void act(async controller => { await save(controller); })}>Save editorial direction</button><p className="small muted">Connected source coverage: {profile.coverage.filter(item => item.enabled && preferences.category_ids.includes(item.category_id)).map(item => `${item.source} (${item.country})`).join(" · ") || "No verified discovery connector for these categories yet"}. {!profile.mission_policy_ready && "A reviewed mission policy is required for automated factual discovery."}</p></details>}
      {profile && !profile.mission_policy_ready && <details className="agent-preferences"><summary>Research setup · administrator required</summary><p className="small muted">A reviewed mission policy is required before automatic discovery. Applying a policy is a separate choice; it does not start research.</p>{admin && profile.policy_templates.length > 0 ? <><label>Workspace research policy<select value={policyId} onChange={event => setPolicyId(event.target.value)}>{profile.policy_templates.map(item => <option key={item.policy_id} value={item.policy_id}>{item.name}</option>)}</select></label><button className="button secondary compact" onClick={() => void act(enableResearch)}>Use verified workspace research policy</button></> : <p className="small muted">Ask a workspace administrator to configure the research policy.</p>}</details>}
      <div className="opportunity-actions">{ready && intent.creation_mode === "AUTO" && <button className="button secondary" disabled={busy || !operator} onClick={() => void act(findStories)}>Suggest topics</button>}<button className="button secondary" disabled={busy || !operator || !profile} onClick={() => { const controller = scope.current; if (controller && active(controller) && currentDirection.current === direction && !lock.current && operator && profile) onManual(creatorId); }}>I have my own source</button></div><p className="small muted">Your own source is optional. Your team handles source details for supported topics; your plan allowance still applies.</p></details>
    </fieldset>
    {error && <p className="notice error" role="alert">{error}</p>}{notice && <p className="notice" role="status">{notice}</p>}{dirty && <p className="notice">Editorial direction changed. Find stories again to use your updated preferences.</p>}{staleTopics && !busy && <p className="notice">Your saved editorial direction changed after this research. Suggest topics again to use the current direction; previous story history stays saved.</p>}
    {generated && generated.status !== "READY_FOR_REVIEW" && <section className="onboarding-assistant" role="status"><strong>{generated.status === "RETRY_WAIT" ? "Resume your saved story after the retry time" : "Your team needs one next step"}</strong>{generated.blockers.map((blocker, index) => <p key={index}>{blocker.message}{blocker.retry_at && <> Retry after {new Date(blocker.retry_at).toLocaleString()}.</>}</p>)}{onPlan && generated.blockers.some(item => item.action === "CHECK_PLAN") && <button className="button secondary compact" disabled={busy} onClick={() => { const controller = scope.current; if (controller && active(controller)) onPlan(); }}>View plan and allowance</button>}{generated.workflow && <button className="button secondary compact" disabled={busy} onClick={() => { const controller = scope.current; if (controller && active(controller) && currentDirection.current === direction && generated.workflow) void onCreated(generated.workflow, checkedSavedCreationIntent(generated.intent) ?? undefined); }}>Review saved draft</button>}</section>}
    {cycle && <><div className="section-heading"><div><span className={`pill ${stateTone(cycle.cycle.state)}`}>{label(cycle.cycle.state)}</span><h3>{staleTopics ? "Saved topics need fresh research" : qualified.length ? `Choose from ${qualified.length} verified ${qualified.length === 1 ? "topic" : "topics"}` : pending ? "Research in progress" : "No story is ready to draft yet"}</h3></div>{pending && <button className="button secondary compact" disabled={busy || !operator || dirty || staleTopics || !!cycle.cycle.retry_at && Date.parse(cycle.cycle.retry_at) > clock} onClick={() => void act(resume)}>Resume saved research</button>}</div>{cycle.cycle.retry_at && <p className="small muted">Retry available after {new Date(cycle.cycle.retry_at).toLocaleString()}.</p>}
      {!qualified.length && !pending && <section className="onboarding-assistant"><strong>No topic passed the evidence checks yet.</strong><p>Your team keeps uncertain or conflicting stories out of content. Try fresh suggestions or change the optional direction. You can add your own source if you already have one.</p></section>}
      {!!qualified.length && <div className="opportunity-list">{qualified.map(recommendation)}</div>}
      {!!held.length && <details className="agent-preferences"><summary>{held.length} {held.length === 1 ? "story needs" : "stories need"} more evidence · see why</summary><div className="opportunity-list">{held.map(recommendation)}</div>{!!qualified.length && <button className="button secondary compact" disabled={busy || !operator} onClick={() => onManual(creatorId)}>Add a trusted source</button>}</details>}
      <details className="agent-preferences"><summary>Research activity</summary><p className="small muted">{cycle.attempts.length} recorded skill attempts · {cycle.audit.length} audit events · human approval is required before publication.</p></details>
    </>}
    <p className="small muted">Topic → story draft and QA → final images or video → your approval → connected account posting → actual post insights. Audience relevance is not a guarantee of viral reach.</p>
  </Modal>;
}
