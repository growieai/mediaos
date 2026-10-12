"use client";
import { useEffect, useRef, useState } from "react";
import Icon, { categoryIcon } from "./Icons";
import Modal from "./Modal";
import Avatar from "./Avatar";
import CreatorWizard from "./CreatorWizard";
import InfluencerSetup from "./InfluencerSetup";
import type { InfluencerSetupStage } from "./InfluencerSetup";
import CreatorHome from "./CreatorHome";
import PostInsights from "./PostInsights";
import SourceComposer from "./SourceComposer";
import ContentDetail from "./ContentDetail";
import Channels from "./Channels";
import Discovery from "./Discovery";
import AgentWorkspace, { type CreationIntent } from "./AgentWorkspace";
import AgentTeam from "./AgentTeam";
import Billing from "./Billing";
import PlatformProfiles from "./PlatformProfiles";
import TestingGuide, { type TestingGuideAction } from "./TestingGuide";
import { accountRequest, accountSession, SignInRequired, currentConnections, label, request, stateTone, workflowOutputFormat, type AccountIdentity, type Accounts, type Category, type Identity, type Influencer, type Overview, type Session, type StudioData, type Workflow } from "./types";

const navigation = [{ name: "Overview", label: "Home", icon: "grid" }, { name: "Influencers", label: "Influencers", icon: "people" }, { name: "Content studio", label: "Content", icon: "layers" }, { name: "Insights", label: "Analytics", icon: "chart" }];
const settingsNavigation = [{ name: "Channels", label: "Social accounts", icon: "link" }, { name: "Plan & usage", label: "Plan & usage", icon: "business" }, { name: "AI team", label: "AI team details", icon: "spark" }];
const starterCategories: Category[] = [
  { id: "business", name: "Business & money", description: "Ideas that move businesses forward.", accent: "forest" },
  { id: "beauty", name: "Beauty & style", description: "A fresh perspective on everyday rituals.", accent: "rose" },
  { id: "food", name: "Food & hospitality", description: "Stories with a little more flavour.", accent: "coral" },
  { id: "fitness", name: "Fitness & wellbeing", description: "Good habits. A stronger community.", accent: "lime" },
  { id: "technology", name: "Technology", description: "Make the new and complex feel clear.", accent: "blue" },
  { id: "travel", name: "Travel & places", description: "New places, through your own lens.", accent: "teal" },
  { id: "education", name: "Education", description: "Useful knowledge, made shareable.", accent: "yellow" },
  { id: "lifestyle", name: "Lifestyle", description: "Find the extraordinary in the everyday.", accent: "purple" },
];

export async function loadStudio(session: Session, signal: AbortSignal): Promise<StudioData> {
  const [identity, overview, catalog, categories, accounts, dependencies] = await Promise.all([
    request<Identity>(session, "context", "GET", undefined, signal),
    request<Overview>(session, "studio/overview", "GET", undefined, signal),
    request<{ influencers: Influencer[]; creation_enabled: boolean }>(session, "studio/influencers", "GET", undefined, signal),
    request<{ categories: Category[] }>(session, "studio/categories", "GET", undefined, signal),
    request<Accounts>(session, "social/connections", "GET", undefined, signal),
    request<Record<string, boolean>>(session, "social/dependencies", "GET", undefined, signal),
  ]);
  if (identity.tenant_id.toLowerCase() !== session.tenant.toLowerCase() || overview.tenant_id.toLowerCase() !== session.tenant.toLowerCase()) throw new Error("Workspace identity did not match this access. Reopen the correct workspace.");
  overview.workflows.forEach(workflowOutputFormat);
  return { identity, overview, influencers: catalog.influencers, creationEnabled: catalog.creation_enabled, categories: categories.categories, accounts, dependencies };
}

