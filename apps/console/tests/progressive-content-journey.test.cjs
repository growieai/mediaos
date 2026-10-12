// Customer progress uses exact saved approvals; normal tests never call providers.
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text } = require("./component-harness.cjs");

const compiled = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../app/studio/types.ts"), "utf8"), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
const types = { exports: {} };
new Function("require", "module", "exports", compiled)(() => { throw new Error("Unexpected dependency"); }, types, types.exports);
const panes = Object.fromEntries(["VisualReview", "SocialPanel", "MediaPanel", "CommunityReview", "ConversionPanel"].map(name => { const component = () => null; component.displayName = name; return [`../${name}`, { default: component }]; }));
const block = value => ({ text: value, kind: "CREATIVE", fact_ids: [] });
const button = (host, label) => { const result = elements(host.tree).find(node => node.type === "button" && text(node) === label); assert.ok(result, label); return result; };
const panel = (host, name) => elements(host.tree).find(node => node.type?.displayName === name);
const primary = host => elements(elements(host.tree).find(node => node.props["aria-label"] === "Story next step")).find(node => node.type === "button");
const progress = (overrides = {}) => ({ workflow_run_id: "run", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", artifact_id: "final-design", ready: true, ...overrides });

function fixture(overrides = {}) {
  let run = { id: "run", influencer_id: "creator", mission_id: "mission", state: "APPROVED", source_snapshot_id: "source", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", title: "Saved story" };
  const calls = [], results = [];
  const props = { session: { tenant: "tenant", token: "test-only-token" }, initialRun: run, roles: ["OPERATOR", "APPROVER"], onClose() {}, onChange: async () => {}, onInsights: () => results.push(true), ...overrides };
  const request = async (...args) => {
    calls.push(args);
    const route = args[1];
    if (route.endsWith("/audit")) return overrides.auditEvents ?? [];
    if (route.endsWith("/readiness")) return { score: 80, gate: "NOT_READY", current_ids: { asset_version_id: run.asset_version_id, research_version_id: run.research_version_id, qa_report_id: run.qa_report_id, render_run_id: null }, components: [], blockers: [], summary: "Saved checks", disclaimer: "Not a reach prediction" };
    if (route.endsWith("/artifacts")) return {
      source_snapshots: [{ id: "source", title: "Recorded source", raw_content: "Exact source", verification_status: "VERIFIED", is_fixture: false }],
      qa_reports: [{ id: run.qa_report_id, asset_version_id: run.asset_version_id, research_version_id: run.research_version_id, payload: { status: "PASS", findings: [] } }],
      content_asset_versions: [{ id: run.asset_version_id, payload: { slides: [{ headline: block("Opening"), body: block("Supported body") }], caption: block("Caption"), cta: block("Next step"), disclosure: "AI creator" } }],
      ...(overrides.artifactExtras ?? {}),
    };
    return run;
  };
  const Component = load("studio/ContentDetail.tsx", { ...panes, "./types": { ...types.exports, request }, "./Icons": { default: () => null }, "./Modal": { default: () => null } });
  return { host: mount(Component, props), calls, results, props, updateRun: update => { run = { ...run, ...update }; } };
}

test("the main journey has four plain-language stages and hides engineering tabs in optional tools", async () => {
  const { host, calls } = fixture(); await host.settle();
  const navigation = elements(host.tree).find(node => node.props["aria-label"] === "Create and post your content");
  assert.deepEqual(elements(navigation).filter(node => node.type === "button").map(text), ["1. Review story", "2. Final carousel", "3. Post", "4. Results"]);
  const tools = elements(host.tree).find(node => node.type === "details" && text(elements(node).find(child => child.type === "summary")) === "Evidence & other tools");
  assert.ok(tools); assert.ok(!tools.props.open);
  assert.ok(elements(tools).some(node => node.props["aria-label"] === "Content workspace"));
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("video intent reviews a story outline instead of returning to carousel pagination", async () => {
  const { host } = fixture({ initialFormat: "VIDEO" }); await host.settle();
  assert.ok(elements(host.tree).some(node => node.props["aria-label"] === "Video story outline"));
  assert.match(text(host.tree), /not a finished video/);
  assert.ok(!elements(host.tree).some(node => node.type === "button" && text(node) === "Preview carousel design"));
  assert.ok(!elements(host.tree).some(node => node.props["aria-label"] === "Next slide"));
  host.unmount();
});

test("customer activity preserves workflow history without rendering raw provider artifacts or audit amounts", async () => {
  const { host, calls } = fixture({ roles: ["ADMIN"], artifactExtras: { cost_events: [{ provider: "private-vendor", cost: "4.20", model: "private-model" }], skill_runs: [{ skill_identifier: "content.carousel", status: "SUCCEEDED", workflow_run_id: "run", asset_version_id: "asset", actual_cost: "3.14", provider: "private-vendor", output: { secret_rate: "0.3" } }] }, auditEvents: [{ id: "event", event_type: "CONTENT_COMPLETE", created_at: "2026-10-02T00:00:00Z", details: { expected_max_cost: "4.20", provider: "private-vendor" } }] });
  await host.settle(); button(host, "Activity").props.onClick(); await host.settle(); const copy = text(host.tree); assert.match(copy, /Every step, accounted for/); assert.match(copy, /Content complete/); assert.doesNotMatch(copy, /Exact artifacts & audit data|private-vendor|private-model|4\.20|3\.14|secret_rate|actual_cost|expected_max_cost/); assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("content approval alone cannot unlock posting", async () => {
  const { host, calls } = fixture(); await host.settle();
  assert.equal(button(host, "3. Post").props.disabled, true);
  button(host, "3. Post").props.onClick(); await host.settle();
  assert.equal(panel(host, "SocialPanel"), undefined);
  primary(host).props.onClick(); await host.settle();
  assert.ok(panel(host, "VisualReview")); assert.equal(button(host, "3. Post").props.disabled, true);
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

for (const [field, value] of [["workflow_run_id", "other-run"], ["asset_version_id", "old-asset"], ["research_version_id", "old-research"], ["qa_report_id", "old-qa"], ["artifact_id", null]]) {
  test(`final-media readiness must match the current ${field}`, async () => {
    const { host, calls } = fixture(); await host.settle();
    primary(host).props.onClick(); await host.settle();
    panel(host, "VisualReview").props.onReadinessChange(progress({ [field]: value })); host.render();
    assert.equal(button(host, "3. Post").props.disabled, true);
    assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
  });
}

test("exact approved design advances to posting without posting or unmounting the checked media", async () => {
  const { host, calls } = fixture(); await host.settle();
  primary(host).props.onClick(); await host.settle();
  panel(host, "VisualReview").props.onReadinessChange(progress()); host.render();
  assert.equal(button(host, "3. Post").props.disabled, false);
  assert.equal(text(primary(host)), "Continue to posting");
  primary(host).props.onClick(); await host.settle();
  assert.ok(panel(host, "SocialPanel")); assert.ok(panel(host, "VisualReview"));
  const final = elements(host.tree).find(node => node.props["aria-label"] === "Final content creation");
  assert.equal(final.props.hidden, true);
  assert.match(text(host.tree), /Only your separate, explicit posting confirmation can send the post/);
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("readiness withdrawal invalidates a previously captured posting action", async () => {
  const { host, calls } = fixture(); await host.settle();
  primary(host).props.onClick(); await host.settle();
  const callback = panel(host, "VisualReview").props.onReadinessChange;
  callback(progress()); host.render(); const old = primary(host).props.onClick;
  callback(progress({ ready: false })); host.render(); old(); await host.settle();
  assert.equal(button(host, "3. Post").props.disabled, true); assert.equal(panel(host, "SocialPanel"), undefined);
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("a changed content revision invalidates the old media callback and posting action", async () => {
  const { host, updateRun, calls } = fixture(); await host.settle();
  primary(host).props.onClick(); await host.settle();
  const callback = panel(host, "VisualReview").props.onReadinessChange;
  callback(progress()); host.render(); const old = primary(host).props.onClick;
  updateRun({ asset_version_id: "new-asset", qa_report_id: "new-qa", state: "AWAITING_APPROVAL" });
  button(host, "Refresh").props.onClick(); await host.settle();
  callback(progress()); old(); await host.settle();
  assert.equal(button(host, "3. Post").props.disabled, true); assert.equal(panel(host, "SocialPanel"), undefined);
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

for (const change of ["tenant", "role", "unmount"]) {
  test(`a previous readiness callback cannot cross ${change}`, async () => {
    const { host, props, calls } = fixture(); await host.settle();
    primary(host).props.onClick(); await host.settle(); const callback = panel(host, "VisualReview").props.onReadinessChange;
    if (change === "unmount") host.unmount(); else host.render({ ...props, ...(change === "tenant" ? { session: { tenant: "other", token: "other-test-token" } } : { roles: ["OPERATOR"] }) });
    callback(progress()); await host.settle();
    if (change !== "unmount") assert.equal(button(host, "3. Post").props.disabled, true);
    assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
  });
}

test("switching format clears carousel readiness and does not reuse its approval for video", async () => {
  const { host, calls } = fixture(); await host.settle();
  primary(host).props.onClick(); await host.settle(); const old = panel(host, "VisualReview").props.onReadinessChange;
  old(progress()); host.render(); assert.equal(button(host, "3. Post").props.disabled, false);
  button(host, "Speaking video").props.onClick(); await host.settle(); old(progress()); host.render();
  assert.equal(button(host, "3. Post").props.disabled, true); assert.equal(panel(host, "VisualReview"), undefined);
  primary(host).props.onClick(); await host.settle(); assert.ok(panel(host, "MediaPanel"));
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("the chosen video format opens its guarded flow and never pretends connected video publishing exists", async () => {
  const { host, calls } = fixture({ initialFormat: "VIDEO" }); await host.settle();
  assert.equal(text(primary(host)), "Create your video"); primary(host).props.onClick(); await host.settle();
  panel(host, "MediaPanel").props.onReadinessChange(progress({ artifact_id: "finished-video" })); host.render();
  assert.equal(text(primary(host)), "View finished video"); assert.equal(button(host, "3. Post").props.disabled, true);
  assert.match(text(host.tree), /Connected video posting is not available yet/);
  primary(host).props.onClick(); await host.settle(); assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("an initial video format cannot open the carousel posting panel through an inherited Publish view", async () => {
  const { host, calls } = fixture({ initialFormat: "VIDEO", initialView: "Publish" }); await host.settle();
  assert.equal(panel(host, "SocialPanel"), undefined); assert.equal(text(primary(host)), "Create your video");
  assert.equal(button(host, "3. Post").props.disabled, true);
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("results require a confirmed saved publication and open actual insights", async () => {
  const { host, results, calls } = fixture(); await host.settle();
  primary(host).props.onClick(); await host.settle(); panel(host, "VisualReview").props.onReadinessChange(progress()); host.render();
  primary(host).props.onClick(); await host.settle();
  const callback = panel(host, "SocialPanel").props.onPublicationChange;
  callback({ ...progress(), published: true, workflow_run_id: "wrong" }); host.render(); assert.equal(button(host, "4. Results").props.disabled, true);
  callback({ ...progress(), artifact_id: "confirmed-post", published: true }); host.render();
  assert.equal(button(host, "4. Results").props.disabled, false); assert.equal(text(primary(host)), "View post results");
  primary(host).props.onClick(); assert.equal(results.length, 1);
  callback({ ...progress(), artifact_id: "confirmed-post", published: false }); host.render();
  assert.equal(button(host, "4. Results").props.disabled, true); assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("changing format revokes an old publication callback and its results action", async () => {
  const { host, results } = fixture(); await host.settle();
  primary(host).props.onClick(); await host.settle(); panel(host, "VisualReview").props.onReadinessChange(progress()); host.render();
  primary(host).props.onClick(); await host.settle(); const callback = panel(host, "SocialPanel").props.onPublicationChange;
  callback({ ...progress(), artifact_id: "confirmed-post", published: true }); host.render(); const old = primary(host).props.onClick;
  button(host, "Speaking video").props.onClick(); await host.settle(); callback({ ...progress(), artifact_id: "confirmed-post", published: true }); host.render(); old();
  assert.equal(results.length, 0); assert.equal(button(host, "4. Results").props.disabled, true); assert.equal(panel(host, "SocialPanel"), undefined);
  host.unmount();
});

test("a persisted private video outline cannot switch to carousel or open its render and post tools", async () => {
  const { host, calls, updateRun } = fixture(); await host.settle();
  const oldPreview = button(host, "Preview carousel design").props.onClick;
  const oldCarousel = button(host, "Carousel").props.onClick;
  updateRun({ output_purpose: "VIDEO_OUTLINE", production_intent: { creation_mode: "AUTO", preferred_output_format: "VIDEO", profile_id: "00000000-0000-0000-0000-000000000012", profile_version: 1 } });
  button(host, "Refresh").props.onClick(); await host.settle();
  assert.match(text(host.tree), /Video story|STORY FOR YOUR VIDEO/);
  assert.match(text(host.tree), /start a new story and choose Carousel/);
  assert.equal(button(host, "Carousel").props.disabled, true);
  assert.equal(button(host, "Design").props.disabled, true);
  button(host, "Carousel").props.onClick(); button(host, "Design").props.onClick(); oldCarousel(); oldPreview(); await host.settle();
  assert.equal(panel(host, "VisualReview"), undefined); assert.equal(panel(host, "SocialPanel"), undefined);
  assert.equal(button(host, "2. Final video").props.disabled, false);
  assert.ok(calls.every(call => call[2] === "GET")); host.unmount();
});

test("workflow output restoration rejects unsupported or inconsistent accounting purpose", () => {
  const intent = { creation_mode: "AUTO", preferred_output_format: "VIDEO", profile_id: "00000000-0000-0000-0000-000000000012", profile_version: 1 };
  assert.equal(types.exports.workflowOutputFormat({ production_intent: intent, output_purpose: "VIDEO_OUTLINE" }), "VIDEO");
  assert.equal(types.exports.workflowOutputFormat({ output_purpose: null }), "CAROUSEL");
  for (const purpose of ["AUDIO", ["VIDEO_OUTLINE"], {}, 1, false]) assert.throws(() => types.exports.workflowOutputFormat({ production_intent: intent, output_purpose: purpose }), /output purpose/);
  assert.throws(() => types.exports.workflowOutputFormat({ output_purpose: "VIDEO_OUTLINE" }), /missing its saved creation mode/);
  assert.throws(() => types.exports.workflowOutputFormat({ production_intent: { ...intent, preferred_output_format: "CAROUSEL" }, output_purpose: "VIDEO_OUTLINE" }), /does not match/);
});
