"use client";
import { useEffect, useRef, useState } from "react";
import Avatar from "./Avatar";
import Icon from "./Icons";
import Modal from "./Modal";
import VoiceChoices from "./VoiceChoices";
import { targetCountries } from "./CreatorWizard";
import { request, type Influencer, type Session } from "./types";

export type InfluencerSetupState = {
  schema_version: 1; influencer_id: string; configuration_version_id: string;
  target_country: string | null; language: string;
  character: { status: "REFERENCE_READY" | "REFERENCE_REQUIRED"; has_reference: boolean; visual_config_version_id: string | null; reference_sha256: string | null; angle_coverage: string[]; persona: string; visual_policy: string; direction: string | null };
  voice: { status: "CONFIGURED" | "NOT_CONFIGURED"; current: boolean; profile_id: string | null; voice_id: string | null; model: string | null };
  research: { status: "READY" | "CONFIGURATION_REQUIRED"; country: string | null; notice: string };
  dependencies: { character_generation_available: boolean; angle_library_available: boolean; voice_selection_available: boolean; live_media_enabled: boolean; elevenlabs_configured: boolean; heygen_configured: boolean };
};
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const uuid = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
const nullable = (value: unknown) => value === null || typeof value === "string";
export function checkedSetup(value: unknown, creator: Influencer): InfluencerSetupState {
  if (!object(value) || value.schema_version !== 1 || value.influencer_id !== creator.id || !uuid(value.configuration_version_id) || value.configuration_version_id !== creator.character_config_version_id || !(value.target_country === null || typeof value.target_country === "string" && targetCountries.includes(value.target_country)) || (creator.target_country !== undefined && value.target_country !== creator.target_country) || typeof value.language !== "string" || value.language !== creator.language || !object(value.character) || !object(value.voice) || !object(value.research) || !object(value.dependencies)) throw new Error("The saved influencer setup changed. Refresh the library before continuing.");
  const c = value.character, v = value.voice, r = value.research, d = value.dependencies;
  if (!["REFERENCE_READY", "REFERENCE_REQUIRED"].includes(String(c.status)) || typeof c.has_reference !== "boolean" || (c.visual_config_version_id !== null && !uuid(c.visual_config_version_id)) || c.visual_config_version_id !== creator.visual_config_version_id || !(c.reference_sha256 === null || typeof c.reference_sha256 === "string" && /^[0-9a-f]{64}$/.test(c.reference_sha256)) || !Array.isArray(c.angle_coverage) || !c.angle_coverage.every(a => typeof a === "string") || typeof c.persona !== "string" || typeof c.visual_policy !== "string" || !nullable(c.direction) || c.has_reference !== (c.status === "REFERENCE_READY") || c.has_reference && (!uuid(c.visual_config_version_id) || !c.reference_sha256)) throw new Error("The character references could not be validated.");
  if (!["CONFIGURED", "NOT_CONFIGURED"].includes(String(v.status)) || typeof v.current !== "boolean" || !(v.profile_id === null || uuid(v.profile_id)) || !nullable(v.voice_id) || !nullable(v.model) || v.status === "CONFIGURED" && (!v.current || !uuid(v.profile_id) || !v.voice_id || !v.model)) throw new Error("The saved speaking voice could not be validated.");
  if (!["READY", "CONFIGURATION_REQUIRED"].includes(String(r.status)) || !nullable(r.country) || typeof r.notice !== "string" || !["character_generation_available", "angle_library_available", "voice_selection_available", "live_media_enabled", "elevenlabs_configured", "heygen_configured"].every(key => typeof d[key] === "boolean")) throw new Error("The next available action could not be validated.");
  return value as InfluencerSetupState;
}
export function countryName(code: string | null | undefined) { if (!code) return "Not selected"; try { return new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code; } catch { return code; } }
const angles = [{ id: "FRONT", label: "Front" }, { id: "THREE_QUARTER_LEFT", label: "¾ left" }, { id: "THREE_QUARTER_RIGHT", label: "¾ right" }, { id: "LEFT_PROFILE", label: "Left profile" }, { id: "RIGHT_PROFILE", label: "Right profile" }, { id: "BACK", label: "Back" }];

