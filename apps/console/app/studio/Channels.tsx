"use client";
import { useEffect, useRef, useState } from "react";
import Icon from "./Icons";
import { currentConnections, request, type Accounts, type Influencer, type Session } from "./types";
export default function Channels({ session, creators, accounts, dependencies, admin, refresh, initialCreatorId, onSelectCreator }: { session: Session; creators: Influencer[]; accounts: Accounts; dependencies: Record<string, boolean>; admin: boolean; refresh: () => Promise<void>; initialCreatorId?: string; onSelectCreator?: (id: string) => void }) {
  const initialSelection = initialCreatorId === undefined ? creators[0]?.id ?? "" : creators.some(creator => creator.id === initialCreatorId) ? initialCreatorId : "";
  const [creatorId, setCreatorId] = useState(initialSelection); const [authorization, setAuthorization] = useState<{ scope: string; url: string } | null>(null); const [message, setMessage] = useState(""); const [busy, setBusy] = useState(false);
  const controller = useRef<AbortController | null>(null); const lock = useRef(false);
  const ready = ["connect_enabled", "app_configured", "vault_configured"].every(key => dependencies[key] === true);
  const ownedCreators = JSON.stringify(creators.map(creator => creator.id));
  const selectedCreatorId = creators.some(creator => creator.id === creatorId) ? creatorId : "";
  const scope = `${session.tenant}:${session.token}:${creatorId}:${initialCreatorId ?? "default"}:${ownedCreators}:${admin}:${ready}`;
  const currentScope = useRef(scope); currentScope.current = scope;
  useEffect(() => { setCreatorId(initialSelection); }, [session.tenant, session.token, initialCreatorId]);
  useEffect(() => { setCreatorId(previous => creators.some(creator => creator.id === previous) ? previous : initialSelection); }, [ownedCreators, initialSelection]);
  useEffect(() => {
    const abort = new AbortController(); controller.current = abort; lock.current = false;
    setAuthorization(null); setMessage(""); setBusy(false);
    return () => abort.abort();
  }, [scope]);
  const current = currentConnections(accounts).filter(connection => connection.influencer_id === selectedCreatorId);
  function selectCreator(value: string) {
    const abort = controller.current;
    if (currentScope.current !== scope || !abort || abort.signal.aborted || !creators.some(creator => creator.id === value)) return;
    setCreatorId(value); setAuthorization(null);
    onSelectCreator?.(value);
  }
  async function refreshAccounts() {
    const abort = controller.current;
    const active = () => currentScope.current === scope && controller.current === abort && !!abort && !abort.signal.aborted;
    if (!active()) return;
    setMessage("");
    try { await refresh(); }
    catch (cause) { if (active()) setMessage(cause instanceof Error ? cause.message : "Could not refresh connected accounts."); }
  }
  async function connect() {
    const abort = controller.current;
    const active = () => currentScope.current === scope && controller.current === abort && !!abort && !abort.signal.aborted;
    if (lock.current || !admin || !ready || !selectedCreatorId || !active()) return;
    lock.current = true; setBusy(true); setMessage(""); setAuthorization(null);
    try {
      const result = await request<{ authorization_url: string }>(session, "social/connect", "POST", { influencer_id: selectedCreatorId }, abort?.signal);
      const url = new URL(result.authorization_url);
      if (url.protocol !== "https:" || url.hostname !== "www.instagram.com" || url.pathname !== "/oauth/authorize" || url.port || url.username || url.password) throw new Error("The authorization destination could not be verified.");
      if (active()) setAuthorization({ scope, url: url.href });
    } catch (error) { if (active()) setMessage(error instanceof Error ? error.message : "Could not start account connection."); }
    finally { if (active()) { lock.current = false; setBusy(false); } }
  }
  return <><div className="page-heading"><div><span className="eyebrow">POST TO YOUR AUDIENCE</span><h1>Connect your social account.</h1><p>Choose the account your influencer will post to. You review each post before it goes live.</p></div><button className="button secondary" disabled={busy} onClick={() => void refreshAccounts()}>Refresh accounts</button></div>
    <div className="channel-layout"><section className="surface channel-card"><div className="channel-brand"><span className="instagram-icon"><Icon name="instagram" size={30}/></span><div><h2>Instagram</h2><p>Professional accounts · Carousel publishing</p></div><span className={`pill ${current.length ? "success" : "neutral"}`}>{current.length ? `${current.length} connected` : "Not connected"}</span></div>
      {current.map(row => <div className="connected-account" key={row.id}><Icon name="check"/><div><strong>@{row.username}</strong><p>{creators.find(creator => creator.id === row.influencer_id)?.name ?? "Workspace influencer"}</p></div><span className="pill success">Connected</span></div>)}
      <div className="channel-connect"><h3>{current.length ? "Add another account" : "Connect Instagram"}</h3><p className="muted">Continue to Instagram to authorize your professional account. You won’t need to share your password here.</p><label>Influencer<select value={selectedCreatorId} disabled={busy} onChange={event => selectCreator(event.target.value)}>{!selectedCreatorId && <option value="">{creators.length ? "Choose your influencer" : "Create an influencer first"}</option>}{creators.map(creator => <option value={creator.id} key={creator.id}>{creator.name}</option>)}</select></label>
        <button className="button primary" disabled={busy || !ready || !admin || !selectedCreatorId} onClick={() => void connect()}><Icon name="instagram" size={18}/>{busy ? "Preparing secure connection…" : "Connect Instagram"}</button>
        {authorization?.scope === scope && <a className="button primary" href={authorization.url} target="_blank" rel="noopener noreferrer">Continue securely to Instagram<Icon name="arrow" size={16}/></a>}
        {(!ready || !admin) && <p className="notice small">{!ready ? "Instagram connection is not available yet. The platform administrator needs to activate it; your influencer and content stay saved." : "Ask your workspace administrator to connect this account. You can continue creating content."}</p>}
        {message && <p role="alert" className="notice error">{message}</p>}
      </div>
    </section><aside className="surface publishing-guide"><span className="eyebrow">THE PUBLISHING FLOW</span><h2>Creative control.<br/>All the way through.</h2>{[["01", "Create", "Build a sourced carousel with your influencer’s point of view."], ["02", "Review", "Approve the content, then the exact rendered design."], ["03", "Publish", "Check the account, images and caption. Authorize and send the post."]].map(([number, title, description]) => <div className="guide-step" key={number}><span>{number}</span><div><strong>{title}</strong><p>{description}</p></div></div>)}<div className="notice"><Icon name="shield"/><span>Connecting an account does not publish anything.</span></div></aside></div>
    <div className="format-strip"><Icon name="layers"/><div><strong>Built for the format.</strong><p>Carousel exports are 1080 × 1350. Speaking-video composition is vertical; video publishing and additional networks are not connected yet.</p></div></div>
  </>;
}
