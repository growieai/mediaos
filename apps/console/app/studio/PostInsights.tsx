"use client";
import { useEffect, useRef, useState } from "react";
import Icon from "./Icons";
import { request, type Session } from "./types";
const metricNames = ["reach", "saved", "shares", "comments", "follows", "views", "likes"] as const;
type Metric = typeof metricNames[number];
type Post = { publish_run_id: string; workflow_run_id: string; influencer_id: string; influencer_name: string; title: string; platform: "INSTAGRAM"; username: string; post_id: string; published_at: string; observation_status: "OBSERVED" | "NOT_OBSERVED"; snapshot_id: string | null; captured_at: string | null; provenance: "PLATFORM" | null; metrics: Record<Metric, number | null>; definitions: Partial<Record<Metric, string>> };
type Insights = { schema_version: 1; posts: Post[]; limit: 50; network_performed: false; notice: string };
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === "object" && !Array.isArray(value);
const uuid = (value: unknown) => typeof value === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
const timestamp = (value: unknown) => typeof value === "string" && Number.isFinite(Date.parse(value));
export function checkedPostInsights(value: unknown): Insights {
  if (!object(value) || value.schema_version !== 1 || value.limit !== 50 || value.network_performed !== false || typeof value.notice !== "string" || !Array.isArray(value.posts) || value.posts.length > 50) throw new Error("The saved post insights could not be validated.");
  const ids = new Set<string>();
  for (const item of value.posts) {
    if (!object(item) || !uuid(item.publish_run_id) || ids.has(String(item.publish_run_id)) || !uuid(item.workflow_run_id) || !uuid(item.influencer_id) || typeof item.influencer_name !== "string" || typeof item.title !== "string" || item.platform !== "INSTAGRAM" || typeof item.username !== "string" || typeof item.post_id !== "string" || !/^[0-9]{1,64}$/.test(item.post_id) || !timestamp(item.published_at) || !["OBSERVED", "NOT_OBSERVED"].includes(String(item.observation_status)) || !object(item.metrics) || !object(item.definitions) || !metricNames.every(name => item.metrics && ((item.metrics as Record<string, unknown>)[name] === null || Number.isSafeInteger((item.metrics as Record<string, unknown>)[name]) && Number((item.metrics as Record<string, unknown>)[name]) >= 0)) || !Object.entries(item.definitions).every(([name, definition]) => metricNames.includes(name as Metric) && typeof definition === "string")) throw new Error("A saved post observation could not be validated.");
    if (item.observation_status === "OBSERVED" ? !uuid(item.snapshot_id) || !timestamp(item.captured_at) || item.provenance !== "PLATFORM" : item.snapshot_id !== null || item.captured_at !== null || item.provenance !== null || Object.values(item.metrics).some(n => n !== null)) throw new Error("The post metrics are not linked to a saved platform observation.");
    for (const name of metricNames) if (item.metrics[name] !== null && (typeof item.definitions[name] !== "string" || !(item.definitions[name] as string).trim())) throw new Error("A post counter is missing its saved platform definition.");
    ids.add(String(item.publish_run_id));
  }
  return value as Insights;
}
export default function PostInsights({ session, onOpenStory, influencerId, onCreateContent }: { session: Session; onOpenStory: (workflowId: string) => void; influencerId?: string; onCreateContent?: () => void }) {
  const [data, setData] = useState<Insights | null>(null); const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const [generation, setGeneration] = useState(0);
  const scope = `${session.tenant}:${session.token}:${influencerId ?? "all"}`; const current = useRef(scope); current.current = scope;
  const accepted = useRef<{ scope: string; controller: AbortController; data: Insights } | null>(null); const [savedScope, setSavedScope] = useState("");
  useEffect(() => {
    const controller = new AbortController(); accepted.current = null; setData(null); setSavedScope(""); setLoading(true); setError("");
    void request<unknown>(session, "studio/post-insights", "GET", undefined, controller.signal).then(value => {
      if (controller.signal.aborted || current.current !== scope) return;
      const saved = checkedPostInsights(value); accepted.current = { scope, controller, data: saved }; setData(saved); setSavedScope(scope);
    }).catch(cause => { if (!controller.signal.aborted && current.current === scope) setError(cause instanceof Error ? cause.message : "Could not load saved observations."); }).finally(() => { if (!controller.signal.aborted && current.current === scope) setLoading(false); });
    return () => { controller.abort(); if (accepted.current?.controller === controller) accepted.current = null; };
  }, [scope, generation]);
  const ready = savedScope === scope && data;
  const posts = ready ? data.posts.filter(post => influencerId === undefined || post.influencer_id === influencerId) : [];
  function currentData() { const active = accepted.current; return ready && active && active.scope === scope && current.current === scope && !active.controller.signal.aborted && active.data === data ? active : null; }
  function open(post: Post) { const active = currentData(); if (!active || !active.data.posts.includes(post) || influencerId !== undefined && post.influencer_id !== influencerId) return; onOpenStory(post.workflow_run_id); }
  function createContent() { if (currentData()) onCreateContent?.(); }
  return <section aria-label="Published post insights"><div className="section-heading"><div><span className="eyebrow">AFTER PUBLISHING</span><h2>Your posts. Their actual results.</h2></div><button className="button secondary" disabled={loading} onClick={() => { if (current.current !== scope) return; accepted.current?.controller.abort(); accepted.current = null; setSavedScope(""); setLoading(true); setGeneration(value => value + 1); }}>Refresh saved insights</button></div>
    <p className="muted">See how your published Instagram posts performed. Results show the latest saved platform observation.</p>
    {loading && <p role="status">Loading your saved post results…</p>}{error && <p role="alert" className="notice error">{error}</p>}
    {ready && <>{!posts.length ? <div className="surface insights-empty"><Icon name="chart" size={36}/><h3>No confirmed posts yet.</h3><p>Create a post, review the finished content, then publish it to a connected account. Its results will appear here after the platform confirms the post and an observation is saved.</p>{onCreateContent && <button className="button primary" onClick={createContent}>Create content<Icon name="arrow" size={15}/></button>}<small>Actual platform results only. Missing metrics stay unknown.</small></div> : <div className="post-insights-grid">{posts.map(post => <article className="surface post-insight" key={post.publish_run_id}><span className="eyebrow">{post.platform} · @{post.username}</span><h3>{post.title}</h3><p>{post.influencer_name} · Posted {new Date(post.published_at).toLocaleString()}</p><dl className="post-metrics">{metricNames.map(name => <div key={name}><dt title={post.definitions[name]}>{name === "saved" ? "Saves" : name[0].toUpperCase() + name.slice(1)}</dt><dd>{post.metrics[name] === null ? "—" : post.metrics[name].toLocaleString()}</dd></div>)}</dl><p className="small muted">{post.captured_at ? `Observed ${new Date(post.captured_at).toLocaleString()}. Counters reflect that observation’s definitions and time.` : "Posted, but no platform observation has been saved yet. Unavailable counters remain unknown."}</p><button className="button secondary" onClick={() => open(post)}>Open post & insights<Icon name="arrow" size={15}/></button></article>)}</div>}<details className="evidence-details"><summary>About these results</summary><p className="small muted">{data.notice}</p></details></>}
  </section>;
}
