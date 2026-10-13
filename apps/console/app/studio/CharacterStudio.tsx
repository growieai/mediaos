"use client";
import { useEffect, useRef, useState } from "react";
import { request, type Influencer, type Session } from "./types";

type Manifest = { schema_version: 1; angle: "PORTRAIT"; image_sha256: string; size_bytes: number; mime_type: "image/png"; width: number; height: number };
type CharacterAttempt = { id: string; status: "RUNNING" | "SUCCEEDED" | "FAILED" | "UNKNOWN_OUTCOME"; attempt: number; error_category: string | null; started_at: string; ended_at: string | null };
export type CharacterRun = { schema_version: 2; id: string; influencer_id: string; character_config_version_id: string; visual_config_version_id: string; mode: "GENERATE" | "UPLOAD"; status: "CREATED" | "GENERATING" | "AWAITING_APPROVAL" | "APPROVED" | "REJECTED" | "BLOCKED" | "FAILED" | "UNKNOWN_OUTCOME"; current: boolean; manifest: Manifest | null; manifest_hash: string | null; resulting_visual_config_version_id: string | null; reconciliation_id: string | null; replacement_run_id: string | null; error_category: string | null; created_at: string; jobs: CharacterAttempt[] };
type CharacterCollection = { schema_version: 2; runs: CharacterRun[]; dependencies: { import_available: boolean; generation_available: boolean; notice: string; angle_library_available: false; offer: { status: "OWNER_INCLUDED" | "PRICING_NOT_CONFIGURED" | "UNAVAILABLE"; offer_id: string | null; customer_price_cents: 0 | null; currency: "USD"; label: string } } };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const uuid = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
const hash = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
const statuses = ["CREATED", "GENERATING", "AWAITING_APPROVAL", "APPROVED", "REJECTED", "BLOCKED", "FAILED", "UNKNOWN_OUTCOME"];
export function checkedCharacterRun(value: unknown, creator: Influencer, exact = true): CharacterRun {
  if (!object(value) || value.schema_version !== 2 || !uuid(value.id) || value.influencer_id !== creator.id || !uuid(value.character_config_version_id) || !uuid(value.visual_config_version_id) || exact && (value.character_config_version_id !== creator.character_config_version_id || value.visual_config_version_id !== creator.visual_config_version_id) || !["GENERATE", "UPLOAD"].includes(String(value.mode)) || !statuses.includes(String(value.status)) || typeof value.current !== "boolean" || !(value.manifest_hash === null || hash(value.manifest_hash)) || !(value.resulting_visual_config_version_id === null || uuid(value.resulting_visual_config_version_id)) || !(value.error_category === null || typeof value.error_category === "string") || typeof value.created_at !== "string" || !Number.isFinite(Date.parse(value.created_at)) || !Array.isArray(value.jobs)) throw new Error("The appearance does not match this saved influencer. Refresh before continuing.");
  if (value.manifest !== null) {
    const m = value.manifest;
    if (!object(m) || m.schema_version !== 1 || m.angle !== "PORTRAIT" || !hash(m.image_sha256) || m.mime_type !== "image/png" || !Number.isInteger(m.size_bytes) || Number(m.size_bytes) <= 0 || Number(m.size_bytes) > 10_000_000 || ![m.width, m.height].every(size => Number.isInteger(size) && Number(size) >= 512 && Number(size) <= 4096)) throw new Error("The portrait bytes have not passed the required checks.");
  }
  if (["AWAITING_APPROVAL", "APPROVED"].includes(String(value.status)) && (!value.manifest || !value.manifest_hash) || value.status === "APPROVED" && !value.resulting_visual_config_version_id) throw new Error("The appearance review is missing its exact image revision.");
  if (!(value.reconciliation_id === null || uuid(value.reconciliation_id)) || !(value.replacement_run_id === null || uuid(value.replacement_run_id)) || value.replacement_run_id !== null && (!value.reconciliation_id || value.replacement_run_id === value.id) || value.reconciliation_id !== null && (value.status !== "UNKNOWN_OUTCOME" || value.mode !== "GENERATE")) throw new Error("The saved appearance reconciliation could not be validated. Refresh before continuing.");
  if (!value.jobs.every(job => object(job) && uuid(job.id) && ["RUNNING", "SUCCEEDED", "FAILED", "UNKNOWN_OUTCOME"].includes(String(job.status)) && Number.isSafeInteger(job.attempt) && Number(job.attempt) > 0 && (job.error_category === null || typeof job.error_category === "string") && typeof job.started_at === "string" && Number.isFinite(Date.parse(job.started_at)) && (job.ended_at === null || typeof job.ended_at === "string" && Number.isFinite(Date.parse(job.ended_at))))) throw new Error("The saved appearance progress could not be validated.");
  return value as CharacterRun;
}
export function checkedCharacterCollection(value: unknown, creator: Influencer): CharacterCollection {
  if (!object(value) || value.schema_version !== 2 || !Array.isArray(value.runs) || !object(value.dependencies)) throw new Error("The appearance options could not be loaded.");
  const d = value.dependencies;
  if (!["import_available", "generation_available"].every(key => typeof d[key] === "boolean") || d.angle_library_available !== false || typeof d.notice !== "string" || !object(d.offer) || !["OWNER_INCLUDED", "PRICING_NOT_CONFIGURED", "UNAVAILABLE"].includes(String(d.offer.status)) || d.offer.currency !== "USD" || typeof d.offer.label !== "string" || !d.offer.label.trim() || d.offer.status === "OWNER_INCLUDED" && (!uuid(d.offer.offer_id) || d.offer.customer_price_cents !== 0) || d.offer.status !== "OWNER_INCLUDED" && (d.offer.offer_id !== null || d.offer.customer_price_cents !== null) || d.generation_available && d.offer.status !== "OWNER_INCLUDED") throw new Error("Appearance creation options could not be validated.");
  value.runs.forEach(row => checkedCharacterRun(row, creator, false));
  if (new Set(value.runs.map(row => (row as CharacterRun).id)).size !== value.runs.length) throw new Error("The saved appearance history could not be validated.");
  const runs = value.runs as CharacterRun[], replacementIds = new Set<string>();
  for (const row of runs) {
    if (!row.replacement_run_id) continue;
    const replacement = runs.find(candidate => candidate.id === row.replacement_run_id);
    if (!replacement || replacement.mode !== "GENERATE" || replacement.character_config_version_id !== row.character_config_version_id || replacement.visual_config_version_id !== row.visual_config_version_id || Date.parse(replacement.created_at) < Date.parse(row.created_at) || replacementIds.has(replacement.id)) throw new Error("The separately saved portrait could not be validated. Refresh before continuing.");
    replacementIds.add(replacement.id);
  }
  for (const row of runs) {
    const seen = new Set<string>(); let candidate: CharacterRun | undefined = row;
    while (candidate) {
      if (seen.has(candidate.id)) throw new Error("The saved appearance replacement history could not be validated.");
      seen.add(candidate.id); const nextId: string | null = candidate.replacement_run_id; candidate = nextId ? runs.find(item => item.id === nextId) : undefined;
    }
  }
  return value as CharacterCollection;
}
const reviewChecks = { original_or_authorized: "This is an original fictional character, or I hold permission to use this likeness.", identity_matches: "The appearance matches this influencer’s intended identity and presentation.", adult: "The character is clearly an adult.", no_text_or_logos: "The reference has no generated text, logos or distracting marks." };
const emptyChecks = () => ({ original_or_authorized: false, identity_matches: false, adult: false, no_text_or_logos: false });
function appearanceNotice(run: CharacterRun): string {
  switch (run.status) {
    case "AWAITING_APPROVAL": return "Review this exact portrait before using it. It does not approve any content or start a video.";
    case "APPROVED": return "This appearance is saved. Content and video still require their own review.";
    case "CREATED": return "Your appearance request is saved. Start the saved portrait when creation is available.";
    case "GENERATING": return "Your saved portrait is being prepared. Recover its saved result before starting another attempt.";
    case "UNKNOWN_OUTCOME": return run.replacement_run_id ? "The uncertain attempt remains in its history. A separate replacement is saved; refresh appearance to load its exact portrait. No generation will start automatically." : run.reconciliation_id ? "The uncertain attempt has been reviewed and preserved. No replacement portrait is saved yet. A new generation will not start automatically." : run.error_category === "INVALID_OUTPUT" ? "The generation result could not be validated, so there is no portrait to review. The outcome is uncertain; support must review the saved attempt. No new generation will start automatically." : "The appearance result is uncertain. Recover the saved attempt; a new generation will not start automatically.";
    case "FAILED": return "Portrait creation failed. No new appearance has been saved.";
    case "BLOCKED": return "This appearance is blocked. It cannot be approved or used.";
    case "REJECTED": return "Appearance rejected. Your previously approved reference remains unchanged.";
  }
}

