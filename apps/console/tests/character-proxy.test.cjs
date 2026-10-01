const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const compiled = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../app/api/internal/[...path]/route.ts"), "utf8"), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
const moduleValue = { exports: {} }; new Function("require", "module", "exports", compiled)(() => ({}), moduleValue, moduleValue.exports);
const uuid = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const create = `studio/influencers/${uuid}/character-runs`;
const cookie = "__Host-mediaos_session=" + "x".repeat(40);
async function call(route, method = "POST", size = 0, headers = { Cookie: cookie, Origin: "https://mediaos.example.test" }) {
  const value = new Request(`https://mediaos.example.test/api/internal/${route}`, { method, headers, ...(method === "POST" ? { body: "x".repeat(size) } : {}) }); value.nextUrl = new URL(value.url);
  return moduleValue.exports[method](value, { params: Promise.resolve({ path: route.split("/") }) });
}
async function upstream(work) {
  const previous = { fetch: global.fetch, origin: process.env.AUTH_PUBLIC_ORIGIN }; const calls = []; const state = { mime: "application/json", bytes: "{}", size: null };
  process.env.AUTH_PUBLIC_ORIGIN = "https://mediaos.example.test";
  global.fetch = async (...args) => { calls.push(args); return new Response(state.bytes, { headers: { "Content-Type": state.mime, ...(state.size ? { "Content-Length": state.size } : {}) } }); };
  try { await work(state, calls); } finally { global.fetch = previous.fetch; if (previous.origin === undefined) delete process.env.AUTH_PUBLIC_ORIGIN; else process.env.AUTH_PUBLIC_ORIGIN = previous.origin; }
}
test("only an authenticated exact character submission can pass a larger bounded image body", async () => upstream(async (_state, calls) => {
  assert.equal((await call(create, "POST", 300000)).status, 200); assert.equal(calls.length, 1);
  for (const route of ["workflow-runs", create + "/extra", create.replace(uuid, "invalid"), `studio/character-runs/${uuid}/review`]) assert.equal((await call(route, "POST", 300000)).status, 413);
  assert.equal((await call(create, "POST", 7 * 1024 * 1024 + 1)).status, 413);
  assert.equal((await call(create, "POST", 300000, {})).status, 401);
  assert.equal((await call(create, "POST", 300000, { Cookie: cookie, Origin: "https://evil.example.test" })).status, 403);
  assert.equal(calls.length, 1);
}));
test("character preview has a strict private PNG contract and bounded bytes", async () => upstream(async (state) => {
  const route = `studio/character-runs/${uuid}/portrait`; state.mime = "image/png"; state.bytes = "offline fixture";
  const ok = await call(route, "GET"); assert.equal(ok.status, 200); assert.equal(ok.headers.get("Cache-Control"), "no-store"); assert.equal(ok.headers.get("X-Content-Type-Options"), "nosniff");
  for (const mime of ["image/jpeg", "image/webp", "video/mp4", "audio/mpeg", "text/html"]) { state.mime = mime; assert.equal((await call(route, "GET")).status, 502); }
  state.mime = "image/png"; state.size = "10485761"; assert.equal((await call(route, "GET")).status, 502);
}));
