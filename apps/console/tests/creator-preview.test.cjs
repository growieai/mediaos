// Offline preview-first onboarding. No providers, payment requests or shared database.
const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, field, change, form, submit, deferred } = require("./component-harness.cjs");
const session = { tenant: "preview-tenant", token: "offline-token" };
const categories = ["education", "technology"].map(id => ({ id, name: id, description: `Explore ${id}`, accent: "blue" }));
function drafts() { return { schema_version: 1, provider: "mock", mode: "MOCK", cost: 0, notice: "Template preview. No model calls or saved identity.", suggestions: ["community", "practical", "explainer"].map(id => ({ id, label: id, name: `Creator ${id}`, audience: ["Curious learners"], objective: `Help curious learners explore ${id} topics with sources and human review.` })) }; }
function setup(handler, extra = {}) {
  const calls = [], created = [];
  const props = { session, categories, initialCategory: "education", mockMode: true, onClose() {}, onCreated: async value => { created.push(value); }, ...extra };
  const request = async (...args) => { calls.push(args); if (handler) { const result = handler(...args); if (result !== undefined) return result; } return args[1] === "billing/summary" ? { schema_version: 1, status: "UNENROLLED", environment: "sandbox", checkout_ready: false } : args[1] === "studio/onboarding-drafts" ? drafts() : { id: "saved" }; };
  const component = load("studio/CreatorWizard.tsx", { "./types": { request }, "./Icons": { default: () => null, categoryIcon: {} }, "./Modal": { default: () => null } });
  return { host: mount(component, props), props, calls, created };
}
function button(host, label) { return elements(host.tree).find(node => node.type === "button" && text(node).trim() === label); }
function customize(host) { return elements(host.tree).find(node => node.type === "details"); }
function category(host, id) { elements(host.tree).find(node => node.type === "button" && node.props.className?.includes(`category-option category-${id}`)).props.onClick(); host.render(); }
const previews = calls => calls.filter(call => call[1] === "studio/onboarding-drafts");
const saves = calls => calls.filter(call => call[1] === "studio/influencers");

test("a preselected category automatically prepares one complete practical preview and waits for Create", async () => {
  const { host, calls, created } = setup(); await host.settle();
  assert.equal(previews(calls).length, 1); assert.equal(saves(calls).length, 0); assert.deepEqual(created, []);
  assert.equal(field(host, "Creator name").props.value, "Creator practical");
  assert.equal(field(host, "Who is their content for?").props.value, "Curious learners");
  assert.match(field(host, "Editorial mission").props.value, /practical topics/);
  assert.equal(customize(host).props.open, false); assert.equal(button(host, "Create influencer").props.disabled, false);
  const preview = elements(host.tree).find(node => node.props["aria-label"] === "Influencer preview");
  assert.ok(preview); assert.match(text(preview), /Curious learners/); assert.match(text(preview), /practical topics/);
  assert.match(text(host.tree), /No AI calls or charges/); assert.match(text(host.tree), /Nothing is saved/);
});

for (const initialCategory of ["", "missing"]) test(`category choice is one click and no suggestion runs before it: ${initialCategory}`, async () => {
  const { host, calls } = setup(undefined, { initialCategory }); await host.settle();
  assert.equal(previews(calls).length, 0); assert.equal(button(host, "Create influencer"), undefined);
  category(host, "technology"); await host.settle();
  assert.equal(previews(calls).length, 1); assert.equal(previews(calls)[0][3].category_id, "technology");
  assert.equal(button(host, "Create influencer").props.disabled, false); assert.equal(saves(calls).length, 0);
});

test("preview creation saves exactly the shown identity and no checkout or generation", async () => {
  const { host, calls, created } = setup(); await host.settle();
  change(host, "Creator name", "My own name"); change(host, "Editorial mission", "A precise mission from my own editorial judgment.");
  submit(host, 0); await host.settle();
  assert.equal(saves(calls).length, 1); assert.deepEqual(created, [{ id: "saved" }]);
  assert.deepEqual({ ...saves(calls)[0][3], idempotency_key: undefined }, { category_id: "education", language: "en", tone: "CLEAR", name: "My own name", audience: ["Curious learners"], objective: "A precise mission from my own editorial judgment.", idempotency_key: undefined });
  assert.ok(calls.every(call => ["billing/summary", "studio/onboarding-drafts", "studio/influencers"].includes(call[1])));
});

test("a user edit cancels automatic preview and a late response cannot replace it", async () => {
  const pending = deferred(); const { host, calls } = setup((_session, endpoint) => endpoint === "studio/onboarding-drafts" ? pending.promise : undefined);
  change(host, "Creator name", "My typed name"); pending.resolve(drafts()); await host.settle();
  assert.equal(previews(calls)[0][4].aborted, true); assert.equal(field(host, "Creator name").props.value, "My typed name");
  assert.equal(field(host, "Editorial mission").props.value, ""); assert.equal(button(host, "Create influencer").props.disabled, true);
});

