// Saved identity -> topics navigation. No provider execution or publishing.
const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const creator = { id: id(1), name: "Creator", target_country: "IN", language: "en", audience: ["Readers"], character_config_version_id: id(2), visual_config_version_id: id(3), portrait_available: false };
const session = { tenant: id(4), token: "offline-test" };
const VoiceChoices = () => null;
function saved() { return { schema_version: 1, influencer_id: creator.id, configuration_version_id: creator.character_config_version_id, target_country: "IN", language: "en", character: { status: "REFERENCE_REQUIRED", has_reference: false, visual_config_version_id: creator.visual_config_version_id, reference_sha256: null, angle_coverage: [], persona: "An openly disclosed virtual creator.", visual_policy: "No generated face.", direction: "A fictional Indian presenter in everyday clothing." }, voice: { status: "NOT_CONFIGURED", current: false, profile_id: null, voice_id: null, model: null }, research: { status: "CONFIGURATION_REQUIRED", country: "IN", notice: "Reviewed sources for this category and country are needed." }, dependencies: { character_generation_available: false, angle_library_available: false, voice_selection_available: false, live_media_enabled: false, elevenlabs_configured: false, heygen_configured: false } }; }
function setup(handler = () => saved()) {
  const calls = [], topics = [], channels = [], insights = [];
  const props = { session, creator, onClose() {}, onTopics: () => topics.push(creator.id), onChannels: () => channels.push(creator.id), onInsights: () => insights.push(creator.id) };
  const component = load("studio/InfluencerSetup.tsx", { "./VoiceChoices": { default: VoiceChoices }, "./CreatorWizard": { targetCountries: ["IN", "ES"] }, "./types": { request: async (...args) => { calls.push(args); return handler(...args); } }, "./Avatar": { default: () => null }, "./Icons": { default: () => null }, "./Modal": { default: () => null } });
  return { host: mount(component, props), props, calls, topics, channels, insights };
}
function button(host, name) { const node = elements(host.tree).find(item => item.type === "button" && text(item).trim() === name); assert.ok(node, name); return node; }
function click(host, name) { button(host, name).props.onClick(); host.render(); }
function continueTopics(host) { const chooser = elements(host.tree).find(node => node.type === VoiceChoices); assert.ok(chooser); chooser.props.onContinue(); host.render(); }

test("creation setup reads only exact saved identity and never asks for source passages", async () => {
  const v = setup(); await v.host.settle();
  assert.equal(v.calls.length, 1); assert.equal(v.calls[0][1], `studio/influencers/${creator.id}/setup`); assert.equal(v.calls[0][2], "GET");
  assert.match(text(v.host.tree), /India/); assert.match(text(v.host.tree), /Character brief saved/); assert.match(text(v.host.tree), /No face has been generated/);
  assert.ok(!text(v.host.tree).includes("Paste your source")); assert.ok(!text(v.host.tree).includes("Stored")); assert.deepEqual(v.topics, []);
  assert.match(text(v.host.tree), /Indian presenter/); v.host.unmount();
});

test("progressive setup connects saved identity to topics, channels and insights without executing anything", async () => {
  const v = setup(); await v.host.settle(); click(v.host, "Continue to voice");
  const chooser = elements(v.host.tree).find(node => node.type === VoiceChoices); assert.ok(chooser); assert.equal(chooser.props.influencerId, creator.id); assert.equal(chooser.props.characterConfigVersionId, creator.character_config_version_id); assert.equal(chooser.props.visualConfigVersionId, creator.visual_config_version_id);
  assert.ok(!elements(v.host.tree).some(node => node.type === "button" && text(node) === "Continue to topics")); continueTopics(v.host); assert.match(text(v.host.tree), /up to five qualified topics/); assert.match(text(v.host.tree), /Reviewed sources/);
  click(v.host, "Find topics for Creator"); click(v.host, "Connect social media"); click(v.host, "View insights");
  assert.deepEqual(v.topics, [creator.id]); assert.deepEqual(v.channels, [creator.id]); assert.deepEqual(v.insights, [creator.id]); assert.equal(v.calls.length, 1);
  assert.match(text(v.host.tree), /cannot guarantee zero revisions/); v.host.unmount();
});

test("actual saved reference and voice are shown without claiming audition or full angle readiness", async () => {
  const s = saved(); Object.assign(s.character, { status: "REFERENCE_READY", has_reference: true, reference_sha256: "a".repeat(64), angle_coverage: ["FRONT"] }); Object.assign(s.voice, { status: "CONFIGURED", current: true, profile_id: id(5), voice_id: "configured-voice", model: "eleven_multilingual_v2" });
  const v = setup(() => s); await v.host.settle(); assert.match(text(v.host.tree), /A saved portrait does not establish a complete angle pack/); assert.match(text(v.host.tree), /Recorded in reference/); click(v.host, "Continue to voice");
  assert.ok(!text(v.host.tree).includes("configured-voice")); assert.ok(!text(v.host.tree).includes("eleven_multilingual_v2")); assert.ok(elements(v.host.tree).some(node => node.type === VoiceChoices)); assert.equal(v.calls.length, 1); v.host.unmount();
});

