"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MediaSetup from "./MediaSetup";
import GeneratedVisuals, { type GeneratedScript } from "./GeneratedVisuals";
import VideoPlanning, { type VideoAllowance, type VideoEstimate } from "./VideoPlanning";

type Workflow = { id: string; influencer_id: string; state: string; asset_version_id: string | null; research_version_id: string | null; qa_report_id: string | null };
type TextChoice = { path: string; text: string; kind: string };
type Profile = { id: string; version: number; display_name?: string; visual_config_version_id: string; content_hash: string; payload: { voice_id: string; tts_model: string; presenter_provider: string; tts_usd_per_1000_characters: string; avatar_usd_per_second: string; price_reference: string; price_checked_at: string } };
type VisualConfiguration = { id: string; version: number };
type Policy = { id: string; version: number; enabled: boolean; per_run_usd: string | number; per_day_usd: string | number; expires_at: string };
type Job = { id: string; stage: string; status: string; attempt: number; provider: string; expected_max_cost: string | number; actual_cost: string | number | null; retry_at: string | null; error_category: string | null; result?: { audio_sha256?: string } | null };
type Preflight = { schema_version: 1; action: "AUDITION" | "CONTINUE_PAID" | "RESUME_FREE" | "RECORD_FAILURE" | "REVIEW" | "DOWNLOAD" | "NONE"; allowed: boolean; auto_resume: boolean; blockers: { code: string; message: string }[]; allowance: VideoAllowance };
type MediaRun = { preflight: Preflight; id: string; sequence: number; status: string; video_plan_id: string | null; plan_current: boolean; profile_id: string; visual_config_version_id: string; asset_version_id: string; research_version_id: string; qa_report_id: string; script_hash: string; script: GeneratedScript; manifest_hash: string | null; manifest: Record<string, unknown> | null; qa_result: { status: string; findings: unknown[] } | null; next_poll_at: string | null; error_category: string | null; jobs: Job[]; approvals: { id: string; decision: string; created_at: string; comment: string | null }[] };
type Collection = { allowance: VideoAllowance | null; profiles: Profile[]; configurations: VisualConfiguration[]; spend_policies: Policy[]; dependencies: Record<string, unknown>; runs: MediaRun[] };
type Checks = { identity: boolean; voice: boolean; lip_sync: boolean; captions: boolean; disclosure: boolean };
type Props = { tenant: string; token: string; run: Workflow; operator: boolean; approver: boolean; admin: boolean; choices: TextChoice[]; onReadinessChange?: (result: { workflow_run_id: string; asset_version_id: string | null; research_version_id: string | null; qa_report_id: string | null; artifact_id: string | null; ready: boolean }) => void };
const emptyChecks = (): Checks => ({ identity: false, voice: false, lip_sync: false, captions: false, disclosure: false });
const empty: Collection = { allowance: null, profiles: [], configurations: [], spend_policies: [], dependencies: {}, runs: [] };
const maximumVideoBytes = 200 * 1024 * 1024;
const terminal = new Set(["AWAITING_APPROVAL", "APPROVED", "REJECTED", "BLOCKED", "FAILED", "UNKNOWN_OUTCOME"]);
function profileLabel(profile: Profile) { const model = profile.payload.tts_model === "eleven_multilingual_v2" ? "Multilingual narration" : profile.payload.tts_model === "eleven_v3" ? "Expressive narration" : "Reviewed narration"; return `${typeof profile.display_name === "string" && profile.display_name.trim() || "Saved speaking voice"} · ${model}`; }

async function failure(response: Response) {
  if (response.headers.get("content-type")?.split(";")[0] === "application/json") {
    const result = await response.json();
    if (typeof result.detail === "string") return new Error(result.detail);
  }
  return new Error(`Media request failed (${response.status}). Refresh saved state before retrying.`);
}

