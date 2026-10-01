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
function protectedStudio(accountRequest) {
  const stubs = Object.fromEntries(["Modal", "Avatar", "InfluencerSetup", "PostInsights", "CreatorWizard", "SourceComposer", "ContentDetail", "Channels", "Discovery", "AgentWorkspace", "AgentTeam", "Billing", "PlatformProfiles", "TestingGuide"].map(name => [`./${name}`, { default: () => null }]));
  return mount(load("studio/CreatorStudio.tsx", { "./Icons": { default: () => null, categoryIcon: {} }, ...stubs, "./types": { ...types, accountRequest, request: async (_session, route) => ({ context: privateData.identity, "studio/overview": privateData.overview, "studio/influencers": { influencers: [], creation_enabled: true }, "studio/categories": { categories: [] }, "social/connections": privateData.accounts, "social/dependencies": {} })[route] } }), { protectedAccount: identity });
}
test("protected product never renders an anonymous shell or browser bearer form during restoration", async () => withWindow(async ({ locations }) => {
  const pending = deferred(); const host = protectedStudio(async () => pending.promise);
  try { assert.match(text(host.tree), /Opening your workspace/); assert.equal(elements(host.tree).filter(node => node.type === "nav").length, 0); assert.ok(!text(host.tree).includes("Advanced access")); pending.reject(new types.SignInRequired()); await host.settle(); assert.deepEqual(locations, ["/login"]); assert.ok(!text(host.tree).includes("Create new")); }
  finally { host.unmount(); }
}));
test("revoked cookie signal immediately clears protected workspace and redirects to fixed sign-in", async () => withWindow(async ({ locations, listeners }) => {
  const host = protectedStudio(async () => identity);
  try { await host.settle(); assert.match(text(host.tree), /Welcome to Private workspace/); listeners.get("mediaos:session-expired")({ detail: { tenant: "unrelated" } }); assert.equal(locations.length, 0);
    listeners.get("mediaos:session-expired")({ detail: { tenant: identity.tenant_id } }); host.render(); assert.deepEqual(locations, ["/login"]); assert.ok(!text(host.tree).includes("Private workspace")); assert.equal(elements(host.tree).filter(node => node.type === "nav").length, 0);
  } finally { host.unmount(); }
}));
test("session revalidation outage hides product while preserving a recovery action", async () => withWindow(async ({ locations, listeners }) => {
  let available = true; const host = protectedStudio(async () => { if (!available) throw new Error("network details"); return identity; });
  try { await host.settle(); available = false; listeners.get("focus")(); await host.settle(); assert.equal(locations.length, 0); assert.match(text(host.tree), /connection was interrupted/); assert.ok(!text(host.tree).includes("Private workspace")); assert.equal(elements(host.tree).filter(node => node.type === "nav").length, 0); }
  finally { host.unmount(); }
}));
test("logout failure exposes only retry and successful revocation redirects away from product", async () => withWindow(async ({ locations }) => {
  let failure = true; const host = protectedStudio(async action => { if (action === "logout") { if (failure) throw new Error("network"); return null; } return identity; });
  try { await host.settle(); elements(host.tree).find(node => node.props["aria-label"] === "Sign out / switch access").props.onClick(); await host.settle(); assert.equal(locations.length, 0); assert.ok(!text(host.tree).includes("Private workspace")); assert.match(text(host.tree), /Retry sign out/); failure = false; elements(host.tree).find(node => node.type === "button" && text(node) === "Retry sign out").props.onClick(); await host.settle(); assert.deepEqual(locations, ["/login"]); }
  finally { host.unmount(); }
}));