test("configured provider flags do not claim generation readiness", async () => {
  const s = saved(); s.dependencies.live_media_enabled = true; s.dependencies.elevenlabs_configured = true;
  const v = setup(() => s); await v.host.settle(); click(v.host, "Continue to voice");
  assert.ok(elements(v.host.tree).some(node => node.type === VoiceChoices));
  assert.ok(!text(v.host.tree).includes("Voice execution is enabled")); assert.equal(v.calls.length, 1); v.host.unmount();
});

for (const [name, mutate] of [
  ["wrong influencer", s => s.influencer_id = id(8)],
  ["old character revision", s => s.configuration_version_id = id(8)],
  ["old visual revision", s => s.character.visual_config_version_id = id(8)],
  ["wrong language", s => s.language = "es"],
  ["invalid country", s => s.target_country = "India"],
  ["wrong saved country", s => s.target_country = "ES"],
  ["unknown ISO country", s => s.target_country = "ZZ"],
  ["missing reference hash", s => { s.character.status = "REFERENCE_READY"; s.character.has_reference = true; }],
  ["inconsistent reference state", s => s.character.has_reference = true],
  ["stale speaking voice", s => { s.voice.status = "CONFIGURED"; s.voice.current = false; s.voice.profile_id = id(5); s.voice.voice_id = "voice"; s.voice.model = "model"; }],
  ["missing dependency", s => delete s.dependencies.live_media_enabled],
]) test(`invalid setup fails closed: ${name}`, async () => {
  const s = saved(); mutate(s); const v = setup(() => s); await v.host.settle();
  assert.ok(elements(v.host.tree).some(node => node.props.role === "alert")); assert.ok(!elements(v.host.tree).some(node => node.type === "button" && text(node).startsWith("Find topics"))); assert.deepEqual(v.topics, []); v.host.unmount();
});

test("failed load offers refresh without losing or inventing configuration", async () => {
  let fail = true; const v = setup(() => { if (fail) throw new Error("Not available"); return saved(); }); await v.host.settle();
  assert.match(text(v.host.tree), /Not available/); fail = false; click(v.host, "Refresh setup"); await v.host.settle(); assert.match(text(v.host.tree), /Character brief saved/); assert.equal(v.calls.length, 2); v.host.unmount();
});

test("late old-tenant data and captured topic action cannot open a new identity", async () => {
  const pending = deferred(); const v = setup(() => pending.promise); v.host.render({ ...v.props, session: { tenant: id(20), token: "new-test" }, creator: { ...creator, id: id(21) } });
  pending.resolve(saved()); await v.host.settle(); assert.ok(!text(v.host.tree).includes("Indian presenter")); assert.deepEqual(v.topics, []); v.host.unmount();
  const w = setup(); await w.host.settle(); click(w.host, "Continue to voice"); continueTopics(w.host); const old = button(w.host, "Find topics for Creator").props.onClick;
  w.host.render({ ...w.props, session: { tenant: id(30), token: "new-test" } }); old(); await w.host.settle(); assert.deepEqual(w.topics, []); w.host.unmount();
});

test("an unmounted setup cannot open downstream actions", async () => {
  const v = setup(); await v.host.settle(); click(v.host, "Continue to voice"); continueTopics(v.host); const action = button(v.host, "Find topics for Creator").props.onClick;
  v.host.unmount(); action(); assert.deepEqual(v.topics, []);
});

test("refresh invalidates captured actions even when identity and tenant remain the same", async () => {
  const pending = deferred(); let first = true; const v = setup(() => { if (first) { first = false; return saved(); } return pending.promise; });
  await v.host.settle(); click(v.host, "Continue to voice"); continueTopics(v.host); const prior = button(v.host, "Find topics for Creator").props.onClick;
  click(v.host, "Refresh setup"); prior(); await v.host.settle(); assert.deepEqual(v.topics, []);
  pending.resolve(saved()); await v.host.settle(); prior(); assert.deepEqual(v.topics, []); v.host.unmount();
});

test("combined voice continuation remains valid after authoritative setup refresh replaces the saved payload", async () => {
  const v = setup(); await v.host.settle(); click(v.host, "Continue to voice");
  const chooser = elements(v.host.tree).find(node => node.type === VoiceChoices);
  await chooser.props.onSaved(); v.host.render(); assert.equal(v.calls.length, 2);
  chooser.props.onContinue(); v.host.render(); assert.match(text(v.host.tree), /Choose the next story/); v.host.unmount();
});

test("captured voice continuation cannot cross a parent refresh or unmount", async () => {
  const v = setup(); await v.host.settle(); click(v.host, "Continue to voice");
  const old = elements(v.host.tree).find(node => node.type === VoiceChoices).props.onContinue;
  click(v.host, "Refresh setup"); old(); await v.host.settle(); old(); v.host.render(); assert.ok(!text(v.host.tree).includes("Choose the next story"));
  click(v.host, "Continue to voice"); const current = elements(v.host.tree).find(node => node.type === VoiceChoices).props.onContinue;
  v.host.unmount(); current(); v.host.render(); assert.ok(!text(v.host.tree).includes("Choose the next story"));
});
