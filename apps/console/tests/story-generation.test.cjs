const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, field, change, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const session = { tenant: id(1), token: "test-only" };
const creator = { id: id(2), name: "Test creator", category_id: "business", objective: "Help the saved audience" };
const profile = { schema_version: 1, id: id(3), version: 1, influencer_id: creator.id, profile: { schema_version: 1, category_ids: ["business"], audience_segment_ids: [id(4)], geography: ["ES"], topics: [], creation_mode: "AUTO", preferred_output_format: "VIDEO" }, coverage: [{ category_id: "business", source: "BDNS", country: "ES", enabled: true }], audiences: [{ id: id(4), code: "GENERIC_SMB" }], mission_policy_ready: true, policy_templates: [] };
const workflow = { id: id(7), tenant_id: session.tenant, influencer_id: creator.id, mission_id: id(8), state: "AWAITING_APPROVAL", source_snapshot_id: id(9), asset_version_id: id(10), research_version_id: id(11), qa_report_id: id(12) };
const cycle = { schema_version: 1, cycle: { id: id(5), influencer_id: creator.id, profile_id: profile.id, state: "COMPLETED", retry_at: null, error_category: null, intent: { creation_mode: "AUTO", preferred_output_format: "VIDEO", profile_id: profile.id, profile_version: profile.version } }, proposals: [{ id: id(6), status: "VERIFIED", expires_at: "2099-01-01T00:00:00Z", workflow_run_id: workflow.id, payload: { title: "Verified recorded story", reasons: ["Matches saved mission"], next_action: "CREATE_DRAFT", source_urls: ["https://www.boe.es/"], score: 70, verification: "VERIFIED", notice: "Review exact evidence before approval" } }], attempts: [], audit: [] };
const result = { schema_version: 1, status: "READY_FOR_REVIEW", execution_mode: "DETERMINISTIC", intent: { ...cycle.cycle.intent }, cycle, selected_proposal_id: id(6), workflow, blockers: [] };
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
  const calls = [], created = [], intents = []; const props = { session, creators: [creator], categories: [{ id: "business", name: "Business" }], initialCreatorId: creator.id, operator: true, onClose() {}, onManual() {}, onCreated: async (run, intent) => { created.push(run); intents.push(intent); } };
  const request = async (...args) => { calls.push(args); const override = handler?.(...args); if (override !== undefined) return override; if (args[1].endsWith("/profile")) return clone(profile); if (args[1] === "organization/dashboard") return { cycles: [] }; if (args[1] === "organization/story-generations") return clone(result); throw new Error("Unexpected request"); };
  const host = mount(load("studio/AgentWorkspace.tsx", { ...stubs, "./types": { ...types, request } }), props); return { host, calls, created, intents, props };
}
function button(host, name) { const found = elements(host.tree).find(item => item.type === "button" && text(item).trim() === name); assert.ok(found, name); return found; }
function click(host, name) { const item = button(host, name); assert.ok(!item.props.disabled); item.props.onClick(); host.render(); }
test("one Prepare my next story action opens a QA-passing draft without mandatory fields or approval writes", async () => {
  const v = setup(); await v.host.settle(); const custom = elements(v.host.tree).find(item => item.type === "details" && text(item).includes("Customize · optional")); assert.ok(custom && !custom.props.open);
  assert.ok(v.calls.every(item => item[2] === "GET")); click(v.host, "Prepare my next story"); await v.host.settle();
  const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes.length, 1); assert.equal(writes[0][1], "organization/story-generations"); assert.equal(writes[0][3].creator_id, creator.id); assert.equal(writes[0][3].topic, ""); assert.equal(v.created[0].state, "AWAITING_APPROVAL"); v.host.unmount();
});
test("lost generation response retries the same key and never submits paid work", async () => {
  let first = true; const v = setup((_s, route) => route === "organization/story-generations" && first ? (first = false, Promise.reject(new Error("Connection interrupted"))) : undefined);
  await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes.length, 2); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); assert.equal(v.created.length, 1); v.host.unmount();
});
test("rapid repeated clicks create one request", async () => {
  const pending = deferred(); const v = setup((_s, route) => route === "organization/story-generations" ? pending.promise : undefined); await v.host.settle(); const action = button(v.host, "Prepare my next story"); action.props.onClick(); action.props.onClick(); await v.host.settle(); assert.equal(v.calls.filter(item => item[2] === "POST").length, 1); pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 1); v.host.unmount();
});
for (const status of ["NEEDS_INPUT", "RETRY_WAIT", "FAILED"]) test(`a ${status} result explains the next step without opening an approval`, async () => {
  const held = { ...clone(result), status, workflow: null, selected_proposal_id: null, blockers: [{ code: "SOURCE_REQUIRED", message: "Connect a trusted source for this category.", action: "ADD_SOURCE", retry_at: null }] };
  const v = setup((_s, route) => route === "organization/story-generations" ? held : undefined); await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); assert.match(text(v.host.tree), /Connect a trusted source/); assert.equal(v.created.length, 0); v.host.unmount();
});
test("backoff resumption retains the same saved generation key", async () => {
  let first = true; const v = setup((_s, route) => route === "organization/story-generations" && first ? (first = false, { ...clone(result), status: "RETRY_WAIT", workflow: null, selected_proposal_id: null, blockers: [{ code: "BACKOFF", message: "Wait for source backoff", action: "RETRY", retry_at: null }] }) : undefined);
  await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); v.host.unmount();
});
test("server-adopted defaults refresh the saved profile and retain the retry key", async () => {
  let generated = false; const refreshed = clone(profile); refreshed.version = 2; refreshed.profile.topics = ["Saved server direction"];
  const held = { ...clone(result), status: "RETRY_WAIT", workflow: null, selected_proposal_id: null, blockers: [{ code: "BACKOFF", message: "Source is waiting", action: "RETRY", retry_at: null }] };
  const v = setup((_s, route) => route.endsWith("/profile") ? generated ? refreshed : clone(profile) : route === "organization/story-generations" ? generated ? clone(result) : (generated = true, held) : undefined);
  await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); assert.equal(field(v.host, "Content pillars").props.value, "Saved server direction"); click(v.host, "Prepare my next story"); await v.host.settle(); const writes = v.calls.filter(item => item[2] === "POST"); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); assert.equal(writes[0][3].expected_profile_version, writes[1][3].expected_profile_version); assert.equal(v.created.length, 1); v.host.unmount();
});
for (const mutate of [v => v.workflow.tenant_id = id(99), v => v.workflow.influencer_id = id(99), v => v.workflow.state = "APPROVED", v => v.workflow.qa_report_id = null, v => v.selected_proposal_id = id(99), v => v.cycle.proposals[0].workflow_run_id = id(99), v => v.execution_mode = "MODEL", v => v.blockers.push({ code: "BAD", message: "Do not execute", action: "AUTO_PUBLISH", retry_at: null })]) test("malformed, stale or mismatched generation cannot be opened", () => { const value = clone(result); mutate(value); assert.throws(() => helpers.checkedGeneration(value, session, creator.id)); });
for (const event of ["tenant", "creator", "unmount", "direction"]) test(`late generation does not open after ${event} changes`, async () => {
  const pending = deferred(); const v = setup((_s, route) => route === "organization/story-generations" ? pending.promise : undefined); await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle();
  if (event === "unmount") v.host.unmount(); else if (event === "tenant") v.host.render({ ...v.props, session: { tenant: id(99), token: "other" } }); else if (event === "creator") v.host.render({ ...v.props, initialCreatorId: id(99), creators: [{ ...creator, id: id(99) }] }); else { button(v.host, "CEO mode").props.onClick(); v.host.render(); }
  pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 0); v.host.unmount();
});
test("captured Generate handler cannot submit a superseded topic", async () => { const v = setup(); await v.host.settle(); const old = button(v.host, "Prepare my next story"); click(v.host, "CEO mode"); change(v.host, "Your topic", "Updated topic"); old.props.onClick(); await v.host.settle(); assert.equal(v.calls.filter(item => item[2] === "POST").length, 0); v.host.unmount(); });
test("saving edited editorial preferences does not discard its own generated draft", async () => {
  const pending = deferred(); const v = setup((_s, route, method, body) => route.endsWith("/profile") && method === "PUT" ? { ...clone(profile), version: 2, profile: body.profile } : route === "organization/story-generations" ? pending.promise : undefined);
  await v.host.settle(); change(v.host, "Content pillars", "Funding, Hiring"); click(v.host, "Prepare my next story"); await v.host.settle(); const saved = v.calls.find(item => item[2] === "PUT"); assert.deepEqual(saved[3].profile.topics, ["Funding", "Hiring"]); pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 1); v.host.unmount();
});
test("an exact administrator-approved default makes a new creator ready without silently writing on GET", async () => {
  const initial = { ...clone(profile), mission_policy_ready: false, research_default: { ready: true, binding_id: id(20), country: "ES", reason: null } }; initial.profile.audience_segment_ids = []; initial.profile.geography = [];
  const v = setup((_s, route) => route.endsWith("/profile") ? initial : undefined); await v.host.settle(); assert.ok(!button(v.host, "Prepare my next story").props.disabled); assert.ok(v.calls.every(item => item[2] === "GET")); change(v.host, "Countries or places", "US"); assert.equal(helpers.discoveryReady(initial, initial.profile, "US"), false); v.host.unmount();
});
test("read-only users cannot trigger automatic draft generation", async () => { const v = setup(); v.host.render({ ...v.props, operator: false }); await v.host.settle(); const action = button(v.host, "Prepare my next story"); assert.equal(action.props.disabled, true); action.props.onClick(); await v.host.settle(); assert.ok(v.calls.every(item => item[2] === "GET")); v.host.unmount(); });
test("an exhausted allowance offers plan navigation without automatically starting checkout", async () => {
  const held = { ...clone(result), status: "NEEDS_INPUT", workflow: null, selected_proposal_id: null, blockers: [{ code: "CAROUSEL_LIMIT_REACHED", message: "This allowance is used.", action: "CHECK_PLAN", retry_at: null }] };
  let opened = 0; const v = setup((_s, route) => route === "organization/story-generations" ? held : undefined); v.host.render({ ...v.props, onPlan: () => opened++ }); await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); assert.equal(opened, 0); click(v.host, "View plan and allowance"); assert.equal(opened, 1); assert.equal(v.calls.filter(item => item[2] === "POST").length, 1); v.host.unmount();
});

