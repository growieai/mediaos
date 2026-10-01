"use client";
import { useEffect, useRef, useState } from "react";
import Avatar from "./Avatar";
import Icon from "./Icons";
import Modal from "./Modal";
import VoiceChoices from "./VoiceChoices";
import CharacterStudio from "./CharacterStudio";
import { targetCountries } from "./CreatorWizard";
import { request, type Influencer, type Session } from "./types";

export type InfluencerSetupState = {
  schema_version: 1; influencer_id: string; configuration_version_id: string;
  target_country: string | null; language: string;
  character: { status: "REFERENCE_READY" | "REFERENCE_REQUIRED"; has_reference: boolean; visual_config_version_id: string | null; reference_sha256: string | null; angle_coverage: string[]; persona: string; visual_policy: string; direction: string | null; character_presentation?: "MASCULINE" | "FEMININE" | "NEUTRAL" | null };
  voice: { status: "CONFIGURED" | "NOT_CONFIGURED"; current: boolean; profile_id: string | null; voice_id: string | null; model: string | null };
  research: { status: "READY" | "CONFIGURATION_REQUIRED"; country: string | null; notice: string };
  dependencies: { character_generation_available: boolean; character_import_available?: boolean; angle_library_available: boolean; voice_selection_available: boolean; live_media_enabled: boolean; elevenlabs_configured: boolean; heygen_configured: boolean };
};
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const uuid = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
const nullable = (value: unknown) => value === null || typeof value === "string";
export function checkedSetup(value: unknown, creator: Influencer): InfluencerSetupState {
  if (!object(value) || value.schema_version !== 1 || value.influencer_id !== creator.id || !uuid(value.configuration_version_id) || value.configuration_version_id !== creator.character_config_version_id || !(value.target_country === null || typeof value.target_country === "string" && targetCountries.includes(value.target_country)) || (creator.target_country !== undefined && value.target_country !== creator.target_country) || typeof value.language !== "string" || value.language !== creator.language || !object(value.character) || !object(value.voice) || !object(value.research) || !object(value.dependencies)) throw new Error("The saved influencer setup changed. Refresh the library before continuing.");
  const c = value.character, v = value.voice, r = value.research, d = value.dependencies;
  if (c.character_presentation !== undefined && c.character_presentation !== null && !["MASCULINE", "FEMININE", "NEUTRAL"].includes(String(c.character_presentation)) || creator.character_presentation !== undefined && c.character_presentation !== creator.character_presentation || d.character_import_available !== undefined && typeof d.character_import_available !== "boolean") throw new Error("The saved character presentation changed. Refresh before continuing.");
  if (!["REFERENCE_READY", "REFERENCE_REQUIRED"].includes(String(c.status)) || typeof c.has_reference !== "boolean" || (c.visual_config_version_id !== null && !uuid(c.visual_config_version_id)) || c.visual_config_version_id !== creator.visual_config_version_id || !(c.reference_sha256 === null || typeof c.reference_sha256 === "string" && /^[0-9a-f]{64}$/.test(c.reference_sha256)) || !Array.isArray(c.angle_coverage) || !c.angle_coverage.every(a => typeof a === "string") || typeof c.persona !== "string" || typeof c.visual_policy !== "string" || !nullable(c.direction) || c.has_reference !== (c.status === "REFERENCE_READY") || c.has_reference && (!uuid(c.visual_config_version_id) || !c.reference_sha256)) throw new Error("The character references could not be validated.");
  if (!["CONFIGURED", "NOT_CONFIGURED"].includes(String(v.status)) || typeof v.current !== "boolean" || !(v.profile_id === null || uuid(v.profile_id)) || !nullable(v.voice_id) || !nullable(v.model) || v.status === "CONFIGURED" && (!v.current || !uuid(v.profile_id) || !v.voice_id || !v.model)) throw new Error("The saved speaking voice could not be validated.");
  if (!["READY", "CONFIGURATION_REQUIRED"].includes(String(r.status)) || !nullable(r.country) || typeof r.notice !== "string" || !["character_generation_available", "angle_library_available", "voice_selection_available", "live_media_enabled", "elevenlabs_configured", "heygen_configured"].every(key => typeof d[key] === "boolean")) throw new Error("The next available action could not be validated.");
  return value as InfluencerSetupState;
}
export function countryName(code: string | null | undefined) { if (!code) return "Not selected"; try { return new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code; } catch { return code; } }
const angles = [{ id: "FRONT", label: "Front" }, { id: "THREE_QUARTER_LEFT", label: "¾ left" }, { id: "THREE_QUARTER_RIGHT", label: "¾ right" }, { id: "LEFT_PROFILE", label: "Left profile" }, { id: "RIGHT_PROFILE", label: "Right profile" }, { id: "BACK", label: "Back" }];
export type InfluencerSetupStage = "Character" | "Voice" | "Topics";
export function nextSetupStage(setup: InfluencerSetupState): InfluencerSetupStage {
  return !setup.character.has_reference ? "Character" : setup.voice.status === "CONFIGURED" && setup.voice.current ? "Topics" : "Voice";
}

