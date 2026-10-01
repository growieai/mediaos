const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const compiled = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../app/api/internal/[...path]/route.ts"), "utf8"), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
const moduleValue = { exports: {} }; new Function("require", "module", "exports", compiled)(() => ({}), moduleValue, moduleValue.exports);
const proxy = moduleValue.exports;
const influencer = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const catalog = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const character = "cccccccc-cccc-4ccc-8ccc-cccccccccccc";
const visual = "dddddddd-dddd-4ddd-8ddd-dddddddddddd";
const key = "e".repeat(64);
const route = `influencers/${influencer}/voice-options/${key}/preview`;
const pins = `?catalog_version_id=${catalog}&character_config_version_id=${character}&visual_config_version_id=${visual}`;
const cookie = "__Host-mediaos_session=" + "x".repeat(40);
async function request(endpoint = route, query = pins, headers = { Cookie: cookie }) { const req = new Request(`https://workspace.example.test/api/internal/${endpoint}${query}`, { headers }); req.nextUrl = new URL(req.url); return proxy.GET(req, { params: Promise.resolve({ path: endpoint.split("/") }) }); }
async function upstream(work) {
  const previous = { fetch: global.fetch, origin: process.env.AUTH_PUBLIC_ORIGIN }; const calls = []; const state = { mime: "audio/mpeg", bytes: "offline saved sample", status: 200, length: null };
  process.env.AUTH_PUBLIC_ORIGIN = "https://workspace.example.test";
  global.fetch = async (...args) => { calls.push(args); return new Response(state.bytes, { status: state.status, headers: { "Content-Type": state.mime, "Set-Cookie": "unsafe=discard", ...(state.length === null ? {} : { "Content-Length": state.length }) } }); };
  try { await work(state, calls); }
  finally { global.fetch = previous.fetch; if (previous.origin === undefined) delete process.env.AUTH_PUBLIC_ORIGIN; else process.env.AUTH_PUBLIC_ORIGIN = previous.origin; }
}

test("voice proxy forwards only exact authenticated pinned sample with private response headers", async () => upstream(async (state, calls) => {
  const response = await request(); assert.equal(response.status, 200); assert.equal(response.headers.get("Content-Type"), "audio/mpeg"); assert.equal(response.headers.get("Cache-Control"), "no-store"); assert.equal(response.headers.get("X-Content-Type-Options"), "nosniff"); assert.equal(response.headers.get("Set-Cookie"), null); assert.equal(await response.text(), state.bytes); assert.equal(calls.length, 1); assert.ok(calls[0][0].endsWith(`/v1/${route}${pins}`)); assert.equal(calls[0][1].headers.Cookie, cookie); assert.equal(calls[0][1].redirect, "manual");
}));

test("pre-portrait samples require catalogue and character pins without inventing a visual UUID", async () => upstream(async (_state, calls) => {
  assert.equal((await request(route, `?catalog_version_id=${catalog}&character_config_version_id=${character}`)).status, 200); assert.equal(calls.length, 1); assert.ok(!calls[0][0].includes("visual_config_version_id"));
}));

test("voice proxy rejects malformed keys, routes and revision queries before upstream access", async () => upstream(async (_state, calls) => {
  for (const endpoint of [route.replace(key, "provider-id"), route.replace(key, key.toUpperCase()), route.replace(influencer, "not-a-uuid"), route + "/extra", `influencers/${influencer}/voice-options/preview`]) assert.equal((await request(endpoint)).status, 400, endpoint);
  for (const query of ["", `?catalog_version_id=${catalog}`, `?character_config_version_id=${character}`, pins + "&export=true", pins + `&catalog_version_id=${catalog}`, `?catalog_version_id=old&character_config_version_id=${character}`, `?catalog_version_id=${catalog}&character_config_version_id=${character}&visual_config_version_id=null`]) assert.equal((await request(route, query)).status, 400, query);
  assert.equal(calls.length, 0);
}));

test("voice proxy requires authentication and never widens preview queries for other endpoints", async () => upstream(async (_state, calls) => {
  assert.equal((await request(route, pins, {})).status, 401); assert.equal((await request(`influencers/${influencer}/voice-options`, pins)).status, 400); assert.equal((await request(`media-runs/${influencer}/audio/${key}`, pins)).status, 400); assert.equal(calls.length, 0);
}));

test("voice proxy accepts typed failures but rejects arbitrary binary content", async () => upstream(async state => {
  state.mime = "application/json"; state.status = 409; state.bytes = JSON.stringify({ detail: "Reviewed catalogue has changed" }); const failed = await request(); assert.equal(failed.status, 409); assert.deepEqual(await failed.json(), { detail: "Reviewed catalogue has changed" });
  state.status = 200;
  for (const mime of ["text/html", "image/png", "image/jpeg", "video/mp4", "application/zip"]) { state.mime = mime; assert.equal((await request()).status, 502); }
}));

test("voice proxy enforces declared and streamed 12 MB preview bounds", async () => upstream(async state => {
  state.length = "12000001"; assert.equal((await request()).status, 502); state.length = null; state.bytes = new Uint8Array(12000001); assert.equal((await request()).status, 502);
}));
