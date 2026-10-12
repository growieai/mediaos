const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, change, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const session = { tenant: id(1), token: "test-operator" };
const creator = { id: id(2), name: "Test creator", category_id: "business" };
const category = { id: "business", name: "Business" };
const profile = { schema_version: 1, id: id(3), version: 1, influencer_id: creator.id, profile: { schema_version: 1, category_ids: ["business"], audience_segment_ids: [id(4)], geography: ["ES"], topics: [], creation_mode: "AUTO", preferred_output_format: "VIDEO" }, coverage: [{ category_id: "business", source: "BDNS", country: "ES", enabled: true }], audiences: [{ id: id(4), code: "GENERIC_SMB" }], mission_policy_ready: true, policy_templates: [] };
const proposal = { id: id(6), status: "VERIFIED", expires_at: "2099-01-01T00:00:00Z", workflow_run_id: null, payload: { title: "Recorded official story", reasons: ["Audience fit verified"], next_action: "CREATE_DRAFT", source_urls: ["https://www.boe.es/official"], score: 75, verification: "VERIFIED", notice: "Evidence checked" } };
const workflow = { id: id(7), tenant_id: session.tenant, influencer_id: creator.id, mission_id: id(8), state: "AWAITING_APPROVAL", source_snapshot_id: id(9), asset_version_id: id(10), research_version_id: id(11), qa_report_id: id(12) };
const cycle = { schema_version: 1, cycle: { id: id(5), influencer_id: creator.id, profile_id: profile.id, state: "COMPLETED", retry_at: null, error_category: null, intent: { creation_mode: "AUTO", preferred_output_format: "VIDEO", profile_id: profile.id, profile_version: profile.version } }, proposals: [proposal], attempts: [], audit: [] };
const clone = value => structuredClone(value);
const icons = { default: () => null };
const stubs = { "./Icons": icons, "./Modal": { default: () => null }, "./paddleCheckout": { openPaddleCheckout: async () => {}, closePaddleCheckout() {} } };
function exported(name, deps = {}) {
  const source = fs.readFileSync(path.join(__dirname, "../app/studio", name), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  const result = { exports: {} }; new Function("require", "module", "exports", code)(key => ({ react: {}, "react/jsx-runtime": {}, ...stubs, ...deps })[key] || {}, result, result.exports); return result.exports;
}
const types = exported("types.ts");
const helpers = exported("AgentWorkspace.tsx", { "./types": types });
function click(host, name) { const button = elements(host.tree).find(node => node.type === "button" && text(node).trim() === name); assert.ok(button, name); assert.ok(!button.props.disabled, `${name} enabled`); button.props.onClick(); host.render(); }
function stories(handler) {
  let workflowSaved = false; const calls = [], created = [], manual = []; const props = { session, creators: [creator], categories: [category, { id: "beauty", name: "Beauty" }], initialCreatorId: creator.id, operator: true, onClose() {}, onManual: value => manual.push(value), onCreated: async value => created.push(value) };
  const request = async (...args) => { calls.push(args); const override = handler?.(...args); if (override !== undefined) return override; const route = args[1]; if (route.endsWith("/profile")) return clone(profile); if (route === "organization/dashboard") return { cycles: [] }; if (route.endsWith("/workflow")) { workflowSaved = true; return clone(workflow); } if (route === `organization/research-cycles/${cycle.cycle.id}` && workflowSaved) { const linked = clone(cycle); linked.proposals[0].workflow_run_id = workflow.id; return linked; } return clone(cycle); };
  const host = mount(load("studio/AgentWorkspace.tsx", { ...stubs, "./types": { ...types, request } }), props); return { host, props, calls, created, manual };
}
test("story assistant loads saved preferences without starting discovery or paid work", async () => { const v = stories(); await v.host.settle(); assert.ok(v.calls.every(row => row[2] === "GET")); assert.match(text(v.host.tree), /Suggest topics/); assert.ok(!text(v.host.tree).includes("Original source text")); v.host.unmount(); });

test("loading a historical cycle never adds a prospective creation intent to its saved request", async () => {
  const historical = clone(cycle); delete historical.cycle.intent; historical.cycle.request = { influencer_id: creator.id, topic: "", lookback_days: 7, max_stories: 5 };
  const legacyProfile = clone(profile); delete legacyProfile.profile.creation_mode; delete legacyProfile.profile.preferred_output_format;
  const v = stories((_s, route) => route.endsWith("/profile") ? legacyProfile : route === "organization/dashboard" ? { cycles: [{ id: historical.cycle.id, influencer_id: creator.id }] } : route === `organization/research-cycles/${historical.cycle.id}` ? historical : undefined);
  await v.host.settle(); assert.ok(v.calls.every(call => call[2] === "GET")); assert.match(text(v.host.tree), /Auto mode is suggested/);
  assert.ok(!("creation_mode" in historical.cycle.request)); assert.ok(!("preferred_output_format" in historical.cycle.request)); assert.equal(historical.cycle.intent, undefined); v.host.unmount();
});
test("unsupported saved category preserves setup and keeps source entry optional", async () => {
  const unsupported = clone(profile); unsupported.profile.category_ids = ["beauty"];
  const v = stories((_s, route) => route.endsWith("/profile") ? unsupported : undefined);
  await v.host.settle(); assert.ok(!elements(v.host.tree).some(row => row.type === "button" && text(row) === "Suggest topics"));
  click(v.host, "I have my own source"); assert.deepEqual(v.manual, [creator.id]); assert.ok(v.calls.every(row => row[2] === "GET")); v.host.unmount();
});
test("an unreviewed mission never starts research or silently adopts a policy", async () => {
  const unconfigured = { ...clone(profile), mission_policy_ready: false, policy_templates: [{ mission_id: id(70), policy_id: id(71), name: "Reviewed policy" }] };
  const v = stories((_s, route) => route.endsWith("/profile") ? unconfigured : undefined); v.host.render({ ...v.props, admin: true }); await v.host.settle();
  click(v.host, "I have my own source"); assert.deepEqual(v.manual, [creator.id]); assert.ok(v.calls.every(row => row[2] === "GET")); v.host.unmount();
});
test("all blocked saved stories have one actionable recovery above collapsed evidence", async () => {
  const blocked = clone(cycle); blocked.proposals[0].status = "BLOCKED"; Object.assign(blocked.proposals[0].payload, { verification: "BLOCKED", next_action: "REVIEW_EVIDENCE", reasons: ["EVIDENCE_VALIDATION_BLOCKED"] });
  const v = stories((_s, route) => route === "organization/dashboard" ? { cycles: [{ id: cycle.cycle.id, influencer_id: creator.id }] } : route === `organization/research-cycles/${cycle.cycle.id}` ? blocked : undefined);
  await v.host.settle(); assert.match(text(v.host.tree), /No story is ready to draft yet/);
  assert.ok(!elements(v.host.tree).some(row => row.type === "button" && text(row) === "Create story"));
  const held = elements(v.host.tree).find(row => row.type === "details" && text(row).includes("1 story needs more evidence")); assert.ok(held); assert.ok(!held.props.open);
  click(v.host, "I have my own source"); assert.deepEqual(v.manual, [creator.id]); assert.ok(v.calls.every(row => row[2] === "GET")); v.host.unmount();
});
test("research coverage respects selected category and geography", () => {
  assert.equal(helpers.discoveryReady(profile, profile.profile, "ES"), true);
  assert.equal(helpers.discoveryReady(profile, profile.profile, "es"), false);
  assert.equal(helpers.discoveryReady(profile, profile.profile, "US"), false);
  assert.equal(helpers.discoveryReady(profile, { ...profile.profile, category_ids: ["beauty"] }, "ES"), false);
  assert.equal(helpers.discoveryReady({ ...profile, mission_policy_ready: false }, profile.profile, "ES"), false);
  assert.equal(helpers.discoveryReady(profile, profile.profile, ""), true);
  assert.equal(helpers.discoveryReady(profile, { ...profile.profile, audience_segment_ids: [] }, "ES"), false);
});
test("one action persists and executes research, then explicit draft keeps human approval", async () => { const v = stories(); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); assert.equal(v.calls.filter(row => row[1] === "organization/research-cycles").length, 1); assert.ok(v.calls.some(row => row[1].endsWith("/execute"))); assert.match(text(v.host.tree), /Recorded official story/); click(v.host, "Create story"); await v.host.settle(); assert.equal(v.created[0].state, "AWAITING_APPROVAL"); assert.ok(!v.calls.some(row => row[1].includes("approve") || row[1].includes("publish"))); v.host.unmount(); });
test("retry after unknown create outcome reuses the same research idempotency key", async () => { let first = true; const v = stories((_session, route) => { if (route === "organization/research-cycles" && first) { first = false; return Promise.reject(new Error("Connection lost")); } }); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); const writes = v.calls.filter(row => row[1] === "organization/research-cycles"); assert.equal(writes.length, 2); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); v.host.unmount(); });
test("rapid double-click cannot start duplicate research cycles", async () => { const pending = deferred(); const v = stories((_s, route) => route === "organization/research-cycles" ? pending.promise : undefined); await v.host.settle(); const button = elements(v.host.tree).find(row => row.type === "button" && text(row) === "Suggest topics"); button.props.onClick(); button.props.onClick(); await v.host.settle(); assert.equal(v.calls.filter(row => row[1] === "organization/research-cycles").length, 1); pending.resolve(clone(cycle)); await v.host.settle(); v.host.unmount(); });
test("unsupported category supplies an action without inventing a source or draft", async () => { const blocked = clone(cycle); blocked.cycle.state = "NEEDS_INPUT"; blocked.proposals[0].status = "NEEDS_INPUT"; blocked.proposals[0].expires_at = null; Object.assign(blocked.proposals[0].payload, { verification: "NEEDS_INPUT", next_action: "ADD_TRUSTED_SOURCE", source_urls: [], title: "A trusted source is needed" }); const v = stories((_s, route) => route.endsWith("/execute") ? blocked : undefined); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); assert.match(text(v.host.tree), /A trusted source is needed/); assert.ok(!elements(v.host.tree).some(row => row.type === "button" && text(row) === "Create story")); click(v.host, "I have my own source"); assert.deepEqual(v.manual, [creator.id]); v.host.unmount(); });
test("editing category invalidates the displayed proposal action until fresh research", async () => { const v = stories(); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); change(v.host, "Beauty", true); const draft = elements(v.host.tree).find(row => row.type === "button" && text(row) === "Create story"); assert.equal(draft.props.disabled, true); assert.match(text(v.host.tree), /Editorial direction changed/); v.host.unmount(); });
test("late research results cannot appear after a tenant change", async () => { const pending = deferred(); const v = stories((_s, route) => route.endsWith("/execute") ? pending.promise : undefined); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); v.host.render({ ...v.props, session: { tenant: id(99), token: "other" } }); pending.resolve(clone(cycle)); await v.host.settle(); assert.ok(!text(v.host.tree).includes("Recorded official story")); assert.equal(v.created.length, 0); v.host.unmount(); });
test("unmounting during a draft request cannot open a saved draft", async () => { const pending = deferred(); const v = stories((_s, route) => route.endsWith("/workflow") ? pending.promise : undefined); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Create story"); v.host.unmount(); pending.resolve(clone(workflow)); await new Promise(setImmediate); assert.equal(v.created.length, 0); });
test("new preferences save exact expected revision before the next cycle", async () => { const v = stories((_s, route, method, body) => { if (route.endsWith("/profile") && method === "PUT") return { ...clone(profile), version: 2, profile: body.profile }; }); await v.host.settle(); change(v.host, "Content pillars", "Funding, Hiring"); click(v.host, "Suggest topics"); await v.host.settle(); const saved = v.calls.find(row => row[2] === "PUT"); assert.equal(saved[3].expected_version, 1); assert.deepEqual(saved[3].profile.topics, ["Funding", "Hiring"]); assert.ok(v.calls.indexOf(saved) < v.calls.findIndex(row => row[1] === "organization/research-cycles")); v.host.unmount(); });
test("read-only reviewer cannot start or save research", async () => { const v = stories(); v.host.render({ ...v.props, operator: false }); await v.host.settle(); for (const button of elements(v.host.tree).filter(row => row.type === "button" && ["Suggest topics", "Save editorial direction", "I have my own source"].includes(text(row)))) assert.equal(button.props.disabled, true); assert.ok(v.calls.every(row => row[2] === "GET")); v.host.unmount(); });
test("late saved history cannot overwrite a newly completed research cycle", async () => {
  const pending = deferred(); const older = clone(cycle); older.cycle.id = id(77); older.proposals[0].payload.title = "Older recommendation";
  const v = stories((_s, route) => route === "organization/dashboard" ? pending.promise : route === `organization/research-cycles/${id(77)}` ? older : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); pending.resolve({ cycles: [{ id: id(77), influencer_id: creator.id }] }); await v.host.settle();
  assert.match(text(v.host.tree), /Recorded official story/); assert.ok(!text(v.host.tree).includes("Older recommendation")); v.host.unmount();
});
test("a new explicit research request after completion receives a fresh idempotency key", async () => { const v = stories(); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); const starts = v.calls.filter(row => row[1] === "organization/research-cycles"); assert.equal(starts.length, 2); assert.notEqual(starts[0][3].idempotency_key, starts[1][3].idempotency_key); v.host.unmount(); });
test("admin can explicitly inherit an exact reviewed workspace policy", async () => {
  const template = { mission_id: id(70), policy_id: id(71), name: "Reviewed business research" }; const unconfigured = { ...clone(profile), mission_policy_ready: false, policy_templates: [template] };
  const v = stories((_s, route) => route.endsWith("/research-policy") ? { ...unconfigured, mission_policy_ready: true, version: 2 } : route.endsWith("/profile") ? unconfigured : undefined);
  v.host.render({ ...v.props, admin: true }); await v.host.settle(); click(v.host, "Use verified workspace research policy"); await v.host.settle();
  const adoption = v.calls.find(row => row[1].endsWith("/research-policy")); assert.deepEqual(adoption[3], { template_mission_id: template.mission_id, template_policy_id: template.policy_id, expected_profile_version: 1 }); assert.match(text(v.host.tree), /policy applied/); v.host.unmount();
});
for (const update of [{ status: "BLOCKED" }, { expires_at: "2000-01-01T00:00:00Z" }, { payload: { ...proposal.payload, verification: "BLOCKED" } }, { payload: { ...proposal.payload, next_action: "WAIT" } }]) test(`proposal action fails closed ${JSON.stringify(update)}`, () => assert.equal(helpers.canDraft({ ...proposal, ...update }), false));
for (const url of ["javascript:alert(1)", "http://insecure.example", "https://user:password@example.org", "/relative"]) test(`untrusted source link not rendered ${url}`, () => assert.equal(helpers.safeSourceURL(url), null));
test("mismatched influencer and malformed recommendations fail validation", () => { assert.throws(() => helpers.checkedProfile(profile, id(88))); assert.throws(() => helpers.checkedCycle(cycle, id(88))); const broken = clone(cycle); broken.proposals[0].payload.next_action = "AUTO_PUBLISH"; assert.throws(() => helpers.checkedCycle(broken, creator.id)); });

test("Auto preparation is primary and source and topic tools stay optional", async () => {
  const v = stories(); await v.host.settle();
  const intro = elements(v.host.tree).find(row => row.type === "section" && row.props["aria-label"] === "Choose your creation mode");
  assert.deepEqual(elements(intro).filter(row => row.type === "button").map(text), ["Auto mode", "CEO mode", "Prepare my next story"]);
  const custom = elements(v.host.tree).find(row => row.type === "details" && text(row).includes("Customize · optional"));
  assert.ok(custom && !custom.props.open);
  assert.ok(elements(custom).some(row => row.type === "button" && text(row) === "Suggest topics"));
  assert.ok(elements(custom).some(row => row.type === "button" && text(row) === "I have my own source"));
  assert.ok(!text(intro).includes("Paste a source"));
  assert.match(text(v.host.tree), /actual post insights/); assert.match(text(v.host.tree), /not a guarantee of viral reach/);
  v.host.unmount();
});
test("unsupported coverage has no primary source entry or fabricated topic suggestions", async () => {
  const unsupported = clone(profile); unsupported.profile.geography = ["US"];
  const v = stories((_s, route) => route.endsWith("/profile") ? unsupported : undefined); await v.host.settle();
  assert.match(text(v.host.tree), /Your influencer is saved/);
  const intro = elements(v.host.tree).find(row => row.type === "section" && row.props["aria-label"] === "Choose your creation mode");
  assert.ok(!elements(intro).some(row => row.type === "button" && row.props.className === "button primary"));
  assert.equal(v.manual.length, 0); assert.ok(v.calls.every(row => row[2] === "GET"));
  v.host.unmount();
});
test("only up to five currently qualified topics are shown without filling missing slots", () => {
  const many = clone(cycle); many.proposals = Array.from({ length: 7 }, (_, index) => ({ ...clone(proposal), id: id(100 + index) }));
  assert.equal(helpers.suggestedTopics(many).length, 5);
  many.proposals[0].status = "BLOCKED"; many.proposals[1].expires_at = "2000-01-01T00:00:00Z";
  assert.equal(helpers.suggestedTopics(many).length, 5);
  many.proposals = many.proposals.slice(0, 3);
  assert.deepEqual(helpers.suggestedTopics(many).map(item => item.id), [id(102)]);
  assert.deepEqual(helpers.suggestedTopics(null), []);
});
test("a captured topic lookup cannot submit after the requested direction changes", async () => {
  const v = stories(); await v.host.settle();
  const prior = elements(v.host.tree).find(row => row.type === "button" && text(row) === "Suggest topics");
  const mode = elements(v.host.tree).find(row => row.type === "button" && text(row) === "CEO mode"); mode.props.onClick(); v.host.render(); prior.props.onClick(); await v.host.settle();
  assert.ok(v.calls.every(row => row[2] === "GET")); v.host.unmount();
});
test("late topics cannot replace recommendations after an editorial direction edit", async () => {
  const pending = deferred(); const v = stories((_s, route) => route.endsWith("/execute") ? pending.promise : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  const mode = elements(v.host.tree).find(row => row.type === "button" && text(row) === "CEO mode"); mode.props.onClick(); v.host.render();
  const result = clone(cycle); result.proposals[0].payload.title = "Superseded recommendation";
  pending.resolve(result); await v.host.settle();
  assert.ok(!text(v.host.tree).includes("Superseded recommendation")); assert.equal(v.created.length, 0); v.host.unmount();
});
test("a changed direction stops lookup before executing a newly created cycle", async () => {
  const pending = deferred(); const v = stories((_s, route) => route === "organization/research-cycles" ? pending.promise : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  const mode = elements(v.host.tree).find(row => row.type === "button" && text(row) === "CEO mode"); mode.props.onClick(); v.host.render(); pending.resolve(clone(cycle)); await v.host.settle();
  assert.ok(!v.calls.some(row => row[1].endsWith("/execute"))); v.host.unmount();
});
test("a response for another research cycle cannot be displayed", async () => {
  const mismatch = clone(cycle); mismatch.cycle.id = id(90);
  const v = stories((_s, route) => route.endsWith("/execute") ? mismatch : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  assert.match(text(v.host.tree), /does not match the saved topic search/); v.host.unmount();
});
test("topic lookup refreshes an adopted default without invalidating its own proposals", async () => {
  const initial = clone(profile); initial.version = 0; initial.id = null; initial.mission_policy_ready = false;
  initial.research_default = { ready: true, binding_id: id(20), country: "ES", reason: null };
  initial.profile.audience_segment_ids = []; initial.profile.geography = [];
  let searching = false;
  const v = stories((_s, route) => route.endsWith("/profile") ? searching ? clone(profile) : clone(initial) : route === "organization/research-cycles" ? (searching = true, clone(cycle)) : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  assert.ok(!elements(v.host.tree).find(row => row.type === "button" && text(row) === "Create story").props.disabled);
  click(v.host, "Create story"); await v.host.settle(); assert.equal(v.created.length, 1); v.host.unmount();
});
test("adopting a default preserves the original topic cycle and key across backoff", async () => {
  const initial = clone(profile); initial.version = 0; initial.id = null; initial.mission_policy_ready = false;
  initial.research_default = { ready: true, binding_id: id(20), country: "ES", reason: null };
  initial.profile.audience_segment_ids = []; initial.profile.geography = [];
  const waiting = clone(cycle); waiting.cycle.state = "RETRY_WAIT"; waiting.proposals = [];
  let searches = 0, executions = 0;
  const v = stories((_s, route) => route.endsWith("/profile") ? searches ? clone(profile) : clone(initial) : route === "organization/research-cycles" ? (searches++, clone(cycle)) : route.endsWith("/execute") ? ++executions === 1 ? waiting : clone(cycle) : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  assert.equal(searches, 1); assert.equal(executions, 2);
  assert.equal(v.calls.filter(row => row[1] === "organization/research-cycles").length, 1);
  assert.ok(v.calls.filter(row => row[1].endsWith("/execute")).every(row => row[1] === `organization/research-cycles/${cycle.cycle.id}/execute`));
  assert.match(text(v.host.tree), /Recorded official story/); v.host.unmount();
});
test("a late selected draft cannot open after the editorial direction changes", async () => {
  const pending = deferred(); const v = stories((_s, route) => route.endsWith("/workflow") ? pending.promise : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Create story"); await v.host.settle();
  const mode = elements(v.host.tree).find(row => row.type === "button" && text(row) === "CEO mode"); mode.props.onClick(); v.host.render(); pending.resolve(clone(workflow)); await v.host.settle();
  assert.equal(v.created.length, 0); v.host.unmount();
});
test("selected draft must be durably linked to the exact chosen topic", async () => {
  const v = stories((_s, route) => route === `organization/research-cycles/${cycle.cycle.id}` ? clone(cycle) : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Create story"); await v.host.settle();
  assert.equal(v.created.length, 0); assert.match(text(v.host.tree), /not linked to the topic you chose/); v.host.unmount();
});
for (const mutate of [run => run.tenant_id = id(99), run => run.influencer_id = id(99), run => run.state = "PUBLISHED", run => run.mission_id = "missing", run => run.qa_report_id = null]) test("selected draft rejects invalid ownership, state and QA contracts", () => {
  const value = clone(workflow); mutate(value); assert.throws(() => helpers.checkedProposalWorkflow(value, session, creator.id, proposal));
});
test("previously linked topic cannot open a different workflow revision", () => assert.throws(() => helpers.checkedProposalWorkflow(workflow, session, creator.id, { ...proposal, workflow_run_id: id(99) })));
test("research responses require an exact typed editorial profile ID", () => {
  for (const invalid of [undefined, null, "missing", 1]) { const malformed = clone(cycle); malformed.cycle.profile_id = invalid; assert.throws(() => helpers.checkedCycle(malformed, creator.id)); }
  assert.equal(helpers.currentTopicProfile(cycle, profile), true);
  assert.equal(helpers.currentTopicProfile(cycle, { ...profile, id: id(99) }), false);
  assert.equal(helpers.currentTopicProfile(cycle, null), false);
});
test("historical topics cannot be drafted after a saved editorial profile revision", async () => {
  const current = clone(profile); current.id = id(90); current.version = 2;
  const v = stories((_s, route) => route.endsWith("/profile") ? current : route === "organization/dashboard" ? { cycles: [{ id: cycle.cycle.id, influencer_id: creator.id }] } : undefined);
  await v.host.settle();
  const draft = elements(v.host.tree).find(row => row.type === "button" && text(row) === "Create story");
  assert.ok(draft.props.disabled); assert.match(text(v.host.tree), /Saved topics need fresh research/);
  draft.props.onClick(); await v.host.settle();
  assert.equal(v.created.length, 0); assert.ok(!v.calls.some(row => row[1].endsWith("/workflow"))); v.host.unmount();
});
test("pending research on an old editorial profile cannot be resumed", async () => {
  const current = clone(profile); current.id = id(90); current.version = 2;
  const held = clone(cycle); held.cycle.state = "RETRY_WAIT";
  const v = stories((_s, route) => route.endsWith("/profile") ? current : route === "organization/dashboard" ? { cycles: [{ id: cycle.cycle.id, influencer_id: creator.id }] } : route === `organization/research-cycles/${cycle.cycle.id}` ? held : undefined);
  await v.host.settle(); const resume = elements(v.host.tree).find(row => row.type === "button" && text(row) === "Resume saved research");
  assert.ok(resume.props.disabled); resume.props.onClick(); await v.host.settle();
  assert.ok(!v.calls.some(row => row[1].endsWith("/execute"))); v.host.unmount();
});
test("a profile changed remotely during backoff starts fresh research instead of remapping old work", async () => {
  const updated = clone(profile); updated.id = id(90); updated.version = 2;
  const held = clone(cycle); held.cycle.state = "RETRY_WAIT";
  const fresh = clone(cycle); fresh.cycle.id = id(91); fresh.cycle.profile_id = updated.id; fresh.cycle.intent = { ...fresh.cycle.intent, profile_id: updated.id, profile_version: updated.version };
  let starts = 0;
  const v = stories((_s, route) => route.endsWith("/profile") ? starts ? updated : clone(profile) : route === "organization/research-cycles" ? ++starts === 1 ? clone(cycle) : fresh : route.endsWith("/execute") ? starts === 1 ? held : fresh : undefined);
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  assert.match(text(v.host.tree), /Saved topics need fresh research/);
  click(v.host, "Suggest topics"); await v.host.settle();
  assert.equal(starts, 2); const writes = v.calls.filter(row => row[1] === "organization/research-cycles");
  assert.notEqual(writes[0][3].idempotency_key, writes[1][3].idempotency_key);
  const draft = elements(v.host.tree).find(row => row.type === "button" && text(row) === "Create story");
  assert.ok(!draft.props.disabled); v.host.unmount();
});

const summary = { schema_version: 1, status: "ENROLLED", checkout_ready: false, checkout_client_token: null, environment: "sandbox", reason: null, plan: { monthly_price_cents: 4900, currency: "USD", free_carousels: 3, free_video_trial: 1, free_video_seconds: 15, paid_carousels: 10, paid_videos: 10, paid_video_seconds: 30 }, influencers: [] };
function billing(handler, options = {}) { const calls = [], opens = []; const props = { session, creators: [creator], admin: true }; const host = mount(load("studio/Billing.tsx", { ...stubs, "./paddleCheckout": { openPaddleCheckout: async (...args) => opens.push(args), closePaddleCheckout() {} }, "./types": { ...types, request: async (...args) => { calls.push(args); const override = handler?.(...args); return override !== undefined ? override : { ...summary, ...options }; } } }), props); return { host, calls, opens, props }; }
test("unconfigured payment screen never loads SDK or starts a checkout", async () => { const v = billing(); await v.host.settle(); assert.match(text(v.host.tree), /Payments are not enabled/); assert.equal(v.opens.length, 0); assert.ok(v.calls.every(row => row[2] === "GET")); v.host.unmount(); });
test("owner exemption remains distinct from tenant admin and provider spending", async () => { const v = billing(null, { status: "OWNER_EXEMPT" }); await v.host.settle(); assert.match(text(v.host.tree), /Platform owner/); assert.match(text(v.host.tree), /Generation availability and approval requirements still apply/); assert.ok(!text(v.host.tree).includes("Add a paid influencer")); v.host.unmount(); });

test("customer plan view keeps subscription terms visible and platform audit cost reasons private", async () => { const v = billing(null, { reason: "Internal provider reservation US$4.20; account-ratecard verified" }); await v.host.settle(); const copy = text(v.host.tree); assert.match(copy, /\$49/); assert.match(copy, /10 carousels \+ 10 videos each month/); assert.doesNotMatch(copy, /4\.20|account-ratecard|Internal provider reservation/); v.host.unmount(); });
for (const status of ["UNENROLLED", "OWNER_EXEMPT"]) test(`pilot pricing is explicitly provisional for ${status}`, async () => { const v = billing(null, { status }); await v.host.settle(); assert.match(text(v.host.tree), /Public launch pricing is under review/); assert.match(text(v.host.tree), /Pilot allowance proposal, not a paid offer/); assert.doesNotMatch(text(v.host.tree), /\$49/); assert.equal(v.opens.length, 0); v.host.unmount(); });
test("explicit checkout uses exact server transaction without granting browser entitlements", async () => { const result = { status: "READY", transaction_id: "txn_" + "a".repeat(26), amount_cents: 4900, currency: "USD", interval: "month", quantity: 1 }; const v = billing((_s, route) => route.endsWith("/checkout") ? result : undefined, { checkout_ready: true, checkout_client_token: "test_public" }); await v.host.settle(); click(v.host, "Add a paid influencer - $49 / month"); await v.host.settle(); assert.equal(v.opens.length, 1); assert.equal(v.opens[0][2], result.transaction_id); assert.match(text(v.host.tree), /verified server notification/); assert.equal(v.calls.filter(row => row[2] === "POST").length, 1); v.host.unmount(); });
test("unknown checkout outcome cannot open a second payment", async () => { const v = billing((_s, route) => route.endsWith("/checkout") ? { status: "UNKNOWN_OUTCOME", transaction_id: null, amount_cents: 4900, currency: "USD", interval: "month", quantity: 1 } : undefined, { checkout_ready: true, checkout_client_token: "test_public" }); await v.host.settle(); click(v.host, "Add a paid influencer - $49 / month"); await v.host.settle(); assert.equal(v.opens.length, 0); assert.match(text(v.host.tree), /Contact the administrator/); v.host.unmount(); });
test("changed checkout price fails before the SDK opens", async () => { const v = billing((_s, route) => route.endsWith("/checkout") ? { status: "READY", transaction_id: "txn_" + "a".repeat(26), amount_cents: 9900, currency: "USD", interval: "month", quantity: 1 } : undefined, { checkout_ready: true, checkout_client_token: "test_public" }); await v.host.settle(); click(v.host, "Add a paid influencer - $49 / month"); await v.host.settle(); assert.equal(v.opens.length, 0); assert.match(text(v.host.tree), /terms could not be validated/); v.host.unmount(); });
test("late checkout after switching workspace never opens another user's payment", async () => { const pending = deferred(); const v = billing((_s, route) => route.endsWith("/checkout") ? pending.promise : undefined, { checkout_ready: true, checkout_client_token: "test_public" }); await v.host.settle(); click(v.host, "Add a paid influencer - $49 / month"); v.host.render({ ...v.props, session: { tenant: id(99), token: "other" } }); pending.resolve({ status: "READY", transaction_id: "txn_" + "a".repeat(26), amount_cents: 4900, currency: "USD", interval: "month", quantity: 1 }); await v.host.settle(); assert.equal(v.opens.length, 0); v.host.unmount(); });
test("billing response rejects negative usage and unrecognized plan terms", () => { const helper = exported("Billing.tsx").checkedBilling; assert.throws(() => helper({ ...summary, plan: { ...summary.plan, monthly_price_cents: 1 } })); assert.throws(() => helper({ ...summary, influencers: [{ influencer_id: id(2), plan: "PAID", active: true, carousel_used: -1, video_used: 0 }] })); });
test("Paddle module rejects bad transaction and environment token before external loading", async () => { const helper = exported("paddleCheckout.ts"); await assert.rejects(() => helper.openPaddleCheckout("live", "test_token", "txn_" + "a".repeat(26), () => true)); await assert.rejects(() => helper.openPaddleCheckout("sandbox", "test_token", "javascript:evil", () => true)); });