function generationFor(saved, overrides = {}) {
  const value = clone(result);
  value.intent = { creation_mode: saved.profile.creation_mode, preferred_output_format: saved.profile.preferred_output_format, profile_id: saved.id, profile_version: saved.version };
  value.cycle.cycle.profile_id = saved.id; value.cycle.cycle.intent = clone(value.intent);
  return { ...value, ...overrides };
}

function savedJourney(initial = profile, additional) {
  let saved = clone(initial);
  const v = setup((session, route, method, body) => {
    const override = additional?.(session, route, method, body, saved);
    if (override !== undefined) return override;
    if (route.endsWith("/profile") && method === "PUT") { saved = { ...saved, id: id(30 + saved.version), version: saved.version + 1, profile: clone(body.profile) }; return clone(saved); }
    if (route.endsWith("/profile")) return clone(saved);
    if (route === "organization/story-generations") return generationFor(saved);
    return undefined;
  });
  return { ...v, saved: () => saved };
}

test("Auto has one visible preparation action and no required topic or technical source form", async () => {
  const v = savedJourney(); await v.host.settle();
  const intro = elements(v.host.tree).find(node => node.props["aria-label"] === "Choose your creation mode");
  assert.deepEqual(elements(intro).filter(node => node.type === "button").map(text), ["Auto mode", "CEO mode", "Prepare my next story"]);
  assert.ok(!elements(intro).some(node => ["input", "textarea", "select"].includes(node.type)));
  assert.match(text(intro), /saved story draft is not a finished video/);
  const custom = elements(v.host.tree).find(node => node.type === "details" && text(node).includes("Customize · optional"));
  assert.ok(custom && !custom.props.open); assert.ok(v.calls.every(call => call[2] === "GET"));
  click(v.host, "Prepare my next story"); await v.host.settle();
  const start = v.calls.find(call => call[1] === "organization/story-generations");
  assert.equal(start[3].creation_mode, "AUTO"); assert.equal(start[3].preferred_output_format, "VIDEO"); assert.equal(start[3].expected_profile_version, 1); assert.equal(start[3].topic, "");
  assert.equal(v.intents[0].preferred_output_format, "VIDEO"); assert.equal(v.created[0].state, "AWAITING_APPROVAL");
  assert.ok(!v.calls.some(call => /approve|media-runs|publish|checkout/.test(call[1]))); v.host.unmount();
});

