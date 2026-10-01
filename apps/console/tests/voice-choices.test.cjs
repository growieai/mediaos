// Saved catalogue samples and guarded selection only; no provider or database calls.
const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const keys = ["a", "b", "c"].map(letter => letter.repeat(64));
const session = { tenant: id(1), token: "offline-authentication-fixture" };
function catalog(changes = {}) { return { schema_version: 1, influencer_id: id(2), character_config_version_id: id(3), visual_config_version_id: id(4), catalog_version_id: id(5), available: true, notice: null, recommended_voice_key: keys[0], selection: null, options: ["Warm storyteller", "Clear guide", "Bright host"].map((label, index) => ({ voice_key: keys[index], label, description: "A reviewed speaking style for the saved character.", language: "en", accent: "Neutral international English", preview_available: true, recommended: index === 0, reasons: ["Matches the saved conversational tone."], quality_notes: ["Audition names and pronunciation in the actual script."] })), ...changes }; }
function button(host, label) { const node = elements(host.tree).find(item => item.type === "button" && text(item).trim() === label); assert.ok(node, label); return node; }
function click(host, label) { button(host, label).props.onClick(); host.render(); }
function pick(host, index) { const radio = elements(host.tree).filter(node => node.type === "input" && node.props.type === "radio")[index]; assert.ok(radio); radio.props.onChange(); host.render(); }
function environment(saved = catalog(), props = {}) {
  const original = { fetch: global.fetch, create: URL.createObjectURL, revoke: URL.revokeObjectURL };
  const calls = [], samples = [], refreshed = [], created = [], revoked = [];
  const state = { saved, jsonOverride: null, sampleOverride: null };
  const request = async (_session, endpoint, method = "GET", body, signal) => {
    const call = { endpoint, method, body, signal }; calls.push(call);
    if (state.jsonOverride) { const value = await state.jsonOverride(call); if (value !== undefined) return value; }
    if (method === "GET") return structuredClone(state.saved);
    if (endpoint.endsWith("/voice-selection")) { const option = state.saved.options.find(value => value.voice_key === body.voice_key); state.saved.selection = { voice_key: option.voice_key, label: option.label, profile_id: id(8) }; return { profile_id: id(8), label: option.label }; }
    throw new Error("Unexpected synthetic route");
  };
  global.fetch = async (endpoint, options) => { samples.push({ endpoint, options }); return state.sampleOverride ? state.sampleOverride(endpoint, options) : new Response("offline saved audio sample", { headers: { "Content-Type": "audio/mpeg" } }); };
  URL.createObjectURL = blob => { const url = `blob:voice-fixture-${created.length}`; created.push({ blob, url }); return url; };
  URL.revokeObjectURL = url => revoked.push(url);
  const component = load("studio/VoiceChoices.tsx", { "./types": { request } });
  const initial = { session, influencerId: id(2), influencerName: "Creator", characterConfigVersionId: id(3), visualConfigVersionId: id(4), onSaved: async () => refreshed.push(true), ...props };
  const host = mount(component, initial);
  return { host, props: initial, state, calls, samples, refreshed, created, revoked, close() { host.unmount(); global.fetch = original.fetch; URL.createObjectURL = original.create; URL.revokeObjectURL = original.revoke; } };
}

test("three descriptive cards preselect the recommendation without spending or loading audio", async () => {
  const v = environment();
  try { await v.host.settle(); const radios = elements(v.host.tree).filter(node => node.type === "input" && node.props.type === "radio"); assert.equal(radios.length, 3); assert.equal(radios[0].props.checked, true); assert.equal(radios[1].props.checked, false); assert.match(text(v.host.tree), /Recommended for your character/); assert.match(text(v.host.tree), /English · Neutral international English/); assert.match(text(v.host.tree), /Matches the saved conversational tone/); assert.match(text(v.host.tree), /does not generate speech, spend on video or approve media/); assert.ok(!text(v.host.tree).includes(keys[0])); assert.ok(!elements(v.host.tree).some(node => node.type === "a")); assert.equal(v.samples.length, 0); assert.ok(v.calls.every(call => call.method === "GET")); }
  finally { v.close(); }
});