export default function InfluencerSetup({ session, creator, canEditVoice = false, onClose, onTopics, onChannels, onInsights }: { session: Session; creator: Influencer; canEditVoice?: boolean; onClose: () => void; onTopics: () => void; onChannels: () => void; onInsights: () => void }) {
  const [setup, setSetup] = useState<InfluencerSetupState | null>(null); const [stage, setStage] = useState("Character"); const [error, setError] = useState(""); const [loading, setLoading] = useState(true);
  const scope = `${session.tenant}:${session.token}:${creator.id}:${creator.character_config_version_id}:${creator.visual_config_version_id}`;
  const current = useRef(scope); current.current = scope; const controller = useRef<AbortController | null>(null);
  const accepted = useRef<{ scope: string; controller: AbortController; payload: InfluencerSetupState } | null>(null);
  const [savedScope, setSavedScope] = useState(""); const [reload, setReload] = useState(0);
  useEffect(() => {
    const abort = new AbortController(); controller.current = abort; accepted.current = null; setSetup(null); setSavedScope(""); setError(""); setLoading(true); setStage("Character");
    void request<unknown>(session, `studio/influencers/${creator.id}/setup`, "GET", undefined, abort.signal).then(value => {
      if (current.current !== scope || abort.signal.aborted) return;
      const saved = checkedSetup(value, creator); accepted.current = { scope, controller: abort, payload: saved }; setSetup(saved); setSavedScope(scope);
    }).catch(cause => { if (current.current === scope && !abort.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not load the saved setup."); }).finally(() => { if (current.current === scope && !abort.signal.aborted) setLoading(false); });
    return () => { abort.abort(); if (accepted.current?.controller === abort) accepted.current = null; };
  }, [scope, reload]);
  const ready = savedScope === scope && !!setup;
  function act(callback: () => void) { const saved = accepted.current; if (!ready || current.current !== scope || !saved || saved.scope !== scope || saved.payload !== setup || saved.controller !== controller.current || saved.controller.signal.aborted) return; callback(); }
  async function voiceSaved() {
    const abort = controller.current;
    if (current.current !== scope || !abort || abort.signal.aborted) return;
    const saved = checkedSetup(await request<unknown>(session, `studio/influencers/${creator.id}/setup`, "GET", undefined, abort.signal), creator);
    if (current.current !== scope || abort.signal.aborted || controller.current !== abort) return;
    accepted.current = { scope, controller: abort, payload: saved }; setSetup(saved); setSavedScope(scope);
  }
  const voiceController = controller.current;
  function voiceContinue() {
    const saved = accepted.current;
    if (current.current !== scope || !saved || saved.scope !== scope || saved.controller !== voiceController || saved.controller !== controller.current || saved.controller.signal.aborted) return;
    setStage("Topics");
  }
  return <Modal title="Influencer setup" onClose={onClose} wide>
    <div className="detail-header"><div><span className="eyebrow">YOUR INFLUENCER · SAVED IDENTITY</span><h2>{creator.name}</h2><p>{countryName(ready ? setup.target_country : creator.target_country)} · {creator.language.toUpperCase()} · {creator.audience.join(" · ")}</p></div><button className="button secondary" disabled={loading} onClick={() => { if (current.current === scope) { accepted.current = null; controller.current?.abort(); setSavedScope(""); setLoading(true); setReload(value => value + 1); } }}>Refresh setup</button></div>
    <ol className="influencer-journey" aria-label="Influencer journey">{["Country & language", "Character", "Voice", "Topics", "Content", "Approval", "Posting", "Insights"].map(name => <li key={name} aria-current={name === stage ? "step" : undefined}>{name}</li>)}</ol>
    {loading && <p role="status">Loading this influencer’s saved configuration…</p>}
    {error && <p className="notice error" role="alert">{error}</p>}
    {ready && <><nav className="detail-tabs" aria-label="Identity setup"><button aria-pressed={stage === "Character"} onClick={() => act(() => setStage("Character"))}>Character library</button><button aria-pressed={stage === "Voice"} onClick={() => act(() => setStage("Voice"))}>Speaking voice</button><button aria-pressed={stage === "Topics"} onClick={() => act(() => setStage("Topics"))}>Topics & next steps</button></nav>
      {stage === "Character" && <section className="identity-setup-grid" aria-label="Saved character">
        <div className="identity-reference"><Avatar creator={{ ...creator, portrait_available: setup.character.has_reference }} session={session} large/><span className={`pill ${setup.character.has_reference ? "success" : "warning"}`}>{setup.character.has_reference ? "Saved reference" : "Character brief saved"}</span><p>{setup.character.has_reference ? "This reference belongs to this influencer’s current visual configuration." : "No face has been generated. This placeholder is your saved identity, not a finished character."}</p></div>
        <div className="form-stack"><div><h3>One character, reused across your content.</h3><p>{setup.character.direction ?? "AI can propose an appearance when character generation is connected. Country does not determine ethnicity."}</p></div><details><summary>Saved character direction</summary><p>{setup.character.persona}</p><p>{setup.character.visual_policy}</p></details><div><strong>Reference angles</strong><ul className="reference-angles" aria-label="Reference angle coverage">{angles.map(angle => <li key={angle.id}><span aria-hidden="true">{setup.character.angle_coverage.includes(angle.id) ? "✓" : "○"}</span>{angle.label}<small>{setup.character.angle_coverage.includes(angle.id) ? "Recorded in reference" : "Required for angle pack"}</small></li>)}</ul></div><p className="notice">{setup.character.has_reference ? "A saved portrait does not establish a complete angle pack. Identity, clothing and visual consistency still need review on the final content." : "Character generation and a reusable angle library are not connected yet. Your saved brief will remain attached to this influencer."}</p><button className="button primary" onClick={() => act(() => setStage("Voice"))}>Continue to voice<Icon name="arrow" size={16}/></button></div>
      </section>}
      {stage === "Voice" && <section className="form-stack" aria-label="Speaking voice setup">{setup.voice.status === "CONFIGURED" && <p>A speaking voice is saved for this character. Compare the reviewed choices before changing it.</p>}<VoiceChoices session={session} influencerId={creator.id} influencerName={creator.name} characterConfigVersionId={creator.character_config_version_id} visualConfigVersionId={setup.character.visual_config_version_id} canSave={canEditVoice} onSaved={voiceSaved} onContinue={voiceContinue}/></section>}
      {stage === "Topics" && <section className="form-stack" aria-label="Connected content journey"><h3>Choose the next story.</h3><p>Your team checks the saved audience, country and editorial mission, then offers up to five qualified topics. You choose the topic before a story is drafted.</p><p className={`notice ${setup.research.status === "READY" ? "" : "warning"}`}>{setup.research.notice}</p><button className="button primary" onClick={() => act(onTopics)}>Find topics for {creator.name}<Icon name="arrow" size={16}/></button><div className="identity-next-grid"><article className="surface"><h4>Review the final content</h4><p>Draft → factual QA → content approval → rendered carousel or video → final media review. Check the exact output before approving it.</p><p className="small muted">Layout QA checks dimensions, text overflow and disclosure. It cannot guarantee zero revisions or predict virality.</p></article><article className="surface"><h4>Post and measure</h4><p>Connect a supported account, authorize the exact publishing package, then retrieve the platform’s actual post observations.</p><button className="button secondary" onClick={() => act(onChannels)}>Connect social media</button><button className="text-button" onClick={() => act(onInsights)}>View insights<Icon name="arrow" size={15}/></button></article></div></section>}
    </>}
  </Modal>;
}
