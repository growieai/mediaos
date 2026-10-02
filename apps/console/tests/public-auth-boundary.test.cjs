const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, change, submit, deferred } = require("./component-harness.cjs");

function exported(file, dependencies = {}) {
  const source = fs.readFileSync(path.join(__dirname, "../app", file), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText;
  const result = { exports: {} };
  new Function("require", "module", "exports", code)(name => dependencies[name] || {}, result, result.exports);
  return result.exports;
}
const { verifyServerSession } = exported("auth/session.ts");
const types = exported("studio/types.ts");
const identity = { email: "operator@example.test", tenant_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", tenant_name: "Private workspace", roles: ["OPERATOR"], expires_at: new Date(Date.now() + 3600000).toISOString() };
const cookie = "__Host-mediaos_session=" + "x".repeat(64);
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
async function configured(work) {
  const previous = { origin: process.env.AUTH_PUBLIC_ORIGIN, api: process.env.INTERNAL_API_URL };
  process.env.AUTH_PUBLIC_ORIGIN = "https://mediaos.example.test"; process.env.INTERNAL_API_URL = "http://api:8000";
  try { await work(); } finally { for (const [key, value] of [["AUTH_PUBLIC_ORIGIN", previous.origin], ["INTERNAL_API_URL", previous.api]]) { if (value === undefined) delete process.env[key]; else process.env[key] = value; } }
}
test("server workspace gate accepts only an API-verified session and forwards no other credentials", async () => configured(async () => {
  const calls = []; const result = await verifyServerSession(`analytics=private; ${cookie}; mediaos_session=wrong`, async (...args) => { calls.push(args); return json(identity); });
  assert.deepEqual(result, { status: "authenticated", identity }); assert.equal(calls.length, 1);
  assert.equal(calls[0][0], "http://api:8000/v1/auth/session");
  assert.deepEqual(calls[0][1].headers, { Cookie: cookie, Accept: "application/json" });
  assert.equal(calls[0][1].cache, "no-store"); assert.equal(calls[0][1].redirect, "manual"); assert.ok(calls[0][1].signal instanceof AbortSignal);
}));
for (const value of ["", "mediaos_session=" + "x".repeat(64), cookie + "; " + cookie, "__Host-mediaos_session=bad", "__Host-mediaos_session=" + "x".repeat(513)]) {
  test(`server gate rejects absent, malformed or ambiguous cookie (${value.length})`, async () => configured(async () => {
    let fetched = false; assert.deepEqual(await verifyServerSession(value, async () => { fetched = true; return json(identity); }), { status: "anonymous" }); assert.equal(fetched, false);
  }));
}
for (const status of [401, 403]) test(`forged, revoked or expired session rejected by backend (${status}) never opens workspace`, async () => configured(async () => {
  assert.deepEqual(await verifyServerSession(cookie, async () => json({ detail: "Invalid session" }, status)), { status: "anonymous" });
}));
test("auth outage, redirected backend and invalid identity fail closed as unavailable", async () => configured(async () => {
  for (const response of [() => json({}, 503), () => json({}, 302), () => new Response("html"), () => json({ ...identity, tenant_id: "forged" }), () => json({ ...identity, expires_at: "2000-01-01T00:00:00Z" }), () => json({ ...identity, roles: [] }), () => json({ ...identity, roles: ["OWNER"] }), () => json({ ...identity, roles: ["ADMIN", "ADMIN"] }), () => json({ ...identity, tenant_name: "x".repeat(201) }), () => json({ ...identity, email: "invalid" }), () => json({ ...identity, extra: "not allowed" }), () => json({ ...identity, tenant_name: "x".repeat(33000) }), () => { throw new Error("private network details"); }]) {
    assert.deepEqual(await verifyServerSession(cookie, async () => response()), { status: "unavailable" });
  }
}));
test("server gate refuses unsafe or missing production origin without calling backend", async () => configured(async () => {
  const previous = process.env.NODE_ENV; process.env.NODE_ENV = "production";
  try { for (const origin of ["", "http://public.example", "https://mediaos.example.test/", "https://secret@mediaos.example.test"]) { process.env.AUTH_PUBLIC_ORIGIN = origin; assert.deepEqual(await verifyServerSession(cookie, async () => { throw new Error("must not fetch"); }), { status: "unavailable" }); } }
  finally { process.env.NODE_ENV = previous; }
}));
test("server route redirects anonymously and never renders the product on auth outages", async () => {
  const rendered = []; const component = () => null;
  async function page(check) {
    return exported("app/page.tsx", { "next/headers": { headers: async () => new Headers() }, "next/navigation": { redirect: url => { throw new Error(`REDIRECT:${url}`); } }, "../auth/session": { verifyServerSession: async () => check }, "../studio/CreatorStudio": { default: component }, "../login/login.module.css": { default: {} }, "react/jsx-runtime": { jsx: (type, props) => { rendered.push({ type, props }); return { type, props }; }, jsxs: (type, props) => ({ type, props }) } }).default();
  }
  await assert.rejects(() => page({ status: "anonymous" }), /REDIRECT:\/login/); assert.equal(rendered.length, 0);
  await page({ status: "unavailable" }); assert.ok(!rendered.some(row => row.type === component));
  rendered.length = 0; await page({ status: "authenticated", identity }); assert.equal(rendered[0].type, component); assert.deepEqual(rendered[0].props.protectedAccount, identity);
});

async function withWindow(work, hash = "") {
  const previous = global.window, locations = [], erased = [], listeners = new Map();
  global.window = { location: { hash, pathname: "/login", search: "?next=https://attacker.example", replace: value => locations.push(value) }, history: { replaceState: (...args) => { erased.push(args); global.window.location.hash = ""; } }, addEventListener: (name, listener) => listeners.set(name, listener), removeEventListener: name => listeners.delete(name) };
  try { await work({ locations, erased, listeners }); } finally { global.window = previous; }
}
function login(accountRequest) { return mount(load("login/LoginForm.tsx", { "../studio/types": { ...types, accountRequest }, "./login.module.css": { default: {} } }), {}); }
test("dedicated login uses email/password and always enters the fixed workspace path", async () => withWindow(async ({ locations }) => {
  const calls = []; const host = login(async (action, body) => { calls.push([action, body]); if (action === "session") throw new types.SignInRequired(); return identity; });
  try { await host.settle(); assert.ok(!text(host.tree).includes("Advanced access")); change(host, "Email address", identity.email); change(host, "Password", "private passphrase"); submit(host, 0); await host.settle(); assert.deepEqual(locations, ["/app"]); assert.deepEqual(calls[1], ["login", { email: identity.email, password: "private passphrase" }]); }
  finally { host.unmount(); }
}));
test("setup fragment is removed before requests and an existing account cannot steal the setup flow", async () => withWindow(async ({ locations, erased }) => {
  const calls = []; const host = login(async (...args) => { calls.push(args); return identity; });
  try { assert.equal(calls.length, 0); assert.deepEqual(erased[0], [null, "", "/login"]); assert.match(text(host.tree), /Create password/);
    change(host, "Create password", "A memorable passphrase"); change(host, "Confirm password", "A memorable passphrase"); submit(host, 0); await host.settle(); assert.equal(calls[0][0], "setup"); assert.equal(calls[0][1].token, "x".repeat(64)); assert.deepEqual(locations, ["/app"]);
  } finally { host.unmount(); }
}, "#setup=" + "x".repeat(64)));
test("invalid credentials clear the secret and leave the visitor on sign-in", async () => withWindow(async ({ locations }) => {
  const host = login(async action => { if (action === "session") throw new types.SignInRequired(); throw new Error("Email or password is incorrect."); });
  try { await host.settle(); change(host, "Email address", identity.email); change(host, "Password", "private passphrase"); submit(host, 0); await host.settle(); assert.match(text(host.tree), /Email or password is incorrect/); assert.equal(elements(host.tree).find(node => node.props.autoComplete === "current-password").props.value, ""); assert.equal(locations.length, 0); }
  finally { host.unmount(); }
}));
test("outage never renders product or hides an unknown session behind an anonymous sign-in", async () => withWindow(async ({ locations }) => {
  const host = login(async () => { throw new Error("private connection details"); });
  try { await host.settle(); assert.match(text(host.tree), /temporarily unavailable/); assert.ok(!text(host.tree).includes("private connection details")); assert.equal(elements(host.tree).filter(node => node.type === "form").length, 0); assert.equal(locations.length, 0); }
  finally { host.unmount(); }
}));
test("late login response cannot redirect after unmount", async () => withWindow(async ({ locations }) => {
  const pending = deferred(); const host = login(async action => { if (action === "session") throw new types.SignInRequired(); return pending.promise; });
  await host.settle(); change(host, "Email address", identity.email); change(host, "Password", "private passphrase"); submit(host, 0); host.unmount(); pending.resolve(identity); await host.settle(); assert.deepEqual(locations, []);
}));
test("legacy root invitation keeps the secret in the fragment and strips the original URL", async () => withWindow(async ({ locations, erased }) => {
  global.window.location.pathname = "/"; global.window.location.search = "";
  const host = mount(load("auth/LegacySetupBridge.tsx"), {});
  try { assert.deepEqual(erased[0], [null, "", "/"]); assert.deepEqual(locations, ["/login#setup=" + "x".repeat(64)]); }
  finally { host.unmount(); }
}, "#setup=" + "x".repeat(64)));
test("private workspace and login headers disallow shared caching and indexing", async () => {
  const rules = await exported("../next.config.ts").default.headers();
  for (const route of ["/app/:path*", "/login"]) { const values = Object.fromEntries(rules.find(row => row.source === route).headers.map(row => [row.key, row.value])); assert.match(values["Cache-Control"], /private, no-store/); assert.equal(values["X-Robots-Tag"], "noindex, nofollow"); }
});

const privateData = { identity: { tenant_id: identity.tenant_id, memberships: [{ roles: ["OPERATOR"] }] }, overview: { tenant_id: identity.tenant_id, tenant_name: identity.tenant_name, counts: { influencers: 0, workflow_runs: 0, awaiting_approval: 0 }, workflows: [] }, influencers: [], creationEnabled: true, categories: [], accounts: { connections: [], revocations: [] }, dependencies: {} };
function protectedStudio(accountRequest, request = async (_session, route) => protectedResponse(route)) {
  const stubs = Object.fromEntries(["Modal", "Avatar", "CreatorHome", "InfluencerSetup", "PostInsights", "CreatorWizard", "SourceComposer", "ContentDetail", "Channels", "Discovery", "AgentWorkspace", "AgentTeam", "Billing", "PlatformProfiles", "TestingGuide"].map(name => [`./${name}`, { default: () => null }]));
  return mount(load("studio/CreatorStudio.tsx", { "./Icons": { default: () => null, categoryIcon: {} }, ...stubs, "./types": { ...types, accountRequest, request } }), { protectedAccount: identity });
}
function protectedResponse(route) { return ({ context: privateData.identity, "studio/overview": privateData.overview, "studio/influencers": { influencers: [], creation_enabled: true }, "studio/categories": { categories: [] }, "social/connections": privateData.accounts, "social/dependencies": {} })[route]; }
function workspaceRetry(host) { const button = elements(host.tree).find(node => node.type === "button" && text(node) === "Retry workspace"); assert.ok(button, "retry workspace action exists"); return button; }
function recoverySignOut(host) { const button = elements(host.tree).find(node => node.type === "button" && text(node) === "Sign out"); assert.ok(button, "recovery sign-out action exists"); return button; }
function assertPrivateHidden(host) { assert.ok(!text(host.tree).includes("Private workspace")); assert.equal(elements(host.tree).filter(node => node.type === "nav" || node.type === "form").length, 0); assert.ok(!text(host.tree).includes("Advanced access")); }
async function withRestorationClock(work) {
  const originalSet = global.setTimeout, originalClear = global.clearTimeout, deadlines = new Map();
  global.setTimeout = (callback, delay, ...args) => { if (delay !== 30000) return originalSet(callback, delay, ...args); const handle = {}; deadlines.set(handle, () => callback(...args)); return handle; };
  global.clearTimeout = handle => { if (!deadlines.delete(handle)) originalClear(handle); };
  const clock = { pending: () => deadlines.size, expire: () => { assert.equal(deadlines.size, 1, "one restoration deadline is active"); const [handle, callback] = deadlines.entries().next().value; deadlines.delete(handle); callback(); } };
  try { await work(clock); } finally { global.setTimeout = originalSet; global.clearTimeout = originalClear; }
}
test("protected product never renders an anonymous shell or browser bearer form during restoration", async () => withWindow(async ({ locations }) => {
  const pending = deferred(); const host = protectedStudio(async () => pending.promise);
  try { assert.match(text(host.tree), /Opening your workspace/); assert.equal(elements(host.tree).filter(node => node.type === "nav").length, 0); assert.ok(!text(host.tree).includes("Advanced access")); pending.reject(new types.SignInRequired()); await host.settle(); assert.deepEqual(locations, ["/login"]); assert.ok(!text(host.tree).includes("Create new")); }
  finally { host.unmount(); }
}));
test("revoked cookie signal immediately clears protected workspace and redirects to fixed sign-in", async () => withWindow(async ({ locations, listeners }) => {
  const host = protectedStudio(async () => identity);
  try { await host.settle(); assert.match(text(host.tree), /Private workspace/); listeners.get("mediaos:session-expired")({ detail: { tenant: "unrelated" } }); assert.equal(locations.length, 0);
    listeners.get("mediaos:session-expired")({ detail: { tenant: identity.tenant_id } }); host.render(); assert.deepEqual(locations, ["/login"]); assert.ok(!text(host.tree).includes("Private workspace")); assert.equal(elements(host.tree).filter(node => node.type === "nav").length, 0);
  } finally { host.unmount(); }
}));
test("session revalidation outage hides product while preserving a recovery action", async () => withWindow(async ({ locations, listeners }) => {
  let available = true; const host = protectedStudio(async () => { if (!available) throw new Error("network details"); return identity; });
  try { await host.settle(); available = false; listeners.get("focus")(); await host.settle(); assert.equal(locations.length, 0); assert.match(text(host.tree), /connection was interrupted/); assert.ok(!text(host.tree).includes("Private workspace")); assert.equal(elements(host.tree).filter(node => node.type === "nav").length, 0); }
  finally { host.unmount(); }
}));

for (const failure of ["session", "workspace"]) test(`initial ${failure} restoration failure recovers through a fresh session and complete workspace load`, async () => withWindow(async ({ locations }) => {
  const calls = []; let available = false;
  const host = protectedStudio(async (action, _body, signal) => { calls.push([action, signal]); if (!available && failure === "session") throw new Error("private server details"); return identity; }, async (session, route, _method, _body, signal) => { calls.push([route, signal, session]); if (!available && route === "social/connections") throw new Error("private connector details"); return protectedResponse(route); });
  try {
    await host.settle(); assert.match(text(host.tree), /Workspace temporarily unavailable/); assertPrivateHidden(host); assert.ok(!text(host.tree).includes("private server details")); assert.ok(!text(host.tree).includes("private connector details"));
    const previousSessionCalls = calls.filter(row => row[0] === "session").length; const previousReadCalls = calls.filter(row => row[0] !== "session").length;
    available = true; workspaceRetry(host).props.onClick(); host.render(); assert.match(text(host.tree), /Opening your workspace/); assertPrivateHidden(host);
    await host.settle(); assert.match(text(host.tree), /Private workspace/); assert.equal(calls.filter(row => row[0] === "session").length, previousSessionCalls + 1); assert.equal(calls.filter(row => row[0] !== "session").length, previousReadCalls + 6); assert.equal(locations.length, 0);
    const lastReads = calls.filter(row => row[0] !== "session").slice(-6); assert.ok(lastReads.every(row => row[1] === lastReads[0][1] && row[2].tenant === identity.tenant_id && row[2].token === ""));
  } finally { host.unmount(); }
}));

for (const failure of ["session", "workspace"]) test(`sign-out after failed ${failure} restoration revokes the cookie without a local session and redirects only after success`, async () => withWindow(async ({ locations }) => {
  const pending = deferred(), calls = []; let reads = 0;
  const host = protectedStudio(async (action, body) => {
    calls.push([action, body]);
    if (action === "logout") return pending.promise;
    if (failure === "session") throw new Error("private session details");
    return identity;
  }, async (_session, route) => { reads++; if (route === "studio/influencers") throw new Error("private creator details"); return protectedResponse(route); });
  try {
    await host.settle(); assertPrivateHidden(host); workspaceRetry(host); assert.equal(reads, failure === "session" ? 0 : 6);
    const signOut = recoverySignOut(host).props.onClick;
    signOut(); signOut(); host.render(); await host.settle();
    assert.match(text(host.tree), /Signing out securely/); assertPrivateHidden(host); assert.deepEqual(calls.filter(([action]) => action === "logout"), [["logout", {}]]); assert.deepEqual(locations, []);
    assert.equal(elements(host.tree).filter(node => node.type === "button").length, 0, "no recovery action can race pending revocation");
    assert.ok(!text(host.tree).includes("private session details")); assert.ok(!text(host.tree).includes("private creator details"));
    pending.resolve(null); await host.settle(); assert.deepEqual(locations, ["/login"]); assertPrivateHidden(host);
    assert.equal(reads, failure === "session" ? 0 : 6, "sign-out never fetches private workspace data");
  } finally { host.unmount(); }
}));

test("failed sign-out from unavailable workspace retains only revocation retry and never redirects or restores private data", async () => withWindow(async ({ locations }) => {
  const calls = []; let failRevocation = true, reads = 0;
  const host = protectedStudio(async (action, body) => {
    calls.push([action, body]);
    if (action === "logout") { if (failRevocation) throw new Error("private revocation details"); return null; }
    return identity;
  }, async (_session, route) => { reads++; if (route === "social/connections") throw new Error("private connector details"); return protectedResponse(route); });
  try {
    await host.settle(); const staleWorkspaceRetry = workspaceRetry(host).props.onClick;
    recoverySignOut(host).props.onClick(); await host.settle();
    assertPrivateHidden(host); assert.match(text(host.tree), /Could not confirm server sign-out/); assert.ok(!text(host.tree).includes("private revocation details")); assert.deepEqual(locations, []);
    const retry = elements(host.tree).find(node => node.type === "button" && text(node) === "Retry sign out"); assert.ok(retry);
    assert.equal(elements(host.tree).filter(node => node.type === "button").length, 1, "only retrying revocation remains available");
    staleWorkspaceRetry(); await host.settle(); assert.equal(reads, 6); assert.equal(calls.filter(([action]) => action === "session").length, 1); assertPrivateHidden(host);
    failRevocation = false; retry.props.onClick(); await host.settle();
    assert.deepEqual(calls.filter(([action]) => action === "logout"), [["logout", {}], ["logout", {}]]); assert.deepEqual(locations, ["/login"]); assertPrivateHidden(host);
  } finally { host.unmount(); }
}));

for (const stage of ["session", "workspace"]) test(`recovery sign-out racing a pending ${stage} bootstrap aborts restoration and rejects late data`, async () => withWindow(async ({ locations }) => withRestorationClock(async clock => {
  const pending = deferred(), revocation = deferred(), signals = []; let sessions = 0, reads = 0, logoutCalls = 0;
  const host = protectedStudio(async (action, body, signal) => {
    if (action === "logout") { logoutCalls++; assert.deepEqual(body, {}); return revocation.promise; }
    signals.push(signal); if (++sessions === 1) throw new Error("network");
    return stage === "session" ? pending.promise : identity;
  }, async (_session, route, _method, _body, signal) => { reads++; signals.push(signal); return route === "studio/overview" ? pending.promise : protectedResponse(route); });
  try {
    await host.settle(); const signOut = recoverySignOut(host).props.onClick;
    workspaceRetry(host).props.onClick(); await host.settle(); assert.match(text(host.tree), /Opening your workspace/); assertPrivateHidden(host); assert.equal(clock.pending(), 1);
    signOut(); host.render(); await host.settle(); assert.match(text(host.tree), /Signing out securely/); assert.ok(signals.every(signal => signal.aborted)); assert.equal(clock.pending(), 0); assert.equal(logoutCalls, 1); assert.deepEqual(locations, []);
    // This response ignores the aborted request; it still cannot restore private data.
    pending.resolve(stage === "session" ? identity : { ...privateData.overview, tenant_name: "Stale private workspace" }); await host.settle(); assertPrivateHidden(host); assert.ok(!text(host.tree).includes("Stale private workspace")); assert.equal(reads, stage === "session" ? 0 : 6); assert.deepEqual(locations, []);
    revocation.resolve(null); await host.settle(); assert.deepEqual(locations, ["/login"]); assertPrivateHidden(host);
  } finally { host.unmount(); }
})));

test("revalidation outage recovers only after fresh session and all workspace data pass", async () => withWindow(async ({ locations, listeners }) => {
  let available = true, sessionCalls = 0, readCalls = 0;
  const host = protectedStudio(async () => { sessionCalls++; if (!available) throw new Error("network"); return identity; }, async (_session, route) => { readCalls++; return protectedResponse(route); });
  try {
    await host.settle(); assert.equal(readCalls, 6); available = false; listeners.get("focus")(); await host.settle(); assertPrivateHidden(host); assert.match(text(host.tree), /Workspace temporarily unavailable/);
    available = true; workspaceRetry(host).props.onClick(); host.render(); assertPrivateHidden(host); await host.settle(); assert.match(text(host.tree), /Private workspace/); assert.equal(sessionCalls, 3); assert.equal(readCalls, 12); assert.equal(locations.length, 0);
  } finally { host.unmount(); }
}));

test("failed recovery retains no private or partially fetched data and offers another retry", async () => withWindow(async ({ locations }) => {
  let sessionCalls = 0;
  const host = protectedStudio(async () => { sessionCalls++; return identity; }, async (_session, route) => { if (route === "studio/influencers") throw new Error("private database details"); return protectedResponse(route); });
  try {
    await host.settle(); workspaceRetry(host).props.onClick(); await host.settle(); assert.equal(sessionCalls, 2); assertPrivateHidden(host); assert.match(text(host.tree), /Workspace temporarily unavailable/); assert.ok(!text(host.tree).includes("private database details")); workspaceRetry(host); assert.equal(locations.length, 0);
  } finally { host.unmount(); }
}));

test("failed restoration aborts sibling reads and their late responses cannot replace a recovered scope", async () => withWindow(async ({ locations }) => {
  const pending = deferred(), signals = []; let available = false;
  const host = protectedStudio(async () => identity, async (_session, route, _method, _body, signal) => { signals.push(signal); if (!available && route === "studio/influencers") throw new Error("network"); if (!available && route === "studio/overview") return pending.promise; return protectedResponse(route); });
  try {
    await host.settle(); assertPrivateHidden(host); assert.equal(signals.length, 6); assert.ok(signals.every(signal => signal.aborted));
    available = true; workspaceRetry(host).props.onClick(); await host.settle(); assert.match(text(host.tree), /Private workspace/);
    pending.resolve({ ...privateData.overview, tenant_name: "Stale workspace" }); await host.settle(); assert.ok(!text(host.tree).includes("Stale workspace")); assert.match(text(host.tree), /Private workspace/); assert.equal(locations.length, 0);
  } finally { host.unmount(); }
}));

for (const failure of ["session", "workspace"]) test(`unauthorized ${failure} during retry redirects to fixed login without opening workspace`, async () => withWindow(async ({ locations }) => {
  let retry = false;
  const host = protectedStudio(async () => { if (!retry) throw new Error("network"); if (failure === "session") throw new types.SignInRequired(); return identity; }, async (_session, route) => { if (route === "studio/overview") throw new types.SignInRequired(); return protectedResponse(route); });
  try { await host.settle(); retry = true; workspaceRetry(host).props.onClick(); await host.settle(); assertPrivateHidden(host); assert.deepEqual(locations, ["/login"]); }
  finally { host.unmount(); }
}));

test("restored cookie identity cannot silently change the server-pinned account or tenant", async () => withWindow(async ({ locations }) => {
  let retry = false, readCalls = 0;
  const host = protectedStudio(async () => { if (!retry) throw new Error("network"); return { ...identity, tenant_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", email: "different@example.test" }; }, async (_session, route) => { readCalls++; return protectedResponse(route); });
  try { await host.settle(); retry = true; workspaceRetry(host).props.onClick(); await host.settle(); assertPrivateHidden(host); assert.equal(readCalls, 0); assert.deepEqual(locations, ["/login"]); }
  finally { host.unmount(); }
}));

test("double click cannot start concurrent workspace retries", async () => withWindow(async ({ locations }) => {
  const pending = deferred(); let attempts = 0;
  const host = protectedStudio(async () => { if (++attempts === 1) throw new Error("network"); return pending.promise; });
  try { await host.settle(); const retry = workspaceRetry(host).props.onClick; retry(); retry(); host.render(); assert.equal(attempts, 2); assertPrivateHidden(host); assert.match(text(host.tree), /Opening your workspace/); pending.resolve(identity); await host.settle(); assert.match(text(host.tree), /Private workspace/); assert.equal(locations.length, 0); }
  finally { host.unmount(); }
}));

for (const stage of ["session", "workspace"]) test(`hung ${stage} restoration times out, releases retry and rejects late ignored-abort completion`, async () => withWindow(async ({ locations }) => withRestorationClock(async clock => {
  const hung = deferred(), retrySession = deferred(), signals = []; let sessionCalls = 0, reads = 0, firstAttempt = true;
  const host = protectedStudio(async (_action, _body, signal) => { sessionCalls++; signals.push(signal); if (sessionCalls > 1) return retrySession.promise; return stage === "session" ? hung.promise : identity; }, async (_session, route, _method, _body, signal) => { reads++; signals.push(signal); if (firstAttempt && route === "studio/overview") return hung.promise; return protectedResponse(route); });
  try {
    await host.settle(); assert.match(text(host.tree), /Opening your workspace/); assertPrivateHidden(host); assert.equal(clock.pending(), 1);
    clock.expire(); host.render(); assert.match(text(host.tree), /took too long to respond/); assertPrivateHidden(host); assert.ok(signals.every(signal => signal.aborted)); const retry = workspaceRetry(host).props.onClick;
    firstAttempt = false; retry(); host.render(); assert.equal(sessionCalls, 2); assert.equal(clock.pending(), 1); assertPrivateHidden(host);
    // The timed-out request deliberately ignores AbortSignal. Its eventual finally
    // must not clear the newer retry lock or its deadline.
    hung.resolve(stage === "session" ? identity : { ...privateData.overview, tenant_name: "Stale workspace" }); await host.settle(); retry(); host.render(); assert.equal(sessionCalls, 2); assert.equal(clock.pending(), 1); assertPrivateHidden(host); assert.ok(!text(host.tree).includes("Stale workspace"));
    retrySession.resolve(identity); await host.settle(); assert.match(text(host.tree), /Private workspace/); assert.ok(!text(host.tree).includes("Stale workspace")); assert.equal(clock.pending(), 0); assert.equal(reads, stage === "session" ? 6 : 12); assert.equal(locations.length, 0);
  } finally { host.unmount(); }
})));

test("leaving during hung restoration aborts reads and clears its deadline", async () => withWindow(async ({ locations }) => withRestorationClock(async clock => {
  const pending = deferred(); let signal, reads = 0;
  const host = protectedStudio(async (_action, _body, requestSignal) => { signal = requestSignal; return pending.promise; }, async (_session, route) => { reads++; return protectedResponse(route); });
  await host.settle(); assert.equal(clock.pending(), 1); host.unmount(); assert.ok(signal.aborted); assert.equal(clock.pending(), 0); pending.resolve(identity); await host.settle(); assertPrivateHidden(host); assert.equal(reads, 0); assert.equal(locations.length, 0);
})));

test("restoration deadline is cleared when an ordinary read failure finishes the attempt", async () => withWindow(async ({ locations }) => withRestorationClock(async clock => {
  const host = protectedStudio(async () => identity, async (_session, route) => { if (route === "studio/overview") throw new Error("network"); return protectedResponse(route); });
  try { await host.settle(); assertPrivateHidden(host); workspaceRetry(host); assert.equal(clock.pending(), 0); assert.equal(locations.length, 0); }
  finally { host.unmount(); }
})));

test("late recovery response is discarded after unmount", async () => withWindow(async ({ locations }) => {
  const pending = deferred(); let attempts = 0, signal, reads = 0;
  const host = protectedStudio(async (_action, _body, requestSignal) => { if (++attempts === 1) throw new Error("network"); signal = requestSignal; return pending.promise; }, async (_session, route) => { reads++; return protectedResponse(route); });
  await host.settle(); workspaceRetry(host).props.onClick(); host.render(); host.unmount(); assert.ok(signal.aborted); pending.resolve(identity); await host.settle(); assertPrivateHidden(host); assert.equal(reads, 0); assert.deepEqual(locations, []);
}));

test("late recovery response cannot reopen workspace after sign out", async () => withWindow(async ({ locations, listeners }) => {
  const pending = deferred(); let available = true, recovering = false, recoverySignal, reads = 0;
  const host = protectedStudio(async (action, _body, signal) => { if (action === "logout") return null; if (recovering) { recoverySignal = signal; return pending.promise; } if (!available) throw new Error("network"); return identity; }, async (_session, route) => { reads++; return protectedResponse(route); });
  try {
    await host.settle(); const logout = elements(host.tree).find(node => node.props["aria-label"] === "Sign out / switch access").props.onClick; available = false; listeners.get("focus")(); await host.settle(); recovering = true; workspaceRetry(host).props.onClick(); host.render(); logout(); await host.settle(); assert.ok(recoverySignal.aborted);
    pending.resolve(identity); await host.settle(); assertPrivateHidden(host); assert.equal(reads, 6); assert.deepEqual(locations, ["/login"]); assert.equal(elements(host.tree).filter(node => node.type === "button" && text(node) === "Retry workspace").length, 0);
  } finally { host.unmount(); }
}));

test("invitation supersession aborts pending recovery and late data cannot reopen the workspace", async () => withWindow(async ({ locations, listeners }) => {
  const pending = deferred(); let attempts = 0, signal, reads = 0;
  const host = protectedStudio(async (_action, _body, requestSignal) => { if (++attempts === 1) throw new Error("network"); signal = requestSignal; return pending.promise; }, async (_session, route) => { reads++; return protectedResponse(route); });
  try {
    await host.settle(); workspaceRetry(host).props.onClick(); host.render(); global.window.location.hash = "#setup=" + "z".repeat(64); listeners.get("hashchange")(); host.render(); assert.ok(signal.aborted); pending.resolve(identity); await host.settle(); assertPrivateHidden(host); assert.equal(reads, 0); assert.deepEqual(locations, ["/login#setup=" + "z".repeat(64)]);
  } finally { host.unmount(); }
}));
test("logout failure exposes only retry and successful revocation redirects away from product", async () => withWindow(async ({ locations }) => {
  let failure = true; const host = protectedStudio(async action => { if (action === "logout") { if (failure) throw new Error("network"); return null; } return identity; });
  try { await host.settle(); elements(host.tree).find(node => node.props["aria-label"] === "Sign out / switch access").props.onClick(); await host.settle(); assert.equal(locations.length, 0); assert.ok(!text(host.tree).includes("Private workspace")); assert.match(text(host.tree), /Retry sign out/); failure = false; elements(host.tree).find(node => node.type === "button" && text(node) === "Retry sign out").props.onClick(); await host.settle(); assert.deepEqual(locations, ["/login"]); }
  finally { host.unmount(); }
}));