test("explicit save pins catalogue, character, portrait and choice; saving the existing voice does nothing", async () => {
  const v = environment();
  try { await v.host.settle(); click(v.host, "Save speaking voice"); await v.host.settle(); assert.deepEqual(v.calls.filter(call => call.method === "POST").map(call => call.body), [{ catalog_version_id: id(5), character_config_version_id: id(3), visual_config_version_id: id(4), voice_key: keys[0] }]); assert.equal(v.refreshed.length, 1); assert.match(text(v.host.tree), /Saved Warm storyteller for Creator/); assert.equal(button(v.host, "Save voice change").props.disabled, true); click(v.host, "Save voice change"); await v.host.settle(); assert.equal(v.calls.filter(call => call.method === "POST").length, 1); pick(v.host, 1); click(v.host, "Save voice change"); await v.host.settle(); assert.equal(v.state.saved.selection.voice_key, keys[1]); assert.equal(v.samples.length, 0); assert.ok(v.calls.every(call => !/execute|audition|media-profiles|spend-policy/.test(call.endpoint))); }
  finally { v.close(); }
});

test("an already saved choice remains selected even when another voice is recommended", async () => {
  const v = environment(catalog({ selection: { voice_key: keys[1], label: "Clear guide", profile_id: id(8) } }));
  try { await v.host.settle(); assert.equal(elements(v.host.tree).filter(node => node.type === "input")[1].props.checked, true); assert.match(text(v.host.tree), /Saved speaking voice: Clear guide/); assert.equal(button(v.host, "Save voice change").props.disabled, true); }
  finally { v.close(); }
});

test("reviewed partial catalogues and unknown accents remain honest without fabricated extra voices", async () => {
  const saved = catalog(); saved.options = saved.options.slice(0, 2); saved.options[0].accent = null; saved.options[0].reasons = Array.from({ length: 6 }, (_, index) => `Reviewed fit reason ${index + 1}.`);
  const v = environment(saved);
  try { await v.host.settle(); assert.equal(elements(v.host.tree).filter(node => node.type === "input" && node.props.type === "radio").length, 2); assert.match(text(v.host.tree), /Two reviewed voices are available/); assert.match(text(v.host.tree), /Accent not specified in catalogue/); assert.equal(button(v.host, "Save speaking voice").props.disabled, false); assert.match(text(v.host.tree), /Reviewed fit reason 3/); assert.ok(!text(v.host.tree).includes("Reviewed fit reason 4")); }
  finally { v.close(); }
});

test("saved audio loads only after listening, through authenticated exact version pins and an owned blob", async () => {
  const v = environment();
  try { await v.host.settle(); click(v.host, "Listen to Warm storyteller"); await v.host.settle(); assert.equal(v.samples.length, 1); const url = new URL(v.samples[0].endpoint, "https://workspace.invalid"); assert.equal(url.pathname, `/api/internal/influencers/${id(2)}/voice-options/${keys[0]}/preview`); assert.equal(url.searchParams.get("catalog_version_id"), id(5)); assert.equal(url.searchParams.get("character_config_version_id"), id(3)); assert.equal(url.searchParams.get("visual_config_version_id"), id(4)); assert.equal(v.samples[0].options.headers.Authorization, `Bearer ${session.token}`); assert.equal(v.samples[0].options.credentials, "same-origin"); assert.equal(v.samples[0].options.cache, "no-store"); const audio = elements(v.host.tree).find(node => node.type === "audio"); assert.ok(audio.props.src.startsWith("blob:")); assert.equal(audio.props.preload, "none"); assert.equal(v.created[0].blob.type, "audio/mpeg"); assert.ok(v.calls.every(call => call.method === "GET")); click(v.host, "Listen to Clear guide"); await v.host.settle(); assert.ok(v.revoked.includes(v.created[0].url)); }
  finally { v.close(); }
});

test("voice samples remain comparable before a portrait exists, while save is disabled", async () => {
  const v = environment(catalog({ visual_config_version_id: null }), { visualConfigVersionId: null });
  try { await v.host.settle(); assert.equal(button(v.host, "Save speaking voice").props.disabled, true); click(v.host, "Save speaking voice"); assert.ok(v.calls.every(call => call.method === "GET")); click(v.host, "Listen to Warm storyteller"); await v.host.settle(); assert.equal(new URL(v.samples[0].endpoint, "https://workspace.invalid").searchParams.has("visual_config_version_id"), false); assert.ok(elements(v.host.tree).some(node => node.type === "audio")); assert.match(text(v.host.tree), /Save the current character reference/); }
  finally { v.close(); }
});