test("returning to the same category after interrupting its preview retries without saving", async () => {
  const old = deferred(); let attempts = 0;
  const { host, calls } = setup((_session, endpoint) => endpoint === "studio/onboarding-drafts" && ++attempts === 1 ? old.promise : undefined);
  button(host, "Change category").props.onClick(); host.render(); category(host, "education"); await host.settle();
  const stale = drafts(); stale.suggestions.forEach(item => { item.name = "Stale creator"; }); old.resolve(stale); await host.settle();
  assert.equal(previews(calls).length, 2); assert.equal(previews(calls)[0][4].aborted, true);
  assert.equal(field(host, "Creator name").props.value, "Creator practical"); assert.equal(saves(calls).length, 0);
});

test("a captured Create handler cannot save an earlier preview after an edit", async () => {
  const { host, calls } = setup(); await host.settle(); const save = form(host, 0).props.onSubmit;
  change(host, "Editorial mission", "A changed mission that has not been submitted."); save({ preventDefault() {} }); await host.settle();
  assert.equal(saves(calls).length, 0);
});

test("unsupported live onboarding offers manual editing without any automatic model call", async () => {
  const { host, calls } = setup(undefined, { mockMode: false }); await host.settle();
  assert.equal(previews(calls).length, 0); assert.equal(customize(host).props.open, true); assert.match(text(host.tree), /Live AI drafting is not configured/);
  change(host, "Creator name", "Manual creator"); change(host, "Who is their content for?", "Readers"); change(host, "Editorial mission", "Help readers make thoughtful decisions with evidence.");
  submit(host, 0); await host.settle(); assert.equal(saves(calls).length, 1); assert.equal(previews(calls).length, 0);
});

for (const [status, expected] of [["UNENROLLED", /customer billing is not enrolled/], ["OWNER_EXEMPT", /subscription fees are waived/], ["ENROLLED", /server confirms an available influencer slot/]]) test(`current ${status} plan status never starts checkout or promises a paid seat`, async () => {
  const { host, calls } = setup((_session, endpoint) => endpoint === "billing/summary" ? { schema_version: 1, status, environment: "live", checkout_ready: true } : undefined); await host.settle();
  assert.match(text(host.tree), expected); assert.match(text(host.tree), /does not start a payment/);
  assert.equal(calls.filter(call => call[1] === "billing/summary").length, 1); assert.equal(saves(calls).length, 0);
  assert.equal(calls.some(call => call[1] === "billing/checkout"), false);
});

test("malformed billing status is unavailable and cannot manufacture an entitlement", async () => {
  const { host, calls } = setup((_session, endpoint) => endpoint === "billing/summary" ? { schema_version: 1, status: "FREE_FOR_EVERYONE", environment: "live", checkout_ready: true } : undefined); await host.settle();
  assert.match(text(host.tree), /Plan status is unavailable/); assert.doesNotMatch(text(host.tree), /FREE_FOR_EVERYONE/); assert.equal(saves(calls).length, 0);
});

test("the prior workspace billing response is discarded after a tenant switch", async () => {
  const pending = deferred(); let billingCalls = 0;
  const { host, props } = setup((_session, endpoint) => endpoint === "billing/summary" && ++billingCalls === 1 ? pending.promise : undefined);
  host.render({ ...props, session: { ...session, tenant: "new-tenant" } }); await host.settle();
  pending.resolve({ schema_version: 1, status: "OWNER_EXEMPT", environment: "live", checkout_ready: true }); await host.settle();
  assert.match(text(host.tree), /customer billing is not enrolled/); assert.doesNotMatch(text(host.tree), /subscription fees are waived/);
});

test("opening Customize during creation cannot mutate or deadlock the saved preview", async () => {
  const pending = deferred(); const { host, calls, created } = setup((_session, endpoint) => endpoint === "studio/influencers" ? pending.promise : undefined); await host.settle();
  const edit = field(host, "Creator name").props.onChange; const toggle = customize(host).props.onToggle;
  submit(host, 0); const target = { open: true }; toggle({ currentTarget: target }); edit({ target: { value: "Late name" } }); host.render();
  assert.equal(target.open, false); assert.equal(field(host, "Creator name").props.value, "Creator practical");
  pending.resolve({ id: "saved" }); await host.settle(); assert.equal(created.length, 1); assert.equal(button(host, "Create influencer").props.disabled, false); assert.equal(saves(calls).length, 1);
});
