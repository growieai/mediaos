const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../app/api/internal/[...path]/route.ts"), "utf8");
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
const loaded = { exports: {} };
new Function("require", "module", "exports", compiled)(() => ({}), loaded, loaded.exports);
const proxy = loaded.exports;
const run = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const hash = "b".repeat(64);
const cookie = "__Host-mediaos_session=" + "x".repeat(40);
const preview = (phase = "IMAGE", block = "fact_one", digest = hash) => `generated-visual-runs/${run}/preview/${phase}/${block}/${digest}`;
async function request(route, method = "GET", headers = { Cookie: cookie }, query = "") {
  const value = new Request(`https://mediaos.example.test/api/internal/${route}${query}`, { method, headers, ...(method === "POST" ? { body: "{}" } : {}) });
  value.nextUrl = new URL(value.url);
  return proxy[method](value, { params: Promise.resolve({ path: route.split("/") }) });
}
async function withUpstream(work) {
  const previous = { fetch: global.fetch, origin: process.env.AUTH_PUBLIC_ORIGIN }; const calls = [];
  process.env.AUTH_PUBLIC_ORIGIN = "https://mediaos.example.test";
  const state = { mime: "image/png", bytes: "offline private preview", length: null, status: 200 };
  global.fetch = async (...args) => { calls.push(args); return new Response(state.bytes, { status: state.status, headers: { "Content-Type": state.mime, "Set-Cookie": "unsafe=discard", "Content-Disposition": "inline; filename=scene.png", ...(state.length === null ? {} : { "Content-Length": state.length }) } }); };
  try { await work(state, calls); }
  finally { global.fetch = previous.fetch; if (previous.origin === undefined) delete process.env.AUTH_PUBLIC_ORIGIN; else process.env.AUTH_PUBLIC_ORIGIN = previous.origin; }
}

for (const mime of ["image/png", "image/jpeg", "image/webp"]) test(`private generated IMAGE proxy accepts exact underscore block route and ${mime}`, async () => withUpstream(async (state, calls) => {
  state.mime = mime; const response = await request(preview());
  assert.equal(response.status, 200); assert.equal(response.headers.get("Content-Type"), mime); assert.equal(response.headers.get("Cache-Control"), "no-store"); assert.equal(response.headers.get("X-Content-Type-Options"), "nosniff"); assert.equal(response.headers.get("Set-Cookie"), null); assert.equal(await response.text(), state.bytes);
  assert.equal(calls.length, 1); assert.ok(calls[0][0].endsWith(`/v1/${preview()}`)); assert.equal(calls[0][1].headers.Cookie, cookie); assert.equal(calls[0][1].headers.Authorization, undefined); assert.equal(calls[0][1].cache, "no-store"); assert.equal(calls[0][1].redirect, "manual");
}));

test("private generated VIDEO proxy accepts only an exact MP4 phase response", async () => withUpstream(async state => {
  state.mime = "video/mp4"; const response = await request(preview("VIDEO")); assert.equal(response.status, 200); assert.equal(response.headers.get("Content-Type"), "video/mp4"); assert.equal(response.headers.get("Cache-Control"), "no-store");
  assert.equal((await request(preview("IMAGE"))).status, 502);
  for (const mime of ["image/png", "image/jpeg", "image/webp", "audio/mpeg", "text/html"]) { state.mime = mime; assert.equal((await request(preview("VIDEO"))).status, 502); }
}));

test("generated preview paths reject wrong phase, hash, shape or block before upstream access", async () => withUpstream(async (_state, calls) => {
  for (const route of [preview("image"), preview("AUDIO"), preview("IMAGE", "Fact_one"), preview("IMAGE", "_fact"), preview("IMAGE", "a".repeat(51)), preview("IMAGE", "fact_one", "B".repeat(64)), preview("IMAGE", "fact_one", "b".repeat(63)), preview("IMAGE", "fact_one", "invalid"), preview() + "/extra", preview().split("/").slice(0, -1).join("/"), preview().replace(run, "not_a_uuid"), preview("IMAGE", "fact.one"), preview("IMAGE", "%2e%2e")]) {
    const response = await request(route); assert.equal(response.status, 400, route); assert.equal(response.headers.get("Cache-Control"), "no-store");
  }
  assert.equal(calls.length, 0);
}));

test("generated private previews require authentication and reject all queries and cross-origin cookie mutation", async () => withUpstream(async (_state, calls) => {
  assert.equal((await request(preview(), "GET", {})).status, 401);
  assert.equal((await request(preview(), "GET", { Cookie: cookie }, "?export=true")).status, 400);
  assert.equal((await request(preview(), "GET", { Cookie: cookie }, "?phase=VIDEO")).status, 400);
  assert.equal((await request(preview(), "POST", { Cookie: cookie, Origin: "https://evil.example.test" })).status, 403);
  assert.equal(calls.length, 0);
}));

for (const mime of ["image/png", "image/jpeg", "image/webp"]) test(`generated ${mime} preview has the same 20 MB declared bound`, async () => withUpstream(async (state, calls) => {
  state.mime = mime; state.length = "20000001"; const response = await request(preview()); assert.equal(response.status, 502); assert.match(await response.text(), /supported size limit/); assert.equal(calls.length, 1);
}));

test("generated image streams enforce 20 MB even when Content-Length is absent", async () => withUpstream(async state => {
  state.bytes = new Uint8Array(20000001); const response = await request(preview()); assert.equal(response.status, 502); assert.match(await response.text(), /supported size limit/);
}));

test("private preview JSON failures retain upstream status without returning cookies", async () => withUpstream(async state => {
  state.mime = "application/json"; state.status = 409; state.bytes = JSON.stringify({ detail: "Exact saved preview unavailable" }); const response = await request(preview()); assert.equal(response.status, 409); assert.equal(response.headers.get("Set-Cookie"), null); assert.deepEqual(await response.json(), { detail: "Exact saved preview unavailable" });
}));
