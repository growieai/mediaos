"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { VideoAllowance } from "./VideoPlanning";

type JsonRequest = <T>(path: string, method?: string, body?: unknown, signal?: AbortSignal) => Promise<T>;
type BlobRequest = (path: string, method?: string, body?: unknown, signal?: AbortSignal) => Promise<Response>;
export type GeneratedScript = { text: string; disclosure: string; blocks?: { id: string; role: string; text: string }[]; shots?: { block_id: string; kind: string; purpose: string }[] };
type Parent = { id: string; status: string; video_plan_id: string | null; script_hash: string; visual_config_version_id: string; manifest_hash: string | null; script: GeneratedScript };
type Scene = { block_id: string; direction: string; duration_seconds: 5 };
type Profile = { id: string; version: number; visual_config_version_id: string; content_hash: string; payload: { schema_version: 1; image_model: string; video_model: string; image_usd_per_image: string; video_usd_per_second: string; price_reference: string; price_checked_at: string } };
type Image = { block_id: string; image_sha256: string; image_size_bytes: number; mime_type: string; width: number; height: number };
type Clip = { block_id: string; image_sha256: string; video_sha256: string; video_size_bytes: number; duration_seconds: number; width: number; height: number; fps: number; video_codec: string; audio_present: boolean; qa_status: string };
type ImageManifest = { schema_version: 1; generated_visual_run_id: string; media_run_id: string; video_plan_id: string; script_hash: string; illustrative: true; shots: (Scene & { image: Image })[] };
type VideoManifest = { schema_version: 1; generated_visual_run_id: string; media_run_id: string; video_plan_id: string; script_hash: string; image_manifest_hash: string; illustrative: true; qa_status: "PASS"; shots: { block_id: string; duration_seconds: 5; image_sha256: string; video: Clip }[] };
type Job = { id: string; block_id: string; stage: string; status: string; attempt: number; provider: string; expected_max_cost: string | number; actual_cost: string | number | null; retryable: boolean; retry_at: string | null; error_category: string | null };
type VisualRun = { id: string; media_run_id: string; video_plan_id: string; visual_config_version_id: string; script_hash: string; profile_id: string; current: boolean; status: string; input_hash: string; request: { schema_version: 1; shots: Scene[] }; image_manifest: ImageManifest | null; image_manifest_hash: string | null; manifest: VideoManifest | null; manifest_hash: string | null; next_stage: string | null; next_poll_at: string | null; error_category: string | null; jobs: Job[]; approvals: { id: string; phase: string; decision: string; manifest_hash: string }[] };
type Collection = { profiles: Profile[]; run: VisualRun | null; dependencies: Record<string, unknown> };
type Phase = "IMAGE" | "VIDEO";
type Checks = { identity: boolean; illustrative_non_factual: boolean; no_text_or_logos: boolean; story_fit: boolean; motion: boolean; continuity: boolean };
type Preview = { identity: string; digest: string; url: string; rendered: boolean };
type Props = { workflowId: string; influencerId: string; parent: Parent; current: boolean; configurationId: string; operator: boolean; approver: boolean; admin: boolean; json: JsonRequest; request: BlobRequest; allowance?: VideoAllowance | null; parentBusy?: boolean; onUpdated: () => Promise<void> };
const imageModel = "gemini-3.1-flash-image";
const videoModel = "kling-video/v3.0/pro/image-to-video";
const imageLimit = 20_000_000;
const videoLimit = 200_000_000;
const maxCooldownTimer = 24 * 60 * 60 * 1000;
const hold = new Set(["APPROVED", "REJECTED", "BLOCKED", "FAILED", "UNKNOWN_OUTCOME"]);
const freeStages = new Set(["IMAGE_UPLOAD", "VIDEO_POLL", "VIDEO_VALIDATE"]);
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const identifier = (value: unknown): value is string => typeof value === "string" && /^[A-Za-z0-9_.:-]{1,128}$/.test(value);
const digest = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
const money = (value: unknown): boolean => typeof value === "string" && /^(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?$/.test(value);
const cost = (value: unknown): boolean => typeof value === "number" && Number.isFinite(value) && value >= 0 || money(value);
const emptyChecks = (): Checks => ({ identity: false, illustrative_non_factual: false, no_text_or_logos: false, story_fit: false, motion: false, continuity: false });
const emptyPrices = { image_usd_per_image: "", video_usd_per_second: "", price_reference: "", price_checked_at: "" };

function checkedScene(value: unknown): value is Scene {
  return object(value) && typeof value.block_id === "string" && /^[a-z][a-z0-9_]{0,49}$/.test(value.block_id) && typeof value.direction === "string" && !!value.direction.trim() && value.direction === value.direction.trim() && value.direction.length <= 400 && !/[\x00-\x1f\x7f]/.test(value.direction) && value.duration_seconds === 5;
}

function checkedRun(value: unknown, parent: Parent): VisualRun {
  if (!object(value) || !identifier(value.id) || value.media_run_id !== parent.id || value.video_plan_id !== parent.video_plan_id || typeof value.current !== "boolean" || !identifier(value.visual_config_version_id) || !identifier(value.profile_id) || !digest(value.script_hash) || !digest(value.input_hash) || !["CREATED", "IMAGE_REVIEW", "IMAGE_APPROVED", "AWAITING_APPROVAL", ...hold].includes(String(value.status)) || !object(value.request) || value.request.schema_version !== 1 || !Array.isArray(value.request.shots) || value.request.shots.length < 1 || value.request.shots.length > 2 || !value.request.shots.every(checkedScene) || new Set(value.request.shots.map(scene => scene.block_id)).size !== value.request.shots.length || !Array.isArray(value.jobs) || !Array.isArray(value.approvals) || !(value.next_stage === null || ["IMAGE_GENERATE", "IMAGE_UPLOAD", "VIDEO_SUBMIT", "VIDEO_POLL", "VIDEO_VALIDATE"].includes(String(value.next_stage))) || !(value.next_poll_at === null || typeof value.next_poll_at === "string" && Number.isFinite(Date.parse(value.next_poll_at))) || !(value.error_category === null || typeof value.error_category === "string")) throw new Error("The saved generated scenes could not be verified. Refresh before continuing.");
  if (!value.jobs.every(job => object(job) && identifier(job.id) && identifier(job.block_id) && typeof job.stage === "string" && typeof job.status === "string" && Number.isSafeInteger(job.attempt) && Number(job.attempt) > 0 && typeof job.provider === "string" && cost(job.expected_max_cost) && (job.actual_cost === null || cost(job.actual_cost)) && typeof job.retryable === "boolean" && (job.retry_at === null || typeof job.retry_at === "string") && (job.error_category === null || typeof job.error_category === "string"))) throw new Error("The saved visual attempt costs could not be verified.");
  if (!value.approvals.every(approval => object(approval) && identifier(approval.id) && ["IMAGE", "VIDEO"].includes(String(approval.phase)) && ["APPROVE", "REJECT"].includes(String(approval.decision)) && digest(approval.manifest_hash))) throw new Error("The saved visual reviews could not be verified.");
  const scenes = value.request.shots;
  for (const [manifest, hash, phase] of [[value.image_manifest, value.image_manifest_hash, "IMAGE"], [value.manifest, value.manifest_hash, "VIDEO"]] as const) {
    if (manifest === null && hash === null) continue;
    if (!object(manifest) || !digest(hash) || manifest.schema_version !== 1 || manifest.generated_visual_run_id !== value.id || manifest.media_run_id !== parent.id || manifest.video_plan_id !== parent.video_plan_id || manifest.script_hash !== value.script_hash || manifest.illustrative !== true || !Array.isArray(manifest.shots) || manifest.shots.length !== scenes.length) throw new Error("The exact visual manifest is incomplete. Refresh before review.");
    for (let index = 0; index < scenes.length; index++) {
      const shot = manifest.shots[index];
      if (!object(shot) || shot.block_id !== scenes[index].block_id || shot.duration_seconds !== 5) throw new Error("The exact selected scenes do not match their manifest.");
      const media = phase === "IMAGE" ? shot.image : shot.video;
      if (!object(media) || media.block_id !== shot.block_id) throw new Error("The exact scene file could not be verified.");
      if (phase === "IMAGE") {
        if (shot.direction !== scenes[index].direction || !digest(media.image_sha256) || !Number.isSafeInteger(media.image_size_bytes) || Number(media.image_size_bytes) <= 0 || Number(media.image_size_bytes) > imageLimit || !["image/png", "image/jpeg", "image/webp"].includes(String(media.mime_type)) || !Number.isSafeInteger(media.width) || !Number.isSafeInteger(media.height) || Number(media.width) < 720 || Number(media.height) < 1280 || Number(media.width) > 4096 || Number(media.height) > 4096 || Number(media.width) / Number(media.height) < .5 || Number(media.width) / Number(media.height) > .625) throw new Error("The exact scene image could not be verified.");
      } else {
        const imageManifest = value.image_manifest as ImageManifest | null;
        if (manifest.qa_status !== "PASS" || manifest.image_manifest_hash !== value.image_manifest_hash || !imageManifest || shot.image_sha256 !== imageManifest.shots[index].image.image_sha256 || media.image_sha256 !== shot.image_sha256 || !digest(media.video_sha256) || !Number.isSafeInteger(media.video_size_bytes) || Number(media.video_size_bytes) <= 0 || Number(media.video_size_bytes) > videoLimit || typeof media.duration_seconds !== "number" || media.duration_seconds < 4.95 || media.duration_seconds > 5.05 || media.width !== 1080 || media.height !== 1920 || media.fps !== 24 || media.video_codec !== "h264" || media.audio_present !== false || media.qa_status !== "PASS") throw new Error("The silent scene clip did not pass its exact media checks.");
      }
    }
  }
  if (["IMAGE_REVIEW", "IMAGE_APPROVED", "AWAITING_APPROVAL", "APPROVED"].includes(String(value.status)) && value.image_manifest === null || ["AWAITING_APPROVAL", "APPROVED"].includes(String(value.status)) && value.manifest === null) throw new Error("The review manifest is unavailable.");
  return value as VisualRun;
}

function checkedCollection(value: unknown, parent: Parent): Collection {
  if (!object(value) || !Array.isArray(value.profiles) || !object(value.dependencies)) throw new Error("Generated visual dependencies could not be verified.");
  const dependencies = value.dependencies;
  if (!["live_enabled", "gemini_configured", "higgsfield_configured", "upload_hosts_configured", "public_hosts_configured", "output_hosts_configured"].every(key => typeof dependencies[key] === "boolean")) throw new Error("Generated visual dependencies could not be verified.");
  for (const profile of value.profiles) {
    if (!object(profile) || !identifier(profile.id) || !Number.isSafeInteger(profile.version) || Number(profile.version) < 1 || !identifier(profile.visual_config_version_id) || !digest(profile.content_hash) || !object(profile.payload) || profile.payload.schema_version !== 1 || profile.payload.image_model !== imageModel || profile.payload.video_model !== videoModel || !money(profile.payload.image_usd_per_image) || Number(profile.payload.image_usd_per_image) < 4.20 || Number(profile.payload.image_usd_per_image) > 1000 || !money(profile.payload.video_usd_per_second) || Number(profile.payload.video_usd_per_second) <= 0 || Number(profile.payload.video_usd_per_second) > 1000 || typeof profile.payload.price_reference !== "string" || !profile.payload.price_reference.trim() || typeof profile.payload.price_checked_at !== "string" || !Number.isFinite(Date.parse(profile.payload.price_checked_at))) throw new Error("The current generated visual price profile could not be verified.");
  }
  return { profiles: [...value.profiles].sort((a, b) => b.version - a.version), run: value.run === null ? null : checkedRun(value.run, parent), dependencies: value.dependencies } as Collection;
}

async function previewBlob(response: Response, mime: string, limit: number, signal: AbortSignal): Promise<Blob> {
  if (!response.ok) throw new Error(`The private scene preview is unavailable (${response.status}). Refresh saved state.`);
  if (response.headers.get("content-type")?.split(";")[0] !== mime) throw new Error("The private preview has an unexpected media type.");
  const advertised = response.headers.get("content-length");
  if (advertised !== null && (!/^\d+$/.test(advertised) || Number(advertised) > limit)) throw new Error("The scene preview exceeds its supported size limit.");
  if (!response.body) throw new Error("The scene preview has no readable media.");
  const reader = response.body.getReader();
  const parts: Uint8Array<ArrayBuffer>[] = []; let size = 0;
  try {
    while (true) {
      if (signal.aborted) throw new Error("The scene preview was canceled.");
      const next = await reader.read(); if (next.done) break;
      size += next.value.byteLength;
      if (size > limit) throw new Error("The scene preview exceeds its supported size limit.");
      parts.push(new Uint8Array(next.value));
    }
    if (!size) throw new Error("The scene preview is empty.");
    return new Blob(parts, { type: mime });
  } finally { await reader.cancel().catch(() => {}); reader.releaseLock(); }
}

export default function GeneratedVisuals({ workflowId, influencerId, parent, current, configurationId, operator, approver, admin, json, request, allowance, parentBusy = false, onUpdated }: Props) {
  const [collection, setCollection] = useState<Collection | null>(null);
  const [readyScope, setReadyScope] = useState<object | null>(null);
  const [busy, setBusy] = useState(false); const [message, setMessage] = useState("");
  const [cooldownRevision, setCooldownRevision] = useState(0);
  const [selected, setSelected] = useState<string[]>([]); const [directions, setDirections] = useState<Record<string, string>>({});
  const [prices, setPrices] = useState(emptyPrices); const [priceAcknowledgement, setPriceAcknowledgement] = useState<string | null>(null);
  const [spendAcknowledgement, setSpendAcknowledgement] = useState<string | null>(null);
  const [checks, setChecks] = useState<Checks>(emptyChecks); const [comment, setComment] = useState("");
  const [previews, setPreviews] = useState<Record<string, Preview>>({});
  const scriptIdentity = JSON.stringify(parent.script);
  const scope = useMemo(() => ({}), [workflowId, influencerId, parent.id, parent.video_plan_id, parent.script_hash, parent.visual_config_version_id, scriptIdentity, current, configurationId, operator, approver, admin, json, request]);
  const active = useRef<object | null>(scope); active.current = scope;
  const controller = useRef<AbortController | null>(null); const previewController = useRef<AbortController | null>(null);
  const inFlight = useRef<object | null>(null); const epoch = useRef(0); const urls = useRef(new Set<string>()); const keys = useRef(new Map<string, string>());
  const updated = useRef(onUpdated); updated.current = onUpdated;
  const eligible = useMemo(() => {
    const blocks = new Map((Array.isArray(parent.script.blocks) ? parent.script.blocks : []).filter(block => object(block) && typeof block.id === "string" && typeof block.role === "string" && typeof block.text === "string").map(block => [block.id, block]));
    const seen = new Set<string>();
    return (Array.isArray(parent.script.shots) ? parent.script.shots : []).filter(shot => {
      if (!object(shot) || typeof shot.block_id !== "string" || !/^[a-z][a-z0-9_]{0,49}$/.test(shot.block_id) || !["PRESENTER", "FACT_CARD"].includes(shot.kind) || typeof shot.purpose !== "string" || !shot.purpose.trim() || !blocks.has(shot.block_id) || blocks.get(shot.block_id)?.role === "DISCLOSURE" || seen.has(shot.block_id)) return false;
      seen.add(shot.block_id); return true;
    });
  }, [scriptIdentity]);
  const valid = () => active.current === scope && readyScope === scope && !controller.current?.signal.aborted;
  const releasePreviews = useCallback(() => { previewController.current?.abort(); for (const url of urls.current) URL.revokeObjectURL(url); urls.current.clear(); setPreviews({}); }, []);
  const load = useCallback(async () => {
    const captured = ++epoch.current;
    const data = checkedCollection(await json<unknown>(`media-runs/${encodeURIComponent(parent.id)}/generated-visuals`, "GET", undefined, controller.current?.signal), parent);
    if (active.current !== scope || controller.current?.signal.aborted || epoch.current !== captured) return;
    setCollection(data); setReadyScope(scope);
  }, [json, scope, parent.id, parent.video_plan_id, parent.script_hash]);

  useEffect(() => {
    const abort = new AbortController(); controller.current = abort; active.current = scope; inFlight.current = null; epoch.current++;
    setReadyScope(null); setCollection(null); setBusy(false); setMessage(""); setPrices(emptyPrices); setPriceAcknowledgement(null); setSpendAcknowledgement(null); setChecks(emptyChecks()); setComment(""); keys.current.clear(); releasePreviews();
    const choices = [...eligible].sort((a, b) => Number(b.kind === "FACT_CARD") - Number(a.kind === "FACT_CARD")).slice(0, 1);
    setSelected(choices.map(shot => shot.block_id)); setDirections(Object.fromEntries(eligible.map(shot => [shot.block_id, `Illustrative scene: ${shot.purpose.trim()}`.replace(/[\x00-\x1f\x7f]/g, " ").slice(0, 400).trim()])));
    void load().catch(error => { if (active.current === scope && !abort.signal.aborted) setMessage(error instanceof Error ? error.message : "Could not load generated scenes."); });
    return () => { abort.abort(); previewController.current?.abort(); for (const url of urls.current) URL.revokeObjectURL(url); urls.current.clear(); if (active.current === scope) active.current = null; };
  }, [scope, load]);

  const visual = collection?.run ?? null; const profile = collection?.profiles[0];
  const parentPending = !parent.manifest_hash && !hold.has(parent.status) && parent.status !== "AWAITING_APPROVAL";
  const profileCurrent = !!profile && profile.visual_config_version_id === configurationId && configurationId === parent.visual_config_version_id;
  const priceTime = Date.parse(profile?.payload.price_checked_at ?? "");
  const freshPrices = Number.isFinite(priceTime) && priceTime <= Date.now() && priceTime > Date.now() - 30 * 86400000;
  const exact = !!visual && current && visual.current && visual.script_hash === parent.script_hash && visual.visual_config_version_id === parent.visual_config_version_id && profileCurrent && visual.profile_id === profile?.id;
  const phase: Phase | null = visual?.status === "IMAGE_REVIEW" ? "IMAGE" : visual?.status === "AWAITING_APPROVAL" ? "VIDEO" : null;
  const reviewHash = phase === "IMAGE" ? visual?.image_manifest_hash : phase === "VIDEO" ? visual?.manifest_hash : null;
  const reviewIdentity = JSON.stringify([visual?.id, phase, reviewHash, exact, phase === "IMAGE" ? visual?.image_manifest : phase === "VIDEO" ? visual?.manifest : null]);
  const reviewRef = useRef(reviewIdentity); reviewRef.current = reviewIdentity;
  const phaseShots = phase === "IMAGE" ? visual?.image_manifest?.shots.map(shot => ({ block_id: shot.block_id, digest: shot.image.image_sha256, mime: shot.image.mime_type, size: shot.image.image_size_bytes, width: shot.image.width, height: shot.image.height })) ?? [] : phase === "VIDEO" ? visual?.manifest?.shots.map(shot => ({ block_id: shot.block_id, digest: shot.video.video_sha256, mime: "video/mp4", size: shot.video.video_size_bytes, width: shot.video.width, height: shot.video.height })) ?? [] : [];
  const allRendered = phaseShots.length > 0 && phaseShots.every(shot => previews[shot.block_id]?.identity === reviewIdentity && previews[shot.block_id]?.digest === shot.digest && previews[shot.block_id]?.rendered);
  const sceneRequest = selected.map(block_id => ({ block_id, direction: directions[block_id]?.trim() ?? "", duration_seconds: 5 as const }));
  const draftIdentity = JSON.stringify({ media: parent.id, profile: profile?.id, shots: sceneRequest });
  const priceIdentity = JSON.stringify([configurationId, prices]);
  const dependencyIdentity = JSON.stringify(collection?.dependencies ?? null);
  const allowanceIdentity = JSON.stringify(allowance ?? null);
  const spendIdentity = JSON.stringify([visual?.id, visual?.input_hash, visual?.next_stage, visual?.jobs, profile?.id, profile?.content_hash, dependencyIdentity, allowanceIdentity]);
  const required = visual?.next_stage === "IMAGE_GENERATE" ? ["live_enabled", "gemini_configured"] : visual?.next_stage === "VIDEO_SUBMIT" ? ["live_enabled", "higgsfield_configured", "upload_hosts_configured", "public_hosts_configured"] : visual?.next_stage === "VIDEO_VALIDATE" ? ["output_hosts_configured"] : ["higgsfield_configured", "upload_hosts_configured", "public_hosts_configured"];
  const dependenciesReady = required.every(key => collection?.dependencies[key] === true);
  const canPaid = operator && exact && parentPending && freshPrices && dependenciesReady && !hold.has(visual?.status ?? "") && ["IMAGE_GENERATE", "VIDEO_SUBMIT"].includes(visual?.next_stage ?? "");
  const due = !visual?.next_poll_at || Date.parse(visual.next_poll_at) <= Date.now();
  const canFree = operator && exact && parentPending && dependenciesReady && due && !hold.has(visual?.status ?? "") && freeStages.has(visual?.next_stage ?? "");
  const canCreate = operator && current && parentPending && !!parent.video_plan_id && profileCurrent && !visual && selected.length > 0 && selected.length <= 2 && sceneRequest.every(checkedScene) && selected.every(id => eligible.some(shot => shot.block_id === id));
  const canReview = approver && exact && parentPending && !!phase && !!reviewHash;
  const imageChecks = { identity: checks.identity, illustrative_non_factual: checks.illustrative_non_factual, no_text_or_logos: checks.no_text_or_logos, story_fit: checks.story_fit };
  const reviewChecks = phase === "VIDEO" ? { ...imageChecks, motion: checks.motion, continuity: checks.continuity } : imageChecks;
  const canApprove = canReview && allRendered && Object.values(reviewChecks).every(Boolean);
  const view = useMemo(() => ({}), [scope, draftIdentity, priceIdentity, priceAcknowledgement, spendIdentity, spendAcknowledgement, reviewIdentity, JSON.stringify(previews), JSON.stringify(checks), comment, canCreate, canPaid, canFree, canApprove, parentPending, parentBusy, dependencyIdentity, allowanceIdentity]);
  const activeView = useRef(view); activeView.current = view;

  useEffect(() => { releasePreviews(); previewController.current = new AbortController(); setChecks(emptyChecks()); setComment(""); }, [scope, reviewIdentity, releasePreviews]);
  useEffect(() => { setSpendAcknowledgement(null); }, [spendIdentity]);
  useEffect(() => {
    if (readyScope !== scope || !exact || !parentPending || !operator || !visual || hold.has(visual.status) || !freeStages.has(visual.next_stage ?? "")) return;
    const remaining = Date.parse(visual.next_poll_at ?? "") - Date.now();
    if (!Number.isFinite(remaining) || remaining <= 0) return;
    let pending = true;
    // Expiry only refreshes local eligibility; provider progress requires a click.
    const timer = setTimeout(() => {
      if (!pending || active.current !== scope || controller.current?.signal.aborted) return;
      setCooldownRevision(value => value + 1);
    }, Math.min(remaining, maxCooldownTimer));
    return () => { pending = false; clearTimeout(timer); };
  }, [scope, readyScope, visual, exact, parentPending, operator, cooldownRevision]);

  async function action(work: () => Promise<void>) {
    if (!valid() || activeView.current !== view || inFlight.current || parentBusy) return;
    const operation = {}; inFlight.current = operation; setBusy(true); setMessage("");
    try { await work(); }
    catch (error) { if (active.current === scope && !controller.current?.signal.aborted) { setMessage(error instanceof Error ? error.message : "Request failed. Refresh saved scenes before retrying."); } }
    finally { if (inFlight.current === operation) { inFlight.current = null; if (active.current === scope) setBusy(false); } }
  }

  async function accept(value: unknown) {
    const saved = checkedRun(value, parent);
    if (!valid()) return;
    setCollection(old => old ? { ...old, run: saved } : old);
    if (saved.status === "APPROVED") await updated.current();
  }

  function keyFor(identity: string) { if (!keys.current.has(identity)) keys.current.set(identity, crypto.randomUUID()); return keys.current.get(identity)!; }
  async function loadPreview(blockId: string) {
    if (!visual || !phase || !canReview) return;
    const shot = phaseShots.find(item => item.block_id === blockId); const captured = reviewIdentity; const abort = previewController.current;
    if (!shot || !abort || abort.signal.aborted) return;
    const response = await request(`generated-visual-runs/${encodeURIComponent(visual.id)}/preview/${phase}/${encodeURIComponent(blockId)}/${shot.digest}`, "GET", undefined, abort.signal);
    const blob = await previewBlob(response, shot.mime, phase === "IMAGE" ? imageLimit : videoLimit, abort.signal);
    if (blob.size !== shot.size) throw new Error("The private preview size differs from its exact manifest.");
    const hash = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
    const hashText = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
    if (hashText !== shot.digest) throw new Error("The private preview differs from its exact saved digest.");
    if (!valid() || reviewRef.current !== captured || abort.signal.aborted) return;
    const url = URL.createObjectURL(blob); urls.current.add(url);
    setPreviews(old => { const prior = old[blockId]; if (prior) { URL.revokeObjectURL(prior.url); urls.current.delete(prior.url); } return { ...old, [blockId]: { identity: captured, digest: shot.digest, url, rendered: false } }; });
    setChecks(emptyChecks());
  }

  function rendered(blockId: string, sha: string, url: string, ok: boolean, dimensions?: { width: number; height: number }) {
    if (!valid() || reviewRef.current !== reviewIdentity) return;
    const expected = phaseShots.find(shot => shot.block_id === blockId);
    if (!expected || expected.digest !== sha || previews[blockId]?.url !== url || !urls.current.has(url)) return;
    const matches = ok && (!dimensions || dimensions.width === expected.width && dimensions.height === expected.height);
    setPreviews(old => old[blockId]?.identity === reviewIdentity && old[blockId].digest === sha && old[blockId].url === url ? { ...old, [blockId]: { ...old[blockId], rendered: matches } } : old);
    if (!matches) { setChecks(emptyChecks()); setMessage("A scene preview could not be rendered as saved. Reload it before approving."); }
  }

  const batchSize = visual?.request.shots.length ?? selected.length;
  const imageCeiling = profileCurrent ? Number(profile!.payload.image_usd_per_image) * batchSize : null;
  const videoCeiling = profileCurrent ? Number(profile!.payload.video_usd_per_second) * 5 * batchSize : null;
  const priceDate = Date.parse(prices.price_checked_at);
  const profileFormReady = admin && current && parentPending && !visual && !!configurationId && configurationId === parent.visual_config_version_id && money(prices.image_usd_per_image) && Number(prices.image_usd_per_image) >= 4.20 && Number(prices.image_usd_per_image) <= 1000 && money(prices.video_usd_per_second) && Number(prices.video_usd_per_second) > 0 && Number(prices.video_usd_per_second) <= 1000 && !!prices.price_reference.trim() && Number.isFinite(priceDate) && priceDate <= Date.now() && priceDate > Date.now() - 30 * 86400000;
  const editPrices = (change: Partial<typeof emptyPrices>) => { if (!valid()) return; setPrices(old => ({ ...old, ...change })); setPriceAcknowledgement(null); };

  return <section aria-label="Optional generated cutaways" style={{ borderTop: "1px solid #ddd", marginTop: 16 }}>
    <h4>Optional illustrated cutaways</h4>
    <p>Generate up to two illustrative scene images, review each image, then authorize silent motion and review each clip. The approved narration and factual cards remain the source for the finished video. Add scenes before final composition.</p>
    <p>The first paid image phase reserves this parent request’s video allowance, including a free trial if available. Later narration and presenter steps use that same reservation. Failed attempts do not automatically refund quota or provider spend. These visuals use additional provider budget; actual charges are unknown unless reported.</p>
    {allowance?.remaining !== null && allowance?.remaining !== undefined && <p>Current video allowance remaining: {allowance.remaining}. {allowance.blockers.map(blocker => blocker.message).join(" ")}</p>}
    {!current && <p className="notice">This parent video is historical or its approved source, plan or visual configuration has changed. Scene execution and review are unavailable.</p>}
    {!parent.video_plan_id && <p>Prepare a current approved video plan before adding generated scenes.</p>}
    {!parentPending && <p>Final composition has started or this parent video is closed. Prepare a new planned request to add scenes.</p>}
    <p role="status">{busy ? "Working on the saved scene request…" : message}</p>
    <button disabled={busy || parentBusy} onClick={() => { if (active.current !== scope || activeView.current !== view || inFlight.current) return; void load().catch(error => { if (active.current === scope) setMessage(error instanceof Error ? error.message : "Could not refresh scenes."); }); }}>Refresh generated scenes</button>
    {collection && <p>Gemini: {collection.dependencies.gemini_configured === true ? "Configured (access unverified)" : "Missing"} · Higgsfield: {collection.dependencies.higgsfield_configured === true ? "Configured (access unverified)" : "Missing"} · Paid scene execution: {collection.dependencies.live_enabled === true ? "Enabled" : "Disabled"}.</p>}
    {collection && ["upload_hosts_configured", "public_hosts_configured", "output_hosts_configured"].some(key => collection.dependencies[key] !== true) && <p className="notice">An administrator must configure verified exact upload, public-reference and output storage hosts before the corresponding Higgsfield steps.</p>}
    {admin && !visual && <details><summary>Configure verified scene prices</summary><form onSubmit={event => {
      event.preventDefault(); if (!profileFormReady || priceAcknowledgement !== priceIdentity) return;
      void action(async () => { setPriceAcknowledgement(null); await json(`influencers/${encodeURIComponent(influencerId)}/generated-visual-profiles`, "POST", { visual_config_version_id: configurationId, payload: { schema_version: 1, image_model: imageModel, video_model: videoModel, ...prices, price_reference: prices.price_reference.trim(), price_checked_at: new Date(prices.price_checked_at).toISOString() } }, controller.current?.signal); if (valid()) { await load(); setMessage("Saved the scene price profile. No images or clips were generated."); } });
    }}><fieldset disabled={busy || parentBusy || readyScope !== scope || !current || !parentPending}><legend>Current portrait and explicit provider ceilings</legend>
      <p>Uses the current character reference. Gemini: {imageModel}; Higgsfield: Kling 3.0 Pro image-to-video. Enter account prices checked within 30 days. The image ceiling must cover bounded token usage and be at least US$4.20 per image.</p>
      <label>Image reservation ceiling, USD per image <input type="number" required min="4.20" max="1000" step="0.000001" value={prices.image_usd_per_image} onChange={event => editPrices({ image_usd_per_image: event.target.value })}/></label>
      <label>Silent clip reservation ceiling, USD per second <input type="number" required min="0.000001" max="1000" step="0.000001" value={prices.video_usd_per_second} onChange={event => editPrices({ video_usd_per_second: event.target.value })}/></label>
      <label>Scene price reference (no credentials) <input required maxLength={1000} value={prices.price_reference} onChange={event => editPrices({ price_reference: event.target.value })}/></label>
      <label>Scene prices checked at (your local time) <input type="datetime-local" required value={prices.price_checked_at} onChange={event => editPrices({ price_checked_at: event.target.value })}/></label>
      <label><input type="checkbox" checked={priceAcknowledgement === priceIdentity} onChange={event => { if (valid()) setPriceAcknowledgement(event.target.checked ? priceIdentity : null); }}/>I verified these exact scene ceilings and the current portrait. A new profile invalidates earlier scene eligibility.</label>
      <button disabled={!profileFormReady || priceAcknowledgement !== priceIdentity}>Save generated scene price profile</button>
    </fieldset></form></details>}
    {!profileCurrent && <p className="notice">Configure a current generated-scene profile for this portrait before preparing optional scenes.</p>}
    {profileCurrent && <><p>Profile version {profile!.version}. Image reservation maximum: US${imageCeiling?.toFixed(6)} for {batchSize} image(s); silent-motion maximum: US${videoCeiling?.toFixed(6)} for {batchSize} × 5 seconds. These are spending ceilings, not quotes or actual charges.</p>{!freshPrices && <p className="notice">The scene prices are stale or future-dated. Verify fresh prices before any paid step.</p>}</>}
    {!visual && <fieldset disabled={busy || parentBusy || readyScope !== scope || !current || !parentPending}><legend>Select approved narration shots for illustration</legend>
      {!eligible.length && <p>The approved narration blocks and shot purposes are unavailable. Prepare a current planned video before selecting scenes.</p>}
      {eligible.map(shot => <div key={shot.block_id}><label><input type="checkbox" checked={selected.includes(shot.block_id)} disabled={!selected.includes(shot.block_id) && selected.length >= 2} onChange={event => { if (!valid()) return; setSelected(old => event.target.checked ? old.length < 2 ? [...old, shot.block_id] : old : old.filter(id => id !== shot.block_id)); }}/>{shot.purpose}</label><p>{parent.script.blocks?.find(block => block.id === shot.block_id)?.text}</p>{selected.includes(shot.block_id) && <label>Illustrative direction for {shot.block_id}<input maxLength={400} value={directions[shot.block_id] ?? ""} onChange={event => { if (valid()) setDirections(old => ({ ...old, [shot.block_id]: event.target.value })); }}/></label>}</div>)}
      <button disabled={!canCreate} onClick={() => { if (!canCreate) return; void action(async () => { await accept(await json(`media-runs/${encodeURIComponent(parent.id)}/generated-visuals`, "POST", { profile_id: profile!.id, request: { schema_version: 1, shots: sceneRequest }, idempotency_key: keyFor(draftIdentity) }, controller.current?.signal)); }); }}>Prepare generated scenes (no paid calls)</button>
    </fieldset>}
    {visual && <article><p><strong>Generated scenes: {visual.status}</strong>{!exact && " · Historical; execution and review disabled"}</p>{visual.error_category && <p>Saved error: {visual.error_category}</p>}
      {visual.status === "UNKNOWN_OUTCOME" && <p className="notice">A provider submission has an uncertain outcome. Administrative reconciliation is required; no resubmission is offered.</p>}
      {visual.next_poll_at && <p>Next safe progress check: {visual.next_poll_at}</p>}
      {canPaid && <fieldset disabled={busy || parentBusy}><legend>{visual.next_stage === "IMAGE_GENERATE" ? "Authorize scene images" : "Authorize silent motion"}</legend><label><input type="checkbox" checked={spendAcknowledgement === spendIdentity} onChange={event => { if (valid()) setSpendAcknowledgement(event.target.checked ? spendIdentity : null); }}/>I authorize this exact saved {visual.next_stage === "IMAGE_GENERATE" ? "Gemini image phase" : "Higgsfield clip submission"} within the configured scene ceilings and tenant spending policy.</label><button disabled={spendAcknowledgement !== spendIdentity} onClick={() => { if (!canPaid || spendAcknowledgement !== spendIdentity) return; void action(async () => { setSpendAcknowledgement(null); await accept(await json(`generated-visual-runs/${encodeURIComponent(visual.id)}/execute`, "POST", undefined, controller.current?.signal)); }); }}>{visual.next_stage === "IMAGE_GENERATE" ? "Generate selected scene images" : "Generate silent cutaway clip"}</button></fieldset>}
      {visual.next_stage && !hold.has(visual.status) && !["IMAGE_REVIEW", "AWAITING_APPROVAL"].includes(visual.status) && !dependenciesReady && <p className="notice">Configure the selected provider and verified storage dependencies before this step.</p>}
      {freeStages.has(visual.next_stage ?? "") && !hold.has(visual.status) && <p><button disabled={busy || parentBusy || !canFree} onClick={() => { if (!canFree) return; void action(async () => { await accept(await json(`generated-visual-runs/${encodeURIComponent(visual.id)}/resume-free`, "POST", undefined, controller.current?.signal)); }); }}>Resume scene processing (no new generation)</button> Upload a reviewed reference, check an already-submitted clip, or validate its private file.</p>}
      {phase && <><h5>{phase === "IMAGE" ? "Review each exact scene image" : "Review each exact silent clip"}</h5>{phaseShots.map(shot => {
        const preview = previews[shot.block_id]; const shown = preview?.identity === reviewIdentity && preview.digest === shot.digest;
        return <div key={shot.block_id}><p>Scene: {shot.block_id}</p><button disabled={busy || parentBusy || !canReview} onClick={() => { void action(() => loadPreview(shot.block_id)); }}>Load exact {phase === "IMAGE" ? "image" : "clip"} for {shot.block_id}</button>{shown && (phase === "IMAGE" ? <img src={preview.url} alt={`Illustrative generated scene for ${shot.block_id}`} style={{ display: "block", maxWidth: 300, width: "100%" }} onLoad={event => rendered(shot.block_id, shot.digest, preview.url, true, { width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight })} onError={() => rendered(shot.block_id, shot.digest, preview.url, false)}/> : <video src={preview.url} controls playsInline preload="metadata" style={{ display: "block", maxWidth: 300, width: "100%" }} onLoadedData={event => rendered(shot.block_id, shot.digest, preview.url, true, { width: event.currentTarget.videoWidth, height: event.currentTarget.videoHeight })} onError={() => rendered(shot.block_id, shot.digest, preview.url, false)}/>)}</div>;
      })}{canReview && <fieldset disabled={busy || parentBusy}><legend>Review this exact {phase === "IMAGE" ? "image" : "motion"} manifest</legend>{!allRendered && <p>Load and render every selected preview before checking quality or approving. An unavailable preview can be rejected with a note.</p>}{([ ["identity", "Character identity and visual policy are preserved."], ["illustrative_non_factual", "Every scene is illustrative and adds no factual claim or real-event evidence."], ["no_text_or_logos", "The scenes contain no generated text, logos, statistics or documents."], ["story_fit", "Each scene fits its exact approved narration block."], ...(phase === "VIDEO" ? [["motion", "The motion is coherent and contains no visual distortions."], ["continuity", "The clip preserves the approved image identity and scene continuity."]] : []) ] as [keyof Checks, string][]).map(([key, label]) => <label key={key}><input type="checkbox" disabled={!allRendered} checked={checks[key]} onChange={event => { if (valid() && reviewRef.current === reviewIdentity && allRendered) setChecks(old => ({ ...old, [key]: event.target.checked })); }}/>{label}</label>)}
        <label>Scene review note<textarea maxLength={2000} value={comment} onChange={event => { if (valid()) setComment(event.target.value); }}/></label>
        <button disabled={!canApprove} onClick={() => { if (!canApprove) return; void action(async () => { await accept(await json(`generated-visual-runs/${encodeURIComponent(visual.id)}/review`, "POST", { phase, manifest_hash: reviewHash, decision: "APPROVE", checks: reviewChecks, comment: comment.trim() || null }, controller.current?.signal)); }); }}>Approve exact {phase === "IMAGE" ? "scene images" : "silent clips"}</button>
        <button disabled={!comment.trim()} onClick={() => { if (!canReview || !comment.trim()) return; void action(async () => { await accept(await json(`generated-visual-runs/${encodeURIComponent(visual.id)}/review`, "POST", { phase, manifest_hash: reviewHash, decision: "REJECT", checks: reviewChecks, comment: comment.trim() }, controller.current?.signal)); }); }}>Reject generated {phase === "IMAGE" ? "images" : "clips"}</button>
      </fieldset>}{!approver && <p>An authorized reviewer must inspect and approve each exact scene before continuing.</p>}</>}
      {visual.status === "IMAGE_APPROVED" && <p>The exact images passed human review. Silent motion requires its own spending authorization and a separate clip review.</p>}
      {visual.status === "APPROVED" && exact && <p>The exact silent cutaways passed human review. The parent video can now compose them against the saved narration timeline; its finished MP4 still needs final review.</p>}
      <details><summary>Saved scene attempts, reservation ceilings and review references</summary>{visual.jobs.map(job => <p key={job.id}>{job.block_id} · {job.stage} · {job.status} · reservation US${job.expected_max_cost} · actual {job.actual_cost === null ? "unknown" : `US$${job.actual_cost}`}{job.error_category ? ` · ${job.error_category}` : ""}</p>)}<p>Image manifest: <code>{visual.image_manifest_hash}</code><br/>Clip manifest: <code>{visual.manifest_hash}</code></p>{visual.approvals.map(approval => <p key={approval.id}>{approval.phase} human decision: {approval.decision}</p>)}</details>
    </article>}
  </section>;
}