function WorkspaceLogin({ onClose, onConnected, setupToken = null }: { onClose: () => void; onConnected: (session: Session, data: StudioData) => void; setupToken?: string | null }) {
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [confirmation, setConfirmation] = useState("");
  const [tenant, setTenant] = useState(""); const [token, setToken] = useState(""); const [advanced, setAdvanced] = useState(false);
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false); const [resetHelp, setResetHelp] = useState(false); const [accountReady, setAccountReady] = useState(false);
  const abort = useRef<AbortController | null>(null); const lock = useRef(false); const authenticatedSession = useRef<Session | null>(null);
  useEffect(() => { const controller = new AbortController(); abort.current = controller; return () => controller.abort(); }, []);
  async function connect() {
    const controller = abort.current; if (lock.current || !controller || controller.signal.aborted) return;
    setError("");
    if (!authenticatedSession.current && setupToken && (Array.from(password).length < 15 || new TextEncoder().encode(password).length > 72 || password.includes("\0"))) { setError("Choose at least 15 characters, no more than 72 UTF-8 bytes, and no null characters. A memorable passphrase works well."); return; }
    if (!authenticatedSession.current && setupToken && password !== confirmation) { setError("The passwords do not match."); return; }
    lock.current = true; setBusy(true);
    try {
      let next: Session;
      if (authenticatedSession.current) next = authenticatedSession.current;
      else if (advanced && !setupToken) next = { tenant: tenant.trim(), token: token.trim() };
      else {
        const identity = await accountRequest(setupToken ? "setup" : "login", setupToken ? { token: setupToken, password } : { email: email.trim(), password }, controller.signal);
        if (!identity || controller.signal.aborted) return;
        next = accountSession(identity); authenticatedSession.current = next; setAccountReady(true); setPassword(""); setConfirmation("");
      }
      const data = await loadStudio(next, controller.signal); if (!controller.signal.aborted) onConnected(next, data);
    }
    catch (cause) { if (!controller.signal.aborted) { setPassword(""); setConfirmation(""); setError(authenticatedSession.current ? "You are signed in, but the workspace could not load. Try opening it again." : cause instanceof Error ? cause.message : "Could not open this workspace."); } }
    finally { lock.current = false; if (!controller.signal.aborted) setBusy(false); }
  }
  return <Modal title={setupToken ? "Create your password" : "Sign in"} onClose={onClose}>
    <div className="login-intro"><span className="login-symbol"><Icon name="layers" size={30}/></span><span className="eyebrow">YOUR CREATOR WORKSPACE</span><h2>{setupToken ? "Make yourself at home." : "Welcome back."}</h2><p className="muted">{setupToken ? "Create a password to activate your invited account." : "Sign in to create, review and share your next story."}</p></div>
    <form onSubmit={event => { event.preventDefault(); void connect(); }}><fieldset className="plain-fieldset form-stack" disabled={busy}>
      {accountReady ? <p className="notice" role="status">Your account is signed in. Your password has been cleared from this form.</p> : advanced && !setupToken ? <><label>Workspace ID<input autoFocus required autoComplete="off" spellCheck={false} value={tenant} onChange={event => setTenant(event.target.value)} placeholder="Workspace UUID"/></label><label>Access key<input required type="password" autoComplete="off" value={token} onChange={event => setToken(event.target.value)} placeholder="Personal workspace access key"/></label></> : <>
        {!setupToken && <label>Email address<input autoFocus required type="email" autoComplete="username" maxLength={254} value={email} onChange={event => { setEmail(event.target.value); setError(""); }} placeholder="you@company.com"/></label>}
        <label>{setupToken ? "Create password" : "Password"}<input autoFocus={!!setupToken} required type="password" autoComplete={setupToken ? "new-password" : "current-password"} maxLength={128} value={password} onChange={event => { setPassword(event.target.value); setError(""); }} placeholder={setupToken ? "A memorable passphrase" : "Your password"}/></label>
        {setupToken && <><p className="small muted">Use a unique passphrase of at least 15 characters. Longer Unicode characters may reach the 72-byte limit sooner.</p><label>Confirm password<input required type="password" autoComplete="new-password" maxLength={128} value={confirmation} onChange={event => { setConfirmation(event.target.value); setError(""); }}/></label></>}
      </>}
      {error && <p className="notice error" role="alert">{error}</p>}<button className="button primary">{busy ? "Opening workspace…" : accountReady ? "Open workspace" : setupToken ? "Create password & sign in" : advanced ? "Open workspace" : "Sign in"}<Icon name="arrow" size={17}/></button>
    </fieldset></form>
    {!setupToken && !accountReady && <div className="login-options"><button type="button" className="text-button" disabled={busy} onClick={() => setResetHelp(value => !value)}>Forgot password?</button><button type="button" className="text-button login-advanced" disabled={busy} onClick={() => { setAdvanced(value => !value); setError(""); setPassword(""); setToken(""); }}>{advanced ? "Back to email sign-in" : "Advanced access"}</button></div>}
    {resetHelp && <p className="notice" role="status">Contact your workspace administrator for a new password setup link. This workspace does not send password reset emails yet.</p>}
    <p className="small muted login-footnote"><Icon name="shield" size={15}/>{advanced ? "Access keys stay in this tab’s memory." : "Your workspace access is protected by a secure session. Sign out when using a shared device."}</p>
  </Modal>;
}