test("a removed player's late error cannot clear another voice's current sample", async () => {
  const v = environment();
  try { await v.host.settle(); click(v.host, "Listen to Warm storyteller"); await v.host.settle(); const prior = elements(v.host.tree).find(node => node.type === "audio").props.onError; click(v.host, "Listen to Clear guide"); await v.host.settle(); const audio = elements(v.host.tree).find(node => node.type === "audio"); prior(); v.host.render(); assert.equal(elements(v.host.tree).find(node => node.type === "audio").props.src, audio.props.src); assert.ok(!v.revoked.includes(audio.props.src)); audio.props.onError(); v.host.render(); assert.ok(!elements(v.host.tree).some(node => node.type === "audio")); assert.ok(v.revoked.includes(audio.props.src)); }
  finally { v.close(); }
});

test("empty reviewed catalogue explains platform availability without requesting IDs, prices or external sites", async () => {
  const v = environment(catalog({ available: false, catalog_version_id: null, recommended_voice_key: null, options: [] }));
  try { await v.host.settle(); assert.match(text(v.host.tree), /Platform support will connect the voice catalogue/); assert.match(text(v.host.tree), /continue setting up topics/); assert.ok(!elements(v.host.tree).some(node => ["input", "a", "audio"].includes(node.type))); assert.ok(!text(v.host.tree).includes("voice ID")); }
  finally { v.close(); }
});

test("a read-only reviewer can listen while voice selection is denied locally", async () => {
  const v = environment(catalog(), { canSave: false });
  try { await v.host.settle(); assert.equal(button(v.host, "Save speaking voice").props.disabled, true); click(v.host, "Save speaking voice"); await v.host.settle(); assert.ok(v.calls.every(call => call.method === "GET")); click(v.host, "Listen to Warm storyteller"); await v.host.settle(); assert.ok(elements(v.host.tree).some(node => node.type === "audio")); assert.match(text(v.host.tree), /An operator or administrator can save/); }
  finally { v.close(); }
});

for (const [name, mutate] of [
  ["wrong influencer", value => value.influencer_id = id(99)],
  ["changed character", value => value.character_config_version_id = id(99)],
  ["changed portrait", value => value.visual_config_version_id = id(99)],
  ["provider ID as key", value => value.options[0].voice_key = "provider-voice-id"],
  ["duplicate keys", value => value.options[1].voice_key = keys[0]],
  ["missing recommendation", value => value.options[0].recommended = false],
  ["wrong recommendation", value => value.recommended_voice_key = keys[1]],
  ["unreviewed fourth voice", value => value.options.push({ ...value.options[0], voice_key: "d".repeat(64) })],
]) test(`invalid voice catalogue cannot save or play: ${name}`, async () => {
  const saved = catalog(); mutate(saved); const v = environment(saved);
  try { await v.host.settle(); assert.ok(elements(v.host.tree).some(node => node.props.role === "alert")); assert.ok(!elements(v.host.tree).some(node => node.type === "input")); assert.equal(v.samples.length, 0); assert.ok(v.calls.every(call => call.method === "GET")); }
  finally { v.close(); }
});

test("stale selected-choice handlers cannot write after a choice changes or refresh", async () => {
  const v = environment();
  try { await v.host.settle(); const old = button(v.host, "Save speaking voice").props.onClick; pick(v.host, 1); old(); await v.host.settle(); assert.ok(v.calls.every(call => call.method === "GET")); const selected = button(v.host, "Save speaking voice").props.onClick; click(v.host, "Refresh voice choices"); selected(); await v.host.settle(); selected(); await v.host.settle(); assert.ok(v.calls.every(call => call.method === "GET")); }
  finally { v.close(); }
});