test("legacy profiles keep mode unknown on read and persist the suggested Auto choice before preparation", async () => {
  const legacy = clone(profile); delete legacy.profile.creation_mode; delete legacy.profile.preferred_output_format;
  assert.equal(helpers.checkedCreationIntent(helpers.checkedProfile(legacy, creator.id).profile), null);
  const v = savedJourney(legacy); await v.host.settle();
  assert.match(text(v.host.tree), /Auto mode is suggested/); assert.ok(v.calls.every(call => call[2] === "GET"));
  click(v.host, "Prepare my next story"); await v.host.settle();
  const save = v.calls.find(call => call[2] === "PUT"), start = v.calls.find(call => call[1] === "organization/story-generations");
  assert.equal(save[3].expected_version, 1); assert.equal(save[3].profile.creation_mode, "AUTO"); assert.equal(save[3].profile.preferred_output_format, "VIDEO");
  assert.ok(v.calls.indexOf(save) < v.calls.indexOf(start)); assert.equal(start[3].expected_profile_version, 2);
  assert.equal(v.intents[0].profile_id, v.saved().id); assert.equal(v.created.length, 1); v.host.unmount();
});

test("CEO asks only for a visible topic and saves its mode before preparing the exact input", async () => {
  const v = savedJourney(); await v.host.settle(); click(v.host, "CEO mode");
  assert.equal(button(v.host, "Prepare this topic").props.disabled, true);
  const intro = elements(v.host.tree).find(node => node.props["aria-label"] === "Choose your creation mode");
  assert.equal(elements(intro).filter(node => node.type === "input").length, 1);
  assert.ok(elements(intro).some(node => node.type === "label" && text(node) === "Your topic"));
  assert.ok(v.calls.every(call => call[2] === "GET")); change(v.host, "Your topic", "A useful story for local cafés"); click(v.host, "Prepare this topic"); await v.host.settle();
  const start = v.calls.find(call => call[1] === "organization/story-generations");
  assert.equal(start[3].topic, "A useful story for local cafés"); assert.equal(start[3].creation_mode, "CEO"); assert.equal(start[3].preferred_output_format, "VIDEO"); assert.equal(start[3].expected_profile_version, 2);
  assert.equal(v.intents[0].creation_mode, "CEO"); assert.equal(v.created.length, 1); v.host.unmount();
});

