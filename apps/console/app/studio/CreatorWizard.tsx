"use client";
import { useEffect, useRef, useState } from "react";
import Icon, { categoryIcon } from "./Icons";
import Modal from "./Modal";
import { request, type Category, type Influencer, type Session } from "./types";

export type CharacterPresentation = "MASCULINE" | "FEMININE" | "NEUTRAL";
const presentations = ["MASCULINE", "FEMININE", "NEUTRAL"] as const;
export type CreatorFields = { name: string; category_id: string; target_country: string; character_direction: string; character_presentation?: CharacterPresentation | ""; language: string; tone: string; audience: string; objective: string };
// ISO 3166-1 country codes. Content language and source coverage are separate choices.
export const targetCountries = "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split(" ");
const countryNames = new Intl.DisplayNames(["en"], { type: "region" });
export function targetCountryLabel(code: string) { return targetCountries.includes(code) ? countryNames.of(code) ?? code : "Choose a country"; }
const countryOptions = targetCountries.map(code => ({ code, name: targetCountryLabel(code) })).sort((a, b) => a.name.localeCompare(b.name, "en"));
export type OnboardingSuggestion = { id: string; label: string; name: string; character_presentation?: CharacterPresentation; audience: string[]; objective: string };
export type OnboardingCharacterDirection = { id: "everyday" | "studio" | "editorial"; label: string; description: string; character_direction: string; character_presentation?: CharacterPresentation | null; language: "en" | "es"; target_country: string | null };
type OnboardingDrafts = { schema_version: 1; execution_mode: "MOCK"; mode: "MOCK"; notice: string; suggestions: OnboardingSuggestion[]; character_directions?: OnboardingCharacterDirection[] | null };
export function checkedOnboardingDrafts(value: unknown, context?: { target_country: string; language: string }): OnboardingDrafts {
  const object = (item: unknown): item is Record<string, unknown> => !!item && typeof item === "object" && !Array.isArray(item);
  const plain = (item: unknown, min: number, max: number): item is string => typeof item === "string" && item === item.trim() && Array.from(item).length >= min && Array.from(item).length <= max && !/[\u0000-\u001f\u007f]/.test(item);
  if (!object(value) || value.schema_version !== 1 || value.execution_mode !== "MOCK" || value.mode !== "MOCK" || "provider" in value || "cost" in value || !plain(value.notice, 1, 500) || !Array.isArray(value.suggestions) || value.suggestions.length !== 3) throw new Error("The draft suggestions could not be validated. Your entries are unchanged.");
  const ids = new Set<string>();
  for (const item of value.suggestions) {
    if (!object(item) || typeof item.id !== "string" || !["practical", "explainer", "community"].includes(item.id) || ids.has(item.id) || !plain(item.label, 1, 100) || !plain(item.name, 1, 100) || !plain(item.objective, 10, 500) || !Array.isArray(item.audience) || item.audience.length < 1 || item.audience.length > 8 || item.audience.some(group => !plain(group, 1, 100) || group.includes(",")) || new Set(item.audience).size !== item.audience.length) throw new Error("The draft suggestions could not be validated. Your entries are unchanged.");
    if (item.character_presentation !== undefined && !presentations.includes(item.character_presentation as CharacterPresentation)) throw new Error("The identity suggestion could not be validated. Your entries are unchanged.");
    ids.add(item.id);
  }
  if (value.character_directions !== undefined && value.character_directions !== null) {
    if (!Array.isArray(value.character_directions) || value.character_directions.length !== 3) throw new Error("The character suggestions could not be validated. Your entries are unchanged.");
    const directions = new Set<string>(); const contexts = new Set<string>();
    for (const item of value.character_directions) {
      if (!object(item) || typeof item.id !== "string" || !["everyday", "studio", "editorial"].includes(item.id) || directions.has(item.id) || !plain(item.label, 1, 100) || !plain(item.description, 1, 300) || !plain(item.character_direction, 1, 500) || !["en", "es"].includes(String(item.language)) || !(item.target_country === null || typeof item.target_country === "string" && targetCountries.includes(item.target_country)) || context && (item.target_country !== context.target_country || item.language !== context.language)) throw new Error("The character suggestions could not be validated. Your entries are unchanged.");
      if (item.character_presentation !== undefined && item.character_presentation !== null && !presentations.includes(item.character_presentation as CharacterPresentation)) throw new Error("The character presentation could not be validated. Your entries are unchanged.");
      directions.add(item.id); contexts.add(JSON.stringify([item.target_country, item.language]));
    }
    if (contexts.size !== 1) throw new Error("The character suggestions could not be validated. Your entries are unchanged.");
  }
  return value as OnboardingDrafts;
}
export function creatorPayload(fields: CreatorFields) {
  return { name: fields.name.trim(), category_id: fields.category_id, target_country: fields.target_country, ...(fields.character_direction.trim() ? { character_direction: fields.character_direction.trim() } : {}), ...(fields.character_presentation ? { character_presentation: fields.character_presentation } : {}), language: fields.language, tone: fields.tone,
    audience: fields.audience.split(",").map(value => value.trim()).filter(Boolean), objective: fields.objective.trim() };
}
export function creatorFieldError(fields: CreatorFields, step: number) {
  const value = creatorPayload(fields);
  const length = (text: string) => Array.from(text).length;
  const control = (text: string) => /[\u0000-\u001f\u007f]/.test(text);
  if (step === 1) {
    if (fields.character_presentation && !presentations.includes(fields.character_presentation)) return "Choose a supported character presentation.";
    if (length(fields.character_direction) > 500 || control(fields.character_direction)) return "Keep character direction to 500 characters on one line.";
    if (!value.name || length(value.name) > 100 || control(value.name)) return "Use a creator name of 1–100 characters on one line.";
    if (!value.audience.length || value.audience.length > 8) return "Add 1–8 audience groups, separated by commas.";
    if (value.audience.some(group => length(group) > 100 || control(group))) return "Keep each audience group to 100 characters on one line.";
    if (new Set(value.audience).size !== value.audience.length) return "Use each audience group only once.";
  }
  if (step === 2 && (length(value.objective) < 10 || length(value.objective) > 500 || control(value.objective))) return "Write a mission of 10–500 characters on one line, without line breaks.";
  return "";
}
type CreatorBilling = { schema_version: 1; status: "UNENROLLED" | "ENROLLED" | "OWNER_EXEMPT"; environment: "sandbox" | "live"; checkout_ready: boolean };
export function checkedCreatorBilling(value: unknown): CreatorBilling {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("The workspace plan could not be validated.");
  const data = value as Record<string, unknown>;
  if (data.schema_version !== 1 || !["UNENROLLED", "ENROLLED", "OWNER_EXEMPT"].includes(String(data.status)) || !["sandbox", "live"].includes(String(data.environment)) || typeof data.checkout_ready !== "boolean") throw new Error("The workspace plan could not be validated.");
  return data as CreatorBilling;
}
export default function CreatorWizard({ session, categories, initialCategory = "", mockMode = true, onClose, onCreated }: { session: Session; categories: Category[]; initialCategory?: string; mockMode?: boolean; onClose: () => void; onCreated: (creator: Influencer) => Promise<void> }) {
  const availableInitial = categories.some(category => category.id === initialCategory) ? initialCategory : "";
  const emptyFields = (): CreatorFields => ({ name: "", category_id: availableInitial, target_country: "", character_direction: "", character_presentation: "", language: "en", tone: "CLEAR", audience: "", objective: "" });
  const [stage, setStage] = useState<"category" | "preview">(availableInitial ? "preview" : "category");
  const [fields, setFields] = useState<CreatorFields>(emptyFields);
  const [customizing, setCustomizing] = useState(!mockMode);
  const currentCustomizing = useRef(customizing); currentCustomizing.current = customizing;
  const [busy, setBusy] = useState(false); const [error, setError] = useState("");
  const [drafting, setDrafting] = useState(false); const [draftError, setDraftError] = useState("");
  const [drafts, setDrafts] = useState<{ context: string; controller: AbortController; data: OnboardingDrafts } | null>(null);
  const [draftNotice, setDraftNotice] = useState("");
  const [billing, setBilling] = useState<CreatorBilling | null>(null); const [billingError, setBillingError] = useState("");
  const draftRequest = useRef<AbortController | null>(null); const draftPending = useRef(false);
  const lock = useRef(false); const abort = useRef<AbortController | null>(null); const keys = useRef(new Map<string, string>());
  const characterChoice = useRef<OnboardingCharacterDirection["id"]>("everyday");
  const automatic = useRef(new Set<string>()); const edited = useRef(new Set<keyof CreatorFields>());
  const epochRef = useRef(0); const [epoch, setEpoch] = useState(0);
  const scope = JSON.stringify([session.tenant, session.token, initialCategory, mockMode, categories.map(category => category.id)]);
  const currentScope = useRef(scope); currentScope.current = scope;
  const contextFor = (next: CreatorFields) => JSON.stringify({ scope, epoch, stage, fields: next });
  const draftContext = contextFor(fields);
  const currentDraftContext = useRef(draftContext); currentDraftContext.current = draftContext;
  useEffect(() => {
    const controller = new AbortController(); abort.current = controller; lock.current = false; keys.current.clear(); automatic.current.clear(); edited.current.clear(); characterChoice.current = "everyday";
    epochRef.current += 1; setEpoch(epochRef.current);
    setStage(availableInitial ? "preview" : "category"); setFields(emptyFields()); setCustomizing(!mockMode); setBusy(false); setError("");
    draftRequest.current?.abort(); draftRequest.current = null; draftPending.current = false; setDrafting(false); setDrafts(null); setDraftError(""); setDraftNotice("");
    setBilling(null); setBillingError("");
    void request<unknown>(session, "billing/summary", "GET", undefined, controller.signal).then(value => { if (abort.current === controller && !controller.signal.aborted) setBilling(checkedCreatorBilling(value)); }).catch(cause => { if (abort.current === controller && !controller.signal.aborted) setBillingError(cause instanceof Error ? cause.message : "The workspace plan is unavailable."); });
    return () => { controller.abort(); draftRequest.current?.abort(); };
  }, [scope]);
  const category = categories.find(row => row.id === fields.category_id);
  const current = () => currentScope.current === scope && epoch === epochRef.current && currentDraftContext.current === draftContext && !!abort.current && !abort.current.signal.aborted;
  function clearDrafts() { draftRequest.current?.abort(); draftRequest.current = null; draftPending.current = false; setDrafts(null); setDrafting(false); setDraftError(""); setDraftNotice(""); }
  function edit(change: Partial<CreatorFields>) {
    if (lock.current || !current()) return;
    Object.keys(change).forEach(key => edited.current.add(key as keyof CreatorFields));
    if (change.character_presentation === "") edited.current.delete("character_presentation");
    const appearanceContextChanged = change.target_country !== undefined && change.target_country !== fields.target_country || change.language !== undefined && change.language !== fields.language;
    const presentationChanged = change.character_presentation !== undefined && change.character_presentation !== fields.character_presentation;
    if (appearanceContextChanged || presentationChanged) automatic.current.delete(fields.category_id);
    clearDrafts(); setFields(old => ({ ...old, ...change, ...((appearanceContextChanged || presentationChanged) && !edited.current.has("name") ? { name: "" } : {}), ...(appearanceContextChanged && !edited.current.has("character_presentation") ? { character_presentation: "" } : {}), ...(appearanceContextChanged && !edited.current.has("character_direction") ? { character_direction: "" } : {}) })); setError("");
  }
  function chooseCategory(id: string) {
    if (lock.current || !current() || !categories.some(row => row.id === id)) return;
    clearDrafts(); setError("");
    if (fields.category_id !== id) {
      automatic.current.delete(id);
      setFields(old => ({ ...old, category_id: id, name: edited.current.has("name") ? old.name : "", audience: edited.current.has("audience") ? old.audience : "", objective: edited.current.has("objective") ? old.objective : "" }));
    }
    setStage("preview");
  }
  function changeCategory() { if (!lock.current && current()) { if (draftPending.current) automatic.current.delete(fields.category_id); clearDrafts(); setStage("category"); setError(""); } }
  const validationError = !category ? "Choose a content category." : !targetCountries.includes(fields.target_country) ? "Choose the country this influencer should reach." : creatorFieldError(fields, 1) || creatorFieldError(fields, 2);
  const valid = !validationError;
  async function suggest(applyDefault: boolean) {
    const lifetime = abort.current;
    if (!mockMode || stage !== "preview" || !category || lock.current || draftPending.current || !current() || !lifetime) return;
    if (!targetCountries.includes(fields.target_country)) { setDraftError("Choose the target country first."); return; }
    const payload = creatorPayload(fields);
    const problem = creatorFieldError({ ...fields, name: payload.name || "New creator", audience: payload.audience.length ? fields.audience : "New audience" }, 1);
    if (problem) { setDraftError(problem); setCustomizing(true); return; }
    clearDrafts(); const controller = new AbortController(); draftRequest.current = controller; draftPending.current = true; setDrafting(true);
    const sameRequest = () => !lifetime.signal.aborted && !controller.signal.aborted && abort.current === lifetime && draftRequest.current === controller && currentScope.current === scope && epoch === epochRef.current;
    const active = () => sameRequest() && currentDraftContext.current === draftContext;
    try {
      const response = await request<unknown>(session, "studio/onboarding-drafts", "POST", { category_id: fields.category_id, target_country: fields.target_country, language: fields.language, tone: fields.tone, ...(edited.current.has("character_presentation") && payload.character_presentation ? { character_presentation: payload.character_presentation } : {}), ...(edited.current.has("name") && payload.name ? { name: payload.name } : {}), audience: payload.audience }, controller.signal);
      if (!active()) return;
      const data = checkedOnboardingDrafts(response, { target_country: fields.target_country, language: fields.language });
      const character = data.character_directions?.find(item => item.id === characterChoice.current);
      const selected = data.suggestions.find(item => item.id === "practical")!;
      const next = applyDefault ? { ...fields, name: edited.current.has("name") ? fields.name : selected.name, character_presentation: edited.current.has("character_presentation") ? fields.character_presentation : selected.character_presentation ?? "", audience: edited.current.has("audience") ? fields.audience : selected.audience.join(", "), objective: edited.current.has("objective") ? fields.objective : selected.objective, character_direction: edited.current.has("character_direction") ? fields.character_direction : character?.character_direction ?? fields.character_direction } : fields;
      setFields(next); setDrafts({ context: contextFor(next), controller, data });
      setDraftNotice(applyDefault ? "Your suggested profile is ready. Create it as it is, or change anything under Customize." : "Choose a different direction below to replace the preview. Your current details are unchanged.");
    } catch (cause) { if (active()) { setDraftError(cause instanceof Error ? cause.message : "Could not prepare a preview. Try again or customize the details."); draftRequest.current = null; setCustomizing(true); } }
    finally { if (sameRequest() || draftRequest.current === null && !lifetime.signal.aborted && currentScope.current === scope && epoch === epochRef.current) { draftPending.current = false; setDrafting(false); } }
  }
  useEffect(() => {
    if (epoch !== epochRef.current || stage !== "preview" || !mockMode || !category || !targetCountries.includes(fields.target_country) || automatic.current.has(category.id)) return;
    automatic.current.add(category.id); void suggest(true);
  }, [scope, epoch, stage, category?.id, fields.target_country, fields.language, fields.character_presentation]);
  function useDraft(item: OnboardingSuggestion) {
    if (!drafts || !current() || drafts.context !== draftContext || drafts.controller !== draftRequest.current || drafts.controller.signal.aborted || lock.current || !drafts.data.suggestions.includes(item)) return;
    const next = { ...fields, name: edited.current.has("name") ? fields.name : item.name, character_presentation: edited.current.has("character_presentation") ? fields.character_presentation : item.character_presentation ?? "", audience: item.audience.join(", "), objective: item.objective };
    setFields(next); setDrafts({ ...drafts, context: contextFor(next) }); setError(""); setDraftNotice("Preview updated. Review these exact details before creating.");
  }
  function useCharacter(item: OnboardingCharacterDirection) {
    if (!drafts || !current() || drafts.context !== draftContext || drafts.controller !== draftRequest.current || drafts.controller.signal.aborted || lock.current || !drafts.data.character_directions?.includes(item)) return;
    characterChoice.current = item.id; edited.current.delete("character_direction");
    const next = { ...fields, character_direction: item.character_direction };
    setFields(next); setDrafts({ ...drafts, context: contextFor(next) }); setError(""); setDraftNotice("Character direction selected. This brief is saved when you create; no face has been generated.");
  }
  async function submit() {
    const controller = abort.current;
    const sameLifetime = () => currentScope.current === scope && epoch === epochRef.current && abort.current === controller && !!controller && !controller.signal.aborted;
    const active = () => sameLifetime() && currentDraftContext.current === draftContext;
    if (stage !== "preview" || lock.current || drafting || !active()) return;
    if (!valid) { setError(validationError); setCustomizing(true); return; }
    clearDrafts(); lock.current = true; setBusy(true); setError("");
    const payload = creatorPayload(fields); const signature = JSON.stringify(payload);
    if (!keys.current.has(signature)) keys.current.set(signature, crypto.randomUUID());
    try {
      const saved = await request<Influencer>(session, "studio/influencers", "POST", { ...payload, idempotency_key: keys.current.get(signature) }, controller?.signal);
      if (active()) await onCreated(saved);
    } catch (cause) { if (active()) setError(cause instanceof Error ? cause.message : "Could not confirm creation. Retry this same request to recover it."); }
    finally { if (sameLifetime()) { lock.current = false; setBusy(false); } }
  }
  const showTargetFields = stage === "category" || !targetCountries.includes(fields.target_country);
  const targetFields = <div className="form-two wizard-targets"><label>Target country<select required aria-describedby="target-country-help" disabled={busy} value={fields.target_country} onChange={event => edit({ target_country: event.target.value })}><option value="">Choose a country</option>{countryOptions.map(country => <option key={country.code} value={country.code}>{country.name}</option>)}</select><small id="target-country-help" className="muted">The country sets their audience. Their speaking language can be different.</small></label><label>Content language<select disabled={busy} value={fields.language} onChange={event => edit({ language: event.target.value })}><option value="en">English</option><option value="es">Spanish</option></select><small className="muted">Choose their speaking voice after saving.</small></label></div>;
  return <Modal title="Create new" onClose={onClose} wide><div className="wizard-main">
    <div className="step-label">{stage === "category" ? "1 · CHOOSE A CATEGORY" : "2 · REVIEW AND CREATE"}</div>
    <h2>{stage === "category" ? "What will your influencer talk about?" : "Your influencer, ready to save."}</h2>
    <p className="muted">{stage === "category" ? "Choose a category, country and language. We’ll suggest the rest." : "Keep the suggested name and purpose, or customize them. Next, choose their look and voice, then create your first story."}</p>
    {showTargetFields && targetFields}
    {error && <p className="notice error" role="alert">{error}</p>}
    {stage === "category" ? <div className="category-grid">{categories.map(row => <button type="button" key={row.id} className={`category-option category-${row.id} ${fields.category_id === row.id ? "selected" : ""}`} aria-pressed={fields.category_id === row.id} onClick={() => chooseCategory(row.id)}><span className="category-symbol"><Icon name={categoryIcon[row.id]}/></span><strong>{row.name}</strong><small>{row.description}</small><span className="category-arrow"><Icon name="arrow" size={15}/></span></button>)}</div> : <form onSubmit={event => { event.preventDefault(); void submit(); }}><fieldset disabled={busy} className="plain-fieldset">
      <p className="small muted">{mockMode ? "Template preview · No AI calls or charges. Nothing is saved until you create the influencer." : "Live AI drafting is not configured for onboarding. Customize the details to create your influencer."}</p>
      {drafting && <p role="status">Preparing a complete direction for {category?.name}…</p>}
      {draftError && <p role="alert" className="notice error">{draftError}</p>}
      {draftNotice && <p role="status" className="small">{draftNotice}</p>}
      <section className={`onboarding-draft category-${fields.category_id}`} aria-label="Influencer preview">
        <span className="pill neutral">{category?.name}</span><span className="pill neutral">{targetCountryLabel(fields.target_country)}</span><h3>{fields.name.trim() || "Your influencer’s name"}</h3>
        <p><strong>Audience</strong><br/>{creatorPayload(fields).audience.join(" · ") || "Choose who this creator will help."}</p>
        <p><strong>Editorial mission</strong><br/>{fields.objective.trim() || "Give every story a clear purpose."}</p>
        <p><strong>Presentation</strong><br/>{fields.character_presentation ? fields.character_presentation.toLowerCase() : "Not selected — no gender inferred from their name"}</p>
        <p><strong>Character direction</strong><br/>{drafts?.data.character_directions?.find(item => item.character_direction === fields.character_direction)?.description ?? (fields.character_direction.trim() || "Let AI propose an original character with a neutral appearance.")}</p>
        <p className="small muted">{fields.language === "es" ? "Spanish" : "English"} · {fields.tone.toLowerCase()} tone · Disclosed AI creator</p>
      </section>
      <div className="wizard-actions creator-save-actions"><button type="button" className="button secondary" onClick={changeCategory}>Change category</button><span/><button className="button primary" disabled={!valid || busy || drafting}>{busy ? "Creating…" : "Create influencer"}<Icon name="spark" size={17}/></button></div>
      <details className="evidence-details" open={customizing} onToggle={event => { if (lock.current || !current()) { event.currentTarget.open = currentCustomizing.current; return; } setCustomizing(event.currentTarget.open); }}><summary>Customize · optional</summary><div className="form-stack">
        {!showTargetFields && targetFields}
        <label>Creator name<input required minLength={1} maxLength={100} placeholder="Give your influencer a name" value={fields.name} onChange={event => edit({ name: event.target.value })}/></label>
        <label>Character presentation<select value={fields.character_presentation ?? ""} onChange={event => edit({ character_presentation: event.target.value as CharacterPresentation | "" })}><option value="">Let the suggested profile decide</option><option value="MASCULINE">Masculine</option><option value="FEMININE">Feminine</option><option value="NEUTRAL">Neutral</option></select><small>Used to keep appearance and voice choices consistent. A name or country never determines gender or ethnicity.</small></label>
        <label>Who is their content for?<input required maxLength={815} placeholder="e.g. Independent cafés, first-time founders" value={fields.audience} onChange={event => edit({ audience: event.target.value })}/><small>Separate audience groups with commas.</small></label>
        <label>Character direction · optional<textarea maxLength={500} rows={3} placeholder="Describe age, style or an ethnic background if you want. Country does not determine appearance." value={fields.character_direction} onChange={event => edit({ character_direction: event.target.value })}/><small>Leave this empty to let AI propose a neutral original character. Your choices are saved with the influencer; generated angles need separate setup and review.</small></label>
        <div className="form-two"><label>Editorial tone<select value={fields.tone} onChange={event => edit({ tone: event.target.value })}><option value="CLEAR">Clear & knowledgeable</option><option value="WARM">Warm & approachable</option><option value="BOLD">Bold & direct</option></select></label></div>
        <label>Editorial mission<textarea required minLength={10} maxLength={500} rows={4} placeholder="Help people make practical decisions using source evidence." value={fields.objective} onChange={event => edit({ objective: event.target.value })}/></label>
        {drafts && drafts.context === draftContext && !!drafts.data.character_directions?.length && <section aria-label="Suggested character directions"><h3>Alternative appearance directions</h3><p className="small muted">Optional template briefs, not generated portraits. Appearance and ethnicity are your choice.</p><div className="onboarding-drafts">{drafts.data.character_directions.map(item => <article className="onboarding-draft" key={item.id}><span className="pill neutral">{fields.character_direction === item.character_direction ? "Selected" : "Character brief"}</span><h4>{item.label}</h4><p>{item.description}</p><button type="button" className="button secondary" aria-pressed={fields.character_direction === item.character_direction} onClick={() => useCharacter(item)}>Use {item.label}</button></article>)}</div></section>}
        {validationError && !drafting && <p className="small muted" role="status">{validationError}</p>}
        {mockMode && <button type="button" className="button secondary" disabled={busy || drafting} onClick={() => void suggest(false)}><Icon name="spark" size={15}/>{drafting ? "Preparing suggestions…" : "Suggest other directions"}</button>}
        {drafts && drafts.context === draftContext && <div className="onboarding-drafts"><p className="small muted">{drafts.data.notice}</p>{drafts.data.suggestions.map(item => <article className="onboarding-draft" key={item.id}><span className="pill neutral">{item.label}</span><h3>{item.name}</h3><p>{item.audience.join(" · ")}</p><p>{item.objective}</p><button type="button" className="text-button" onClick={() => useDraft(item)}>Use this direction<Icon name="arrow" size={15}/></button></article>)}</div>}
      </div></details>
      {draftError && mockMode && <button type="button" className="text-button" disabled={drafting || busy} onClick={() => void suggest(true)}>Try preview again<Icon name="arrow" size={15}/></button>}
      <p className="small muted" role="status">{billing ? billing.status === "UNENROLLED" ? "We’ll check your available influencer allowance when you create." : billing.status === "OWNER_EXEMPT" ? "No workspace subscription fee for your account. Media generation has its own budget." : "An available influencer allowance is required. You can review your plan in Plan & usage." : billingError ? "Your plan could not be loaded. Creation will still check your allowance." : "Checking your influencer allowance…"}{billing?.environment === "sandbox" && " Billing is in sandbox mode."}</p>
      <p className="muted small">No payment starts when you save this profile. Portraits, audio and videos are created separately. You review finished content before posting.</p>
    </fieldset></form>}
  </div></Modal>;
}