export default function CharacterStudio({ session, creator, direction, canCreate, canApprove, onApproved }: { session: Session; creator: Influencer; direction: string | null; canCreate: boolean; canApprove: boolean; onApproved: (visualVersionId: string) => Promise<void> }) {
  const scope = JSON.stringify([session.tenant, session.token, session.email, session.expiresAt, creator.id, creator.character_config_version_id, creator.visual_config_version_id, canCreate, canApprove]);
  const current = useRef(scope); current.current = scope;
  const lifetime = useRef<AbortController | null>(null); const lock = useRef(false); const keys = useRef(new Map<string, string>());
  const [collection, setCollection] = useState<CharacterCollection | null>(null); const [selected, setSelected] = useState<CharacterRun | null>(null);
  const [image, setImage] = useState<{ scope: string; run: string; hash: string; url: string; loaded: boolean } | null>(null); const [previewError, setPreviewError] = useState(""); const [previewReload, setPreviewReload] = useState(0); const [loading, setLoading] = useState(true); const [busy, setBusy] = useState(false); const [error, setError] = useState(""); const [notice, setNotice] = useState(""); const [reload, setReload] = useState(0);
  const [checks, setChecks] = useState(emptyChecks); const [appearance, setAppearance] = useState(direction ?? "");
  const ready = useRef<{ scope: string; data: CharacterCollection; controller: AbortController } | null>(null);
  const preview = JSON.stringify([scope, reload, previewReload, selected?.id, selected?.manifest_hash, selected?.status]); const currentPreview = useRef(preview); currentPreview.current = preview;
  const currentImage = useRef(image); currentImage.current = image;
  const previewDeadline = useRef<{ preview: string; timer: ReturnType<typeof setTimeout> } | null>(null);
  const view = JSON.stringify([scope, selected?.id, selected?.manifest_hash, selected?.status, appearance, checks]); const currentView = useRef(view); currentView.current = view;
  const approvalView = JSON.stringify([view, preview, image?.url, image?.loaded, previewError]); const currentApprovalView = useRef(approvalView); currentApprovalView.current = approvalView;
  useEffect(() => {
    const controller = new AbortController(); lifetime.current = controller; ready.current = null; lock.current = false; keys.current.clear();
    setCollection(null); setSelected(null); setChecks(emptyChecks()); setAppearance(direction ?? ""); setLoading(true); setBusy(false); setError(""); setNotice("");
    const deadline = setTimeout(() => { if (current.current === scope && !controller.signal.aborted) { controller.abort(); setLoading(false); setError("Appearance setup did not load in time. Refresh to try again."); } }, 30000);
    void request<unknown>(session, `studio/influencers/${creator.id}/character-runs`, "GET", undefined, controller.signal).then(value => {
      if (current.current !== scope || controller.signal.aborted) return;
      const data = checkedCharacterCollection(value, creator); ready.current = { scope, data, controller }; setCollection(data);
      const latest = data.runs.filter(row => !row.replacement_run_id && row.character_config_version_id === creator.character_config_version_id && (row.status === "APPROVED" ? row.resulting_visual_config_version_id : row.visual_config_version_id) === creator.visual_config_version_id && row.current).sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0]; setSelected(latest ?? null); setNotice(latest ? appearanceNotice(latest) : "");
    }).catch(cause => { if (current.current === scope && !controller.signal.aborted) setError(cause instanceof Error ? cause.message : "Appearance setup is unavailable."); }).finally(() => { clearTimeout(deadline); if (current.current === scope && !controller.signal.aborted) setLoading(false); });
    return () => { clearTimeout(deadline); controller.abort(); if (ready.current?.controller === controller) ready.current = null; };
  }, [scope, reload]);
  useEffect(() => {
    setImage(null); setPreviewError(""); if (!selected?.manifest || !selected.manifest_hash || !["AWAITING_APPROVAL", "APPROVED"].includes(selected.status)) return;
    const controller = new AbortController(); let url: string | undefined; const run = selected;
    const deadline = setTimeout(() => { if (!controller.signal.aborted && current.current === scope && currentPreview.current === preview) { controller.abort(); if (url) URL.revokeObjectURL(url); setImage(null); setPreviewError("The saved portrait preview took too long to load. Retry its preview; no new generation is needed."); } }, 30000);
    previewDeadline.current = { preview, timer: deadline };
    void (async () => {
      const response = await fetch(`/api/internal/studio/character-runs/${run.id}/portrait`, { cache: "no-store", credentials: "same-origin", signal: controller.signal, headers: { ...(session.token ? { Authorization: `Bearer ${session.token}` } : {}), "X-Tenant-ID": session.tenant } });
      if (!response.ok || response.headers.get("content-type")?.split(";")[0] !== "image/png") throw new Error("This portrait preview is unavailable. Refresh before reviewing it.");
      const declared = response.headers.get("content-length"); if (declared && (!/^\d+$/.test(declared) || Number(declared) > 10_000_000)) { await response.body?.cancel(); throw new Error("The portrait preview exceeds its supported size."); }
      const reader = response.body?.getReader(); if (!reader) throw new Error("The portrait preview is empty.");
      const chunks: Uint8Array[] = []; let length = 0;
      while (true) { const part = await reader.read(); if (part.done) break; length += part.value.length; if (length > 10_000_000) { await reader.cancel(); throw new Error("The portrait preview exceeds its supported size."); } chunks.push(part.value); }
      if (length !== run.manifest!.size_bytes) throw new Error("The preview does not match this image revision.");
      const bytes = new Uint8Array(length); let offset = 0; for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
      const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))).map(byte => byte.toString(16).padStart(2, "0")).join("");
      if (digest !== run.manifest!.image_sha256) throw new Error("The preview does not match this image revision.");
      if (controller.signal.aborted || current.current !== scope || currentPreview.current !== preview) return;
      url = URL.createObjectURL(new Blob([bytes], { type: "image/png" })); setImage({ scope, run: run.id, hash: run.manifest_hash!, url, loaded: false });
    })().catch(cause => { if (!controller.signal.aborted && current.current === scope && currentPreview.current === preview) setPreviewError(cause instanceof Error ? cause.message : "Could not preview this portrait."); }).finally(() => { if (!url) clearTimeout(deadline); });
    return () => { clearTimeout(deadline); if (previewDeadline.current?.preview === preview) previewDeadline.current = null; controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [preview]);
  function loadedPortrait(url: string, width: number, height: number) {
    if (current.current !== scope || currentPreview.current !== preview || currentImage.current?.url !== url || currentImage.current.scope !== scope || !selected?.manifest || ready.current?.scope !== scope || ready.current.controller.signal.aborted) return;
    if (width !== selected.manifest.width || height !== selected.manifest.height) { failedPortrait(url); return; }
    if (previewDeadline.current?.preview === preview) { clearTimeout(previewDeadline.current.timer); previewDeadline.current = null; }
    setImage(old => old?.scope === scope && old.url === url && old.run === selected.id && old.hash === selected.manifest_hash ? { ...old, loaded: true } : old);
  }
  function failedPortrait(url: string) {
    if (current.current !== scope || currentPreview.current !== preview || currentImage.current?.url !== url || currentImage.current.scope !== scope) return;
    if (previewDeadline.current?.preview === preview) { clearTimeout(previewDeadline.current.timer); previewDeadline.current = null; }
    URL.revokeObjectURL(url); setImage(null); setPreviewError("Your portrait is saved, but its image could not be displayed. Retry the saved preview before reviewing it.");
  }
  function retryPreview() { if (active() && currentPreview.current === preview && !lock.current && !busy && selected?.manifest_hash && ["AWAITING_APPROVAL", "APPROVED"].includes(selected.status)) setPreviewReload(value => value + 1); }
  function active() { return current.current === scope && currentView.current === view && ready.current?.scope === scope && ready.current.data === collection && ready.current.controller === lifetime.current && !ready.current.controller.signal.aborted; }
  async function action(work: (controller: AbortController) => Promise<void>) {
    if (!active() || lock.current) return; lock.current = true; setBusy(true); setError(""); setNotice(""); const controller = lifetime.current!;
    try { await work(controller); } catch (cause) { if (current.current === scope && !controller.signal.aborted) setError(cause instanceof Error ? cause.message : "The result is uncertain. Refresh the saved appearance before trying again."); }
    finally { if (current.current === scope && lifetime.current === controller) { lock.current = false; setBusy(false); } }
  }
  async function create(mode: "GENERATE" | "UPLOAD", file?: File) {
    await action(async controller => {
      if (!canCreate || !creator.visual_config_version_id || mode === "GENERATE" && !collection?.dependencies.generation_available || mode === "UPLOAD" && !collection?.dependencies.import_available) return;
      if (appearance.trim().length > 500 || /[\u0000-\u001f\u007f]/.test(appearance)) throw new Error("Keep appearance direction to 500 characters on one line.");
      if (selected && ["CREATED", "GENERATING", "UNKNOWN_OUTCOME"].includes(selected.status)) throw new Error("Refresh the existing generation first. An uncertain attempt will not be sent again automatically.");
      let image_base64: string | undefined;
      if (mode === "UPLOAD") {
        if (!file || !["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size <= 0 || file.size > 5_000_000) throw new Error("Choose a PNG, JPEG or WebP up to 5 MB, with dimensions of 512–4096 pixels.");
        const bytes = new Uint8Array(await file.arrayBuffer()); if (!active()) return;
        let binary = ""; for (let offset = 0; offset < bytes.length; offset += 8192) binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192)); image_base64 = btoa(binary);
      }
      const payload = { character_config_version_id: creator.character_config_version_id, visual_config_version_id: creator.visual_config_version_id, mode, ...(appearance.trim() ? { direction: appearance.trim() } : {}), ...(mode === "GENERATE" ? { offer_id: collection!.dependencies.offer.offer_id } : { image_base64 }) };
      const signature = JSON.stringify(payload); if (!keys.current.has(signature)) keys.current.set(signature, crypto.randomUUID());
      const created = checkedCharacterRun(await request(session, `studio/influencers/${creator.id}/character-runs`, "POST", { ...payload, idempotency_key: keys.current.get(signature) }, controller.signal), creator); let saved = created;
      if (current.current !== scope || controller.signal.aborted) return; setSelected(created); setChecks(emptyChecks());
      if (mode === "GENERATE" && created.status === "CREATED" && created.current) {
        const result = checkedCharacterRun(await request(session, `studio/character-runs/${created.id}/execute`, "POST", {}, controller.signal), creator);
        if (current.current !== scope || controller.signal.aborted) return; setSelected(result); saved = result;
      }
      setNotice(appearanceNotice(saved));
    });
  }
  async function review(decision: "APPROVE" | "REJECT") {
    if (currentApprovalView.current !== approvalView) return;
    await action(async controller => {
      if (!canApprove || !selected?.current || selected.status !== "AWAITING_APPROVAL" || !selected.manifest_hash || decision === "APPROVE" && (!Object.values(checks).every(Boolean) || image?.scope !== scope || !image.loaded || image.run !== selected.id || image.hash !== selected.manifest_hash || previewError)) return;
      const reviewed = checkedCharacterRun(await request(session, `studio/character-runs/${selected.id}/review`, "POST", { manifest_hash: selected.manifest_hash, decision, checks }, controller.signal), creator);
      if (current.current !== scope || controller.signal.aborted) return; setSelected(reviewed); setChecks(emptyChecks());
      if (decision === "APPROVE" && reviewed.status === "APPROVED" && reviewed.resulting_visual_config_version_id) await onApproved(reviewed.resulting_visual_config_version_id);
      else setNotice("Appearance rejected. Your previously approved reference remains unchanged.");
    });
  }
  async function recover() {
    await action(async controller => {
      if (!canCreate || !selected || !["CREATED", "GENERATING", "UNKNOWN_OUTCOME"].includes(selected.status)) return;
      const value = checkedCharacterRun(await request(session, `studio/character-runs/${selected.id}/resume-free`, "POST", {}, controller.signal), creator);
      if (current.current !== scope || controller.signal.aborted) return; setSelected(value); setChecks(emptyChecks());
      setNotice("Loaded the saved attempt without starting a new generation. " + appearanceNotice(value));
    });
  }
  async function startSaved() {
    await action(async controller => {
      if (!canCreate || !selected?.current || selected.mode !== "GENERATE" || selected.status !== "CREATED" || selected.jobs.length || !collection?.dependencies.generation_available) return;
      const value = checkedCharacterRun(await request(session, `studio/character-runs/${selected.id}/execute`, "POST", {}, controller.signal), creator);
      if (current.current !== scope || controller.signal.aborted) return; setSelected(value); setChecks(emptyChecks()); setNotice(appearanceNotice(value));
    });
  }
  const uncertain = !!selected && ["CREATED", "GENERATING", "UNKNOWN_OUTCOME"].includes(selected.status);
  const displayedImage = image && selected && image.scope === scope && image.run === selected.id && image.hash === selected.manifest_hash ? image : null;
  const seen = !!displayedImage?.loaded && !previewError;
  const generationHelpId = `character-generation-help-${creator.id}`;
  const importAlternative = collection?.dependencies.import_available ? " You can import a portrait below." : "";
  const generationUnavailable = !canCreate ? "An operator or administrator can create this influencer’s portrait. Ask your workspace administrator for access."
    : uncertain ? "Recover the saved appearance attempt before starting another portrait. An uncertain attempt will not be retried automatically."
    : collection?.dependencies.generation_available ? ""
    : collection?.dependencies.offer.status === "PRICING_NOT_CONFIGURED" ? "AI portrait creation is not available on your plan yet. Contact support for availability." + importAlternative
    : "AI portrait creation is not ready for this workspace. Contact support to enable it." + importAlternative;
  return <section className="character-studio form-stack" aria-label="Create and review character appearance">
    <div className="section-heading"><h3>Create their appearance.</h3><button type="button" className="text-button" disabled={busy} onClick={() => { if (current.current === scope && !lock.current) { ready.current = null; lifetime.current?.abort(); setReload(value => value + 1); } }}>Refresh appearance</button></div>
    {loading && <p role="status">Checking saved portraits and available creation tools…</p>}{error && <p className="notice error" role="alert">{error}</p>}{notice && <p className="notice" role="status">{notice}</p>}
    {collection && <><p>Generate an original portrait, or use a character image you already own. Review the result before choosing their voice.</p>
      {collection.dependencies.generation_available && <p className="small">{collection.dependencies.offer.label}. No generation starts until you choose it.</p>}
      <button type="button" className="button primary" aria-describedby={generationUnavailable ? generationHelpId : undefined} disabled={busy || !canCreate || uncertain || !collection.dependencies.generation_available} onClick={() => void create("GENERATE")}>{busy ? "Preparing appearance…" : "Generate portrait"}</button>
      {generationUnavailable && <p id={generationHelpId} className="notice warning" role="status">{generationUnavailable}</p>}
      {collection.dependencies.import_available && <label className="button secondary">Use an existing character portrait<input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy || !canCreate || uncertain} onChange={event => { const file = event.target.files?.[0]; event.target.value = ""; if (file) void create("UPLOAD", file); }}/><small>PNG, JPEG or WebP · up to 5 MB · clearly adult and original or authorized.</small></label>}
      <details className="evidence-details"><summary>Adjust appearance direction · optional</summary><p className="small muted">Presentation: {creator.character_presentation?.toLowerCase() ?? "not selected"}. Your target country does not determine ethnicity. This first portrait becomes the reference for later images and talking videos; a full angle library is still pending.</p><label>Portrait direction<textarea maxLength={500} rows={3} value={appearance} disabled={busy || !canCreate} onChange={event => { if (canCreate && active() && !lock.current) setAppearance(event.target.value); }}/></label></details>
      {uncertain && <><p className="notice warning">This appearance attempt is {selected!.status.toLowerCase().replaceAll("_", " ")}. Refresh its saved result before starting another attempt; an uncertain outcome is never retried automatically.</p><button type="button" className="button secondary" disabled={busy || !canCreate} onClick={() => void recover()}>Recover saved appearance · no new generation</button></>}
      {selected?.current && selected.mode === "GENERATE" && selected.status === "CREATED" && !selected.jobs.length && collection.dependencies.generation_available && <button type="button" className="button primary" disabled={busy || !canCreate} onClick={() => void startSaved()}>Start saved portrait</button>}
      {selected?.status === "BLOCKED" && <p className="notice warning">This appearance is blocked because its saved identity or policy changed. It cannot be approved or used; its attempt history is retained.</p>}
      {selected && ["FAILED", "REJECTED"].includes(selected.status) && <p className="notice warning">This portrait was {selected.status.toLowerCase()}. It is not your saved character reference.</p>}
      {selected && ["AWAITING_APPROVAL", "APPROVED"].includes(selected.status) && <div className="character-candidate surface">{displayedImage && <img src={displayedImage.url} alt={selected.status === "APPROVED" ? `Saved appearance for ${creator.name}` : `Candidate appearance for ${creator.name}; review before use`} onLoad={event => { if (event.currentTarget.src === displayedImage.url) loadedPortrait(displayedImage.url, event.currentTarget.naturalWidth, event.currentTarget.naturalHeight); }} onError={event => { if (event.currentTarget.src === displayedImage.url) failedPortrait(displayedImage.url); }} style={{ width: "100%", maxWidth: 360, maxHeight: 480, objectFit: "contain" }} />}{!seen && !previewError && <p role="status">{selected.status === "APPROVED" ? "Loading your saved appearance…" : "Loading the exact portrait for review…"}</p>}{previewError && <><p className="notice error" role="alert">{previewError}</p><button type="button" className="button secondary" disabled={busy || loading} onClick={retryPreview}>Retry saved portrait preview</button></>}{selected.status === "AWAITING_APPROVAL" && <><fieldset className="plain-fieldset" disabled={!canApprove || busy || !selected.current || !seen}><legend>Review before saving this appearance</legend>{Object.entries(reviewChecks).map(([key, label]) => <label className="review-check" key={key}><input type="checkbox" checked={checks[key as keyof typeof checks]} onChange={event => { if (seen && canApprove && selected.current && currentApprovalView.current === approvalView && active() && !lock.current) setChecks(old => ({ ...old, [key]: event.target.checked })); }}/>{label}</label>)}</fieldset>{!canApprove && <p className="notice">An authorized approver must review this portrait before it can be used.</p>}<div className="wizard-actions"><button type="button" className="button secondary" disabled={busy || !canApprove || !selected.current} onClick={() => void review("REJECT")}>Reject portrait</button><button type="button" className="button primary" disabled={busy || !canApprove || !selected.current || !seen || !Object.values(checks).every(Boolean)} onClick={() => void review("APPROVE")}>Use this appearance & continue</button></div></>}</div>}
    </>}
  </section>;
}
