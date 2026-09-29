"use client";
import { useEffect, useRef, useState } from "react";
import { accountRequest, SignInRequired } from "../studio/types";
import styles from "./login.module.css";

export default function LoginForm() {
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [confirmation, setConfirmation] = useState("");
  const [setupToken, setSetupToken] = useState<string | null>(null); const [error, setError] = useState(""); const [checking, setChecking] = useState(true); const [busy, setBusy] = useState(false); const [resetHelp, setResetHelp] = useState(false); const [unavailable, setUnavailable] = useState(false);
  const abort = useRef<AbortController | null>(null); const lock = useRef(false); const generation = useRef(0); const setup = useRef<string | null>(null);
  useEffect(() => {
    const consume = () => {
      if (!window.location.hash.startsWith("#setup=")) return false;
      generation.current += 1; abort.current?.abort(); abort.current = new AbortController(); lock.current = false; setBusy(false); setPassword(""); setConfirmation("");
      const token = new URLSearchParams(window.location.hash.slice(1)).get("setup");
      window.history.replaceState(null, "", "/login"); setChecking(false); setUnavailable(false);
      if (token && /^[a-zA-Z0-9_-]{20,512}$/.test(token)) { setup.current = token; setSetupToken(token); setError(""); }
      else { setup.current = null; setSetupToken(null); setError("This setup link is invalid. Ask your administrator for a fresh link."); }
      return true;
    };
    if (!consume() && !setup.current) void restore();
    window.addEventListener("hashchange", consume);
    return () => { generation.current += 1; abort.current?.abort(); window.removeEventListener("hashchange", consume); };
  }, []);
  async function restore() {
    const current = ++generation.current; abort.current?.abort(); const controller = new AbortController(); abort.current = controller; setChecking(true); setUnavailable(false);
    try { const identity = await accountRequest("session", undefined, controller.signal); if (identity && !controller.signal.aborted && current === generation.current) window.location.replace("/app"); }
    catch (cause) { if (!controller.signal.aborted && current === generation.current && !(cause instanceof SignInRequired)) { setUnavailable(true); setError("Sign-in is temporarily unavailable. Please try again."); } }
    finally { if (!controller.signal.aborted && current === generation.current) setChecking(false); }
  }
  async function connect() {
    if (lock.current || checking || unavailable) return;
    if (setupToken && (Array.from(password).length < 15 || new TextEncoder().encode(password).length > 72 || password.includes("\0"))) { setError("Choose at least 15 characters and no more than 72 UTF-8 bytes. A memorable passphrase works well."); return; }
    if (setupToken && password !== confirmation) { setError("The passwords do not match."); return; }
    const current = ++generation.current; abort.current?.abort(); const controller = new AbortController(); abort.current = controller; lock.current = true; setBusy(true); setError("");
    try {
      const identity = await accountRequest(setupToken ? "setup" : "login", setupToken ? { token: setupToken, password } : { email: email.trim(), password }, controller.signal);
      if (identity && !controller.signal.aborted && current === generation.current) { setPassword(""); setConfirmation(""); setup.current = null; setSetupToken(null); window.location.replace("/app"); }
    } catch (cause) { if (!controller.signal.aborted && current === generation.current) { setPassword(""); setConfirmation(""); setError(cause instanceof Error ? cause.message : "Could not sign in. Please try again."); } }
    finally { if (!controller.signal.aborted && current === generation.current) { lock.current = false; setBusy(false); } }
  }
  return <main className={styles.shell}><section className={styles.card}><a className={styles.brand} href="/">media<span>os</span></a><div className={styles.eyebrow}>YOUR CREATOR WORKSPACE</div><h1>{setupToken ? "Make yourself at home." : "Welcome back."}</h1><p>{setupToken ? "Create a password to activate your invited account." : "Sign in to create, review and share your next story."}</p>
    {checking ? <p role="status">Checking your saved session…</p> : unavailable ? <><p className={styles.error} role="alert">{error}</p><button className={styles.submit} onClick={() => void restore()}>Try again</button></> : <form className={styles.form} onSubmit={event => { event.preventDefault(); void connect(); }}><fieldset className={styles.fields} disabled={busy}>
      {!setupToken && <label>Email address<input autoFocus type="email" required autoComplete="username" maxLength={254} value={email} onChange={event => setEmail(event.target.value)}/></label>}
      <label>{setupToken ? "Create password" : "Password"}<input autoFocus={!!setupToken} required type="password" autoComplete={setupToken ? "new-password" : "current-password"} maxLength={128} value={password} onChange={event => setPassword(event.target.value)}/></label>
      {setupToken && <><p>Use a unique passphrase of at least 15 characters, within 72 UTF-8 bytes.</p><label>Confirm password<input required type="password" autoComplete="new-password" maxLength={128} value={confirmation} onChange={event => setConfirmation(event.target.value)}/></label></>}
      {error && <p className={styles.error} role="alert">{error}</p>}<button className={styles.submit} type="submit">{busy ? "Opening workspace…" : setupToken ? "Create password & sign in" : "Sign in"}</button>
    </fieldset></form>}
    {!setupToken && !checking && !unavailable && <button className={styles.secondary} disabled={busy} onClick={() => setResetHelp(value => !value)}>Forgot password?</button>}
    {resetHelp && <p className={styles.notice} role="status">Contact your workspace administrator for a new password setup link. Password reset emails are not available yet.</p>}
    <p className={styles.foot}>Invited accounts only. <a href="/privacy">Privacy</a> · <a href="/terms">Terms</a><br/>Sign out when using a shared device.</p>
  </section></main>;
}