export default function CreatorStudio({ protectedAccount }: { protectedAccount?: AccountIdentity } = {}) {
  const [page, setPage] = useState("Overview"); const [session, setSession] = useState<Session | null>(null); const [data, setData] = useState<StudioData | null>(null);
  const [testingGuide, setTestingGuide] = useState(false);
  const [activeCreatorId, setActiveCreatorId] = useState(""); const [setupStage, setSetupStage] = useState<InfluencerSetupStage | undefined>();
  const [selectedFormat, setSelectedFormat] = useState<"CAROUSEL" | "VIDEO">("CAROUSEL");
  const [selectedView, setSelectedView] = useState<"Content" | "Publish">("Content");
  const currentPage = useRef(page); currentPage.current = page;
  const openingPost = useRef<object | null>(null);
  const navigationGeneration = useRef(0);
  const [login, setLogin] = useState(false); const [setupToken, setSetupToken] = useState<string | null>(null); const [checkingSession, setCheckingSession] = useState(true); const [signingOut, setSigningOut] = useState(false); const [signOutError, setSignOutError] = useState(false); const [wizard, setWizard] = useState<string | null>(null); const [composer, setComposer] = useState<string | null>(null); const [agentCreator, setAgentCreator] = useState<string | null>(null); const [discovery, setDiscovery] = useState(false); const [selected, setSelected] = useState<Workflow | null>(null); const [creatorDetail, setCreatorDetail] = useState<Influencer | null>(null);
  const [query, setQuery] = useState(""); const [filter, setFilter] = useState("all"); const [message, setMessage] = useState(""); const [messageIsError, setMessageIsError] = useState(true); const [busy, setBusy] = useState(false); const [scopeId, setScopeId] = useState(0);
  const scope = useRef<{ session: Session; controller: AbortController } | null>(null); const intent = useRef<string | null>(null); const refreshing = useRef(false);
  const restoration = useRef<AbortController | null>(null); const loginGeneration = useRef(0); const logoutLock = useRef(false); const logoutAccount = useRef(false); const invitation = useRef<string | null>(null);
  const renderedScope = scope.current;
  useEffect(() => {
    const controller = new AbortController(); restoration.current = controller; const generation = loginGeneration.current;
    if (consumeSetupFragment() || invitation.current) return () => controller.abort();
    void restoreWorkspace(controller, generation);
    return () => { controller.abort(); restoration.current?.abort(); scope.current?.controller.abort(); };
  }, []);
  useEffect(() => {
    if (typeof window === "undefined") return;
    const consume = () => { consumeSetupFragment(); };
    window.addEventListener?.("hashchange", consume);
    return () => window.removeEventListener?.("hashchange", consume);
  }, []);
  useEffect(() => {
    if (!session?.expiresAt) return;
    const timer = setTimeout(() => { clearWorkspace(); if (protectedAccount) window.location.replace("/login"); else { setMessage("Your session expired. Sign in again to continue."); setLogin(true); } }, Math.max(0, Date.parse(session.expiresAt) - Date.now()));
    return () => clearTimeout(timer);
  }, [session]);
  useEffect(() => {
    if (!protectedAccount || !session) return;
    const controller = new AbortController(); let verifying = false;
    const expire = () => { clearWorkspace(); window.location.replace("/login"); };
    const unauthorized = (event: Event) => { if ((event as CustomEvent<{ tenant: string }>).detail?.tenant === session.tenant) expire(); };
    const verify = async () => {
      if (verifying || controller.signal.aborted) return; verifying = true;
      try {
        const identity = await accountRequest("session", undefined, controller.signal);
        if (!controller.signal.aborted && (!identity || identity.tenant_id !== session.tenant || identity.email !== session.email)) expire();
      } catch (cause) {
        if (!controller.signal.aborted) {
          if (cause instanceof SignInRequired) expire();
          else { clearWorkspace(); setMessage("Your workspace connection was interrupted. Reconnect to verify your session."); }
        }
      } finally { verifying = false; }
    };
    const focus = () => { void verify(); };
    const timer = setInterval(focus, 60000);
    window.addEventListener("focus", focus); window.addEventListener("mediaos:session-expired", unauthorized);
    return () => { controller.abort(); clearInterval(timer); window.removeEventListener("focus", focus); window.removeEventListener("mediaos:session-expired", unauthorized); };
  }, [protectedAccount, session]);
  useEffect(() => { if (typeof window !== "undefined") window.scrollTo?.(0, 0); }, [page]);
  const categories = data?.categories ?? starterCategories; const creators = data?.influencers ?? []; const runs = data?.overview.workflows ?? [];
  const effectiveCreatorId = creators.some(row => row.id === activeCreatorId) ? activeCreatorId : creators[0]?.id ?? "";
  const roles = data?.identity.memberships.flatMap(row => row.roles) ?? []; const operator = roles.includes("OPERATOR") || roles.includes("ADMIN");
  const replacementContext = useRef({ session, operator, creators, selected }); replacementContext.current = { session, operator, creators, selected };
  const guideContext = useRef({ session, operator, creators, runs, creationEnabled: data?.creationEnabled, testingGuide }); guideContext.current = { session, operator, creators, runs, creationEnabled: data?.creationEnabled, testingGuide };
  const journeyContext = useRef({ session, creators, runs, activeCreatorId: effectiveCreatorId, operator }); journeyContext.current = { session, creators, runs, activeCreatorId: effectiveCreatorId, operator };
  const connected = data ? currentConnections(data.accounts).length : null;
  async function restoreWorkspace(controller: AbortController, generation: number) {
    const current = () => !controller.signal.aborted && generation === loginGeneration.current && !logoutLock.current && !logoutAccount.current;
    const deadline = setTimeout(() => {
      if (!current()) return;
      setMessage("Your workspace took too long to respond. Retry to verify your session and reconnect."); setCheckingSession(false);
      if (restoration.current === controller) restoration.current = null;
      controller.abort();
    }, 30000);
    const clearDeadline = () => { clearTimeout(deadline); controller.signal.removeEventListener("abort", clearDeadline); };
    controller.signal.addEventListener("abort", clearDeadline, { once: true });
    try {
      const identity = await accountRequest("session", undefined, controller.signal);
      if (!current()) return;
      if (!identity || protectedAccount && (identity.tenant_id.toLowerCase() !== protectedAccount.tenant_id.toLowerCase() || identity.email !== protectedAccount.email)) throw new SignInRequired("Sign in to verify your workspace.");
      const next = accountSession(identity); const nextData = await loadStudio(next, controller.signal);
      if (current()) connect(next, nextData);
    } catch (cause) {
      if (current()) {
        if (protectedAccount && cause instanceof SignInRequired) { clearWorkspace(); window.location.replace("/login"); }
        else {
          if (!(cause instanceof SignInRequired)) setMessage("We could not load your workspace. Retry to verify your session and reconnect.");
          setCheckingSession(false); controller.abort();
        }
      }
    } finally {
      clearDeadline();
      if (current()) setCheckingSession(false);
      if (restoration.current === controller) restoration.current = null;
    }
  }
  async function retryWorkspace() {
    if (logoutLock.current || logoutAccount.current || restoration.current && !restoration.current.signal.aborted) return;
    clearWorkspace();
    const controller = new AbortController(); restoration.current = controller; setCheckingSession(true);
    await restoreWorkspace(controller, loginGeneration.current);
  }
  function consumeSetupFragment() {
    if (typeof window === "undefined" || !window.location.hash.startsWith("#setup=")) return false;
    if (logoutAccount.current) return true;
    const token = new URLSearchParams(window.location.hash.slice(1)).get("setup");
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    clearWorkspace();
    if (protectedAccount) { window.location.replace(token && /^[a-zA-Z0-9_-]{20,512}$/.test(token) ? `/login#setup=${encodeURIComponent(token)}` : "/login#setup=invalid"); return true; }
    if (token && /^[a-zA-Z0-9_-]{20,512}$/.test(token)) { invitation.current = token; setSetupToken(token); }
    else setMessage("This setup link is invalid. Ask your administrator for a fresh link.");
    setLogin(true); return true;
  }
  function openLogin() {
    if (logoutLock.current || logoutAccount.current) return;
    if (protectedAccount) { clearWorkspace(); window.location.replace("/login"); return; }
    loginGeneration.current += 1; restoration.current?.abort(); setCheckingSession(false); setLogin(true);
  }
  function connect(next: Session, nextData: StudioData) {
    navigationGeneration.current += 1; openingPost.current = null;
    if (logoutLock.current || logoutAccount.current) return;
    loginGeneration.current += 1; restoration.current?.abort(); setCheckingSession(false); setSetupToken(null); invitation.current = null;
    scope.current?.controller.abort(); scope.current = { session: next, controller: new AbortController() };
    refreshing.current = false; setBusy(false); setSelected(null); setSelectedView("Content"); setWizard(null); setComposer(null); setCreatorDetail(null); setDiscovery(false); setAgentCreator(null);
    setSession(next); setData(nextData); setScopeId(old => old + 1); setLogin(false); setMessage(""); setFilter("all"); setQuery("");
    setTestingGuide(false);
    setActiveCreatorId(nextData.influencers[0]?.id ?? ""); setSetupStage(undefined); setSelectedFormat("CAROUSEL");
    const nextIntent = intent.current; intent.current = null;
    if (nextIntent !== null && nextData.creationEnabled && nextData.identity.memberships.some(row => row.roles.some(role => ["ADMIN", "OPERATOR"].includes(role)))) setWizard(nextIntent);
  }
  function clearWorkspace() {
    navigationGeneration.current += 1; openingPost.current = null;
    loginGeneration.current += 1; restoration.current?.abort(); setCheckingSession(false); setSetupToken(null); invitation.current = null;
    scope.current?.controller.abort(); scope.current = null; refreshing.current = false; intent.current = null;
    setSession(null); setData(null); setLogin(false); setSelected(null); setSelectedView("Content"); setWizard(null); setComposer(null); setCreatorDetail(null); setDiscovery(false); setAgentCreator(null); setQuery(""); setFilter("all"); setMessage(""); setBusy(false); setScopeId(old => old + 1); setPage("Overview");
    setTestingGuide(false);
    setActiveCreatorId(""); setSetupStage(undefined); setSelectedFormat("CAROUSEL");
  }
  async function logout() {
    if (logoutLock.current) return;
    const cookieSession = !!protectedAccount || (session && !session.token) || logoutAccount.current; clearWorkspace();
    if (!cookieSession) return;
    logoutAccount.current = true; setSignOutError(false);
    logoutLock.current = true; setSigningOut(true);
    try { await accountRequest("logout", {}); if (protectedAccount) window.location.replace("/login"); else logoutAccount.current = false; }
    catch { setSignOutError(true); setMessage("Could not confirm server sign-out. Please reconnect and try signing out again before leaving a shared device."); }
    finally { logoutLock.current = false; setSigningOut(false); }
  }
  async function refresh() {
    const captured = renderedScope; if (!captured || scope.current !== captured || captured.controller.signal.aborted) return;
    const next = await loadStudio(captured.session, captured.controller.signal);
    if (scope.current === captured && !captured.controller.signal.aborted) setData(next);
  }
  async function refreshClick() {
    setMessageIsError(true);
    if (refreshing.current) return; const captured = scope.current; refreshing.current = true; setBusy(true); setMessage("");
    try { await refresh(); } catch (cause) { if (scope.current === captured) setMessage(cause instanceof Error ? cause.message : "Could not refresh the workspace."); }
    finally { if (scope.current === captured) { refreshing.current = false; setBusy(false); } }
  }
  function create(category = "") {
    if (session && (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted)) return;
    setMessageIsError(true);
    if (!session) { intent.current = category; openLogin(); return; }
    if (!operator || !replacementContext.current.operator) { setMessage("An operator or administrator can create influencers in this workspace."); return; }
    if (!data?.creationEnabled || !guideContext.current.creationEnabled) { setMessage("Influencer creation is not activated for this workspace. Ask your administrator to enable the creator feature."); return; }
    setWizard(category);
  }
  function content(creatorId = "") {
    if (session && (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted)) return;
    setMessageIsError(true);
    if (!session) { openLogin(); return; }
    if (!operator || !replacementContext.current.operator) { setMessage("An operator or administrator can create content."); return; }
    if (!creators.length) { create(); return; }
    const target = creatorId || effectiveCreatorId;
    if (!replacementContext.current.creators.some(row => row.id === target)) return;
    setActiveCreatorId(target); setAgentCreator(target);
  }
  async function createdRun(run: Workflow, intent?: CreationIntent) { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted || !replacementContext.current.creators.some(creator => creator.id === run.influencer_id)) return; setComposer(null); setDiscovery(false); setAgentCreator(null); setPage("Content studio"); setSelectedView("Content"); setSelectedFormat(intent?.preferred_output_format ?? workflowOutputFormat(run)); setSelected(run); await refresh(); }
  async function createdInfluencer(creator: Influencer) { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted) return; setWizard(null); setPage("Overview"); setActiveCreatorId(creator.id); setSetupStage(undefined); setMessageIsError(false); setMessage(`${creator.name} is saved. Continue with their appearance, voice and first story.`); await refresh(); if (scope.current === renderedScope && !renderedScope.controller.signal.aborted) setCreatorDetail(creator); }
  function journeyActive(id?: string) {
    const current = journeyContext.current;
    return !!renderedScope && scope.current === renderedScope && !renderedScope.controller.signal.aborted && current.session === session && (!id || (current.activeCreatorId || current.creators[0]?.id) === id && current.creators.some(row => row.id === id));
  }
  function journeySetup(creator: Influencer, stage?: InfluencerSetupStage) {
    if (!journeyActive(creator.id)) return;
    const current = journeyContext.current.creators.find(row => row.id === creator.id);
    if (!current || current.character_config_version_id !== creator.character_config_version_id || current.visual_config_version_id !== creator.visual_config_version_id) return;
    setSetupStage(stage); setCreatorDetail(current);
  }
  async function identityChanged(updated: Influencer, nextStage: InfluencerSetupStage) {
    const captured = renderedScope; const original = creatorDetail;
    if (!captured || !original || !journeyActive(original.id) || updated.id !== original.id || updated.mission_id !== original.mission_id || !replacementContext.current.operator) return;
    const next = await loadStudio(captured.session, captured.controller.signal);
    if (scope.current !== captured || captured.controller.signal.aborted || !journeyActive(original.id)) return;
    const saved = next.influencers.find(row => row.id === updated.id);
    if (!saved || saved.character_config_version_id !== updated.character_config_version_id || saved.visual_config_version_id !== updated.visual_config_version_id || saved.influencer_version_id !== updated.influencer_version_id) throw new Error("The saved identity changed again. Refresh the library before continuing.");
    setData(next); setSetupStage(nextStage); setCreatorDetail(saved); setMessageIsError(false); setMessage(`${saved.name}’s identity is saved. Continue from the current appearance and voice.`);
  }
  async function appearanceChanged(visualVersionId: string) {
    const captured = renderedScope; const original = creatorDetail;
    if (!captured || !original || !journeyActive(original.id) || !replacementContext.current.operator) return;
    const saved = await request<Influencer>(captured.session, `studio/influencers/${original.id}`, "GET", undefined, captured.controller.signal);
    if (scope.current !== captured || captured.controller.signal.aborted || !journeyActive(original.id)) return;
    if (saved.id !== original.id || saved.character_config_version_id !== original.character_config_version_id || saved.visual_config_version_id !== visualVersionId || !saved.portrait_available) throw new Error("The approved portrait is not the current usable reference. Refresh the library before continuing.");
    await identityChanged(saved, "Voice");
  }
  function openSavedWorkflow(run: Workflow) {
    const context = journeyContext.current;
    if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted || context.session !== session) return;
    const current = context.runs.find(row => row.id === run.id && row.influencer_id === run.influencer_id);
    if (!current || !context.creators.some(creator => creator.id === current.influencer_id) ||
      current.mission_id !== run.mission_id || current.source_snapshot_id !== run.source_snapshot_id || current.state !== run.state ||
      current.asset_version_id !== run.asset_version_id || current.research_version_id !== run.research_version_id || current.qa_report_id !== run.qa_report_id ||
      current.production_intent?.creation_mode !== run.production_intent?.creation_mode ||
      current.production_intent?.preferred_output_format !== run.production_intent?.preferred_output_format ||
      current.production_intent?.profile_id !== run.production_intent?.profile_id || current.production_intent?.profile_version !== run.production_intent?.profile_version) return;
    setSelectedView("Content"); setSelectedFormat(workflowOutputFormat(current)); setSelected(current);
  }
  function journeyStory(run: Workflow) { if (journeyActive(run.influencer_id)) openSavedWorkflow(run); }
  function journeyNavigate(id: string, next: "Channels" | "Insights") { if (journeyActive(id)) { setActiveCreatorId(id); changePage(next); } }
  function journeySelect(id: string) { if (journeyActive() && journeyContext.current.creators.some(row => row.id === id)) setActiveCreatorId(id); }
  function replaceSelectedStory() {
    const current = replacementContext.current;
    if (!session || !operator || !current.operator || current.session !== session || !selected || current.selected?.id !== selected.id || !renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted || !current.creators.some(creator => creator.id === selected.influencer_id)) return;
    setSelected(null); setAgentCreator(selected.influencer_id); setPage("Content studio"); setMessage("");
  }
  async function openPublishedStory(workflowId: string) {
    if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted || openingPost.current || currentPage.current !== "Insights") return;
    const captured = renderedScope; const generation = navigationGeneration.current; const operation = {}; openingPost.current = operation;
    try {
      const run = await request<Workflow & { tenant_id: string }>(captured.session, `workflow-runs/${workflowId}`, "GET", undefined, captured.controller.signal);
      if (scope.current !== captured || captured.controller.signal.aborted || currentPage.current !== "Insights" || navigationGeneration.current !== generation || openingPost.current !== operation) return;
      if (run.id !== workflowId || run.tenant_id !== captured.session.tenant) throw new Error("The post does not belong to this workspace.");
      workflowOutputFormat(run);
      // Confirmed connected posts currently contain carousels. A future video
      // connector must pass the actual publication format, not its original preference.
      setSelectedView("Publish"); setSelectedFormat("CAROUSEL"); setSelected(run);
    } catch (cause) { if (scope.current === captured && !captured.controller.signal.aborted && currentPage.current === "Insights" && navigationGeneration.current === generation && openingPost.current === operation) { setMessageIsError(true); setMessage(cause instanceof Error ? cause.message : "Could not open this post."); } }
    finally { if (openingPost.current === operation) openingPost.current = null; }
  }
  const filteredRuns = runs.filter(run => (filter === "all" || run.influencer_id === filter) && `${run.title ?? ""} ${creators.find(creator => creator.id === run.influencer_id)?.name ?? ""} ${label(run.state)}`.toLowerCase().includes(query.toLowerCase()));
  const filteredCreators = creators.filter(creator => `${creator.name} ${creator.category_id ?? ""} ${creator.objective}`.toLowerCase().includes(query.toLowerCase()));
  function changePage(next: string) { navigationGeneration.current += 1; openingPost.current = null; setPage(next); setQuery(""); setFilter("all"); setMessage(""); }
  function followTestingGuide(action: TestingGuideAction) {
    const current = guideContext.current;
    if (!session || current.session !== session || !current.testingGuide || !renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted) return;
    if (action.type === "create") {
      if (!current.operator || !current.creationEnabled) return;
      setTestingGuide(false); create();
    } else if (action.type === "content") {
      if (!current.operator || !current.creators.some(row => row.id === action.influencerId)) return;
      setTestingGuide(false); content(action.influencerId);
    } else if (action.type === "story") {
      const story = current.runs.find(row => row.id === action.workflowId);
      if (!story) return;
      setTestingGuide(false); changePage("Content studio"); setSelectedView("Content"); setSelectedFormat(workflowOutputFormat(story)); setSelected(story);
    } else {
      setTestingGuide(false); changePage(action.page);
    }
  }
  function workflowCards(rows: Workflow[]) {
    return <div className="content-grid">{rows.map((run, index) => { const creator = creators.find(row => row.id === run.influencer_id); return <button className="content-card" key={run.id} onClick={() => openSavedWorkflow(run)}><div className={`content-thumbnail category-${creator?.category_id ?? "business"} variant-${index % 3}`}><div className="thumbnail-meta"><span>{creator?.name ?? "AI CREATOR"}</span><Icon name="layers" size={16}/></div><h3>{run.title || "Untitled source story"}</h3><span className="thumbnail-foot">{workflowOutputFormat(run) === "VIDEO" ? "VIDEO STORY DRAFT" : "STRUCTURED CAROUSEL DRAFT"} <Icon name="arrow" size={17}/></span></div><div className="content-card-info"><span className={`pill ${stateTone(run.state)}`}>{label(run.state)}</span><p>{creator?.name ?? "Workspace influencer"}<span>{new Date(run.updated_at).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</span></p></div></button>; })}</div>;
  }
  const needsLogin = !session && page !== "Overview";
  if (protectedAccount && (!session || !data)) return <main className="workspace-main" style={{ maxWidth: 600, margin: "12vh auto", padding: 32 }}><a className="wordmark" href="/">mediaos</a><h1>{signingOut ? "Signing out securely…" : checkingSession ? "Opening your workspace…" : "Workspace temporarily unavailable."}</h1>{message && <p className="notice" role="alert">{message}</p>}{signOutError ? <button className="button primary" disabled={signingOut} onClick={() => void logout()}>Retry sign out</button> : !checkingSession && !signingOut && !logoutAccount.current && <div className="topbar-actions"><button type="button" className="button primary" onClick={() => void retryWorkspace()}>Retry workspace</button><button type="button" className="button secondary" onClick={() => void logout()}>Sign out</button></div>}</main>;
  return <div className="studio-shell"><a className="skip-link" href="#workspace-main">Skip to workspace</a><aside className="studio-sidebar"><button className="wordmark" onClick={() => changePage("Overview")} aria-label="Media OS home"><span className="logo-mark"><span/><span/><span/></span>media<span className="wordmark-os">os</span><span className="wordmark-dot"/></button><button className="workspace-switch" onClick={() => session ? void refreshClick() : openLogin()}><span className="workspace-avatar">{(data?.overview.tenant_name ?? "M").slice(0, 1)}</span><span><strong>{data?.overview.tenant_name ?? "Your workspace"}</strong><small>{session ? "Creator workspace" : "Let’s make something"}</small></span><Icon name="chevron" size={16}/></button><span className="nav-label">WORKSPACE</span><nav aria-label="Main navigation">{navigation.map(item => <button key={item.name} className={page === item.name ? "active" : ""} aria-current={page === item.name ? "page" : undefined} onClick={() => changePage(item.name)}><Icon name={item.icon}/><span>{item.label}</span>{item.name === "Content studio" && !!data?.overview.counts.awaiting_approval && <span className="nav-count">{data.overview.counts.awaiting_approval}</span>}</button>)}</nav><details className="workspace-settings"><summary>Workspace settings</summary><nav aria-label="Workspace settings">{settingsNavigation.map(item => <button key={item.name} className={page === item.name ? "active" : ""} aria-current={page === item.name ? "page" : undefined} onClick={() => changePage(item.name)}><Icon name={item.icon}/><span>{item.label}</span></button>)}</nav></details><div className="sidebar-bottom"><div className="human-note"><Icon name="shield" size={20}/><strong>Creativity, with you in control.</strong><p>You approve the story.<br/>You choose when it goes live.</p></div><button className="account-button" onClick={() => session ? logout() : openLogin()}><Icon name={session ? "settings" : "link"} size={18}/>{session ? "Sign out / switch access" : "Open workspace"}<Icon name="arrow" size={15}/></button></div></aside>
    <div className="studio-body"><header className="studio-topbar"><div className="breadcrumbs"><span>Workspace</span><Icon name="chevron" size={13}/><strong>{[...navigation, ...settingsNavigation].find(item => item.name === page)?.label ?? page}</strong></div><div className="topbar-actions">{!session && <button className="button secondary compact" disabled={checkingSession || signingOut || signOutError} onClick={openLogin}>Sign in</button>}{session && <button className="icon-button" title="Sign out / switch access" aria-label="Sign out / switch access" onClick={() => void logout()}><Icon name="settings" size={18}/></button>}{session && <button className="icon-button" title="Refresh workspace" aria-label="Refresh workspace" disabled={busy} onClick={() => void refreshClick()}><Icon name="clock" size={18}/></button>}<span className="workspace-status"><span/>{session ? "Workspace connected" : "Creator workspace"}</span>{page !== "Overview" && <button className="button secondary compact" onClick={() => create()}><Icon name="plus" size={16}/>Create new</button>}</div></header>
    <main id="workspace-main" className="workspace-main">{checkingSession && <p className="notice" role="status">Checking your saved session…</p>}{signingOut && <p className="notice" role="status">Signing out securely…</p>}{signOutError && <button className="button secondary" disabled={signingOut} onClick={() => void logout()}>Retry sign out</button>}{message && <p className={`notice ${messageIsError ? "error" : ""}`} role={messageIsError ? "alert" : "status"}>{message}</p>}
      {session && data && <details className="workspace-help"><summary>Need a walkthrough?</summary><button type="button" className="button secondary compact" onClick={() => setTestingGuide(true)}><Icon name="book" size={16}/>Test your first creation</button></details>}
      {needsLogin ? <section className="locked-workspace surface"><Icon name={navigation.find(item => item.name === page)?.icon ?? "layers"} size={42}/><span className="eyebrow">YOUR {page.toUpperCase()}</span><h1>{page === "Influencers" ? "A personality. A purpose. Your creator." : page === "Channels" ? "Bring your audience along." : page === "Insights" ? "Learn from what actually happens." : "Your next story starts here."}</h1><p>Open your workspace to see saved influencers, content and connected accounts.</p><button className="button primary" onClick={openLogin}>Open workspace<Icon name="arrow" size={17}/></button></section> : <>
      {page === "Overview" && <CreatorHome key={`home:${scopeId}`} session={session} data={data} creatorId={effectiveCreatorId} operator={operator} onSelect={journeySelect} onCreate={() => create()} onSetup={journeySetup} onContent={id => { if (journeyActive(id)) content(id); }} onStory={journeyStory} onChannels={id => journeyNavigate(id, "Channels")} onInsights={id => journeyNavigate(id, "Insights")}/>}
      {page === "Influencers" && <><div className="page-heading"><div><span className="eyebrow">THE PERSONALITIES BEHIND THE POSTS</span><h1>Your creative collective.</h1><p>Give every creator a distinct perspective, audience and purpose.</p></div><button className="button primary" onClick={() => create()}><Icon name="plus" size={17}/>Create new</button></div><div className="library-toolbar"><label className="search-field"><Icon name="search" size={18}/><input aria-label="Search influencers" placeholder="Find an influencer or category…" value={query} onChange={event => setQuery(event.target.value)}/></label><span className="small muted">{creators.length} saved {creators.length === 1 ? "influencer" : "influencers"}</span></div><div className="influencer-grid">{filteredCreators.map(creator => <article className="influencer-card" key={creator.id}><button className={`influencer-visual category-${creator.category_id ?? "business"}`} onClick={() => { setActiveCreatorId(creator.id); setSetupStage(undefined); setCreatorDetail(creator); }}><Avatar session={session!} creator={creator} large/><span className="identity-badge"><span/>AI CREATOR</span><span className="influencer-visual-name">{creator.name}</span></button><div className="influencer-info"><div><h2>{creator.name}</h2><span className="pill neutral">{categories.find(category => category.id === creator.category_id)?.name ?? "Editorial creator"}</span></div><p>{creator.objective}</p><div className="influencer-meta"><span>{creator.language.toUpperCase()}</span><span>{label(creator.tone)} voice</span><span>{runs.filter(run => run.influencer_id === creator.id).length} recent drafts</span></div><div className="influencer-card-actions"><button className="button secondary" onClick={() => { setActiveCreatorId(creator.id); setSetupStage(undefined); setCreatorDetail(creator); }}>Character & voice<Icon name="people" size={17}/></button><button className="text-button" onClick={() => content(creator.id)}>Choose topics<Icon name="arrow" size={17}/></button></div></div></article>)}<button className="add-creator-card" onClick={() => create()}><span><Icon name="plus" size={30}/></span><h3>Someone new.<br/>Something different.</h3><p>Create new</p></button></div>{query && !filteredCreators.length && <p className="muted">No influencers match that search.</p>}</>}
      {page === "Content studio" && <><div className="page-heading"><div><span className="eyebrow">MAKE SOMETHING WORTH SAVING</span><h1>Your content, with character.</h1><p>A real source. A distinctive story. A design made for the feed.</p></div><button className="button primary" onClick={() => content()}><Icon name="plus" size={17}/>Generate stories</button></div><div className="studio-format-banner"><div><span className="format-label"><Icon name="instagram" size={18}/>INSTAGRAM CAROUSEL</span><strong>Big hooks. Clear facts. A reason to swipe.</strong><p>Portrait 4:5 · Cover, evidence & closing layouts · Human review</p></div>{creators.some(creator => creator.opportunity_discovery) && <button className="button secondary" onClick={() => setDiscovery(true)}><Icon name="globe" size={17}/>Discover opportunities</button>}</div><div className="library-toolbar"><label className="search-field"><Icon name="search" size={18}/><input aria-label="Search content" placeholder="Search stories, creators or status…" value={query} onChange={event => setQuery(event.target.value)}/></label><select aria-label="Filter content by influencer" value={filter} onChange={event => setFilter(event.target.value)}><option value="all">All influencers</option>{creators.map(creator => <option value={creator.id} key={creator.id}>{creator.name}</option>)}</select></div>{filteredRuns.length ? workflowCards(filteredRuns) : <section className="empty-stage surface"><Icon name="layers" size={42}/><h2>{query || filter !== "all" ? "No stories match this view." : "Good stories start with a source."}</h2><p>{query || filter !== "all" ? "Try another creator or search term." : "Let your story team research the first idea, or bring your own source."}</p>{!query && filter === "all" && <button className="button primary" onClick={() => content()}>Create your first story<Icon name="arrow" size={17}/></button>}</section>}<p className="small muted library-footnote">Showing the latest {runs.length} saved workflows. Card artwork is a draft preview; open Design for the exact rendered images.</p></>}
      {page === "Channels" && session && data && <><Channels key={`channels:${scopeId}`} session={session} creators={creators} accounts={data.accounts} dependencies={data.dependencies} admin={roles.includes("ADMIN")} initialCreatorId={effectiveCreatorId} onSelectCreator={journeySelect} refresh={refresh}/><PlatformProfiles session={session}/></>}
      {page === "AI team" && session && <AgentTeam key={`team:${scopeId}`} session={session} creators={creators} onResearch={content}/>}
      {page === "Plan & usage" && session && <Billing key={`billing:${scopeId}`} session={session} creators={creators} admin={roles.includes("ADMIN")}/>}
      {page === "Insights" && session && <><div className="page-heading"><div><span className="eyebrow">CREATE. REVIEW. POST. LEARN.</span><h1>See what your content achieved.</h1><p>Saved platform observations for your confirmed posts.</p></div></div><PostInsights key={`insights:${scopeId}:${effectiveCreatorId}`} session={session} influencerId={effectiveCreatorId || undefined} onCreateContent={operator && effectiveCreatorId ? () => { if (journeyActive(effectiveCreatorId)) content(effectiveCreatorId); } : undefined} onOpenStory={openPublishedStory}/><div className="format-strip"><Icon name="shield"/><div><strong>Results are observations, not a promise of virality.</strong><p>Unknown counters stay unknown. Before posting, each story still needs factual QA, content review and exact media approval.</p></div></div></>}
      </>}
      <footer className="workspace-footer"><span>MADE TO CREATE. BUILT TO BE ACCOUNTABLE.</span><span>Media OS · Creator studio</span></footer>
    </main></div>
    {!protectedAccount && login && !signingOut && !signOutError && <WorkspaceLogin key={`login:${scopeId}`} setupToken={setupToken} onClose={() => { setLogin(false); setSetupToken(null); invitation.current = null; intent.current = null; }} onConnected={connect}/>}
    {session && data && testingGuide && <TestingGuide key={`testing-guide:${scopeId}`} creators={creators} runs={runs} operator={operator} creationEnabled={data.creationEnabled} textMode={data.overview.capabilities?.ai_mode} onAction={followTestingGuide} onClose={() => setTestingGuide(false)}/>}
    {session && wizard !== null && <CreatorWizard key={`wizard:${scopeId}`} session={session} categories={categories} initialCategory={wizard} mockMode={data?.overview.capabilities?.ai_mode === "mock"} onClose={() => setWizard(null)} onCreated={createdInfluencer}/ >}
    {session && agentCreator !== null && <AgentWorkspace key={`agents:${scopeId}:${agentCreator}`} session={session} creators={creators} categories={categories} initialCreatorId={agentCreator} operator={operator} admin={roles.includes("ADMIN")} onPlan={() => { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted) return; setAgentCreator(null); changePage("Plan & usage"); }} onClose={() => setAgentCreator(null)} onManual={id => { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted || !replacementContext.current.operator || !replacementContext.current.creators.some(creator => creator.id === id)) return; setAgentCreator(null); setComposer(id); }} onCreated={createdRun}/>}
    {session && composer !== null && <SourceComposer key={`composer:${scopeId}:${composer}`} session={session} creators={creators} initialCreatorId={composer} mockMode={data?.overview.capabilities?.ai_mode === "mock"} onClose={() => setComposer(null)} onCreated={createdRun}/>}
    {session && selected && <ContentDetail key={`detail:${scopeId}:${selected.id}:${selectedView}`} session={session} initialRun={selected} initialView={selectedView} initialFormat={selectedFormat} onInsights={() => { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted || replacementContext.current.selected?.id !== selected.id) return; setActiveCreatorId(selected.influencer_id); setSelected(null); changePage("Insights"); }} creator={creators.find(creator => creator.id === selected.influencer_id)} roles={roles} onClose={() => setSelected(null)} onChange={refresh} onReplace={operator && creators.some(creator => creator.id === selected.influencer_id) ? replaceSelectedStory : undefined}/>}
    {session && discovery && <Discovery key={`discovery:${scopeId}`} session={session} creators={creators.filter(creator => creator.opportunity_discovery)} operator={operator} onClose={() => setDiscovery(false)} onCreated={createdRun}/>}
    {session && creatorDetail && <InfluencerSetup key={`identity:${scopeId}:${creatorDetail.id}`} session={session} creator={creatorDetail} canEditVoice={operator} canApprove={roles.some(role => ["APPROVER", "ADMIN"].includes(role))} initialStage={setupStage} onIdentitySaved={updated => identityChanged(updated, "Character")} onAppearanceSaved={appearanceChanged} onClose={() => { setCreatorDetail(null); if (renderedScope && scope.current === renderedScope && !renderedScope.controller.signal.aborted) void refresh().catch(() => {}); }} onTopics={() => { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted || replacementContext.current.session !== session || !replacementContext.current.creators.some(item => item.id === creatorDetail.id)) return; const id = creatorDetail.id; setCreatorDetail(null); content(id); }} onChannels={() => { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted) return; setActiveCreatorId(creatorDetail.id); setCreatorDetail(null); changePage("Channels"); }} onInsights={() => { if (!renderedScope || scope.current !== renderedScope || renderedScope.controller.signal.aborted) return; setActiveCreatorId(creatorDetail.id); setCreatorDetail(null); changePage("Insights"); }}/>}
  </div>;
}
