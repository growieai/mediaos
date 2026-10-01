// Offline integration of the curated chooser; selection guards live in voice-choices.test.cjs.
const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text } = require("./component-harness.cjs");
const VoiceChoices = () => null;
const MediaSetup = load("MediaSetup.tsx", { "./studio/VoiceChoices": { default: VoiceChoices } });
const MediaPanel = load("MediaPanel.tsx", { "./MediaSetup": { default: MediaSetup }, "./VideoPlanning": { default: () => null }, "./GeneratedVisuals": { default: () => null } });
const internalAllowance = { schema_version: 1, status: "UNENROLLED", plan: null, max_duration_seconds: 60, max_narration_characters: null, remaining: null, reservation_status: null, can_plan: true, can_use_paid_model: true, can_generate: true, platform_managed: false, blockers: [] };
const configurations = [{ id: "visual-current", version: 2 }];
const initial = { tenant: "tenant-fixture", token: "credential-placeholder", run: { id: "workflow", influencer_id: "influencer", state: "APPROVED" }, operator: true, approver: true, admin: false, choices: [] };
async function panel(work) {
  const original = global.fetch; const calls = []; const state = { allowance: internalAllowance, profiles: [] }; let host;
  global.fetch = async (endpoint, options) => { calls.push({ endpoint, options }); return { ok: true, headers: { get: () => "application/json" }, json: async () => endpoint.endsWith("/renders") ? { configurations } : { profiles: state.profiles, spend_policies: [], dependencies: {}, runs: [], allowance: state.allowance } }; };
  try { host = mount(MediaPanel, initial); await host.settle(); await work(host, state, calls); }
  finally { host?.unmount(); global.fetch = original; }
}

test("video setup delegates to curated voices without provider ID, price or budget forms", () => {
  const saved = []; const props = { tenant: "tenant", token: "credential-placeholder", influencerId: "creator", visualConfigVersionId: "visual", canSave: true, onSaved: async () => saved.push(true) };
  const host = mount(MediaSetup, props);
  try { const chooser = elements(host.tree).find(node => node.type === VoiceChoices); assert.ok(chooser); assert.deepEqual(chooser.props.session, { tenant: props.tenant, token: props.token }); assert.equal(chooser.props.influencerId, props.influencerId); assert.equal(chooser.props.visualConfigVersionId, props.visualConfigVersionId); assert.equal(chooser.props.canSave, true); assert.equal(chooser.props.onSaved, props.onSaved); assert.ok(!elements(host.tree).some(node => ["form", "input", "select"].includes(node.type))); assert.ok(!text(host.tree).includes("voice ID")); assert.ok(!text(host.tree).includes("verified prices")); assert.equal(saved.length, 0); }
  finally { host.unmount(); }
});

test("operators can choose a managed customer voice without receiving administrator rate fields", async () => panel(async (host, state, calls) => {
  state.allowance = { ...internalAllowance, status: "ENROLLED", plan: "FREE", platform_managed: true };
  elements(host.tree).find(node => node.type === "button" && text(node) === "Refresh videos and dependencies").props.onClick(); await host.settle();
  const setup = elements(host.tree).find(node => node.type === MediaSetup); assert.ok(setup); assert.equal(setup.props.canSave, true); assert.equal(setup.props.tenant, initial.tenant); assert.equal(setup.props.token, initial.token); assert.equal(setup.props.visualConfigVersionId, configurations[0].id); assert.ok(!setup.key.includes(initial.token)); assert.equal(setup.props.json, undefined, "the chooser owns its abort signal, independently of parent requests"); assert.ok(calls.every(call => call.options.method === "GET"));
}));

test("revoked operator/admin authority removes voice changes until the new scope loads", async () => panel(async host => {
  assert.ok(elements(host.tree).some(node => node.type === MediaSetup));
  host.render({ ...initial, operator: false, admin: false }); await host.settle(); assert.ok(!elements(host.tree).some(node => node.type === MediaSetup));
  host.render({ ...initial, operator: false, admin: true }); assert.ok(!elements(host.tree).some(node => node.type === MediaSetup)); await host.settle(); assert.ok(elements(host.tree).some(node => node.type === MediaSetup));
}));

test("video profiles show friendly voice and narration labels while hiding provider identifiers", async () => panel(async (host, state) => {
  state.profiles = [{ id: "profile", version: 1, display_name: "Warm storyteller", visual_config_version_id: "visual-current", payload: { voice_id: "private-provider-voice-id", tts_model: "eleven_multilingual_v2", presenter_provider: "heygen" } }];
  elements(host.tree).find(node => node.type === "button" && text(node) === "Refresh videos and dependencies").props.onClick(); await host.settle();
  assert.match(text(host.tree), /Warm storyteller · Multilingual narration/); assert.ok(!text(host.tree).includes("private-provider-voice-id")); assert.ok(!text(host.tree).includes("eleven_multilingual_v2"));
  state.profiles = [{ ...state.profiles[0], display_name: undefined, payload: { ...state.profiles[0].payload, tts_model: "eleven_v3" } }];
  elements(host.tree).find(node => node.type === "button" && text(node) === "Refresh videos and dependencies").props.onClick(); await host.settle(); assert.match(text(host.tree), /Saved speaking voice · Expressive narration/);
}));
