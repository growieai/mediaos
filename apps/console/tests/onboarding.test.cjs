// Offline onboarding event flows. No provider calls or shared database.
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, change, field, form, submit, deferred } = require("./component-harness.cjs");

const session = { tenant: "onboarding-tenant-a", token: "fixture-access-a" };
const categories = [
  { id: "education", name: "Education", description: "Teach clearly", accent: "yellow" },
  { id: "technology", name: "Technology", description: "Explain digital tools", accent: "blue" },
];
const icons = { default: () => null, categoryIcon: { education: "book", technology: "book" } };
const modal = { default: () => null };
const saved = { id: "saved-creator", mission_id: "saved-mission", name: "Edited creator" };
function drafts() {
  return {
    schema_version: 1, execution_mode: "MOCK", mode: "MOCK",
    notice: "Mock mode: template-based drafts. No AI model was called and nothing was saved.",
    suggestions: ["practical", "explainer", "community"].map((id, n) => ({
      id, label: ["Practical guide", "Clear explanations", "Useful conversations"][n],
      name: ["Noa", "Alex", "Sage"][n], audience: ["Curious learners", "Independent educators"],
      objective: `Help curious learners understand ${["daily study habits", "complex ideas", "learning questions"][n]} using sources and human review.`,
    })),
  };
}
function wizard(handler, extra = {}) {
  const calls = [], created = [];
  const props = { session, categories, initialCategory: "education", mockMode: true, onClose() {}, onCreated: async value => { created.push(value); }, ...extra };
  const request = async (...args) => { if (args[1] === "billing/summary") return { schema_version: 1, status: "UNENROLLED", environment: "sandbox", checkout_ready: false }; calls.push(args); return handler ? handler(...args) : args[1] === "studio/onboarding-drafts" ? drafts() : saved; };
  const component = load("studio/CreatorWizard.tsx", { "./types": { initials: name => name.slice(0, 2), request }, "./Icons": icons, "./Modal": modal });
  const host = mount(component, props);
  if (extra.chooseCountry !== false) change(host, "Target country", "ES");
  return { host, props, calls, created };
}
function buttons(host, name) { return elements(host.tree).filter(node => node.type === "button" && text(node).trim() === name); }
function button(host, name, n = 0) { const node = buttons(host, name)[n]; assert.ok(node, `button exists: ${name}`); return node; }
function click(host, name, n = 0) { const node = button(host, name, n); assert.ok(!node.props.disabled, `${name} enabled`); node.props.onClick(); host.render(); }
function category(host, id) { elements(host.tree).find(node => node.type === "button" && node.props.className?.includes(`category-option category-${id}`)).props.onClick(); host.render(); }
function helperExports() {
  const source = fs.readFileSync(path.join(__dirname, "../app/studio/CreatorWizard.tsx"), "utf8");
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText;
  const result = { exports: {} };
  new Function("require", "module", "exports", code)(name => ({ react: {}, "react/jsx-runtime": {}, "./Icons": icons, "./Modal": modal, "./types": {} })[name], result, result.exports);
  return result.exports;
}

test("a valid category entry skips its repeated step while preserving category changes and entered identity", async () => {
  const { host, calls } = wizard(); await host.settle();
  assert.equal(host.tree.props.title, "Create new"); assert.match(text(host.tree), /REVIEW AND CREATE/);
  change(host, "Creator name", "Keep this identity"); change(host, "Who is their content for?", "Readers");
  click(host, "Change category"); assert.match(text(host.tree), /CHOOSE A CATEGORY/); category(host, "technology"); await host.settle();
  assert.equal(field(host, "Creator name").props.value, "Keep this identity");
  assert.equal(field(host, "Who is their content for?").props.value, "Readers"); assert.equal(calls.length, 2);
});