test("returning to a saved CEO profile restores the mode without restoring or inventing a topic", async () => {
  const saved = clone(profile); saved.profile.creation_mode = "CEO";
  const v = savedJourney(saved); await v.host.settle();
  assert.equal(button(v.host, "CEO mode").props["aria-pressed"], true); assert.equal(field(v.host, "Your topic").props.value, ""); assert.equal(button(v.host, "Prepare this topic").props.disabled, true);
  assert.ok(v.calls.every(call => call[2] === "GET")); v.host.unmount();
});

test("CEO can choose an exact suggested topic without resubmitting its title as a different search", async () => {
  let linked = false;
  const v = savedJourney(profile, (_s, route, _method, _body, saved) => {
    const detail = generationFor(saved).cycle; detail.proposals[0].workflow_run_id = linked ? workflow.id : null;
    if (route === "organization/research-cycles" || route.endsWith("/execute") || route === `organization/research-cycles/${cycle.cycle.id}`) return detail;
    if (route === `organization/proposals/${id(6)}/workflow`) { linked = true; return clone(workflow); }
    return undefined;
  });
  await v.host.settle(); click(v.host, "CEO mode"); click(v.host, "Suggest topics"); await v.host.settle();
  assert.equal(field(v.host, "Your topic").props.value, ""); assert.ok(!button(v.host, "Create story").props.disabled);
  click(v.host, "Create story"); await v.host.settle(); assert.equal(v.created.length, 1); assert.equal(v.intents[0].creation_mode, "CEO"); assert.equal(v.intents[0].preferred_output_format, "VIDEO");
  assert.ok(v.calls.some(call => call[1] === `organization/proposals/${id(6)}/workflow`)); assert.ok(!v.calls.some(call => call[1] === "organization/story-generations"));
  const search = v.calls.find(call => call[1] === "organization/research-cycles");
  assert.equal(search[3].creation_mode, "CEO"); assert.equal(search[3].preferred_output_format, "VIDEO"); assert.equal(search[3].expected_profile_version, v.saved().version); assert.equal(search[3].topic_selection, "SUGGESTIONS"); assert.equal(search[3].topic, "");
  assert.ok(!v.calls.some(call => /approve|media-runs|publish|checkout/.test(call[1]))); v.host.unmount();
});

