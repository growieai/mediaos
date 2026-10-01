// Navigation signals are derived from saved exact artifacts, never provider execution.
const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, change } = require("./component-harness.cjs");
const run = { id: "run", influencer_id: "influencer", state: "APPROVED", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa" };
const json = value => new Response(JSON.stringify(value), { headers: { "content-type": "application/json" } });
const button = (host, label) => { const result = elements(host.tree).find(node => node.type === "button" && text(node) === label); assert.ok(result, label); return result; };
const expected = artifactId => ({ workflow_run_id: "run", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", artifact_id: artifactId, ready: true });

async function visual(collection, work) {
  const prior = global.fetch;
  const calls = [], signals = [];
  global.fetch = async (url, options) => { calls.push([url, options]); return url.endsWith("/renders") ? json(collection) : new Response("private image", { headers: { "content-type": "image/png" } }); };
  const Component = load("VisualReview.tsx", { "./DeliveryPreflight": { default: () => null }, "./MetricsReview": { default: () => null } });
  const props = { token: "", tenant: "tenant", run, operator: true, approver: true, refresh: async () => {}, onReadinessChange: result => signals.push(result) };
  const host = mount(Component, props);
  try { await host.settle(); await work({ host, signals, calls, props }); } finally { host.unmount(); global.fetch = prior; }
}
const configuration = { id: "visual", version: 1, payload: { display_name: "Character", template_version: "social-studio-v3", required_disclosure: "AI character" }, reference_sha256: null, reference_metadata: {} };
const design = (overrides = {}) => ({ id: "design", sequence: 1, asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", visual_config_version_id: "visual", status: "PASS", created_at: "2026-10-01T00:00:00Z", manifest_hash: "hash", error_category: null, approvals: [{ decision: "APPROVE" }], manifest: { status: "PASS", reference_sha256: null, caption: { text: "Caption", fact_ids: [] }, findings: [], slides: [{ index: 1, sha256: "a".repeat(64), width: 1080, height: 1350, overflow: false }] }, ...overrides });

test("a current approved design reports its exact identity and revokes readiness on unmount", async () => {
  await visual({ configurations: [configuration], renders: [design()] }, async ({ host, signals, calls }) => {
    assert.deepEqual(signals.at(-1), expected("design"));
    host.unmount(); assert.deepEqual(signals.at(-1), { ...expected("design"), ready: false });
    assert.ok(calls.every(([, options]) => options.method === "GET"));
  });
});

for (const overrides of [{ asset_version_id: "old" }, { research_version_id: "old" }, { qa_report_id: "old" }, { visual_config_version_id: "missing" }, { status: "BLOCKED" }, { manifest_hash: null }, { approvals: [] }, { approvals: [{ decision: "REJECT" }] }, { manifest: null }]) {
  test(`an unready or mismatched design never reports ready: ${JSON.stringify(overrides)}`, async () => {
    await visual({ configurations: [configuration], renders: [design(overrides)] }, async ({ signals }) => assert.equal(signals.some(result => result.ready), false));
  });
}

test("selecting an older approved render clears exact readiness", async () => {
  await visual({ configurations: [configuration], renders: [design({ id: "old" }), design({ id: "latest", sequence: 2 })] }, async ({ host, signals }) => {
    assert.deepEqual(signals.at(-1), expected("latest")); change(host, "Render history", "old"); await host.settle();
    assert.equal(signals.at(-1).artifact_id, "old"); assert.equal(signals.at(-1).ready, false);
  });
});

async function media(overrides, work) {
  const prior = global.fetch, calls = [], signals = [];
  const current = { id: "video", sequence: 1, status: "APPROVED", video_plan_id: null, plan_current: true, profile_id: "voice", visual_config_version_id: "visual", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", script: { text: "Saved script", disclosure: "AI character" }, script_hash: "script", manifest_hash: "hash", qa_result: { status: "PASS", findings: [] }, approvals: [{ decision: "APPROVE" }], jobs: [], preflight: { schema_version: 1, action: "DOWNLOAD", allowed: true, auto_resume: false, blockers: [], allowance: null }, ...overrides };
  const payload = { allowance: null, profiles: [{ id: "voice", version: 1, visual_config_version_id: "visual", payload: { voice_id: "voice-id", presenter_provider: "heygen" } }], spend_policies: [], dependencies: {}, runs: [current] };
  global.fetch = async (url, options) => {
    calls.push([url, options]);
    if (url.endsWith("/renders")) return json({ configurations: [{ id: "visual", version: 1 }] });
    if (url.endsWith("/estimate")) return json({ schema_version: 1, profile_id: "voice", characters: 30, estimated_duration_seconds: 10, measured_duration_seconds: null, speech_usd: "0.01", presenter_usd: "0.50", total_usd: "0.51", eligible: true, blockers: [], notice: "Estimate only" });
    return json(payload);
  };
  const Component = load("MediaPanel.tsx", { "./MediaSetup": { default: () => null }, "./VideoPlanning": { default: () => null }, "./GeneratedVisuals": { default: () => null } });
  const host = mount(Component, { tenant: "tenant", token: "", run, operator: true, approver: true, admin: false, choices: [], onReadinessChange: result => signals.push(result) });
  try { await host.settle(); await work({ host, signals, calls }); } finally { host.unmount(); global.fetch = prior; }
}

test("approved current video reports download readiness without spending or provider requests", async () => {
  await media({}, async ({ host, signals, calls }) => {
    assert.deepEqual(signals.at(-1), expected("video")); host.unmount(); assert.equal(signals.at(-1).ready, false);
    assert.ok(calls.every(([, options]) => options.method === "GET"));
  });
});

for (const overrides of [{ asset_version_id: "old" }, { research_version_id: "old" }, { qa_report_id: "old" }, { profile_id: "old" }, { visual_config_version_id: "old" }, { plan_current: false }, { status: "AWAITING_APPROVAL" }, { qa_result: { status: "BLOCKED", findings: [] } }, { manifest_hash: null }, { approvals: [] }]) {
  test(`a video without current exact approval cannot advance: ${JSON.stringify(overrides)}`, async () => {
    await media(overrides, async ({ signals }) => assert.equal(signals.some(result => result.ready), false));
  });
}

async function social(status, postId, work, overrides = {}) {
  const prior = global.fetch, calls = [], signals = [];
  const current = { id: "publication", status, created_at: "2026-10-01T00:00:00Z", connection_id: "account", account_id: "123", render_run_id: "design", plan_hash: "hash", plan: { caption: "Saved caption", slides: [] }, post_id: postId, jobs: [], decisions: [], insights: [] };
  let visual = overrides.visual ?? { configurations: [configuration], renders: [design()] };
  global.fetch = async (url, options) => {
    calls.push([url, options]);
    if (url.endsWith("/dependencies")) return json({});
    if (url.endsWith("/connections")) return json({ connections: [], revocations: [] });
    if (url.endsWith("/renders")) return json(visual);
    if (url.endsWith("/learning")) return json([]);
    return json([current]);
  };
  const props = { tenant: "tenant", token: "", run: overrides.run ?? run, operator: true, approver: true, admin: false, onPublicationChange: result => signals.push(result) };
  const host = mount(load("SocialPanel.tsx"), props);
  try { await host.settle(); await work({ host, signals, calls, props, setVisual: value => { visual = value; } }); } finally { host.unmount(); global.fetch = prior; }
}

test("a confirmed saved post reports analytics availability and revokes it on unmount", async () => {
  await social("PUBLISHED", "456", async ({ host, signals, calls }) => {
    const { ready, ...identity } = expected("publication");
    assert.deepEqual(signals.at(-1), { ...identity, published: true }); host.unmount(); assert.equal(signals.at(-1).published, false);
    assert.ok(calls.every(([, options]) => options.method === "GET"));
  });
});

test("a historical published receipt cannot mark a revised and newly rendered story as posted", async () => {
  await social("PUBLISHED", "456", async ({ host, signals, calls, props, setVisual }) => {
    assert.equal(signals.at(-1).published, true);
    const revised = { ...run, asset_version_id: "new-asset", research_version_id: "new-research", qa_report_id: "new-qa" };
    setVisual({ configurations: [configuration], renders: [design(), design({ id: "new-design", sequence: 2, asset_version_id: revised.asset_version_id, research_version_id: revised.research_version_id, qa_report_id: revised.qa_report_id })] });
    host.render({ ...props, run: revised }); await host.settle();
    const currentSignals = signals.filter(result => result.asset_version_id === revised.asset_version_id);
    assert.ok(currentSignals.length > 0); assert.ok(currentSignals.every(result => result.published === false));
    assert.equal(signals.at(-1).artifact_id, "publication"); assert.equal(signals.at(-1).published, false);
    assert.match(text(host.tree), /Confirmed published media: 456/);
    assert.ok(calls.every(([, options]) => options.method === "GET"));
  });
});

test("a newer approved design invalidates progress from an older published render even with unchanged text", async () => {
  await social("PUBLISHED", "456", async ({ host, signals, calls }) => {
    assert.equal(signals.some(result => result.published), false);
    assert.match(text(host.tree), /Confirmed published media: 456/);
    assert.ok(calls.every(([, options]) => options.method === "GET"));
  }, { visual: { configurations: [configuration], renders: [design(), design({ id: "new-design", sequence: 2 })] } });
});

test("an unverifiable current render cannot label a historical publication as current", async () => {
  await social("PUBLISHED", "456", async ({ signals }) => assert.equal(signals.some(result => result.published), false), { visual: { configurations: [], renders: [] } });
});

for (const [status, postId] of [["AUTHORIZED", "456"], ["UNKNOWN_OUTCOME", null], ["PUBLISHED", null], ["PUBLISHED", ""]]) {
  test(`unconfirmed publication never unlocks results: ${status}/${postId}`, async () => {
    await social(status, postId, async ({ signals }) => assert.equal(signals.some(result => result.published), false));
  });
}