for (const initialCategory of ["", "unavailable-category"]) test(`an unselected or unavailable category still requires an explicit choice: ${initialCategory}`, async () => {
  const { host, calls } = wizard(undefined, { initialCategory }); await host.settle();
  assert.match(text(host.tree), /CHOOSE A CATEGORY/); assert.equal(buttons(host, "Create influencer").length, 0); assert.equal(calls.length, 0);
  category(host, "education"); await host.settle(); assert.match(text(host.tree), /REVIEW AND CREATE/); assert.equal(calls.length, 1);
});

test("onboarding prepares, optionally edits and saves the exact reviewed identity", async () => {
  const { host, calls, created } = wizard(); await host.settle();
  assert.deepEqual(calls[0].slice(1, 4), ["studio/onboarding-drafts", "POST", { category_id: "education", target_country: "ES", language: "en", tone: "CLEAR", audience: [] }]);
  assert.equal(field(host, "Creator name").props.value, "Noa"); assert.equal(field(host, "Editorial mission").props.value, drafts().suggestions[0].objective);
  assert.match(text(host.tree), /Template preview/); assert.match(text(host.tree), /No AI calls or charges/);
  click(host, "Use this direction", 1); change(host, "Creator name", "Edited creator"); change(host, "Who is their content for?", "Independent writers, Local teams");
  change(host, "Content language", "es"); change(host, "Editorial tone", "WARM"); change(host, "Editorial mission", "Teach practical writing with cited examples and human editorial review.");
  submit(host, 0); await host.settle(); assert.equal(calls.length, 3); assert.deepEqual(created, [saved]);
  assert.deepEqual({ ...calls[2][3], idempotency_key: undefined }, { name: "Edited creator", category_id: "education", target_country: "ES", language: "es", tone: "WARM", audience: ["Independent writers", "Local teams"], objective: "Teach practical writing with cited examples and human editorial review.", idempotency_key: undefined });
});

test("direction choice preserves a name already entered by the user", async () => {
  const { host } = wizard(); await host.settle(); change(host, "Creator name", "My chosen name");
  click(host, "Suggest other directions"); await host.settle(); click(host, "Use this direction"); assert.equal(field(host, "Creator name").props.value, "My chosen name");
});

test("suggesting alternatives keeps the current mission until an explicit direction choice", async () => {
  const { host, calls } = wizard(); await host.settle(); change(host, "Editorial mission", "A mission I wrote myself.");
  click(host, "Suggest other directions"); await host.settle(); assert.equal(field(host, "Editorial mission").props.value, "A mission I wrote myself.");
  click(host, "Use this direction", 2); assert.equal(field(host, "Editorial mission").props.value, drafts().suggestions[2].objective);
  assert.ok(calls.every(call => call[1] === "studio/onboarding-drafts"));
});

test("double-clicked suggestion is a single request and can be regenerated after completion", async () => {
  const response = deferred(); const { host, calls } = wizard(() => response.promise);
  const suggest = button(host, "Preparing suggestions…").props.onClick;
  suggest(); suggest(); host.render(); assert.equal(calls.length, 1);
  response.resolve(drafts()); await host.settle(); click(host, "Suggest other directions"); await host.settle(); assert.equal(calls.length, 2);
});

test("suggestion errors preserve existing writing and permit a clean retry", async () => {
  let attempt = 0; const { host, calls } = wizard(async () => { if (++attempt === 2) throw new Error("Suggestions unavailable"); return drafts(); }); await host.settle();
  change(host, "Editorial mission", "A mission I want to keep."); click(host, "Suggest other directions"); await host.settle();
  assert.match(text(host.tree), /Suggestions unavailable/); assert.equal(field(host, "Editorial mission").props.value, "A mission I want to keep.");
  click(host, "Suggest other directions"); await host.settle(); assert.equal(calls.length, 3); assert.equal(buttons(host, "Use this direction").length, 3);
});

