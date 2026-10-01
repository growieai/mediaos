"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import VisualReview from "../VisualReview";
import SocialPanel from "../SocialPanel";
import MediaPanel from "../MediaPanel";
import CommunityReview from "../CommunityReview";
import ConversionPanel from "../ConversionPanel";
import Icon from "./Icons";
import Modal from "./Modal";
import { carouselFrom, label, request, stateTone, type Artifacts, type Influencer, type Readiness, type Session, type Workflow } from "./types";

function textChoices(artifacts: Artifacts, run: Workflow) {
  const draft = carouselFrom(artifacts, run); if (!draft) return [];
  return [...draft.slides.flatMap((slide, index) => [{ path: `slides.${index}.headline`, ...slide.headline }, { path: `slides.${index}.body`, ...slide.body }]), { path: "caption", ...draft.caption }, { path: "cta", ...draft.cta }];
}
type GuidedAction = { title: string; reason: string; label: string; kind: "review" | "draft" | "replace" | "design" | "refresh"; disabled?: boolean };
export default function ContentDetail({ session, initialRun, creator, roles, initialView = "Content", onClose, onChange, onReplace }: { session: Session; initialRun: Workflow; creator?: Influencer; roles: string[]; initialView?: "Content" | "Publish"; onClose: () => void; onChange: () => Promise<void>; onReplace?: () => void }) {
  const [run, setRun] = useState(initialRun); const [artifacts, setArtifacts] = useState<Artifacts>({}); const [audit, setAudit] = useState<Record<string, unknown>[]>([]);
  const [readiness, setReadiness] = useState<Readiness | null>(null); const [tab, setTab] = useState<string>(initialView); const [slide, setSlide] = useState(0); const [message, setMessage] = useState(""); const [busy, setBusy] = useState(false); const [loading, setLoading] = useState(true); const [comment, setComment] = useState(""); const [reviewed, setReviewed] = useState(false);
  const abort = useRef<AbortController | null>(null); const lock = useRef(false);
  const reviewPanel = useRef<HTMLElement | null>(null); const [reviewFocus, setReviewFocus] = useState(0);
  useEffect(() => { if (reviewFocus && tab === "Content") { reviewPanel.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); reviewPanel.current?.focus(); } }, [reviewFocus, tab]);
  const operator = roles.includes("OPERATOR") || roles.includes("ADMIN"); const approver = roles.includes("APPROVER") || roles.includes("ADMIN");
  const scope = `${session.tenant}:${session.token}:${initialRun.id}:${operator}:${approver}:${initialView}`;
  const currentScope = useRef(scope); currentScope.current = scope;
  function active(controller: AbortController | null) { return currentScope.current === scope && abort.current === controller && !!controller && !controller.signal.aborted; }
  async function load(controller = abort.current) {
    if (!active(controller)) return;
    const signal = controller?.signal;
    const [current, all, events, score] = await Promise.all([request<Workflow>(session, `workflow-runs/${initialRun.id}`, "GET", undefined, signal), request<Artifacts>(session, `workflow-runs/${initialRun.id}/artifacts`, "GET", undefined, signal), request<Record<string, unknown>[]>(session, `workflow-runs/${initialRun.id}/audit`, "GET", undefined, signal), request<Readiness>(session, `studio/workflow-runs/${initialRun.id}/readiness`, "GET", undefined, signal)]);
    if (!active(controller)) return;
    const savedSource = all.source_snapshots?.find(row => row.id === current.source_snapshot_id);
    setRun({ ...current, title: typeof savedSource?.title === "string" ? savedSource.title : initialRun.title }); setArtifacts(all); setAudit(events); setReadiness(score); setReviewed(false);
  }
  useEffect(() => {
    const controller = new AbortController(); abort.current = controller; lock.current = false;
    setRun(initialRun); setArtifacts({}); setAudit([]); setReadiness(null); setReviewed(false); setComment(""); setSlide(0); setTab(initialView); setReviewFocus(0); setMessage(""); setBusy(false); setLoading(true);
    void load(controller).catch(error => { if (active(controller)) setMessage(error.message); }).finally(() => { if (active(controller)) setLoading(false); });
    return () => controller.abort();
  }, [scope]);
  async function act(work: () => Promise<unknown>) {
    const controller = abort.current;
    if (lock.current || !active(controller)) return;
    lock.current = true; setBusy(true); setMessage(""); setReviewed(false);
    try { await work(); if (active(controller)) { await load(controller); if (active(controller)) await onChange(); } }
    catch (error) { if (active(controller)) setMessage(error instanceof Error ? error.message : "The action could not be completed. Refresh saved state."); }
    finally { if (active(controller)) { lock.current = false; setBusy(false); } }
  }
  async function refreshDetail() {
    const controller = abort.current;
    if (!active(controller)) return;
    await load(controller); if (active(controller)) await onChange();
  }
  const draft = carouselFrom(artifacts, run); const currentSlide = draft?.slides[slide] ?? draft?.slides[0];
  const source = artifacts.source_snapshots?.find(row => row.id === run.source_snapshot_id);
  const sourceMetadata = source?.metadata && typeof source.metadata === "object" && !Array.isArray(source.metadata) ? source.metadata as Record<string, unknown> : null;
  const manualClaimType = typeof sourceMetadata?.manual_claim_classification === "string" ? sourceMetadata.manual_claim_classification : null;
  const generatedSource = source?.source_type === "GENERATED" || !!sourceMetadata?.source_draft_policy;
  const practiceSource = generatedSource || source?.is_fixture === true;
  const currentWriter = run.asset_version_id ? artifacts.skill_runs?.find(row => row.skill_identifier === "content.carousel" && row.status === "SUCCEEDED" && row.workflow_run_id === run.id && row.asset_version_id === run.asset_version_id) : undefined;
  const mockDraft = currentWriter?.is_mock === true || currentWriter?.provider === "mock";
  const deterministicDraft = !mockDraft && currentWriter?.provider === "deterministic";
  const sourceVerified = source?.verification_status === "VERIFIED";
  const needsSourceReview = run.state === "SOURCE_CAPTURED" && !sourceVerified && !generatedSource;
  const needsReplacement = source?.is_fixture === true || ["BLOCKED", "REVISION_REQUIRED", "FAILED"].includes(run.state) || ["BLOCKED", "REVISION_REQUIRED"].includes(readiness?.gate ?? "");
  function replaceStory() {
    if (!operator || busy || loading || lock.current || !active(abort.current)) return;
    onReplace?.();
  }
  const replacementAction = operator && onReplace ? <section className="approval-card"><h3>Start a replacement story</h3><p className="muted small">Use corrected source evidence or shorter exact excerpts to address the checks. A replacement starts a new workflow with fresh QA and approval. This story and its review history stay saved.</p>{tab !== "Content" && <button className="button secondary" disabled={busy || loading} onClick={replaceStory}>Create replacement story<Icon name="arrow" size={16}/></button>}</section> : null;
  const qaRecord = artifacts.qa_reports?.find(row => row.id === run.qa_report_id);
  const qa = qaRecord?.payload;
  const findings = Array.isArray(qa?.findings) ? qa.findings as { code: string; message: string }[] : [];
  const facts = useMemo(() => {
    const allowed = new Set(textChoices(artifacts, run).filter(block => block.kind === "FACT").flatMap(block => block.fact_ids));
    const rows = artifacts.research_pack_versions?.find(row => row.id === run.research_version_id)?.payload?.facts;
    return Array.isArray(rows) ? rows.filter((row): row is { id: string; statement: string } => !!row && typeof row === "object" && typeof row.id === "string" && typeof row.statement === "string" && allowed.has(row.id)) : [];
  }, [artifacts, run]);
  const approvalReady = !practiceSource && !!readiness && ["NOT_READY", "REQUIRES_APPROVAL_CHECKS"].includes(readiness.gate) &&
    readiness.current_ids?.asset_version_id === run.asset_version_id && readiness.current_ids?.research_version_id === run.research_version_id && readiness.current_ids?.qa_report_id === run.qa_report_id &&
    !!run.asset_version_id && !!run.research_version_id && !!run.qa_report_id && qa?.status === "PASS" && findings.length === 0 &&
    qaRecord?.asset_version_id === run.asset_version_id && qaRecord?.research_version_id === run.research_version_id;
  async function decision(kind: "approve" | "reject") {
    if (!approver || run.state !== "AWAITING_APPROVAL" || !comment.trim() || (kind === "approve" && (!reviewed || !approvalReady))) return;
    return request(session, `workflow-runs/${run.id}/${kind}`, "POST", { asset_version_id: run.asset_version_id, research_version_id: run.research_version_id, qa_report_id: run.qa_report_id, comment: comment.trim() || null }, abort.current?.signal);
  }
  const resumable = ["CREATED", "SOURCE_CAPTURED", "RESEARCHING", "RESEARCH_COMPLETE", "BRIEFING", "BRIEF_COMPLETE", "CONTENT_GENERATING", "CONTENT_COMPLETE", "QA_RUNNING"].includes(run.state);
  const canResume = operator && resumable && sourceVerified && !practiceSource && !needsReplacement;
  const stage = practiceSource || !sourceVerified ? 0 : run.state === "APPROVED" && approvalReady && !needsReplacement ? 3 : run.state === "AWAITING_APPROVAL" || !!run.asset_version_id && needsReplacement ? 2 : 1;
  const next: GuidedAction = (() => {
    if (!readiness || !source) return { title: "Check the saved story", reason: "The current source and checks must load before you continue.", label: "Refresh saved story", kind: "refresh" };
    if (practiceSource) return { title: "Practice story · real evidence needed", reason: "Generated or fixture evidence stays test material and cannot be approved for publication. An operator can start a replacement with a real source.", label: operator && onReplace ? "Create replacement story" : "Review practice evidence", kind: operator && onReplace ? "replace" : "review" };
    if (needsReplacement) return { title: "Resolve the saved checks", reason: `${readiness.blockers[0]?.message || findings[0]?.message || "This story needs corrected evidence or a new draft before it can continue."} ${operator && onReplace ? "Start a replacement with fresh QA and approval." : "An operator must create a replacement story to continue."}`, label: operator && onReplace ? "Create replacement story" : "Review blocking checks", kind: operator && onReplace ? "replace" : "review" };
    if (run.state === "AWAITING_APPROVAL") return { title: "Review the exact draft", reason: !approvalReady ? "Current passing QA and matching saved revisions are required. Review the checks before any approval." : approver ? "Read every slide and its source evidence, then add your review note and acknowledgement. Approval applies only to this saved content." : "An authorized reviewer must review and approve this exact draft. Your current role cannot approve content.", label: "Review this content", kind: "review" };
    if (run.state === "APPROVED") return approvalReady ? { title: "Content approved · choose the format", reason: "Review the exact design next. Video scripts and finished videos have separate approvals; paid generation and publishing each require their own action.", label: "Review the design", kind: "design" } : { title: "Refresh the approval checks", reason: "Saved approval alone does not confirm that the current evidence and revisions still pass. Refresh and inspect the current checks.", label: "Refresh saved story", kind: "refresh" };
    if (!sourceVerified) return { title: "Review the source first", reason: approver ? "Read the exact evidence and confirm its classification before adding your review note and source attestation." : "An authorized reviewer must verify the exact source evidence before an operator can generate a draft.", label: "Review source evidence", kind: "review" };
    if (resumable) return { title: "Source ready · create the draft", reason: operator ? "The source is verified. Continue the saved drafting and QA steps, then review the result before approval." : "The source is verified. An operator must generate or resume the draft; your current role cannot start generation.", label: "Generate / resume draft", kind: "draft", disabled: !canResume };
    return { title: "Check the saved progress", reason: "Refresh the current workflow before choosing its next step.", label: "Refresh saved story", kind: "refresh" };
  })();
  const nextIdentity = `${scope}:${run.state}:${run.source_snapshot_id}:${run.asset_version_id}:${run.research_version_id}:${run.qa_report_id}:${sourceVerified}:${practiceSource}:${readiness?.gate}:${approvalReady}:${next.kind}`;
  const currentNext = useRef(nextIdentity); currentNext.current = nextIdentity;
  function continueStory() {
    if (!active(abort.current) || currentNext.current !== nextIdentity || busy || loading || lock.current || next.disabled) return;
    if (next.kind === "replace") replaceStory();
    else if (next.kind === "draft" && canResume) void act(() => request(session, `workflow-runs/${run.id}/execute`, "POST", undefined, abort.current?.signal));
    else if (next.kind === "design") setTab("Design");
    else if (next.kind === "refresh") void act(async () => {});
    else if (next.kind === "review") { setTab("Content"); setReviewFocus(value => value + 1); }
  }
  function previewDesign() {
    if (!active(abort.current) || currentNext.current !== nextIdentity || busy || loading || lock.current || !draft) return;
    setTab("Design");
  }
  const tabNames = ["Content", "Design", "Video", "Publish", "Activity"];
  return <Modal title="Content studio" onClose={onClose} wide><header className="detail-header"><div><span className="eyebrow">{creator?.name ?? "YOUR CREATOR"} / CONTENT STUDIO</span><h2>{run.title || "Your next post"}</h2><span className={`pill ${stateTone(run.state)}`}>{label(run.state)}</span></div><button className="button secondary compact" disabled={busy} onClick={() => void act(async () => {})}>Refresh</button></header>
    {!loading && <section className="readiness-card" aria-label="Story next step" style={{ marginBottom: 20 }}>
      <ol aria-label="Story progress" style={{ display: "flex", flexWrap: "wrap", gap: "10px 20px", listStyle: "none", padding: 0, margin: "0 0 20px" }}>{["Source", "Draft", "Review", "Ready"].map((name, index) => <li key={name} aria-current={stage === index ? "step" : undefined} style={{ fontWeight: stage === index ? 700 : 400 }}><span aria-hidden="true">{index < stage ? "✓" : index + 1} </span>{name}{stage === index && <span className="small"> · current</span>}</li>)}</ol>
      <h3>{next.title}</h3><p>{next.reason}</p>{mockDraft && !practiceSource && <p>Template rehearsal: this draft used the mock writer. Review the wording and evidence before approval.</p>}{deterministicDraft && !practiceSource && <p>Deterministic template: this draft was built from saved source evidence using templates. No live AI writer was used. Review the wording and evidence before approval.</p>}
      <button className="button primary" disabled={busy || next.disabled === true} onClick={continueStory} style={{ marginTop: 16 }}>{next.label}<Icon name="arrow" size={16}/></button>
    </section>}
    <p className="small muted">Workspace tools · open a specific format or the saved history</p>
    <nav className="detail-tabs" aria-label="Content workspace">{tabNames.map(name => <button key={name} className={name === tab ? "active" : ""} aria-current={name === tab ? "page" : undefined} onClick={() => setTab(name)}>{name}</button>)}</nav>
    {message && <p className="notice error" role="alert">{message}</p>}{loading && <p className="loading">Loading the saved story and checks…</p>}
    {!loading && tab === "Content" && <div className="content-detail-grid"><section>
      {generatedSource && <p className="notice"><strong>Generated planning draft saved.</strong> This text is test material, not verified evidence. It cannot be verified or approved for publication. Create a replacement story with real source evidence when you are ready.</p>}
      {currentSlide && draft ? <><div style={{ display: "flex", flexWrap: "wrap", gap: 16, justifyContent: "space-between", alignItems: "center", marginBottom: 18 }}><div><strong>Story wording</strong><p className="small muted" style={{ marginBottom: 0 }}>The final carousel uses a separate visual design.</p></div><button className="button primary" disabled={busy} onClick={previewDesign}>Preview carousel design<Icon name="arrow" size={16}/></button></div><div className={`draft-preview category-${creator?.category_id ?? "business"}`}><div className="draft-eyebrow"><span>{creator?.name ?? "AI CREATOR"}</span><span>{String(slide + 1).padStart(2, "0")} / {String(draft.slides.length).padStart(2, "0")}</span></div><h3>{currentSlide.headline.text}</h3><div className="draft-body">{currentSlide.body.text}</div><footer><p>{draft.cta.text}</p><small>{draft.disclosure}</small></footer></div><div className="slide-navigation"><button className="icon-button" disabled={slide === 0} aria-label="Previous slide" onClick={() => setSlide(slide - 1)}><Icon name="chevron" style={{ transform: "rotate(180deg)" }}/></button><span>Slide {slide + 1} of {draft.slides.length}</span><button className="icon-button" disabled={slide >= draft.slides.length - 1} aria-label="Next slide" onClick={() => setSlide(slide + 1)}><Icon name="chevron"/></button></div><p className="small muted">Story text preview · this is not the final graphic. Preview carousel design to see the exact saved PNGs before approval.</p><details className="evidence-details"><summary>Caption & disclosure</summary><p className="preserve-text">{draft.caption.text}</p><p>{draft.disclosure}</p></details></> : <div className="empty-stage"><Icon name="book" size={40}/><h3>The source comes first.</h3><p>Review the supplied evidence, then generate your creator’s draft.</p></div>}
      {source && <details className="evidence-details" open={!draft}><summary>Source evidence · {String(source.title ?? "Original source")}</summary><p className="small muted">{String(source.publisher ?? "")} · {String(source.verification_status ?? "Not verified")}{source.is_fixture ? " · Test fixture" : ""}</p><p className="small muted">Source relationship: {label(String(source.classification ?? "UNKNOWN"))}{manualClaimType ? ` · Submitted claim type: ${label(manualClaimType)}` : ""}</p>{manualClaimType && <p className="small">Verify this classification as well as the source text. Funding, eligibility and time-sensitive claims require the structured evidence workflow.</p>}<p className="source-origin">{String(source.origin ?? "")}</p><pre>{String(source.raw_content ?? "")}</pre></details>}
    </section><aside><section className="readiness-card"><div className="section-kicker"><Icon name="spark"/><strong>Content readiness</strong></div><div className="readiness-number">{readiness?.score ?? "—"}<small>{readiness?.score !== null && readiness ? "/100" : "Not scored yet"}</small></div><p>{readiness?.summary ?? "Create a draft to see actionable checks."}</p><div className="score-components">{readiness?.components.map(component => <details key={component.id}><summary><span>{component.label}</span><strong>{component.score === null ? "—" : `${component.score}/${component.max_points}`}</strong></summary><p>{component.reason}</p>{component.suggestion && <p className="suggestion">{component.suggestion}</p>}</details>)}</div><p className="score-disclaimer">{readiness?.disclaimer ?? "A transparent quality checklist, not a prediction of reach or virality."}</p></section>
      {readiness?.blockers.map(block => <p className="notice error small" key={block.code}>{block.message}</p>)}{findings.map((finding, index) => <p className="notice error small" key={`${finding.code}:${index}`}>{finding.message}</p>)}
      <section className="approval-card" ref={reviewPanel} tabIndex={-1} aria-label="Exact evidence and content review"><h3>{generatedSource ? "Real evidence required" : run.state === "SOURCE_CAPTURED" ? sourceVerified ? "Source verified" : "Verify the source" : "Your approval. Your control."}</h3><p className="muted small">{generatedSource ? "This planning draft stays test material. Start a replacement story with a real source to continue toward approval." : run.state === "SOURCE_CAPTURED" ? sourceVerified ? "The exact source has been reviewed. An operator can now generate the draft; content approval follows QA." : "A reviewer must attest the exact source before generating content." : "Review each slide and its evidence. Approval applies only to these saved revisions."}</p>
        {approver && (needsSourceReview || run.state === "AWAITING_APPROVAL") && <><label>Review note<textarea rows={3} maxLength={2000} value={comment} onChange={event => { setComment(event.target.value); setReviewed(false); }} placeholder="What did you verify?"/></label><label className="checkbox-row"><input type="checkbox" checked={reviewed} onChange={event => setReviewed(event.target.checked)}/>I reviewed the exact content and source evidence.</label></>}
        {approver && needsSourceReview && <button className="button secondary" disabled={busy || !reviewed || !comment.trim() || !source || practiceSource} onClick={() => { if (!reviewed || !comment.trim() || !source || practiceSource) return; void act(() => request(session, `source-snapshots/${run.source_snapshot_id}/verify`, "POST", { decision: "VERIFIED", comment: comment.trim() }, abort.current?.signal)); }}>Verify source evidence<Icon name="check" size={16}/></button>}
        {approver && run.state === "AWAITING_APPROVAL" && <><button className="button secondary" disabled={busy || !reviewed || !comment.trim() || !approvalReady} onClick={() => void act(() => decision("approve"))}>Approve this content<Icon name="check" size={16}/></button><button className="button secondary" disabled={busy || !comment.trim()} onClick={() => void act(() => decision("reject"))}>Request revision</button></>}
        {!approver && (needsSourceReview || run.state === "AWAITING_APPROVAL") && <p className="notice small">An authorized reviewer must complete this step.</p>}
      </section>
      {needsReplacement && replacementAction}
    </aside></div>}
    {!loading && tab === "Design" && <><div className="legacy-pane"><VisualReview token={session.token} tenant={session.tenant} run={run} operator={operator} approver={approver} refresh={refreshDetail}/></div>{replacementAction && <details className="evidence-details" open={needsReplacement}><summary>Need to change the story or fix text overflow?</summary>{replacementAction}</details>}</>}
    {!loading && tab === "Video" && <div className="legacy-pane"><MediaPanel token={session.token} tenant={session.tenant} run={run} operator={operator} approver={approver} admin={roles.includes("ADMIN")} choices={textChoices(artifacts, run)}/></div>}
    {!loading && tab === "Publish" && <div className="legacy-pane"><SocialPanel token={session.token} tenant={session.tenant} run={run} operator={operator} approver={approver} admin={roles.includes("ADMIN")}/></div>}
    {!loading && tab === "Activity" && <><h3>Every step, accounted for.</h3><ol className="audit-list">{audit.map((event, index) => <li key={String(event.id ?? index)}><span className="audit-dot"/><div><strong>{label(String(event.event_type ?? "Workflow event"))}</strong><small>{typeof event.created_at === "string" ? new Date(event.created_at).toLocaleString() : "Saved event"}</small></div></li>)}</ol><details className="evidence-details"><summary>Community review and consent handoffs</summary><div className="legacy-pane"><CommunityReview token={session.token} tenant={session.tenant} run={run} operator={operator} approver={approver} facts={facts}/><ConversionPanel token={session.token} tenant={session.tenant} workflowId={run.id} operator={operator} approver={approver}/></div></details><details className="evidence-details"><summary>Exact artifacts & audit data</summary><pre>{JSON.stringify({ artifacts, audit }, null, 2)}</pre></details></>}
  </Modal>;
}