test("selection mutation is single-flight and unmounted completion cannot refresh another workspace", async () => {
  const v = environment(); const pending = deferred();
  try { await v.host.settle(); v.state.jsonOverride = call => call.method === "POST" ? pending.promise : undefined; const save = button(v.host, "Save speaking voice").props.onClick; save(); save(); v.host.render(); assert.equal(v.calls.filter(call => call.method === "POST").length, 1); v.host.unmount(); pending.resolve({}); await v.host.settle(); assert.equal(v.refreshed.length, 0); }
  finally { v.close(); }
});

test("old-tenant responses and saved samples never enter a new voice scope", async () => {
  const v = environment(); const pending = deferred();
  try { await v.host.settle(); v.state.sampleOverride = () => pending.promise; const oldSave = button(v.host, "Save speaking voice").props.onClick; click(v.host, "Listen to Warm storyteller"); v.host.render({ ...v.props, session: { ...session, tenant: id(20), token: "new-fixture" } }); pending.resolve(new Response("old audio", { headers: { "Content-Type": "audio/mpeg" } })); await v.host.settle(); oldSave(); await v.host.settle(); assert.equal(v.created.length, 0); assert.ok(!elements(v.host.tree).some(node => node.type === "audio")); assert.ok(v.calls.every(call => call.method === "GET")); }
  finally { v.close(); }
});

for (const [name, response] of [
  ["HTML response", () => new Response("not audio", { headers: { "Content-Type": "text/html" } })],
  ["empty MP3", () => new Response("", { headers: { "Content-Type": "audio/mpeg" } })],
  ["oversized declared audio", () => new Response("small", { headers: { "Content-Type": "audio/mpeg", "Content-Length": "12000001" } })],
  ["oversized streamed audio", () => new Response(new Uint8Array(12000001), { headers: { "Content-Type": "audio/mpeg" } })],
]) test(`invalid saved sample is not played: ${name}`, async () => {
  const v = environment();
  try { await v.host.settle(); v.state.sampleOverride = response; click(v.host, "Listen to Warm storyteller"); await v.host.settle(); assert.ok(elements(v.host.tree).some(node => node.props.role === "alert")); assert.equal(v.created.length, 0); assert.ok(!elements(v.host.tree).some(node => node.type === "audio")); }
  finally { v.close(); }
});

test("failed save requires refreshed authoritative selection before another write", async () => {
  const v = environment();
  try { await v.host.settle(); v.state.jsonOverride = call => { if (call.method === "POST") throw new Error("Refresh the saved selection before retrying"); }; click(v.host, "Save speaking voice"); await v.host.settle(); assert.equal(button(v.host, "Save speaking voice").props.disabled, true); click(v.host, "Save speaking voice"); await v.host.settle(); assert.equal(v.calls.filter(call => call.method === "POST").length, 1); click(v.host, "Refresh voice choices"); await v.host.settle(); assert.equal(button(v.host, "Save speaking voice").props.disabled, false); }
  finally { v.close(); }
});

test("strict effect replay loads current choices without previews or mutations", async () => {
  const v = environment();
  try { v.host.replayEffects(); await v.host.settle(); assert.equal(button(v.host, "Save speaking voice").props.disabled, false); assert.equal(v.samples.length, 0); assert.ok(v.calls.every(call => call.method === "GET")); }
  finally { v.close(); }
});

test("one-click continuation saves the recommendation then waits for authoritative selection and parent refresh", async () => {
  const confirmed = deferred(), parent = deferred(), continued = [];
  const v = environment(catalog(), { onContinue: () => continued.push(true), onSaved: async () => parent.promise });
  try {
    await v.host.settle(); assert.ok(v.calls.every(call => call.method === "GET"));
    v.state.jsonOverride = call => call.method === "GET" && v.calls.some(value => value.method === "POST") ? confirmed.promise : undefined;
    click(v.host, "Save voice & continue"); await v.host.settle();
    assert.deepEqual(v.calls.filter(call => call.method === "POST").map(call => call.body), [{ catalog_version_id: id(5), character_config_version_id: id(3), visual_config_version_id: id(4), voice_key: keys[0] }]); assert.equal(continued.length, 0);
    confirmed.resolve(structuredClone(v.state.saved)); await v.host.settle(); assert.equal(continued.length, 0);
    parent.resolve(); await v.host.settle(); assert.equal(continued.length, 1); assert.equal(v.samples.length, 0); assert.ok(v.calls.every(call => !/execute|audition|media-profiles|spend-policy/.test(call.endpoint)));
  } finally { v.close(); }
});

