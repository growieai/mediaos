const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, field, change, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const session = { tenant: id(1), token: "test-only" };
const creator = { id: id(2), name: "Test creator", category_id: "business", objective: "Help the saved audience" };
const profile = { schema_version: 1, id: id(3), version: 1, influencer_id: creator.id, profile: { schema_version: 1, category_ids: ["business"], audience_segment_ids: [id(4)], geography: ["ES"], topics: [] }, coverage: [{ category_id: "business", source: "BDNS", country: "ES", enabled: true }], audiences: [{ id: id(4), code: "GENERIC_SMB" }], mission_policy_ready: true, policy_templates: [] };
const workflow = { id: id(7), tenant_id: session.tenant, influencer_id: creator.id, mission_id: id(8), state: "AWAITING_APPROVAL", source_snapshot_id: id(9), asset_version_id: id(10), research_version_id: id(11), qa_report_id: id(12) };
const cycle = { schema_version: 1, cycle: { id: id(5), influencer_id: creator.id, profile_id: profile.id, state: "COMPLETED", retry_at: null, error_category: null }, proposals: [{ id: id(6), status: "VERIFIED", expires_at: "2099-01-01T00:00:00Z", workflow_run_id: workflow.id, payload: { title: "Verified recorded story", reasons: ["Matches saved mission"], next_action: "CREATE_DRAFT", source_urls: ["https://www.boe.es/"], score: 70, verification: "VERIFIED", notice: "Review exact evidence before approval" } }], attempts: [], audit: [] };
const result = { schema_version: 1, status: "READY_FOR_REVIEW", execution_mode: "DETERMINISTIC", cycle, selected_proposal_id: id(6), workflow, blockers: [] };
const clone = value => structuredClone(value);
const stubs = { "./Icons": { default: () => null }, "./Modal": { default: () => null } };
function exported(name, deps = {}) {
  const source = fs.readFileSync(path.join(__dirname, "../app/studio", name), "utf8");
  const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  const module = { exports: {} }; new Function("require", "module", "exports", compiled)(key => ({ react: {}, "react/jsx-runtime": {}, ...stubs, ...deps })[key] || {}, module, module.exports); return module.exports;
}
const types = exported("types.ts");
const helpers = exported("AgentWorkspace.tsx", { "./types": types });
function setup(handler) {
  const calls = [], created = []; const props = { session, creators: [creator], categories: [{ id: "business", name: "Business" }], initialCreatorId: creator.id, operator: true, onClose() {}, onManual() {}, onCreated: async run => created.push(run) };
  const request = async (...args) => { calls.push(args); const override = handler?.(...args); if (override !== undefined) return override; if (args[1].endsWith("/profile")) return clone(profile); if (args[1] === "organization/dashboard") return { cycles: [] }; if (args[1] === "organization/story-generations") return clone(result); throw new Error("Unexpected request"); };
  const host = mount(load("studio/AgentWorkspace.tsx", { ...stubs, "./types": { ...types, request } }), props); return { host, calls, created, props };
}
function button(host, name) { const found = elements(host.tree).find(item => item.type === "button" && text(item).trim() === name); assert.ok(found, name); return found; }
function click(host, name) { const item = button(host, name); assert.ok(!item.props.disabled); item.props.onClick(); host.render(); }
test("one Generate stories action opens a QA-passing draft without mandatory fields or approval writes", async () => {
  const v = setup(); await v.host.settle(); const custom = elements(v.host.tree).find(item => item.type === "details" && text(item).includes("Customize · optional")); assert.ok(custom && !custom.props.open);
  assert.ok(v.calls.every(item => item[2] === "GET")); click(v.host, "Generate stories"); await v.host.settle();
  const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes.length, 1); assert.equal(writes[0][1], "organization/story-generations"); assert.equal(writes[0][3].creator_id, creator.id); assert.equal(writes[0][3].topic, ""); assert.equal(v.created[0].state, "AWAITING_APPROVAL"); v.host.unmount();
});
test("lost generation response retries the same key and never submits paid work", async () => {
  let first = true; const v = setup((_s, route) => route === "organization/story-generations" && first ? (first = false, Promise.reject(new Error("Connection interrupted"))) : undefined);
  await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle(); const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes.length, 2); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); assert.equal(v.created.length, 1); v.host.unmount();
});
test("rapid repeated clicks create one request", async () => {
  const pending = deferred(); const v = setup((_s, route) => route === "organization/story-generations" ? pending.promise : undefined); await v.host.settle(); const action = button(v.host, "Generate stories"); action.props.onClick(); action.props.onClick(); await v.host.settle(); assert.equal(v.calls.filter(item => item[2] === "POST").length, 1); pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 1); v.host.unmount();
});
for (const status of ["NEEDS_INPUT", "RETRY_WAIT", "FAILED"]) test(`a ${status} result explains the next step without opening an approval`, async () => {
  const held = { ...clone(result), status, workflow: null, selected_proposal_id: null, blockers: [{ code: "SOURCE_REQUIRED", message: "Connect a trusted source for this category.", action: "ADD_SOURCE", retry_at: null }] };
  const v = setup((_s, route) => route === "organization/story-generations" ? held : undefined); await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle(); assert.match(text(v.host.tree), /Connect a trusted source/); assert.equal(v.created.length, 0); v.host.unmount();
});
test("backoff resumption retains the same saved generation key", async () => {
  let first = true; const v = setup((_s, route) => route === "organization/story-generations" && first ? (first = false, { ...clone(result), status: "RETRY_WAIT", workflow: null, selected_proposal_id: null, blockers: [{ code: "BACKOFF", message: "Wait for source backoff", action: "RETRY", retry_at: null }] }) : undefined);
  await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle(); const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); v.host.unmount();
});
test("server-adopted defaults refresh the saved profile and retain the retry key", async () => {
  let generated = false; const refreshed = clone(profile); refreshed.version = 2; refreshed.profile.topics = ["Saved server direction"];
  const held = { ...clone(result), status: "RETRY_WAIT", workflow: null, selected_proposal_id: null, blockers: [{ code: "BACKOFF", message: "Source is waiting", action: "RETRY", retry_at: null }] };
  const v = setup((_s, route) => route.endsWith("/profile") ? generated ? refreshed : clone(profile) : route === "organization/story-generations" ? generated ? clone(result) : (generated = true, held) : undefined);
  await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle(); assert.equal(field(v.host, "Content pillars").props.value, "Saved server direction"); click(v.host, "Generate stories"); await v.host.settle(); const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); assert.equal(v.created.length, 1); v.host.unmount();
});
for (const mutate of [v => v.workflow.tenant_id = id(99), v => v.workflow.influencer_id = id(99), v => v.workflow.state = "APPROVED", v => v.workflow.qa_report_id = null, v => v.selected_proposal_id = id(99), v => v.cycle.proposals[0].workflow_run_id = id(99), v => v.execution_mode = "MODEL", v => v.blockers.push({ code: "BAD", message: "Do not execute", action: "AUTO_PUBLISH", retry_at: null })]) test("malformed, stale or mismatched generation cannot be opened", () => { const value = clone(result); mutate(value); assert.throws(() => helpers.checkedGeneration(value, session, creator.id)); });
for (const event of ["tenant", "creator", "unmount", "direction"]) test(`late generation does not open after ${event} changes`, async () => {
  const pending = deferred(); const v = setup((_s, route) => route === "organization/story-generations" ? pending.promise : undefined); await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle();
  if (event === "unmount") v.host.unmount(); else if (event === "tenant") v.host.render({ ...v.props, session: { tenant: id(99), token: "other" } }); else if (event === "creator") change(v.host, "Influencer", id(99)); else change(v.host, "What should we explore?", "New direction");
  pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 0); v.host.unmount();
});
test("captured Generate handler cannot submit a superseded topic", async () => { const v = setup(); await v.host.settle(); const old = button(v.host, "Generate stories"); change(v.host, "What should we explore?", "Updated topic"); old.props.onClick(); await v.host.settle(); assert.equal(v.calls.filter(item => item[2] === "POST").length, 0); v.host.unmount(); });
test("saving edited editorial preferences does not discard its own generated draft", async () => {
  const pending = deferred(); const v = setup((_s, route, method, body) => route.endsWith("/profile") && method === "PUT" ? { ...clone(profile), version: 2, profile: body.profile } : route === "organization/story-generations" ? pending.promise : undefined);
  await v.host.settle(); change(v.host, "Content pillars", "Funding, Hiring"); click(v.host, "Generate stories"); await v.host.settle(); const saved = v.calls.find(item => item[2] === "PUT"); assert.deepEqual(saved[3].profile.topics, ["Funding", "Hiring"]); pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 1); v.host.unmount();
});
test("an exact administrator-approved default makes a new creator ready without silently writing on GET", async () => {
  const initial = { ...clone(profile), mission_policy_ready: false, research_default: { ready: true, binding_id: id(20), country: "ES", reason: null } }; initial.profile.audience_segment_ids = []; initial.profile.geography = [];
  const v = setup((_s, route) => route.endsWith("/profile") ? initial : undefined); await v.host.settle(); assert.ok(!button(v.host, "Generate stories").props.disabled); assert.ok(v.calls.every(item => item[2] === "GET")); change(v.host, "Countries or places", "US"); assert.equal(helpers.discoveryReady(initial, initial.profile, "US"), false); v.host.unmount();
});
test("read-only users cannot trigger automatic draft generation", async () => { const v = setup(); v.host.render({ ...v.props, operator: false }); await v.host.settle(); const action = button(v.host, "Generate stories"); assert.equal(action.props.disabled, true); action.props.onClick(); await v.host.settle(); assert.ok(v.calls.every(item => item[2] === "GET")); v.host.unmount(); });
test("an exhausted allowance offers plan navigation without automatically starting checkout", async () => {
  const held = { ...clone(result), status: "NEEDS_INPUT", workflow: null, selected_proposal_id: null, blockers: [{ code: "CAROUSEL_LIMIT_REACHED", message: "This allowance is used.", action: "CHECK_PLAN", retry_at: null }] };
  let opened = 0; const v = setup((_s, route) => route === "organization/story-generations" ? held : undefined); v.host.render({ ...v.props, onPlan: () => opened++ }); await v.host.settle(); click(v.host, "Generate stories"); await v.host.settle(); assert.equal(opened, 0); click(v.host, "View plan and allowance"); assert.equal(opened, 1); assert.equal(v.calls.filter(item => item[2] === "POST").length, 1); v.host.unmount();
});