export function checkedIdentityUpdate(value: unknown, creator: Influencer, name: string, presentation: string): Influencer {
  if (!object(value) || value.id !== creator.id || value.name !== name || value.character_presentation !== presentation || value.language !== creator.language || value.mission_id !== creator.mission_id || !uuid(value.influencer_version_id) || !uuid(value.character_config_version_id) || !uuid(value.visual_config_version_id)) throw new Error("The identity update could not be confirmed. Refresh the library before continuing.");
  return value as Influencer;
}
export function IdentityEditor({ session, creator, direction, canEdit, onSaved }: { session: Session; creator: Influencer; direction: string | null; canEdit: boolean; onSaved: (creator: Influencer) => Promise<void> }) {
  const scope = JSON.stringify([session.tenant, session.token, session.email, session.expiresAt, creator.id, creator.character_config_version_id, creator.visual_config_version_id, canEdit]);
  const current = useRef(scope); current.current = scope;
  const lifetime = useRef<AbortController | null>(null); const lock = useRef(false);
  const [name, setName] = useState(creator.name); const [presentation, setPresentation] = useState(creator.character_presentation ?? ""); const [busy, setBusy] = useState(false); const [error, setError] = useState("");
  const view = JSON.stringify([scope, name, presentation]); const currentView = useRef(view); currentView.current = view;
  useEffect(() => { const controller = new AbortController(); lifetime.current = controller; lock.current = false; setName(creator.name); setPresentation(creator.character_presentation ?? ""); setBusy(false); setError(""); return () => controller.abort(); }, [scope]);
  function editable() { return current.current === scope && currentView.current === view && !!lifetime.current && !lifetime.current.signal.aborted && canEdit && !lock.current; }
  async function save() {
    if (!editable() || !creator.visual_config_version_id) return;
    const trimmed = name.trim(); if (!trimmed || Array.from(trimmed).length > 100 || /[\u0000-\u001f\u007f]/.test(trimmed) || !["MASCULINE", "FEMININE", "NEUTRAL"].includes(presentation)) { setError("Choose a name of 1–100 characters and an explicit presentation."); return; }
    lock.current = true; setBusy(true); setError(""); const controller = lifetime.current!;
    try {
      const value = await request(session, `studio/influencers/${creator.id}/identity`, "POST", { configuration_version_id: creator.character_config_version_id, visual_config_version_id: creator.visual_config_version_id, name: trimmed, character_presentation: presentation, ...(direction ? { character_direction: direction } : {}) }, controller.signal);
      if (current.current !== scope || controller.signal.aborted) return;
      const saved = checkedIdentityUpdate(value, creator, trimmed, presentation); await onSaved(saved);
    } catch (cause) { if (current.current === scope && !controller.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not confirm the identity change. Refresh before continuing."); }
    finally { if (current.current === scope && lifetime.current === controller) { lock.current = false; setBusy(false); } }
  }
  return <details className="evidence-details"><summary>Change name or presentation · optional</summary><div className="form-stack"><label>Influencer name<input maxLength={100} disabled={!canEdit || busy} value={name} onChange={event => { if (editable()) setName(event.target.value); }}/></label><label>Identity presentation<select disabled={!canEdit || busy} value={presentation} onChange={event => { if (editable()) setPresentation(event.target.value as typeof presentation); }}><option value="">Choose presentation</option><option value="MASCULINE">Masculine</option><option value="FEMININE">Feminine</option><option value="NEUTRAL">Neutral</option></select></label><p className="small muted">Changing presentation requires a new portrait and voice selection. Saved stories and the original creation receipt remain in their history.</p>{error && <p className="notice error" role="alert">{error}</p>}<button type="button" className="button secondary" disabled={!canEdit || busy || !presentation || name.trim() === creator.name && presentation === creator.character_presentation} onClick={() => void save()}>{busy ? "Saving identity…" : "Save identity correction"}</button></div></details>;
}

export default function InfluencerSetup({ session, creator, canEditVoice = false, canApprove = false, initialStage, onIdentitySaved, onAppearanceSaved, onClose, onTopics, onChannels, onInsights }: { session: Session; creator: Influencer; canEditVoice?: boolean; canApprove?: boolean; initialStage?: InfluencerSetupStage; onIdentitySaved?: (creator: Influencer) => Promise<void>; onAppearanceSaved?: (visualVersionId: string) => Promise<void>; onClose: () => void; onTopics: () => void; onChannels: () => void; onInsights: () => void }) {
  const [setup, setSetup] = useState<InfluencerSetupState | null>(null); const [stage, setStage] = useState<InfluencerSetupStage>("Character"); const [error, setError] = useState(""); const [loading, setLoading] = useState(true);
  const scope = `${session.tenant}:${session.token}:${session.email}:${session.expiresAt}:${creator.id}:${creator.character_config_version_id}:${creator.visual_config_version_id}:${canEditVoice}:${canApprove}:${initialStage ?? "auto"}`;
  const current = useRef(scope); current.current = scope; const controller = useRef<AbortController | null>(null);
  const accepted = useRef<{ scope: string; controller: AbortController; payload: InfluencerSetupState } | null>(null);
  const voiceRead = useRef<{ controller: AbortController; cancel: () => void } | null>(null);
  const [savedScope, setSavedScope] = useState(""); const [reload, setReload] = useState(0);
  useEffect(() => {
    const abort = new AbortController(); controller.current = abort; accepted.current = null; setSetup(null); setSavedScope(""); setError(""); setLoading(true); setStage("Character");
    const deadline = setTimeout(() => {
      if (current.current !== scope || abort.signal.aborted) return;
      accepted.current = null; setError("Your influencer could not load in time. Refresh setup to try again."); setLoading(false); abort.abort();
    }, 30000);
    void request<unknown>(session, `studio/influencers/${creator.id}/setup`, "GET", undefined, abort.signal).then(value => {
      if (current.current !== scope || abort.signal.aborted) return;
      const saved = checkedSetup(value, creator); accepted.current = { scope, controller: abort, payload: saved }; setSetup(saved); setSavedScope(scope); setStage(initialStage ?? nextSetupStage(saved));
    }).catch(cause => { if (current.current === scope && !abort.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not load the saved setup."); }).finally(() => { clearTimeout(deadline); if (current.current === scope && !abort.signal.aborted) setLoading(false); });
    return () => { clearTimeout(deadline); abort.abort(); if (accepted.current?.controller === abort) accepted.current = null; };
  }, [scope, reload]);
  const ready = savedScope === scope && !!setup;
  function act(callback: () => void) { const saved = accepted.current; if (!ready || current.current !== scope || !saved || saved.scope !== scope || saved.payload !== setup || saved.controller !== controller.current || saved.controller.signal.aborted) return; callback(); }
  async function voiceSaved() {
    const abort = controller.current;
    if (current.current !== scope || !abort || abort.signal.aborted) return;
    const read = new AbortController(); let deadline: ReturnType<typeof setTimeout> | undefined;
    const attempt = { controller: read, cancel: () => {} };
    const stopped = new Promise<never>((_resolve, reject) => {
      attempt.cancel = () => { read.abort(); reject(new Error("The saved voice refresh was cancelled.")); };
      deadline = setTimeout(() => { read.abort(); reject(new Error("The saved voice could not refresh in time. Refresh setup to try again.")); }, 30000);
    });
    const previous = voiceRead.current; voiceRead.current = attempt; previous?.cancel();
    accepted.current = null; setError(""); abort.signal.addEventListener("abort", attempt.cancel, { once: true });
    try {
      const value = await Promise.race([request<unknown>(session, `studio/influencers/${creator.id}/setup`, "GET", undefined, read.signal), stopped]);
      if (current.current !== scope || abort.signal.aborted || read.signal.aborted || controller.current !== abort || voiceRead.current !== attempt) return;
      const saved = checkedSetup(value, creator);
      accepted.current = { scope, controller: abort, payload: saved }; setSetup(saved); setSavedScope(scope);
    } catch (cause) {
      if (current.current === scope && !abort.signal.aborted && controller.current === abort && voiceRead.current === attempt) {
        accepted.current = null; setError(cause instanceof Error ? cause.message : "Could not refresh the saved voice. Refresh setup to try again.");
      }
      throw cause;
    } finally {
      clearTimeout(deadline); abort.signal.removeEventListener("abort", attempt.cancel);
      if (voiceRead.current === attempt) voiceRead.current = null;
    }
  }
  const voiceController = controller.current;
  function voiceContinue() {
    const saved = accepted.current;
    if (current.current !== scope || !saved || saved.scope !== scope || saved.controller !== voiceController || saved.controller !== controller.current || saved.controller.signal.aborted) return;
    setStage("Topics");
  }
  return <Modal title="Set up your influencer" onClose={onClose} wide>
    <div className="detail-header"><div><span className="eyebrow">YOUR INFLUENCER</span><h2>{creator.name}</h2><p>{countryName(ready ? setup.target_country : creator.target_country)} · {creator.language.toUpperCase()} · {creator.audience.join(" · ")}</p></div><button className="text-button" disabled={loading} onClick={() => { if (current.current === scope) { accepted.current = null; controller.current?.abort(); setSavedScope(""); setLoading(true); setReload(value => value + 1); } }}>Refresh setup</button></div>
    <ol className="influencer-journey" aria-label="Influencer setup progress">{([{ id: "Character", label: "Appearance" }, { id: "Voice", label: "Voice" }, { id: "Topics", label: "First story" }] as const).map((step, index) => <li key={step.id} aria-current={step.id === stage ? "step" : undefined}>{index + 1}. {step.label}</li>)}</ol>
    {loading && <p role="status">Loading this influencer’s saved configuration…</p>}
    {error && <p className="notice error" role="alert">{error}</p>}
    {ready && <><details className="evidence-details"><summary>Change another setup step</summary><nav className="detail-tabs" aria-label="Identity setup"><button aria-pressed={stage === "Character"} onClick={() => act(() => setStage("Character"))}>Appearance</button><button aria-pressed={stage === "Voice"} onClick={() => act(() => setStage("Voice"))}>Speaking voice</button><button aria-pressed={stage === "Topics"} onClick={() => act(() => setStage("Topics"))}>First story</button></nav></details>
      {stage === "Character" && <section className="identity-setup-grid" aria-label="Saved character">
        <div className="identity-reference"><Avatar creator={{ ...creator, portrait_available: setup.character.has_reference }} session={session} large/><span className={`pill ${setup.character.has_reference ? "success" : "warning"}`}>{setup.character.has_reference ? "Saved reference" : "Character brief saved"}</span><p>{setup.character.has_reference ? "This reference belongs to this influencer’s current visual configuration." : "No face has been generated. This placeholder is your saved identity, not a finished character."}</p></div>
        <div className="form-stack">{onIdentitySaved && <IdentityEditor session={session} creator={creator} direction={setup.character.direction} canEdit={canEditVoice} onSaved={onIdentitySaved}/>}<div><h3>{setup.character.has_reference ? "Their saved appearance is ready to use." : "Your profile is saved. A portrait is still needed."}</h3><p>{setup.character.direction ?? "You can choose an appearance when character generation is connected. Country does not determine ethnicity."}</p></div><p className="notice">{setup.character.has_reference ? "Review this appearance on the final images or video before approving them." : setup.dependencies.character_import_available || setup.dependencies.character_generation_available ? "Create or import a portrait below, review it, then continue to a matching voice." : "Portrait creation is not available here yet. You can still choose a topic and prepare a text story; images and talking videos need a saved portrait."}</p>{onAppearanceSaved && (setup.dependencies.character_import_available || setup.dependencies.character_generation_available) && <CharacterStudio session={session} creator={creator} direction={setup.character.direction} canCreate={canEditVoice} canApprove={canApprove} onApproved={onAppearanceSaved}/>}<div className="wizard-actions">{setup.character.has_reference ? <button className="button primary" onClick={() => act(() => setStage("Voice"))}>Continue to voice<Icon name="arrow" size={16}/></button> : <><button className={`button ${setup.dependencies.character_import_available || setup.dependencies.character_generation_available ? "secondary" : "primary"}`} onClick={() => act(onTopics)}>Start a text story<Icon name="arrow" size={16}/></button><button className="text-button" onClick={() => act(() => setStage("Voice"))}>{setup.dependencies.character_import_available || setup.dependencies.character_generation_available ? "Compare voices only" : "Continue to voice"}<Icon name="arrow" size={16}/></button></>}</div><details className="evidence-details"><summary>Appearance details and reference angles</summary><p>{setup.character.persona}</p><p>{setup.character.visual_policy}</p><ul className="reference-angles" aria-label="Reference angle coverage">{angles.map(angle => <li key={angle.id}><span aria-hidden="true">{setup.character.angle_coverage.includes(angle.id) ? "✓" : "○"}</span>{angle.label}<small>{setup.character.angle_coverage.includes(angle.id) ? "Recorded in reference" : "Not recorded"}</small></li>)}</ul><p className="small muted">A saved portrait does not establish a complete angle pack. Identity and visual consistency still need review on final content.</p></details></div>
      </section>}
      {stage === "Voice" && <section className="form-stack" aria-label="Speaking voice setup">{setup.voice.status === "CONFIGURED" && <p>A speaking voice is saved for this character. Compare the reviewed choices before changing it.</p>}<VoiceChoices session={session} influencerId={creator.id} influencerName={creator.name} characterConfigVersionId={creator.character_config_version_id} visualConfigVersionId={setup.character.visual_config_version_id} canSave={canEditVoice} onSaved={voiceSaved} onContinue={voiceContinue}/></section>}
      {stage === "Topics" && <section className="form-stack" aria-label="Connected content journey"><h3>Let’s create their first story.</h3><p>We’ll suggest up to five qualified topics for {creator.name}’s saved audience and country. Pick one; your team checks the sources and prepares a draft for you to review.</p><p className={`notice ${setup.research.status === "READY" ? "" : "warning"}`}>{setup.research.notice}</p>{!setup.character.has_reference && <p className="small muted">You can prepare text now. A saved portrait is required for influencer images and talking videos.</p>}<button className="button primary" onClick={() => act(onTopics)}>Find topics for {creator.name}<Icon name="arrow" size={16}/></button><p className="small muted">Next: review your draft, create its final images or video, then approve it before posting.</p><details className="evidence-details"><summary>Later: posting and results</summary><p>Connect a supported social account when your content is ready. You approve the exact post before it is sent. Insights show actual platform observations after posting.</p><button className="button secondary" onClick={() => act(onChannels)}>Connect social media</button><button className="text-button" onClick={() => act(onInsights)}>View insights<Icon name="arrow" size={15}/></button><p className="small muted">Layout QA checks dimensions, text overflow and disclosure. It cannot guarantee zero revisions or predict virality.</p></details></section>}
    </>}
  </Modal>;
}