for (const [mode, topic, format] of [["AUTO", "", "VIDEO"], ["CEO", "User's chosen direction", "VIDEO"], ["AUTO", "", "CAROUSEL"]]) test(`${mode}/${format} suggestions pin mode, output and profile without an unnecessary selection discriminator`, async () => {
  const v = savedJourney(profile, (_s, route, _method, _body, saved) => route === "organization/research-cycles" || route.endsWith("/execute") ? generationFor(saved).cycle : undefined);
  await v.host.settle(); if (mode === "CEO") { click(v.host, "CEO mode"); change(v.host, "Your topic", topic); }
  if (format === "CAROUSEL") change(v.host, "Content format", format);
  click(v.host, "Suggest topics"); await v.host.settle();
  const search = v.calls.find(call => call[1] === "organization/research-cycles");
  assert.equal(search[3].creation_mode, mode); assert.equal(search[3].preferred_output_format, format); assert.equal(search[3].expected_profile_version, v.saved().version); assert.equal(search[3].topic, topic);
  assert.ok(!("topic_selection" in search[3])); assert.equal(v.created.length, 0); assert.ok(!v.calls.some(call => call[1] === "organization/story-generations")); v.host.unmount();
});

test("lost CEO suggestion response retries its exact explicit request and idempotency key", async () => {
  const initial = clone(profile); initial.profile.creation_mode = "CEO"; let first = true;
  const v = savedJourney(initial, (_s, route, _method, _body, saved) => {
    if (route === "organization/research-cycles") return first ? (first = false, Promise.reject(new Error("Response interrupted"))) : generationFor(saved).cycle;
    if (route.endsWith("/execute")) return generationFor(saved).cycle;
    return undefined;
  });
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  const starts = v.calls.filter(call => call[1] === "organization/research-cycles"); assert.equal(starts.length, 2); assert.deepEqual(starts[0][3], starts[1][3]);
  assert.equal(starts[0][3].topic_selection, "SUGGESTIONS"); assert.equal(starts[0][3].expected_profile_version, 1); v.host.unmount();
});

test("reviewed-policy adoption resumes the exact suggestion cycle without creating a new request", async () => {
  const initial = clone(profile); initial.profile.creation_mode = "CEO";
  const adopted = clone(initial); adopted.id = id(90); adopted.version = 2;
  let starts = 0, executions = 0;
  const v = savedJourney(initial, (_s, route, method) => {
    if (route.endsWith("/profile") && method === "GET" && starts) return clone(adopted);
    if (route === "organization/research-cycles") { starts++; const detail = generationFor(adopted).cycle; detail.proposals[0].workflow_run_id = null; return detail; }
    if (route.endsWith("/execute")) { const detail = generationFor(adopted).cycle; detail.proposals[0].workflow_run_id = null; if (++executions === 1) { detail.cycle.state = "RETRY_WAIT"; detail.proposals = []; } return detail; }
    return undefined;
  });
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  assert.equal(starts, 1); assert.equal(executions, 2);
  const search = v.calls.find(call => call[1] === "organization/research-cycles"); assert.equal(search[3].expected_profile_version, 1); assert.equal(search[3].topic_selection, "SUGGESTIONS");
  assert.ok(v.calls.filter(call => call[1].endsWith("/execute")).every(call => call[1] === `organization/research-cycles/${cycle.cycle.id}/execute`));
  assert.ok(!button(v.host, "Create story").props.disabled); assert.equal(v.created.length, 0); v.host.unmount();
});