test("an already current voice continues after verification without another selection write", async () => {
  const continued = [], v = environment(catalog({ selection: { voice_key: keys[1], label: "Clear guide", profile_id: id(8) } }), { onContinue: () => continued.push(true) });
  try { await v.host.settle(); click(v.host, "Continue to topics"); await v.host.settle(); assert.equal(continued.length, 1); assert.equal(v.refreshed.length, 1); assert.equal(v.calls.length, 2); assert.ok(v.calls.every(call => call.method === "GET")); click(v.host, "Continue to topics"); await v.host.settle(); assert.equal(continued.length, 1); assert.equal(v.calls.length, 2); }
  finally { v.close(); }
});

test("one-click continuation preserves an explicit changed choice instead of resetting to the recommendation", async () => {
  const continued = [], v = environment(catalog({ selection: { voice_key: keys[0], label: "Warm storyteller", profile_id: id(8) } }), { onContinue: () => continued.push(true) });
  try { await v.host.settle(); pick(v.host, 2); click(v.host, "Save voice & continue"); await v.host.settle(); assert.equal(v.calls.find(call => call.method === "POST").body.voice_key, keys[2]); assert.equal(v.state.saved.selection.voice_key, keys[2]); assert.equal(continued.length, 1); }
  finally { v.close(); }
});

test("failed combined selection cannot continue or automatically repeat its write", async () => {
  const continued = [], v = environment(catalog(), { onContinue: () => continued.push(true) });
  try { await v.host.settle(); v.state.jsonOverride = call => { if (call.method === "POST") throw new Error("Selection conflict; refresh current voice"); }; click(v.host, "Save voice & continue"); await v.host.settle(); assert.equal(continued.length, 0); assert.equal(button(v.host, "Save voice & continue").props.disabled, true); click(v.host, "Save voice & continue"); await v.host.settle(); assert.equal(v.calls.filter(call => call.method === "POST").length, 1); assert.match(text(v.host.tree), /Selection conflict/); }
  finally { v.close(); }
});

test("changed authoritative selection or pinned configuration and a failed parent refresh prevent combined navigation", async () => {
  for (const phase of ["selection", "catalogue", "portrait", "character", "parent"]) {
    const continued = [], v = environment(catalog(), { onContinue: () => continued.push(true), ...(phase === "parent" ? { onSaved: async () => { throw new Error("Saved setup could not be refreshed"); } } : {}) });
    try { await v.host.settle(); if (phase !== "parent") v.state.jsonOverride = call => {
      if (call.method !== "GET" || !v.calls.some(value => value.method === "POST")) return;
      const value = structuredClone(v.state.saved);
      if (phase === "selection") value.selection = { voice_key: keys[1], label: "Clear guide", profile_id: id(8) };
      else value[{ catalogue: "catalog_version_id", portrait: "visual_config_version_id", character: "character_config_version_id" }[phase]] = id(99);
      return value;
    }; click(v.host, "Save voice & continue"); await v.host.settle(); assert.equal(continued.length, 0); assert.ok(elements(v.host.tree).some(node => node.props.role === "alert")); assert.equal(button(v.host, phase === "parent" ? "Continue to topics" : "Save voice & continue").props.disabled, true); }
    finally { v.close(); }
  }
});

for (const phase of ["POST", "selection GET", "parent refresh"]) test(`combined navigation rejects a changed permission scope during ${phase}`, async () => {
  const pending = deferred(), continued = [], v = environment(catalog(), { onContinue: () => continued.push(true), ...(phase === "parent refresh" ? { onSaved: async () => pending.promise } : {}) });
  try { await v.host.settle(); v.state.jsonOverride = call => phase === "POST" && call.method === "POST" || phase === "selection GET" && call.method === "GET" && v.calls.some(value => value.method === "POST") ? pending.promise : undefined; click(v.host, "Save voice & continue"); await v.host.settle(); v.host.render({ ...v.props, canSave: false }); pending.resolve(phase === "selection GET" ? structuredClone(v.state.saved) : {}); await v.host.settle(); assert.equal(continued.length, 0); assert.ok(!elements(v.host.tree).some(node => node.type === "button" && text(node) === "Save voice & continue")); }
  finally { v.close(); }
});

