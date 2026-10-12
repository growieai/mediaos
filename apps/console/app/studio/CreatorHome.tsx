"use client";
import { useEffect, useRef, useState } from "react";
import Avatar from "./Avatar";
import Icon from "./Icons";
import { checkedSetup, countryName, type InfluencerSetupState, type InfluencerSetupStage } from "./InfluencerSetup";
import { label, request, stateTone, type Influencer, type Session, type StudioData, type Workflow } from "./types";

export type JourneyAction = { kind: "setup"; stage: InfluencerSetupStage } | { kind: "topics" } | { kind: "story"; run: Workflow };
export function nextCreatorAction(setup: InfluencerSetupState, runs: Workflow[]): { action: JourneyAction; label: string; heading: string; description: string; step: number } {
  const latest = [...runs].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))[0];
  if (latest) return {
    action: { kind: "story", run: latest },
    label: latest.state === "AWAITING_APPROVAL" ? "Review your draft" : latest.state === "APPROVED" ? "Finish your content" : "Continue your story",
    heading: latest.title || "Your story is saved.",
    description: latest.state === "APPROVED" ? "The story is approved. Next, review the finished carousel or video before sharing it." : latest.state === "AWAITING_APPROVAL" ? "Your draft is ready to read. Check the story, then continue to its final design." : "Pick up where you left off. Your saved story and its checks stay together.",
    step: 2,
  };
  if (!setup.character.has_reference && (setup.dependencies.character_generation_available || setup.dependencies.character_import_available)) return { action: { kind: "setup", stage: "Character" }, label: "Finish their appearance", heading: "Give your influencer a recognizable look.", description: "Keep their appearance attached to this identity so it can be reused in future content.", step: 1 };
  if (setup.character.has_reference && !setup.voice.current) return { action: { kind: "setup", stage: "Voice" }, label: "Choose their voice", heading: "A familiar face. Now a familiar voice.", description: "Listen to a few recommended voices and save the one you like. No generation starts here.", step: 1 };
  return { action: { kind: "topics" }, label: "Create content", heading: "Your influencer. Your next story.", description: "Choose Auto mode to let AI pick a supported topic, or CEO mode to choose the topic yourself. Your saved category and identity guide the draft and video journey.", step: 2 };
}