for (const mismatch of ["missing", "mode", "format"]) test(`new suggestions reject ${mismatch} pinned intent before executing research`, async () => {
  const v = savedJourney(profile, (_s, route, _method, _body, saved) => {
    if (route !== "organization/research-cycles") return undefined;
    const detail = generationFor(saved).cycle;
    if (mismatch === "missing") detail.cycle.intent = null; else if (mismatch === "mode") detail.cycle.intent.creation_mode = "CEO"; else detail.cycle.intent.preferred_output_format = "CAROUSEL";
    return detail;
  });
  await v.host.settle(); click(v.host, "Suggest topics"); await v.host.settle();
  assert.match(text(v.host.tree), /does not match your creation mode/); assert.ok(!v.calls.some(call => call[1].endsWith("/execute"))); assert.equal(v.created.length, 0); v.host.unmount();
});

test("switching from CEO to Auto discards the topic and does not execute until the explicit action", async () => {
  const v = savedJourney(); await v.host.settle(); click(v.host, "CEO mode"); change(v.host, "Your topic", "Previous manual topic"); click(v.host, "Auto mode");
  assert.ok(!elements(v.host.tree).some(node => node.type === "label" && text(node) === "Your topic")); assert.ok(v.calls.every(call => call[2] === "GET"));
  click(v.host, "Prepare my next story"); await v.host.settle(); assert.equal(v.calls.find(call => call[1] === "organization/story-generations")[3].topic, ""); v.host.unmount();
});

test("clicking the selected mode preserves a CEO topic and a saved Auto retry key", async () => {
  const ceo = clone(profile); ceo.profile.creation_mode = "CEO";
  const v = savedJourney(ceo); await v.host.settle(); change(v.host, "Your topic", "Keep this topic"); click(v.host, "CEO mode");
  assert.equal(field(v.host, "Your topic").props.value, "Keep this topic"); assert.ok(v.calls.every(call => call[2] === "GET")); v.host.unmount();
  let first = true;
  const w = savedJourney(profile, (_s, route, _m, _b, saved) => route === "organization/story-generations" && first ? (first = false, generationFor(saved, { status: "RETRY_WAIT", workflow: null, selected_proposal_id: null, blockers: [] })) : undefined);
  await w.host.settle(); click(w.host, "Prepare my next story"); await w.host.settle(); click(w.host, "Auto mode"); click(w.host, "Prepare my next story"); await w.host.settle();
  const writes = w.calls.filter(call => call[1] === "organization/story-generations"); assert.equal(writes[0][3].idempotency_key, writes[1][3].idempotency_key); assert.equal(w.created.length, 1); w.host.unmount();
});

test("a mode change during an interrupted request cannot open that earlier result or reuse its key", async () => {
  const pending = deferred(); let starts = 0;
  const v = savedJourney(profile, (_s, route) => route === "organization/story-generations" && ++starts === 1 ? pending.promise : undefined);
  await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle();
  button(v.host, "CEO mode").props.onClick(); v.host.render(); pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 0);
  change(v.host, "Your topic", "New CEO topic"); click(v.host, "Prepare this topic"); await v.host.settle();
  const requests = v.calls.filter(call => call[1] === "organization/story-generations"); assert.equal(requests.length, 2); assert.notEqual(requests[0][3].idempotency_key, requests[1][3].idempotency_key);
  assert.equal(requests[1][3].creation_mode, "CEO"); assert.equal(v.created.length, 1); v.host.unmount();
});