for (const [label, value] of [["Creator name", "New name"], ["Who is their content for?", "Different audience"], ["Content language", "es"], ["Editorial tone", "WARM"]]) test(`editing ${label} cancels an in-flight suggestion without blocking another request`, async () => {
  const old = deferred(); let first = true;
  const { host, calls } = wizard(() => { if (first) { first = false; return old.promise; } return drafts(); });
  change(host, label, value); assert.equal(calls[0][4].aborted, true); if (label === "Content language") await host.settle(); click(host, "Suggest other directions"); await host.settle();
  const stale = drafts(); stale.suggestions.forEach(row => { row.name = "Old response"; }); old.resolve(stale); await host.settle();
  assert.equal(calls.length, label === "Content language" ? 3 : 2); assert.ok(!text(host.tree).includes("Old response")); assert.equal(buttons(host, "Use this direction").length, 3);
});

test("editing after preview revokes a captured Apply handler", async () => {
  const { host } = wizard(); await host.settle(); const apply = button(host, "Use this direction").props.onClick;
  change(host, "Creator name", "Keep this name"); change(host, "Who is their content for?", "Keep this audience"); apply(); host.render();
  assert.equal(field(host, "Creator name").props.value, "Keep this name"); assert.equal(field(host, "Who is their content for?").props.value, "Keep this audience");
});

test("editing the mission during drafting prevents a late replacement", async () => {
  const response = deferred(); const { host, calls } = wizard(() => response.promise);
  change(host, "Editorial mission", "My freshly written editorial direction."); response.resolve(drafts()); await host.settle();
  assert.equal(calls[0][4].aborted, true); assert.equal(buttons(host, "Use this direction").length, 0); assert.equal(field(host, "Editorial mission").props.value, "My freshly written editorial direction.");
});

test("changing category view revokes captured suggestion and Apply handlers", async () => {
  const { host, calls } = wizard(); await host.settle(); const suggest = button(host, "Suggest other directions").props.onClick; const apply = button(host, "Use this direction").props.onClick;
  click(host, "Change category"); suggest(); apply(); await host.settle(); assert.equal(calls.length, 1); assert.match(text(host.tree), /CHOOSE A CATEGORY/);
  category(host, "education"); await host.settle(); assert.equal(field(host, "Creator name").props.value, "Noa"); assert.equal(calls.length, 1);
});

for (const mode of ["tenant", "token", "category", "mock-mode"]) test(`${mode} changes discard old suggestions and their captured handlers`, async () => {
  const response = deferred(); const { host, props, calls } = wizard(() => response.promise);
  const suggest = button(host, "Preparing suggestions…").props.onClick;
  const changed = mode === "tenant" ? { session: { ...session, tenant: "tenant-b" } } : mode === "token" ? { session: { ...session, token: "other-token" } } : mode === "category" ? { initialCategory: "technology" } : { mockMode: false };
  host.render({ ...props, ...changed }); assert.equal(field(host, "Target country").props.value, ""); change(host, "Target country", "ES"); response.resolve(drafts()); await host.settle(); const count = calls.length; suggest(); await host.settle();
  assert.equal(calls.length, count); assert.equal(count, mode === "mock-mode" ? 1 : 2); assert.equal(calls[0][4].aborted, true);
});

test("unmount aborts helper requests and suppresses their continuations", async () => {
  const response = deferred(); const { host, calls, created } = wizard(() => response.promise); const suggest = button(host, "Preparing suggestions…").props.onClick;
  host.unmount(); response.resolve(drafts()); await host.settle(); suggest(); await host.settle();
  assert.equal(calls.length, 1); assert.equal(calls[0][4].aborted, true); assert.equal(buttons(host, "Use this direction").length, 0); assert.deepEqual(created, []);
});

test("StrictMode effect replay cancels old previews and permits a fresh automatic preview", async () => {
  const old = deferred(); let first = true; const { host, calls } = wizard(() => { if (first) { first = false; return old.promise; } return drafts(); });
  host.replayEffects(); assert.equal(field(host, "Target country").props.value, ""); change(host, "Target country", "ES"); await host.settle(); const stale = drafts(); stale.suggestions.forEach(row => { row.name = "Canceled draft"; }); old.resolve(stale); await host.settle();
  assert.equal(calls.length, 2); assert.equal(calls[0][4].aborted, true); assert.ok(!text(host.tree).includes("Canceled draft")); assert.equal(buttons(host, "Use this direction").length, 3);
});

