"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { request, type Session } from "./types";

export type VoiceOption = { voice_key: string; label: string; description: string; language: string; accent: string | null; preview_available: boolean; recommended: boolean; reasons: string[]; quality_notes: string[] };
export type VoiceCatalog = { schema_version: 1; influencer_id: string; character_config_version_id: string; available: boolean; notice: string | null; visual_config_version_id: string | null; catalog_version_id: string | null; recommended_voice_key: string | null; selection: { voice_key: string; label: string; profile_id: string } | null; options: VoiceOption[] };
type Props = { session: Session; influencerId: string; influencerName?: string; characterConfigVersionId?: string; visualConfigVersionId?: string | null; canSave?: boolean; onSaved?: () => Promise<void>; onContinue?: () => void | Promise<void> };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const uuid = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
const key = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
const line = (value: unknown, maximum: number): value is string => typeof value === "string" && value.trim().length > 0 && value.length <= maximum;
const lines = (value: unknown): value is string[] => Array.isArray(value) && value.length <= 12 && value.every(item => line(item, 600));
const previewLimit = 12_000_000;

export function checkedVoiceCatalog(value: unknown, influencerId: string, characterId?: string, visualId?: string | null): VoiceCatalog {
  if (!object(value) || value.schema_version !== 1 || value.influencer_id !== influencerId || !uuid(value.character_config_version_id) || characterId !== undefined && value.character_config_version_id !== characterId || typeof value.available !== "boolean" || !(value.notice === null || line(value.notice, 2000)) || !(value.visual_config_version_id === null || uuid(value.visual_config_version_id)) || visualId !== undefined && value.visual_config_version_id !== null && value.visual_config_version_id !== visualId || !(value.catalog_version_id === null || uuid(value.catalog_version_id)) || !(value.recommended_voice_key === null || key(value.recommended_voice_key)) || !Array.isArray(value.options) || value.options.length > 3 || value.available && (!value.options.length || !value.catalog_version_id)) throw new Error("The voice choices changed. Refresh this influencer before continuing.");
  const options = value.options;
  for (const option of options) {
    if (!object(option) || !key(option.voice_key) || !line(option.label, 200) || !line(option.description, 2000) || !line(option.language, 200) || !(option.accent === null || line(option.accent, 200)) || typeof option.preview_available !== "boolean" || typeof option.recommended !== "boolean" || !lines(option.reasons) || !lines(option.quality_notes)) throw new Error("The voice descriptions could not be verified. Refresh the choices.");
  }
  if (new Set(options.map(option => option.voice_key)).size !== options.length || options.length && (!value.catalog_version_id || options.filter(option => option.recommended).length !== 1 || !options.some(option => option.recommended && option.voice_key === value.recommended_voice_key)) || !options.length && value.recommended_voice_key !== null) throw new Error("The voice recommendation could not be verified. Refresh the choices.");
  if (value.selection !== null && (!object(value.selection) || !key(value.selection.voice_key) || !line(value.selection.label, 200) || !uuid(value.selection.profile_id))) throw new Error("The saved speaking voice could not be verified.");
  return value as VoiceCatalog;
}

function languageName(value: string) { try { return /^[a-z]{2,3}$/.test(value) ? new Intl.DisplayNames(["en"], { type: "language" }).of(value) ?? value : value; } catch { return value; } }

async function audioBytes(response: Response) {
  if (!response.ok) {
    if (response.headers.get("content-type")?.split(";")[0] === "application/json") {
      const value: unknown = await response.json();
      if (object(value) && typeof value.detail === "string") throw new Error(value.detail);
    }
    throw new Error("This saved voice sample is unavailable. Refresh the choices and try again.");
  }
  if (response.headers.get("content-type")?.split(";")[0] !== "audio/mpeg") throw new Error("The workspace returned an invalid voice sample.");
  const declared = response.headers.get("content-length");
  if (declared && /^\d+$/.test(declared) && Number(declared) > previewLimit) { await response.body?.cancel(); throw new Error("The voice sample exceeds the supported size."); }
  const reader = response.body?.getReader();
  if (!reader) throw new Error("The saved voice sample is empty.");
  const chunks: Uint8Array[] = []; let length = 0;
  while (true) {
    const part = await reader.read(); if (part.done) break;
    length += part.value.length;
    if (length > previewLimit) { await reader.cancel(); throw new Error("The voice sample exceeds the supported size."); }
    chunks.push(part.value);
  }
  if (!length) throw new Error("The saved voice sample is empty.");
  const bytes = new Uint8Array(length); let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
  return new Blob([bytes], { type: "audio/mpeg" });
}