test("changing the preferred format persists it and opens only the matching returned intent", async () => {
  const v = savedJourney(); await v.host.settle(); const old = button(v.host, "Prepare my next story").props.onClick;
  change(v.host, "Content format", "CAROUSEL"); old(); await v.host.settle(); assert.ok(v.calls.every(call => call[2] === "GET"));
  click(v.host, "Prepare my next story"); await v.host.settle(); assert.equal(v.intents[0].preferred_output_format, "CAROUSEL"); assert.equal(v.calls.find(call => call[2] === "PUT")[3].profile.preferred_output_format, "CAROUSEL"); v.host.unmount();
});

test("an unsuccessful mode save stops before story creation rather than silently using the old mode", async () => {
  const v = savedJourney(profile, (_s, route, method) => route.endsWith("/profile") && method === "PUT" ? clone(profile) : undefined);
  await v.host.settle(); click(v.host, "CEO mode"); change(v.host, "Your topic", "Chosen topic"); click(v.host, "Prepare this topic"); await v.host.settle();
  assert.match(text(v.host.tree), /creation mode was not saved/); assert.ok(!v.calls.some(call => call[1] === "organization/story-generations")); assert.equal(v.created.length, 0); v.host.unmount();
});

for (const [reason, mutate] of [
  ["missing saved intent", value => { value.intent = null; }],
  ["different mode", value => { value.intent.creation_mode = "CEO"; }],
  ["different format", value => { value.intent.preferred_output_format = "CAROUSEL"; }],
  ["different profile", value => { value.intent.profile_id = id(99); }],
  ["different profile revision", value => { value.intent.profile_version = 2; }],
  ["missing pinned cycle intent", value => { value.cycle.cycle.intent = null; }],
  ["invalid profile revision", value => { value.intent.profile_version = 0; }],
  ["missing source", value => { value.workflow.source_snapshot_id = null; }],
  ["different stored request", value => { value.cycle.cycle.request = { creation_mode: "CEO", preferred_output_format: "VIDEO" }; }],
]) test(`new preparation rejects ${reason}`, () => {
  const value = clone(result); mutate(value); assert.throws(() => helpers.checkedGeneration(value, session, creator.id, { creation_mode: "AUTO", preferred_output_format: "VIDEO" }));
});

for (const fields of [
  { creation_mode: "SUPERVISOR", preferred_output_format: "VIDEO" },
  { creation_mode: "AUTO", preferred_output_format: "REEL" },
  { creation_mode: "CEO" },
  { preferred_output_format: "VIDEO" },
  { creation_mode: ["AUTO"], preferred_output_format: "VIDEO" },
  { creation_mode: ["CEO"], preferred_output_format: ["CAROUSEL"] },
  { creation_mode: "AUTO", preferred_output_format: ["VIDEO"] },
  { creation_mode: { value: "AUTO" }, preferred_output_format: "VIDEO" },
  { creation_mode: "CEO", preferred_output_format: { value: "VIDEO" } },
  { creation_mode: 1, preferred_output_format: "VIDEO" },
  { creation_mode: "AUTO", preferred_output_format: 1 },
  { creation_mode: false, preferred_output_format: "VIDEO" },
]) test(`saved mode must be an exact paired contract ${JSON.stringify(fields)}`, () => {
  const invalid = clone(profile); delete invalid.profile.creation_mode; delete invalid.profile.preferred_output_format; Object.assign(invalid.profile, fields); assert.throws(() => helpers.checkedProfile(invalid, creator.id));
});

for (const [reason, changeProps] of [
  ["principal", props => ({ ...props, session: { ...props.session, email: "other@example.test" } })],
  ["session", props => ({ ...props, session: { ...props.session, expiresAt: "2026-10-12T10:00:00Z" } })],
  ["identity revision", props => ({ ...props, creators: [{ ...creator, character_config_version_id: id(90) }] })],
  ["permissions", props => ({ ...props, operator: false })],
]) test(`pending preparation cannot cross a changed ${reason}`, async () => {
  const pending = deferred(); const v = savedJourney(profile, (_s, route) => route === "organization/story-generations" ? pending.promise : undefined);
  await v.host.settle(); click(v.host, "Prepare my next story"); await v.host.settle(); v.host.render(changeProps(v.props)); pending.resolve(clone(result)); await v.host.settle(); assert.equal(v.created.length, 0); v.host.unmount();
});