test("disabled live-mode onboarding exposes no callable suggestion and makes no model request", async () => {
  const { host, calls } = wizard(undefined, { mockMode: false }); await host.settle();
  assert.equal(buttons(host, "Suggest other directions").length, 0); assert.equal(calls.length, 0); assert.match(text(host.tree), /Live AI drafting is not configured/);
});

test("oversized identity inputs cannot be sent through a suggestion handler", async () => {
  const { host, calls } = wizard(); await host.settle(); change(host, "Creator name", "x".repeat(101)); click(host, "Suggest other directions"); await host.settle();
  assert.equal(calls.length, 1); assert.match(text(host.tree), /1.100/);
});

test("a pending helper cannot silently replace a submitted reviewed mission", async () => {
  const response = deferred(); let attempt = 0;
  const { host, calls, created } = wizard((_session, endpoint) => endpoint === "studio/onboarding-drafts" ? ++attempt === 1 ? drafts() : response.promise : saved); await host.settle();
  click(host, "Suggest other directions"); assert.equal(button(host, "Create influencer").props.disabled, true); submit(host, 0); assert.equal(calls.length, 2);
  change(host, "Editorial mission", "Reviewed mission ready to save."); submit(host, 0); await host.settle(); response.resolve(drafts()); await host.settle();
  assert.equal(calls[1][4].aborted, true); assert.deepEqual(created, [saved]); assert.equal(calls[2][3].objective, "Reviewed mission ready to save.");
});

const invalidResponses = [
  ["null", () => null], ["schema version", value => ({ ...value, schema_version: 2 })],
  ["missing execution mode", value => { delete value.execution_mode; return value; }],
  ["non-preview execution mode", value => ({ ...value, execution_mode: "MODEL" })],
  ["legacy provider details", value => ({ ...value, provider: "mock" })],
  ["legacy cost details", value => ({ ...value, cost: 0 })],
  ["provider", value => ({ ...value, provider: "openai" })], ["paid mode", value => ({ ...value, mode: "REAL", cost: 1 })],
  ["missing suggestion", value => ({ ...value, suggestions: value.suggestions.slice(1) })],
  ["duplicate direction", value => { value.suggestions[1].id = "practical"; return value; }],
  ["oversized mission", value => { value.suggestions[0].objective = "x".repeat(501); return value; }],
  ["control characters", value => { value.suggestions[0].name = "Name\nInjected line"; return value; }],
  ["ambiguous audience delimiter", value => { value.suggestions[0].audience = ["One, Two"]; return value; }],
  ["duplicate audience", value => { value.suggestions[0].audience = ["Readers", "Readers"]; return value; }],
  ["untrimmed audience", value => { value.suggestions[0].audience = [" Readers"]; return value; }],
];
for (const [name, invalid] of invalidResponses) test(`invalid ${name} response cannot populate the form`, async () => {
  const { host } = wizard(() => invalid(drafts())); await host.settle();
  assert.equal(field(host, "Creator name").props.value, ""); assert.equal(button(host, "Create influencer").props.disabled, true);
  change(host, "Editorial mission", "Keep this reviewed mission."); click(host, "Suggest other directions"); await host.settle();
  assert.equal(buttons(host, "Use this direction").length, 0); assert.match(text(host.tree), /could not be validated/); assert.equal(field(host, "Editorial mission").props.value, "Keep this reviewed mission.");
});

test("response validation counts Unicode code points consistently with the API", () => {
  const { checkedOnboardingDrafts } = helperExports(); const value = drafts(); value.suggestions[0].name = "\u{1f30d}".repeat(100);
  assert.equal(checkedOnboardingDrafts(value), value); value.suggestions[0].name += "\u{1f30d}"; assert.throws(() => checkedOnboardingDrafts(value), /could not be validated/);
});