test("double-click and captured refresh or choice handlers cannot duplicate or interrupt combined selection", async () => {
  const pending = deferred(), continued = [], v = environment(catalog(), { onContinue: () => continued.push(true) });
  try { await v.host.settle(); const refresh = button(v.host, "Refresh voice choices").props.onClick, radio = elements(v.host.tree).filter(node => node.type === "input")[1].props.onChange, next = button(v.host, "Save voice & continue").props.onClick; v.state.jsonOverride = call => call.method === "POST" ? pending.promise : undefined; next(); next(); refresh(); radio(); v.host.render(); assert.equal(v.calls.filter(call => call.method === "POST").length, 1); assert.equal(v.calls[1].signal.aborted, false); assert.equal(elements(v.host.tree).filter(node => node.type === "input")[0].props.checked, true); v.state.saved.selection = { voice_key: keys[0], label: "Warm storyteller", profile_id: id(8) }; pending.resolve({}); await v.host.settle(); assert.equal(continued.length, 1); next(); await v.host.settle(); assert.equal(v.calls.filter(call => call.method === "POST").length, 1); assert.equal(continued.length, 1); }
  finally { v.close(); }
});

test("already-saved continuation is single-flight while authoritative verification is pending", async () => {
  const pending = deferred(), continued = [], v = environment(catalog({ selection: { voice_key: keys[0], label: "Warm storyteller", profile_id: id(8) } }), { onContinue: () => continued.push(true) });
  try { await v.host.settle(); v.state.jsonOverride = () => pending.promise; const next = button(v.host, "Continue to topics").props.onClick; next(); next(); await v.host.settle(); assert.equal(v.calls.length, 2); assert.equal(continued.length, 0); assert.ok(v.calls.every(call => call.method === "GET")); pending.resolve(structuredClone(v.state.saved)); await v.host.settle(); assert.equal(continued.length, 1); }
  finally { v.close(); }
});

for (const [name, saved, props] of [
  ["read-only role", catalog(), { canSave: false }],
  ["missing portrait", catalog({ visual_config_version_id: null }), { visualConfigVersionId: null }],
  ["unavailable catalogue", catalog({ available: false, catalog_version_id: null, recommended_voice_key: null, options: [] }), {}],
]) test(`topic exploration does not imply a saved voice or video readiness: ${name}`, async () => {
  const continued = [], v = environment(saved, { ...props, onContinue: () => continued.push(true) });
  try { await v.host.settle(); assert.match(text(v.host.tree), /does not complete voice setup or make video generation ready/); const next = button(v.host, "Explore topics only").props.onClick; next(); next(); await v.host.settle(); assert.equal(continued.length, 1); assert.ok(v.calls.every(call => call.method === "GET")); assert.equal(v.samples.length, 0); }
  finally { v.close(); }
});

test("a captured exploration action cannot navigate a newly authorized scope", async () => {
  const continued = [], v = environment(catalog(), { canSave: false, onContinue: () => continued.push(true) });
  try { await v.host.settle(); const old = button(v.host, "Explore topics only").props.onClick; v.host.render({ ...v.props, session: { ...session, tenant: id(20), token: "new-offline-scope" } }); old(); await v.host.settle(); old(); await v.host.settle(); assert.equal(continued.length, 0); assert.ok(v.calls.every(call => call.method === "GET")); }
  finally { v.close(); }
});

test("stale combined choice and unmounted confirmation cannot navigate", async () => {
  const pending = deferred(), continued = [], v = environment(catalog(), { onContinue: () => continued.push(true) });
  try { await v.host.settle(); const old = button(v.host, "Save voice & continue").props.onClick; pick(v.host, 1); old(); await v.host.settle(); assert.ok(v.calls.every(call => call.method === "GET")); v.state.jsonOverride = call => call.method === "GET" && v.calls.some(value => value.method === "POST") ? pending.promise : undefined; click(v.host, "Save voice & continue"); await v.host.settle(); v.host.unmount(); pending.resolve(structuredClone(v.state.saved)); await v.host.settle(); assert.equal(continued.length, 0); }
  finally { v.close(); }
});