export default function MediaPanel({ tenant, token, run, operator, approver, admin, choices, onReadinessChange }: Props) {
  const [collection, setCollection] = useState<Collection>(empty);
  const [profileId, setProfileId] = useState("");
  const [selectedPaths, setSelectedPaths] = useState<string[]>([]);
  const [mediaId, setMediaId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [spendAcknowledgement, setSpendAcknowledgement] = useState<string | null>(null);
  const [checks, setChecks] = useState<Checks>(emptyChecks);
  const [comment, setComment] = useState("");
  const [preview, setPreview] = useState<{ identity: string; url: string } | null>(null);
  const [audioPreview, setAudioPreview] = useState<{ identity: string; url: string } | null>(null);
  const [listened, setListened] = useState<string | null>(null);
  const [voiceAcknowledgement, setVoiceAcknowledgement] = useState<string | null>(null);
  const [estimate, setEstimate] = useState<{ identity: string; data: VideoEstimate } | null>(null);
  const [estimateError, setEstimateError] = useState("");
  const [estimateRevision, setEstimateRevision] = useState(0);
  const [hasVideoPlans, setHasVideoPlans] = useState(false);
  const [automaticStopped, setAutomaticStopped] = useState<string | null>(null);
  const scope = useMemo(() => ({}), [tenant, token, run.id, run.asset_version_id, run.research_version_id, run.qa_report_id, run.state, operator, approver, admin]);
  const active = useRef(scope); active.current = scope;
  const controller = useRef<AbortController | null>(null);
  const urls = useRef(new Set<string>());
  const keys = useRef(new Map<string, string>());
  const inFlight = useRef<object | null>(null);

  const request = useCallback(async (path: string, method = "GET", body?: unknown, signal?: AbortSignal) => {
    if (active.current !== scope) throw new Error("Workspace changed. Refresh the current video.");
    return fetch(`/api/internal/${path}`, {
    method, cache: "no-store", signal: signal ?? controller.current?.signal,
    credentials: "same-origin", headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), "X-Tenant-ID": tenant, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    });
  }, [tenant, token, scope]);
  const json = useCallback(async <T,>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> => {
    const response = await request(path, method, body, signal);
    if (!response.ok) throw await failure(response);
    if (response.headers.get("content-type")?.split(";")[0] !== "application/json") throw new Error("Expected a typed media response.");
    return response.json() as Promise<T>;
  }, [request]);
  const load = useCallback(async (preferred?: string) => {
    const [data, visual] = await Promise.all([
      json<Omit<Collection, "configurations">>(`workflow-runs/${run.id}/media-runs`),
      json<{ configurations: VisualConfiguration[] }>(`workflow-runs/${run.id}/renders`),
    ]);
    if (active.current !== scope || controller.current?.signal.aborted) return;
    data.profiles.sort((a, b) => b.version - a.version); data.runs.sort((a, b) => b.sequence - a.sequence);
    visual.configurations.sort((a, b) => b.version - a.version);
    setCollection({ ...data, configurations: visual.configurations }); setEstimateRevision(old => old + 1);
    setProfileId(data.profiles[0]?.visual_config_version_id === visual.configurations[0]?.id ? data.profiles[0]?.id ?? "" : "");
    setMediaId(old => data.runs.some(r => r.id === preferred) ? preferred! : data.runs.some(r => r.id === old) ? old : data.runs[0]?.id ?? "");
  }, [json, run.id, scope]);

  useEffect(() => {
    const abort = new AbortController(); controller.current = abort;
    inFlight.current = null;
    setCollection(empty); setAutomaticStopped(null); setProfileId(""); setSelectedPaths([]); setMediaId(""); setBusy(false); setMessage(""); setHasVideoPlans(false);
    setSpendAcknowledgement(null); setChecks(emptyChecks()); setComment(""); setPreview(null); setAudioPreview(null); setListened(null); setVoiceAcknowledgement(null); setEstimate(null); setEstimateError(""); keys.current.clear();
    load().catch(error => { if (active.current === scope && !abort.signal.aborted) setMessage(error instanceof Error ? error.message : "Could not load media runs."); });
    return () => { abort.abort(); for (const url of urls.current) URL.revokeObjectURL(url); urls.current.clear(); };
  }, [load, scope]);

  const current = collection.runs.find(row => row.id === mediaId);
  const latestProfile = collection.profiles[0];
  const latestConfiguration = collection.configurations[0];
  const configurationIdentity = `${latestProfile?.id ?? ""}:${latestConfiguration?.id ?? ""}`;
  const currentPlan = !!current && current.plan_current === true && (current.video_plan_id === null ? !hasVideoPlans : typeof current.video_plan_id === "string" && !!current.video_plan_id);
  const planIdentity = current ? `${current.video_plan_id}:${current.plan_current}:${hasVideoPlans}` : "";
  const currentIdentity = current ? `${current.id}:${current.manifest_hash}:${configurationIdentity}:${planIdentity}` : "";
  const identityRef = useRef(currentIdentity); identityRef.current = currentIdentity;
  const speechHash = current?.jobs.find(job => job.stage === "SPEECH" && job.status === "SUCCEEDED")?.result?.audio_sha256;
  const audioIdentity = current && speechHash ? `${current.id}:${speechHash}:${configurationIdentity}:${planIdentity}` : "";
  const audioIdentityRef = useRef(audioIdentity); audioIdentityRef.current = audioIdentity;
  const policy = [...collection.spend_policies].sort((a, b) => b.version - a.version)[0];
  const spendIdentity = current && policy ? `${current.id}:${current.profile_id}:${policy.id}` : "";
  const estimateIdentity = current ? `${current.id}:${current.script_hash}:${current.status}:${audioIdentity}:${configurationIdentity}:${policy?.id ?? ""}` : "";
  const currentEstimate = estimate?.identity === estimateIdentity ? estimate.data : null;
  const exact = !!current && current.asset_version_id === run.asset_version_id && current.research_version_id === run.research_version_id && current.qa_report_id === run.qa_report_id;
  const latest = !!current && !collection.runs.some(row => row.sequence > current.sequence);
  const currentProfile = !!current && !!latestProfile && current.profile_id === latestProfile.id;
  const currentVisual = !!current && !!latestConfiguration && current.visual_config_version_id === latestConfiguration.id && latestProfile?.visual_config_version_id === latestConfiguration.id;
  const currentRevisions = exact && latest && currentProfile && currentVisual && currentPlan;
  const profileReady = !!profileId && profileId === latestProfile?.id && !!latestConfiguration && latestProfile.visual_config_version_id === latestConfiguration.id;
  const speechReady = ["live_enabled", "elevenlabs_configured", "ffmpeg_available", "ffprobe_available"].every(key => collection.dependencies[key] === true);
  const budgetReady = !!policy?.enabled && Date.parse(policy.expires_at) > Date.now();
  const executable = operator && !!current && !terminal.has(current.status) && currentRevisions && run.state === "APPROVED";
  const freeResume = current?.status === "AVATAR_PENDING" || current?.status === "AVATAR_READY";
  const capability = current?.preflight;
  const capabilityValid = capability?.schema_version === 1 && typeof capability.allowed === "boolean" && typeof capability.auto_resume === "boolean" && Array.isArray(capability.blockers) && capability.blockers.every(blocker => typeof blocker.code === "string" && typeof blocker.message === "string");
  const capabilityIdentity = JSON.stringify(capability ?? null);
  const canAudition = executable && current.status === "CREATED" && speechReady && budgetReady && capabilityValid && capability?.action === "AUDITION" && capability.allowed;
  const canExecute = executable && current.status !== "CREATED" && capabilityValid && capability?.allowed === true && (freeResume ? capability.action === "RESUME_FREE" : collection.dependencies.live_enabled === true && collection.dependencies.heygen_configured === true && budgetReady && capability.action === "CONTINUE_PAID");
  const canRecordFailure = executable && capabilityValid && capability?.allowed === true && capability.action === "RECORD_FAILURE";
  const canListen = !!speechHash && !!current && !["BLOCKED", "FAILED", "REJECTED", "UNKNOWN_OUTCOME"].includes(current.status) && currentRevisions && run.state === "APPROVED";
  const canReview = approver && current?.status === "AWAITING_APPROVAL" && current.qa_result?.status === "PASS" && currentRevisions && run.state === "APPROVED";
  const readyForDownload = !busy && current?.status === "APPROVED" && current.qa_result?.status === "PASS" && !!current.manifest_hash && current.approvals[0]?.decision === "APPROVE" && currentRevisions && run.state === "APPROVED";
  useEffect(() => {
    if (active.current !== scope || controller.current?.signal.aborted) return;
    const identity = { workflow_run_id: run.id, asset_version_id: run.asset_version_id, research_version_id: run.research_version_id, qa_report_id: run.qa_report_id, artifact_id: current?.id ?? null };
    onReadinessChange?.({ ...identity, ready: readyForDownload });
    return () => onReadinessChange?.({ ...identity, ready: false });
  }, [scope, onReadinessChange, current?.id, readyForDownload]);
  const view = useMemo(() => ({}), [scope, configurationIdentity, currentIdentity, current?.status, spendIdentity, audioIdentity, canAudition, canExecute, canReview, spendAcknowledgement, voiceAcknowledgement, listened, hasVideoPlans, capabilityIdentity, canRecordFailure]);
  const activeView = useRef(view); activeView.current = view;

  useEffect(() => {
    setChecks(emptyChecks()); setComment(""); setPreview(null); setAudioPreview(null); setListened(null); setVoiceAcknowledgement(null); setSpendAcknowledgement(null);
    for (const url of urls.current) URL.revokeObjectURL(url); urls.current.clear();
  }, [currentIdentity, spendIdentity, audioIdentity]);

  useEffect(() => {
    setSelectedPaths([]); keys.current.clear();
  }, [configurationIdentity]);

  useEffect(() => {
    const abort = new AbortController(); setEstimate(null); setEstimateError("");
    if (current) void json<VideoEstimate>(`media-runs/${current.id}/estimate`, "GET", undefined, abort.signal).then(data => {
      if (data.schema_version !== 1 || data.profile_id !== current.profile_id || !Number.isSafeInteger(data.characters) || data.characters < 0 || !Number.isFinite(data.estimated_duration_seconds) || !(data.measured_duration_seconds === null || Number.isFinite(data.measured_duration_seconds)) || ![data.speech_usd, data.presenter_usd, data.total_usd].every(amount => typeof amount === "string" && /^\d+(?:\.\d+)?$/.test(amount)) || typeof data.eligible !== "boolean" || !Array.isArray(data.blockers) || !data.blockers.every(blocker => typeof blocker === "string") || typeof data.notice !== "string") throw new Error("A current media cost estimate is unavailable.");
      if (active.current === scope && !abort.signal.aborted) setEstimate({ identity: estimateIdentity, data });
    }).catch(error => { if (active.current === scope && !abort.signal.aborted) setEstimateError(error instanceof Error ? error.message : "Could not estimate this media request."); });
    return () => abort.abort();
  }, [json, scope, estimateIdentity, estimateRevision, current?.id, current?.profile_id]);

  async function action(work: () => Promise<void>) {
    if (active.current !== scope || activeView.current !== view || inFlight.current || controller.current?.signal.aborted) return;
    const task = {}; inFlight.current = task;
    setBusy(true); setMessage("");
    try { await work(); }
    catch (error) { if (active.current === scope && !controller.current?.signal.aborted) setMessage(error instanceof Error ? error.message : "Request failed; refresh saved state."); }
    finally { if (inFlight.current === task) { inFlight.current = null; if (active.current === scope) setBusy(false); } }
  }

  useEffect(() => {
    if (!current || !canExecute || !freeResume || capability?.auto_resume !== true || automaticStopped === currentIdentity || busy) return;
    const captured = currentIdentity;
    const due = current.next_poll_at ? Date.parse(current.next_poll_at) : Date.now();
    if (!Number.isFinite(due)) return;
    const timer = setTimeout(() => {
      if (active.current !== scope || identityRef.current !== captured || activeView.current !== view || inFlight.current || controller.current?.signal.aborted) return;
      void action(async () => {
        try { await json(`media-runs/${current.id}/resume-free`, "POST"); await load(current.id); }
        catch (error) { if (active.current === scope && identityRef.current === captured) setAutomaticStopped(captured); throw error; }
      });
    }, Math.max(1000, Math.min(300000, due - Date.now())));
    return () => clearTimeout(timer);
  }, [current?.id, current?.status, current?.next_poll_at, currentIdentity, capabilityIdentity, canExecute, freeResume, automaticStopped, busy, json, load, scope, view]);

  async function video(exportApproved: boolean) {
    if (!current?.manifest_hash) return;
    const captured = currentIdentity;
    const response = await request(`media-runs/${current.id}/video${exportApproved ? "?export=true" : ""}`);
    if (!response.ok) throw await failure(response);
    if (response.headers.get("content-type")?.split(";")[0] !== "video/mp4") throw new Error("Expected an authenticated MP4.");
    const blob = await response.blob();
    if (!blob.size || blob.size > maximumVideoBytes) throw new Error("Video exceeds the supported 200 MiB preview limit.");
    if (active.current !== scope || identityRef.current !== captured || controller.current?.signal.aborted) return;
    const url = URL.createObjectURL(blob); urls.current.add(url);
    if (exportApproved) {
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = `media-${current.id}.mp4`; anchor.click();
      setMessage("Downloaded the current human-approved MP4. Nothing was published.");
    } else {
      if (preview) { URL.revokeObjectURL(preview.url); urls.current.delete(preview.url); }
      setPreview({ identity: captured, url });
    }
  }

  async function voice() {
    if (!current || !speechHash || !canListen) return;
    const captured = audioIdentity;
    const response = await request(`media-runs/${current.id}/audio/${speechHash}`);
    if (!response.ok) throw await failure(response);
    if (response.headers.get("content-type")?.split(";")[0] !== "audio/mpeg") throw new Error("Expected an authenticated voice preview.");
    const blob = await response.blob();
    if (!blob.size || blob.size > 12_000_000) throw new Error("Voice preview exceeds the supported 12 MB limit.");
    if (active.current !== scope || audioIdentityRef.current !== captured || controller.current?.signal.aborted) return;
    const url = URL.createObjectURL(blob); urls.current.add(url);
    if (audioPreview) { URL.revokeObjectURL(audioPreview.url); urls.current.delete(audioPreview.url); }
    setAudioPreview({ identity: captured, url }); setListened(null); setVoiceAcknowledgement(null);
  }

  return <section aria-label="Speaking video review" style={{ borderTop: "1px solid #ccc", marginTop: 20 }}>
    <h2>Speaking video</h2>
    <p>Listen to a paid voice preview first, then explicitly continue to a talking presenter and review the exact MP4. The voice preview uses ElevenLabs; continuing to video also uses HeyGen. Nothing is published.</p>
    <button disabled={busy} onClick={() => action(() => load())}>Refresh videos and dependencies</button>
    <p role="status">{busy ? "Working… Saved jobs may continue if a request times out; refresh before resuming." : message}</p>
    {run.state === "APPROVED" && (!profileReady || !speechReady || !budgetReady) && <p className="notice" role="status">{!profileReady ? "Save a speaking voice for the current character before creating a video." : !speechReady ? "Video generation needs platform setup. Your approved story stays saved; your administrator can enable the required media services." : "A current spending allowance is needed before new paid generation."}</p>}
    <details><summary>Generation service status</summary><ul>{[["live_enabled", "Paid media execution", "Enabled", "Disabled"], ["elevenlabs_configured", "ElevenLabs credential", "Configured (access unverified)", "Missing"], ["heygen_configured", "HeyGen credential", "Configured (access unverified)", "Missing"], ["ffmpeg_available", "FFmpeg", "Installed", "Missing"], ["ffprobe_available", "FFprobe", "Installed", "Missing"]].map(([key, label, yes, no]) => <li key={key}>{label}: {collection.dependencies[key] === true ? yes : no}</li>)}</ul></details>
    {policy ? <p>Configured media budget v{policy.version}: US${policy.per_run_usd} per video, US${policy.per_day_usd} per day. {policy.enabled ? "Enabled" : "Disabled"}; expires {policy.expires_at}. These are enforced reservation limits using the configured rate card, not a provider billing quote. Script-model spending uses a separate text-model policy.</p> : <p>Platform support must configure a voice profile with current prices and a media spend policy before paid execution.</p>}
    {(operator || admin) && collection.allowance && <details open={!profileReady}><summary>{profileReady ? "Change speaking voice · optional" : "Choose your speaking voice"}</summary><MediaSetup key={`${tenant}:${run.id}`} tenant={tenant} token={token} influencerId={run.influencer_id} visualConfigVersionId={latestConfiguration?.id ?? null} canSave={operator || admin} onSaved={() => load()} /></details>}
    {latestProfile && <p>Saved speaking voice: {profileLabel(latestProfile)}</p>}
    <VideoPlanning run={run} operator={operator} approver={approver} json={json} profileId={profileReady ? profileId : ""} configurationKey={`${configurationIdentity}:${policy?.id ?? ""}`} onPrepared={id => load(id)} onPlansChanged={async hasPlans => { if (active.current !== scope) return; setHasVideoPlans(hasPlans); if (hasPlans) { setSelectedPaths([]); keys.current.clear(); } await load(); }} />
    {operator && <details><summary>Legacy excerpt request</summary>{hasVideoPlans && <p>This workflow now uses approved video plans. Create and review a plan above for new media; earlier excerpt requests remain in the saved history.</p>}<fieldset disabled={busy || run.state !== "APPROVED" || hasVideoPlans}>
      <p>Preparation saves the script and exact parent revisions; it does not make paid calls. Select the approved excerpts in their desired speaking order. AI disclosure is added by policy.</p>
      <label>Speaking voice <select value={profileId} onChange={event => setProfileId(event.target.value)}><option value="">Choose a saved speaking voice</option>{collection.profiles.map(profile => <option key={profile.id} value={profile.id} disabled={profile.id !== latestProfile?.id || profile.visual_config_version_id !== latestConfiguration?.id}>{profileLabel(profile)} · version {profile.version}{profile.id !== latestProfile?.id || profile.visual_config_version_id !== latestConfiguration?.id ? " · Historical configuration" : ""}</option>)}</select></label>
      {!profileId && <p>Choose and save a speaking voice for the current character before a new video request.</p>}
      {choices.map(choice => <p key={choice.path}><label><input type="checkbox" checked={selectedPaths.includes(choice.path)} disabled={!selectedPaths.includes(choice.path) && selectedPaths.length >= 10} onChange={event => setSelectedPaths(old => event.target.checked ? [...old, choice.path] : old.filter(path => path !== choice.path))} /> {choice.path} · {choice.text} <small>({choice.kind})</small></label></p>)}
      <p>Speaking order: {selectedPaths.join(" → ") || "Choose one or more excerpts."}</p>
      <button disabled={!profileReady || !selectedPaths.length || hasVideoPlans} onClick={() => action(async () => {
        if (!profileReady || hasVideoPlans) return;
        const body = { profile_id: profileId, selected_paths: selectedPaths }; const signature = JSON.stringify(body);
        if (!keys.current.has(signature)) keys.current.set(signature, crypto.randomUUID());
        const saved = await json<MediaRun>(`workflow-runs/${run.id}/media-runs`, "POST", { ...body, idempotency_key: keys.current.get(signature) });
        await load(saved.id);
      })}>Save / recover video request (no paid calls)</button>{" "}
      <button onClick={() => { keys.current.clear(); setMessage("Next save will create a new video request requiring fresh review."); }}>Prepare a new request key</button>
    </fieldset></details>}
    {run.state !== "APPROVED" && <p>Approve the current source-backed content before preparing or executing a video.</p>}
    <details><summary>Saved video history · {collection.runs.length}</summary><p><label>Saved video <select disabled={busy} value={mediaId} onChange={event => setMediaId(event.target.value)}><option value="">No video selected</option>{collection.runs.map(row => <option key={row.id} value={row.id}>{row.status} · {row.id}</option>)}</select></label></p></details>
    {current && <article>
      <h3>{current.status}</h3>
      {!capabilityValid ? <p className="notice">The next permitted action could not be verified. Refresh the saved video before continuing.</p> : <section aria-label="Next video action"><p>{capability?.action === "AUDITION" ? "Next: authorize and listen to the voice preview." : capability?.action === "CONTINUE_PAID" ? "Next: review the voice, then explicitly continue to paid video." : capability?.action === "RESUME_FREE" ? "Your submitted video will update and finish composition automatically while this view stays open. No new paid generation is submitted." : capability?.action === "RECORD_FAILURE" ? "The measured voice exceeds your allowance. Record this confirmed failure to release its video unit, then revise the script." : capability?.action === "REVIEW" ? "Next: review the exact finished video." : capability?.action === "DOWNLOAD" ? "Your reviewed MP4 is ready to download." : "Revise the saved request before continuing."}</p>{capability?.blockers.map((blocker, index) => <p className="notice" key={`${blocker.code}:${index}`}>{blocker.message}</p>)}</section>}
      {canRecordFailure && <p><button disabled={busy} onClick={() => action(async () => { await json(`media-runs/${current.id}/check-layout`, "POST"); await load(current.id); })}>Record confirmed failure (no paid calls)</button></p>}
      {!currentRevisions && <p className="notice">Historical revision; execution/approval disabled. Prepare a current video before continuing.</p>}<details><summary>Saved request details</summary><p>{current.id}</p></details>
      {(!currentProfile || !currentVisual) && <p>The voice profile or character reference has changed. Prepare a new video request using the latest configuration and review it again. Earlier approvals do not transfer.</p>}
      {!currentPlan && <p>The exact approved video plan is no longer current or could not be verified. Refresh the plan, review its current version, and prepare a new video request. Earlier voice previews and approvals do not transfer.</p>}
      <p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{current.script.text}</p>
      {current.video_plan_id && <GeneratedVisuals workflowId={run.id} influencerId={run.influencer_id} parent={current} current={currentRevisions && run.state === "APPROVED"} configurationId={latestConfiguration?.id ?? ""} operator={operator} approver={approver} admin={admin} json={json} request={request} allowance={current.preflight?.allowance ?? collection.allowance} parentBusy={busy} onUpdated={() => load(current.id)} />}
      <h4>2. Check cost, then audition the voice</h4>
      {estimateError ? <p className="notice">{estimateError}</p> : !currentEstimate ? <p>Loading the current cost estimate…</p> : <><p>{currentEstimate.characters} characters · {currentEstimate.measured_duration_seconds === null ? `estimated ${currentEstimate.estimated_duration_seconds.toFixed(1)}s` : `measured speech ${currentEstimate.measured_duration_seconds.toFixed(1)}s`}. Speech: US${currentEstimate.speech_usd}; presenter: US${currentEstimate.presenter_usd}; total: US${currentEstimate.total_usd}.</p><p>{currentEstimate.notice} Actual charges and retained prior attempts may differ; this estimate does not authorize spending.</p>{currentEstimate.blockers.map((blocker, index) => <p className="notice" key={index}>{blocker}</p>)}</>}
      {current.error_category && <p>Saved error: {current.error_category}</p>}{current.next_poll_at && <p>Next safe poll: {current.next_poll_at}</p>}
      {current.status === "UNKNOWN_OUTCOME" && <p>A provider submission has an uncertain outcome. Administrative reconciliation is required; no blind resubmission is offered.</p>}
      {(canAudition || canExecute && !freeResume) && <fieldset disabled={busy}><label><input type="checkbox" checked={spendAcknowledgement === spendIdentity} onChange={event => setSpendAcknowledgement(event.target.checked ? spendIdentity : null)} /> I authorize this exact saved {canAudition ? "voice preview" : "video"} to use the configured paid providers within the current US${policy?.per_run_usd} per-run and US${policy?.per_day_usd} daily reservation limits.</label>
        {canAudition && <p>Generating speech reserves this request’s video allowance, including a free video trial if available. Changing the voice needs a new profile, request and available allowance; provider spend and quota are not automatically refunded.</p>}
        {canAudition && <p><button disabled={spendAcknowledgement !== spendIdentity} onClick={() => action(async () => { setSpendAcknowledgement(null); await json(`media-runs/${current.id}/audition`, "POST"); await load(current.id); })}>Generate voice preview</button></p>}
        {canExecute && current.status === "SPEECH_READY" && <p><label><input type="checkbox" disabled={!audioIdentity || listened !== audioIdentity} checked={voiceAcknowledgement === audioIdentity && !!audioIdentity} onChange={event => setVoiceAcknowledgement(event.target.checked ? audioIdentity : null)} /> I listened to this exact voice preview and want to continue to paid video.</label></p>}
        {canExecute && <p><button disabled={spendAcknowledgement !== spendIdentity || (current.status === "SPEECH_READY" && (!audioIdentity || voiceAcknowledgement !== audioIdentity))} onClick={() => action(async () => { setSpendAcknowledgement(null); await json(`media-runs/${current.id}/execute`, "POST"); await load(current.id); })}>{current.status === "SPEECH_READY" ? "Continue to paid video" : "Resume paid video"}</button></p>}
      </fieldset>}
      {canExecute && freeResume && <p><button disabled={busy} onClick={() => action(async () => { await json(`media-runs/${current.id}/resume-free`, "POST"); await load(current.id); setAutomaticStopped(null); })}>Resume video processing</button> Check the submitted video and finish composition. This step does not start new paid generation.</p>}
      {canListen && <p><button disabled={busy} onClick={() => action(voice)}>Load exact voice preview</button> Listen through the preview to check the voice and pronunciation before continuing. The preview reserves this request’s video allowance. A different voice needs a new profile, request and available allowance; replacing a request does not refund quota or provider spend.</p>}
      {canListen && audioPreview?.identity === audioIdentity && <audio controls preload="metadata" src={audioPreview.url} onEnded={() => { if (active.current === scope && audioIdentityRef.current === audioIdentity) setListened(audioIdentity); }} onError={() => { if (active.current !== scope || audioIdentityRef.current !== audioIdentity) return; setListened(null); setVoiceAcknowledgement(null); setMessage("Voice preview could not be played. Reload it before continuing."); }} aria-label="Exact generated voice preview" />}
      {current.manifest_hash && <><button disabled={busy || !currentRevisions} onClick={() => action(() => video(false))}>Load exact video preview</button>{" "}<button disabled={busy || current.status !== "APPROVED" || !currentRevisions} onClick={() => action(() => video(true))}>Download human-approved MP4</button></>}
      {currentRevisions && preview?.identity === currentIdentity && <video controls playsInline preload="metadata" src={preview.url} style={{ display: "block", maxWidth: 420, width: "100%", marginTop: 12 }} />}
      {current.qa_result && <p>3. Review the finished output. Media QA: {current.qa_result.status}. Human appearance and audiovisual checks remain required.</p>}
      {canReview && <fieldset disabled={busy}><legend>Review the exact preview</legend>
        {preview?.identity !== currentIdentity && <p>Load the exact video before checking quality or approving. You can reject an unavailable or corrupt preview with a review comment.</p>}
        {([["identity", "Character identity and appearance"], ["voice", "Voice and pronunciation"], ["lip_sync", "Lip sync and expression"], ["captions", "Caption accuracy and timing"], ["disclosure", "Visible and correct AI disclosure"]] as const).map(([key, label]) => <p key={key}><label><input type="checkbox" disabled={preview?.identity !== currentIdentity} checked={checks[key]} onChange={event => setChecks(old => ({ ...old, [key]: event.target.checked }))} /> {label}</label></p>)}
        <label>Review comment <input maxLength={2000} value={comment} onChange={event => setComment(event.target.value)} /></label>{" "}
        {(["APPROVE", "REJECT"] as const).map(decision => <button key={decision} disabled={decision === "APPROVE" && (preview?.identity !== currentIdentity || !Object.values(checks).every(Boolean))} onClick={() => action(async () => { await json(`media-runs/${current.id}/review`, "POST", { manifest_hash: current.manifest_hash, decision, checks, comment: comment || null }); await load(current.id); setChecks(emptyChecks()); })}>{decision === "APPROVE" ? "Approve exact video" : "Reject video"}</button>)}
      </fieldset>}
      {current.approvals.map(approval => <p key={approval.id}>Human decision: {approval.decision} · {approval.created_at} · {approval.comment}</p>)}
      <details><summary>Saved attempts, costs and exact manifest</summary><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify({ jobs: current.jobs, manifest: current.manifest, manifest_hash: current.manifest_hash, qa: current.qa_result }, null, 2)}</pre></details>
    </article>}
  </section>;
}