export default function VoiceChoices({ session, influencerId, influencerName, characterConfigVersionId, visualConfigVersionId, canSave = true, onSaved, onContinue }: Props) {
  const [catalog, setCatalog] = useState<VoiceCatalog | null>(null); const [picked, setPicked] = useState("");
  const [loading, setLoading] = useState(true); const [busy, setBusy] = useState(false); const [message, setMessage] = useState(""); const [error, setError] = useState(""); const [reload, setReload] = useState(0);
  const [preview, setPreview] = useState<{ identity: string; voiceKey: string; url: string } | null>(null);
  const previewRef = useRef(preview); previewRef.current = preview;
  const scope = useMemo(() => ({}), [session.tenant, session.token, session.expiresAt, influencerId, characterConfigVersionId, visualConfigVersionId, canSave, !!onContinue]);
  const active = useRef<object | null>(scope); active.current = scope; const controller = useRef<AbortController | null>(null);
  const accepted = useRef<{ scope: object; controller: AbortController; catalog: VoiceCatalog } | null>(null); const inFlight = useRef<object | null>(null); const continued = useRef<object | null>(null); const urls = useRef(new Set<string>());
  const view = useMemo(() => ({}), [scope, catalog, picked, busy, loading]); const currentView = useRef(view); currentView.current = view;
  const identity = catalog ? `${catalog.catalog_version_id}:${catalog.character_config_version_id}:${catalog.visual_config_version_id}` : "";
  const identityRef = useRef(identity); identityRef.current = identity;
  function clearAudio() { for (const url of urls.current) URL.revokeObjectURL(url); urls.current.clear(); setPreview(null); }
  useEffect(() => {
    const abort = new AbortController(); active.current = scope; controller.current = abort; accepted.current = null; inFlight.current = null; continued.current = null;
    setCatalog(null); setPicked(""); setLoading(true); setBusy(false); setError(""); setMessage(""); clearAudio();
    void request<unknown>(session, `influencers/${influencerId}/voice-options`, "GET", undefined, abort.signal).then(value => {
      if (active.current !== scope || abort.signal.aborted) return;
      const saved = checkedVoiceCatalog(value, influencerId, characterConfigVersionId, visualConfigVersionId);
      accepted.current = { scope, controller: abort, catalog: saved }; setCatalog(saved);
      setPicked(saved.options.some(option => option.voice_key === saved.selection?.voice_key) ? saved.selection!.voice_key : saved.recommended_voice_key ?? "");
    }).catch(cause => { if (active.current === scope && !abort.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not load the speaking voices."); }).finally(() => { if (active.current === scope && !abort.signal.aborted) setLoading(false); });
    return () => { abort.abort(); if (active.current === scope) active.current = null; if (accepted.current?.controller === abort) accepted.current = null; for (const url of urls.current) URL.revokeObjectURL(url); urls.current.clear(); };
  }, [scope, reload]);
  function exact() { const saved = accepted.current; return active.current === scope && currentView.current === view && !loading && !!catalog && !!saved && saved.scope === scope && saved.catalog === catalog && saved.controller === controller.current && !saved.controller.signal.aborted; }
  function refresh() { if (active.current !== scope || currentView.current !== view || busy || inFlight.current === scope) return; accepted.current = null; controller.current?.abort(); setLoading(true); clearAudio(); setReload(value => value + 1); }
  async function listen(option: VoiceOption) {
    if (!exact() || busy || inFlight.current === scope || !catalog?.catalog_version_id || !option.preview_available || !catalog.options.includes(option)) return;
    inFlight.current = scope; setBusy(true); setMessage(""); setError(""); clearAudio();
    const captured = identity;
    try {
      const query = new URLSearchParams({ catalog_version_id: catalog.catalog_version_id, character_config_version_id: catalog.character_config_version_id });
      if (catalog.visual_config_version_id) query.set("visual_config_version_id", catalog.visual_config_version_id);
      const response = await fetch(`/api/internal/influencers/${influencerId}/voice-options/${option.voice_key}/preview?${query}`, { method: "GET", cache: "no-store", credentials: "same-origin", signal: controller.current?.signal, headers: { ...(session.token ? { Authorization: `Bearer ${session.token}` } : {}), "X-Tenant-ID": session.tenant } });
      const blob = await audioBytes(response);
      if (active.current !== scope || identityRef.current !== captured || controller.current?.signal.aborted) return;
      const url = URL.createObjectURL(blob); urls.current.add(url); setPreview({ identity: captured, voiceKey: option.voice_key, url });
    } catch (cause) { if (active.current === scope && !controller.current?.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not play this voice sample."); }
    finally { if (inFlight.current === scope) inFlight.current = null; if (active.current === scope) setBusy(false); }
  }
  async function save(continuing = false) {
    if (!exact() || busy || inFlight.current === scope || continuing && (!onContinue || continued.current === scope) || !canSave || !catalog?.available || !catalog.catalog_version_id || !catalog.visual_config_version_id || !catalog.options.some(option => option.voice_key === picked) || !continuing && picked === catalog.selection?.voice_key) return;
    inFlight.current = scope; setBusy(true); setMessage(""); setError("");
    let confirmed = accepted.current!; const abort = confirmed.controller;
    const current = () => active.current === scope && controller.current === abort && !abort.signal.aborted && accepted.current === confirmed;
    const selected = picked; const body = { catalog_version_id: catalog.catalog_version_id, character_config_version_id: catalog.character_config_version_id, visual_config_version_id: catalog.visual_config_version_id, voice_key: selected };
    try {
      if (selected !== catalog.selection?.voice_key) await request<unknown>(session, `influencers/${influencerId}/voice-selection`, "POST", body, abort.signal);
      if (!current()) return;
      const fresh = checkedVoiceCatalog(await request<unknown>(session, `influencers/${influencerId}/voice-options`, "GET", undefined, abort.signal), influencerId, characterConfigVersionId, visualConfigVersionId);
      if (!current()) return;
      if (fresh.catalog_version_id !== body.catalog_version_id || fresh.character_config_version_id !== body.character_config_version_id || fresh.visual_config_version_id !== body.visual_config_version_id || fresh.selection?.voice_key !== selected) throw new Error("The saved voice changed. Refresh the choices before continuing.");
      confirmed = { scope, controller: abort, catalog: fresh }; accepted.current = confirmed; setCatalog(fresh); setPicked(selected);
      await onSaved?.();
      if (!current()) return;
      if (continuing && onContinue) { continued.current = scope; await onContinue(); }
      else setMessage(`Saved ${fresh.selection.label} for ${influencerName ?? "this influencer"}. No audio or video generation has started.`);
    } catch (cause) {
      if (current()) { accepted.current = null; setError(cause instanceof Error ? cause.message : "Could not save this voice. Refresh saved choices before trying again."); }
    } finally { if (inFlight.current === scope) inFlight.current = null; if (active.current === scope) setBusy(false); }
  }
  async function exploreTopics() {
    if (!exact() || busy || inFlight.current === scope || continued.current === scope || !onContinue || canSave && catalog?.available && catalog.visual_config_version_id && catalog.options.some(option => option.voice_key === picked)) return;
    inFlight.current = scope; continued.current = scope; setBusy(true); setError("");
    try { await onContinue(); }
    catch (cause) { if (active.current === scope && !controller.current?.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not open topics. Refresh the choices before continuing."); }
    finally { if (inFlight.current === scope) inFlight.current = null; if (active.current === scope) setBusy(false); }
  }
  const ready = exact(); const selected = catalog?.options.find(option => option.voice_key === picked);
  const canSelect = !!(canSave && catalog?.available && catalog.visual_config_version_id && selected);
  return <section className="voice-choices form-stack" aria-label="Speaking voice choices">
    <div className="voice-choices-header"><div><h3>Find {influencerName ? `${influencerName}’s` : "your influencer’s"} speaking voice.</h3><p>Listen to the saved samples, choose a voice, then {onContinue ? "save and continue to topics" : "save it for this character"}.</p></div><button type="button" className="button secondary" disabled={busy || loading} onClick={refresh}>Refresh voice choices</button></div>
    {loading && <p role="status">Loading the reviewed voice choices…</p>}
    {error && <p className="notice error" role="alert">{error}</p>}
    {message && <p className="notice" role="status">{message}</p>}
    {catalog && <>
      {catalog.selection && <p className="voice-saved">Saved speaking voice: <strong>{catalog.selection.label}</strong></p>}
      {catalog.notice && <p className="notice">{catalog.notice}</p>}
      {!catalog.options.length && <p className="notice">Reviewed voice choices are not available yet. Platform support will connect the voice catalogue and saved samples for this influencer. You can continue setting up topics.</p>}
      {catalog.options.length > 0 && catalog.options.length < 3 && <p className="notice">{catalog.options.length === 1 ? "One reviewed voice is" : "Two reviewed voices are"} available for this language. More choices will appear when platform support has reviewed them.</p>}
      {!!catalog.options.length && <fieldset className="plain-fieldset" disabled={!ready || busy}><legend className="sr-only">Choose a speaking voice</legend><div className="voice-choice-grid">{catalog.options.map(option => <article key={option.voice_key} className={`voice-choice-card surface ${picked === option.voice_key ? "selected" : ""}`}>
        <label className="voice-choice-name"><input type="radio" name={`voice-choice-${influencerId}`} checked={picked === option.voice_key} onChange={() => { if (exact() && !busy && inFlight.current !== scope) { setPicked(option.voice_key); setMessage(""); setError(""); } }} /><strong>{option.label}</strong></label>
        {option.recommended && <span className="pill success">Recommended for your character</span>}
        <p className="voice-choice-language">{languageName(option.language)} · {option.accent ?? "Accent not specified in catalogue"}</p><p>{option.description}</p>
        {option.reasons.length > 0 && <ul className="voice-choice-reasons">{option.reasons.slice(0, 3).map(reason => <li key={reason}>{reason}</li>)}</ul>}
        <button type="button" className="button secondary" disabled={!option.preview_available || busy || !ready} onClick={() => void listen(option)}>{option.preview_available ? `Listen to ${option.label}` : "Sample not available yet"}</button>
        {preview?.identity === identity && preview.voiceKey === option.voice_key && <audio controls autoPlay preload="none" src={preview.url} aria-label={`${option.label} saved voice sample`} onError={() => { if (active.current !== scope || identityRef.current !== identity || previewRef.current?.url !== preview.url) return; clearAudio(); setError("This voice sample could not be played. Refresh the choices and try again."); }} />}
        {option.quality_notes.length > 0 && <details><summary>What to listen for</summary>{option.quality_notes.map(note => <p key={note}>{note}</p>)}</details>}
      </article>)}</div></fieldset>}
      {!catalog.visual_config_version_id && <p className="notice">You can compare voices now. Save the current character reference before saving its speaking voice.</p>}
      {!canSave && !!catalog.options.length && <p className="notice">An operator or administrator can save a speaking voice for this character. You can listen and compare the samples.</p>}
      {selected && <div className="voice-choice-save"><p>{picked === catalog.selection?.voice_key ? `${selected.label} is saved for the current character.` : `${selected.label} is selected. Save it to use this voice for future video requests.`}</p>{(!onContinue || canSelect) && <button type="button" className="button primary" disabled={!ready || busy || !canSelect || (onContinue ? continued.current === scope : picked === catalog.selection?.voice_key)} onClick={() => void save(!!onContinue)}>{busy ? "Working…" : onContinue ? picked === catalog.selection?.voice_key ? "Continue to topics" : "Save voice & continue" : catalog.selection ? "Save voice change" : "Save speaking voice"}</button>}</div>}
      {onContinue && !canSelect && <div className="voice-choice-save"><p>You can explore topics without saving a voice. This does not complete voice setup or make video generation ready.</p><button type="button" className="button secondary" disabled={!ready || busy || continued.current === scope} onClick={() => void exploreTopics()}>Explore topics only</button></div>}
    </>}
    <p className="small muted">Samples are saved previews. Choosing or saving a voice does not generate speech, spend on video or approve media. Review the actual narration and finished video before approving them. A voice change requires a new video request and fresh review.</p>
  </section>;
}