export default function CreatorHome({ session, data, creatorId, operator, onSelect, onCreate, onSetup, onContent, onStory, onChannels, onInsights }: {
  session: Session | null; data: StudioData | null; creatorId: string; operator: boolean;
  onSelect: (id: string) => void; onCreate: () => void; onSetup: (creator: Influencer, stage?: InfluencerSetupStage) => void;
  onContent: (id: string) => void; onStory: (run: Workflow) => void; onChannels: (id: string) => void; onInsights: (id: string) => void;
}) {
  const creator = data?.influencers.find(row => row.id === creatorId) ?? data?.influencers[0];
  const runs = data?.overview.workflows.filter(row => row.influencer_id === creator?.id) ?? [];
  const [setup, setSetup] = useState<InfluencerSetupState | null>(null);
  const [error, setError] = useState(""); const [loading, setLoading] = useState(false); const [reload, setReload] = useState(0);
  const key = `${session?.tenant}:${session?.token}:${session?.email}:${session?.expiresAt}:${creator?.id}:${creator?.character_config_version_id}:${creator?.visual_config_version_id}`;
  const current = useRef(key); current.current = key;
  const permission = useRef(operator); permission.current = operator;
  const accepted = useRef<{ key: string; controller: AbortController; payload: InfluencerSetupState } | null>(null);
  useEffect(() => {
    accepted.current = null; setSetup(null); setError("");
    if (!session || !creator) { setLoading(false); return; }
    const controller = new AbortController(); setLoading(true);
    const deadline = setTimeout(() => {
      if (current.current !== key || controller.signal.aborted) return;
      setError("Your influencer could not load in time. Retry to continue."); setLoading(false); controller.abort();
    }, 30000);
    void request<unknown>(session, `studio/influencers/${creator.id}/setup`, "GET", undefined, controller.signal).then(value => {
      if (controller.signal.aborted || current.current !== key) return;
      const payload = checkedSetup(value, creator); accepted.current = { key, controller, payload }; setSetup(payload);
    }).catch(cause => { if (!controller.signal.aborted && current.current === key) setError(cause instanceof Error ? cause.message : "Could not load this influencer. Try again."); })
      .finally(() => { clearTimeout(deadline); if (!controller.signal.aborted && current.current === key) setLoading(false); });
    return () => { clearTimeout(deadline); controller.abort(); if (accepted.current?.controller === controller) accepted.current = null; };
  }, [key, reload, data]);
  const ready = !!setup && accepted.current?.key === key && current.current === key && !accepted.current.controller.signal.aborted;
  function act(callback: () => void, needsOperator = false) {
    if (!ready || !accepted.current || accepted.current.payload !== setup || current.current !== key || needsOperator && !permission.current) return;
    callback();
  }
  const next = ready ? nextCreatorAction(setup, runs) : null;
  function continueJourney() {
    if (!creator || !next) return;
    act(() => next.action.kind === "story" ? onStory(next.action.run) : next.action.kind === "setup" ? onSetup(creator, next.action.stage) : onContent(creator.id), next.action.kind !== "story");
  }
  if (!creator) return <section className="creator-start" aria-label="Create your first influencer">
    <span className="eyebrow">YOUR FIRST AI INFLUENCER</span><h1>One identity.<br/>A world of stories.</h1>
    <p>Choose their category, country and language. We’ll suggest the rest, then help you create their appearance, voice and first video story.</p>
    <button className="button primary" disabled={!!session && (!operator || !data?.creationEnabled)} onClick={onCreate}>Create new<Icon name="arrow" size={18}/></button>
    {session && (!operator || !data?.creationEnabled) && <p className="notice">{!operator ? "An operator or administrator can create your first influencer." : "Influencer creation needs to be enabled by your workspace administrator."}</p>}
    <ol className="creator-route" aria-label="Your creation journey">{["Create influencer", "Create content", "Review & post", "Check results"].map((name, index) => <li key={name}><span>{index + 1}</span><strong>{name}</strong></li>)}</ol>
    <p className="small muted">Build a content portfolio for potential brand partnerships. Audience growth and paid endorsements are not guaranteed.</p>
  </section>;
  return <div className="creator-home">
    <div className="creator-home-heading"><div><span className="eyebrow">YOUR AI INFLUENCER BUSINESS</span><h1>Let’s make the next story.</h1><p>Create your influencer. Make content. Review, post and learn.</p></div>
      <label>Your influencer<select value={creator.id} onChange={event => { if (current.current === key && data?.influencers.some(row => row.id === event.target.value)) { accepted.current = null; onSelect(event.target.value); } }}>{data?.influencers.map(row => <option value={row.id} key={row.id}>{row.name}</option>)}</select></label>
    </div>
    <ol className="creator-route" aria-label="Your creation journey">{["Influencer", "Content", "Post", "Results"].map((name, index) => <li key={name} aria-current={next?.step === index + 1 ? "step" : undefined}><span>{index + 1}</span><strong>{name}</strong><small>{index === 0 ? ready && setup.character.has_reference ? "Profile & appearance saved" : "Profile saved" : index === 1 ? `${runs.length} recent ${runs.length === 1 ? "story" : "stories"}` : index === 2 ? "Exact content review required" : "Actual post observations"}</small></li>)}</ol>
    <section className="creator-next surface" aria-label="Your next step"><div className="creator-next-copy"><span className="eyebrow">{loading ? "CHECKING YOUR SAVED WORK" : "YOUR NEXT STEP"}</span>
      <h2>{loading ? "Opening your influencer…" : next?.heading ?? "Let’s reconnect your influencer."}</h2><p>{next?.description ?? "Check their saved setup before continuing."}</p>
      {error && <p className="notice error" role="alert">{error}</p>}
      {next && <button className="button primary" disabled={next.action.kind !== "story" && !operator} onClick={continueJourney}>{next.label}<Icon name="arrow" size={17}/></button>}
      {!loading && !ready && <button className="button primary" onClick={() => { if (current.current !== key) return; accepted.current?.controller.abort(); accepted.current = null; setSetup(null); setReload(value => value + 1); }}>Retry influencer</button>}
      {ready && !setup.character.has_reference && !setup.dependencies.character_generation_available && <p className="creator-availability">Profile saved. Automatic character creation is not enabled yet. You can prepare text stories; this placeholder is not a generated face.</p>}
      {ready && setup.research.status !== "READY" && <p className="creator-availability">Automatic topic research needs supported sources for this category and country. The story screen explains what is available.</p>}
    </div><div className="creator-next-identity"><Avatar session={session!} creator={{ ...creator, portrait_available: ready && setup.character.has_reference }} large/><strong>{creator.name}</strong><span>{countryName(creator.target_country)} · {creator.language.toUpperCase()}</span><button className="text-button" disabled={!ready} onClick={() => act(() => onSetup(creator))}>Edit appearance & voice<Icon name="arrow" size={14}/></button></div></section>
    <div className="creator-home-tools"><button className="button secondary" disabled={!ready || !operator} onClick={() => act(() => onContent(creator.id), true)}>New story<Icon name="plus" size={16}/></button><button className="text-button" disabled={!ready} onClick={() => act(() => onChannels(creator.id))}>Social accounts<Icon name="link" size={16}/></button><button className="text-button" disabled={!ready} onClick={() => act(() => onInsights(creator.id))}>View results<Icon name="chart" size={16}/></button><button className="text-button" disabled={!operator || !data?.creationEnabled} onClick={onCreate}>Create new influencer<Icon name="plus" size={15}/></button></div>
    {!!runs.length && <section className="creator-recent"><div className="section-heading"><h2>Recent stories for {creator.name}</h2><span className="small muted">Saved work, ready to continue</span></div><div className="creator-story-list">{[...runs].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at)).slice(0, 3).map(run => <button key={run.id} disabled={!ready} onClick={() => act(() => onStory(run))}><span className="creator-story-icon"><Icon name="layers" size={22}/></span><span><strong>{run.title || "Untitled story"}</strong><small>{new Date(run.updated_at).toLocaleDateString()}</small></span><span className={`pill ${stateTone(run.state)}`}>{label(run.state)}</span><Icon name="arrow" size={17}/></button>)}</div></section>}
    <details className="creator-explainer"><summary>How do I build toward brand partnerships?</summary><p>Create a consistent influencer, publish useful content, then use actual audience results to build a portfolio. Media OS currently helps with content and supported posting; it does not find sponsors, negotiate endorsements or track creator earnings.</p></details>
  </div>;
}
