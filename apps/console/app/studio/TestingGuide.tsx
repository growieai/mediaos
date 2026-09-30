"use client";
import { useState } from "react";
import Modal from "./Modal";
import { label, type Influencer, type Overview, type Workflow } from "./types";
import styles from "./testing-guide.module.css";

export type TestingGuideAction =
  | { type: "create" }
  | { type: "content"; influencerId: string }
  | { type: "story"; workflowId: string }
  | { type: "navigate"; page: "Influencers" | "Content studio" | "Channels" };

export default function TestingGuide({ creators, runs, operator, creationEnabled, textMode, onAction, onClose }: {
  creators: Influencer[];
  runs: Workflow[];
  operator: boolean;
  creationEnabled: boolean;
  textMode: NonNullable<Overview["capabilities"]>["ai_mode"] | undefined;
  onAction: (action: TestingGuideAction) => void;
  onClose: () => void;
}) {
  const [creatorId, setCreatorId] = useState(creators[0]?.id ?? "");
  const [storyId, setStoryId] = useState("");
  const creator = creators.find(row => row.id === creatorId);
  const stories = creator ? runs.filter(row => row.influencer_id === creator.id) : [];
  const story = stories.find(row => row.id === storyId);
  return <Modal title="Test your first creation" onClose={onClose} wide>
    <div className={styles.heading}>
      <span className="eyebrow">FROM PROFILE TO FINISHED CONTENT</span>
      <h2>Test your first creation.</h2>
      <p>Follow one influencer and one story. These shortcuts open your workspace; they never generate, approve or post anything automatically.</p>
    </div>
    <p className="notice" role="status">{textMode === "mock"
      ? "Text drafting: mock mode. Drafts use templates, not a live text model. Paid voice and video have separate controls."
      : textMode === "configured"
        ? "Text drafting: model configured. That alone does not confirm a successful model call, voice or video."
        : "Text drafting mode is unavailable. Refresh your workspace to check it."}</p>
    {!!creators.length && <label className={styles.selector}>Follow an influencer<select value={creator?.id ?? ""} onChange={event => { setCreatorId(event.target.value); setStoryId(""); }}>
      <option value="" disabled>Choose an influencer</option>
      {creators.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
    </select></label>}
    <ol className={styles.steps}>
      <li>
        <div className={styles.stepHeading}><span className={styles.number}>01</span><h3>Create their identity</h3></div>
        <p>Choose a category, name, audience and mission with <strong>Create new</strong>. This saves a profile. It does not generate a face, voice or video.</p>
        <p className={styles.status}>{creator ? `${creator.name}: identity saved. ${creator.portrait_available ? "Portrait reference present; approval is separate." : "No portrait reference configured."}` : "No influencer selected."}</p>
        <div className={styles.actions}>
          <button type="button" className="button secondary compact" disabled={!operator || !creationEnabled} onClick={() => { if (operator && creationEnabled) onAction({ type: "create" }); }}>Create new</button>
          <button type="button" className="text-button" onClick={() => onAction({ type: "navigate", page: "Influencers" })}>View influencers</button>
        </div>
        {!operator ? <p className="small muted">An operator or administrator creates profiles and content. You can still review saved work.</p> : !creationEnabled && <p className="small muted">Influencer creation is not enabled for this workspace.</p>}
      </li>
      <li>
        <div className={styles.stepHeading}><span className={styles.number}>02</span><h3>Make a sourced story</h3></div>
        <p><strong>Create content</strong> opens your story team. Use <strong>Find stories for me</strong> with a supported research policy, or <strong>I have my own source</strong> with real source text and exact evidence.</p>
        <p className={styles.status}>Generated source starters are practice material. They cannot become verified evidence or pass publication approval.</p>
        <p>Open a saved story to review <strong>Content</strong>. After content approval, <strong>Design</strong> shows the exact carousel images for separate visual review.</p>
        <div className={styles.actions}>
          <button type="button" className="button secondary compact" disabled={!operator || !creator} onClick={() => { if (operator && creator) onAction({ type: "content", influencerId: creator.id }); }}>Create content</button>
          <button type="button" className="text-button" onClick={() => onAction({ type: "navigate", page: "Content studio" })}>Browse saved stories</button>
        </div>
      </li>
      <li>
        <div className={styles.stepHeading}><span className={styles.number}>03</span><h3>Plan and approve a short video</h3></div>
        <p>In an approved story’s <strong>Video</strong> tab, choose the audience, takeaway and angle. Aim for 20–30 seconds, then <strong>Draft video plan</strong>. Review the exact spoken lines, source facts, disclosure, shot plan and independent validation findings.</p>
        <p className={styles.status}>Template drafting makes no model call. Model drafting requires explicit consent tied to the current script spending policy. An authorized reviewer must approve the exact script and shots before <strong>Prepare approved video (no paid calls)</strong>.</p>
        <label className={styles.selector}>Saved story to test<select value={story?.id ?? ""} disabled={!stories.length} onChange={event => setStoryId(event.target.value)}>
          <option value="">{stories.length ? "Choose a saved story" : "No recent saved story for this influencer"}</option>
          {stories.map(row => <option key={row.id} value={row.id}>{row.title || "Untitled source story"} · {label(row.state)}</option>)}
        </select></label>
        {story && <p className={styles.status}>Story: {label(story.state)}. {story.state === "APPROVED" ? "Content is approved; the video plan, voice audition and finished output each have separate review steps." : "Content must pass QA and human approval before a video plan."}</p>}
        <div className={styles.actions}><button type="button" className="button secondary compact" disabled={!story} onClick={() => { if (story) onAction({ type: "story", workflowId: story.id }); }}>Open saved story</button></div>
      </li>
      <li>
        <div className={styles.stepHeading}><span className={styles.number}>04</span><h3>Hear the voice, then make the presenter video</h3></div>
        <p>Check the saved duration and provider cost estimate. Authorize <strong>Generate voice preview</strong>, then <strong>Load exact voice preview</strong> and listen through it. Check pronunciation, pacing and the measured duration before authorizing <strong>Continue to paid video</strong>.</p>
        <p className={styles.status}>Real audio and video require a current character reference, voice profile, provider access and an authorized budget. Estimates are provisional; prior attempts can retain charges and quota. Changing the plan or voice requires fresh review and a new media request.</p>
      </li>
      <li>
        <div className={styles.stepHeading}><span className={styles.number}>05</span><h3>Review the actual result</h3></div>
        <p>For a carousel, review every image in <strong>Design</strong>. For a completed video, use <strong>Load exact video preview</strong> in <strong>Video</strong> and check the face, voice, lip sync, captions and AI disclosure. An authorized reviewer approves that exact output before its approved download.</p>
        <p className={styles.status}>Approval and downloading do not post anything. This video workflow ends with an approved MP4 download; it does not publish videos to social channels.</p>
        <div className={styles.actions}><button type="button" className="text-button" onClick={() => onAction({ type: "navigate", page: "Channels" })}>Check channel setup</button></div>
      </li>
    </ol>
  </Modal>;
}
