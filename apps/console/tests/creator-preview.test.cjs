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
  const host = mount(component, props);
  if (extra.chooseCountry !== false) change(host, "Target country", "ES");
  return { host, props, calls, created };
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
  assert.deepEqual({ ...saves(calls)[0][3], idempotency_key: undefined }, { category_id: "education", target_country: "ES", language: "en", tone: "CLEAR", name: "My own name", audience: ["Curious learners"], objective: "A precise mission from my own editorial judgment.", idempotency_key: undefined });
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

for (const [status, expected] of [["UNENROLLED", /check your available influencer allowance/], ["OWNER_EXEMPT", /No workspace subscription fee/], ["ENROLLED", /available influencer allowance is required/]]) test(`current ${status} plan status never starts checkout or promises a paid seat`, async () => {
  const { host, calls } = setup((_session, endpoint) => endpoint === "billing/summary" ? { schema_version: 1, status, environment: "live", checkout_ready: true } : undefined); await host.settle();
  assert.match(text(host.tree), expected); assert.match(text(host.tree), /No payment starts/);
  assert.equal(calls.filter(call => call[1] === "billing/summary").length, 1); assert.equal(saves(calls).length, 0);
  assert.equal(calls.some(call => call[1] === "billing/checkout"), false);
});

test("malformed billing status is unavailable and cannot manufacture an entitlement", async () => {
  const { host, calls } = setup((_session, endpoint) => endpoint === "billing/summary" ? { schema_version: 1, status: "FREE_FOR_EVERYONE", environment: "live", checkout_ready: true } : undefined); await host.settle();
  assert.match(text(host.tree), /Your plan could not be loaded/); assert.doesNotMatch(text(host.tree), /FREE_FOR_EVERYONE/); assert.equal(saves(calls).length, 0);
});

test("the prior workspace billing response is discarded after a tenant switch", async () => {
  const pending = deferred(); let billingCalls = 0;
  const { host, props } = setup((_session, endpoint) => endpoint === "billing/summary" && ++billingCalls === 1 ? pending.promise : undefined);
  host.render({ ...props, session: { ...session, tenant: "new-tenant" } }); await host.settle();
  pending.resolve({ schema_version: 1, status: "OWNER_EXEMPT", environment: "live", checkout_ready: true }); await host.settle();
  assert.match(text(host.tree), /check your available influencer allowance/); assert.doesNotMatch(text(host.tree), /No workspace subscription fee/);
});

test("opening Customize during creation cannot mutate or deadlock the saved preview", async () => {
  const pending = deferred(); const { host, calls, created } = setup((_session, endpoint) => endpoint === "studio/influencers" ? pending.promise : undefined); await host.settle();
  const edit = field(host, "Creator name").props.onChange; const toggle = customize(host).props.onToggle;
  submit(host, 0); const target = { open: true }; toggle({ currentTarget: target }); edit({ target: { value: "Late name" } }); host.render();
  assert.equal(target.open, false); assert.equal(field(host, "Creator name").props.value, "Creator practical");
  pending.resolve({ id: "saved" }); await host.settle(); assert.equal(created.length, 1); assert.equal(button(host, "Create influencer").props.disabled, false); assert.equal(saves(calls).length, 1);
});


test("country is an explicit first choice before previews and creation", async () => {
  const { host, calls, created } = setup(undefined, { chooseCountry: false }); await host.settle();
  assert.equal(field(host, "Target country").props.value, ""); assert.equal(previews(calls).length, 0);
  assert.equal(button(host, "Create influencer").props.disabled, true); submit(host, 0); await host.settle();
  assert.equal(saves(calls).length, 0); assert.deepEqual(created, []); assert.match(text(host.tree), /Choose the country/);
  change(host, "Target country", "IN"); await host.settle();
  assert.equal(previews(calls).length, 1); assert.equal(button(host, "Create influencer").props.disabled, false);
  assert.match(text(host.tree), /India/); assert.equal(field(host, "Content language").props.value, "en");
  assert.doesNotMatch(text(host.tree), /Paste your source|Choose what matters/);
});

for (const country of ["ZZ", "es", "ES<script>"]) test(`invalid country cannot enable creation or trigger drafting: ${country}`, async () => {
  const { host, calls } = setup(undefined, { chooseCountry: false });
  change(host, "Target country", country); await host.settle(); submit(host, 0); await host.settle();
  assert.equal(previews(calls).length, 0); assert.equal(saves(calls).length, 0); assert.equal(button(host, "Create influencer").props.disabled, true);
});

test("country and language are independent and country never supplies ethnicity", async () => {
  const { host, calls } = setup(undefined, { chooseCountry: false });
  change(host, "Content language", "es"); change(host, "Target country", "IN"); await host.settle(); submit(host, 0); await host.settle();
  const saved = saves(calls)[0][3]; assert.equal(saved.target_country, "IN"); assert.equal(saved.language, "es");
  assert.equal("character_direction" in saved, false); assert.equal("ethnicity" in saved, false);
  assert.match(text(host.tree), /neutral appearance/); assert.match(text(host.tree), /Portraits, audio and videos are created separately/);
});

test("an optional character direction is saved exactly and does not call image or voice providers", async () => {
  const { host, calls } = setup(); await host.settle();
  change(host, "Character direction", "A South Asian original character, age 30, warm style and a navy jacket.");
  submit(host, 0); await host.settle();
  assert.equal(saves(calls)[0][3].character_direction, "A South Asian original character, age 30, warm style and a navy jacket.");
  assert.ok(calls.every(call => ["billing/summary", "studio/onboarding-drafts", "studio/influencers"].includes(call[1])));
});

for (const direction of ["x".repeat(501), "Original character\nInjected direction"]) test("invalid character description cannot enter software logic", async () => {
  const { host, calls } = setup(); await host.settle();
  change(host, "Character direction", direction); submit(host, 0); await host.settle();
  assert.equal(saves(calls).length, 0); assert.equal(button(host, "Create influencer").props.disabled, true); assert.match(text(host.tree), /500 characters on one line/);
});

test("changing country revokes an old preview response and stale Create handler", async () => {
  const pending = deferred(); let count = 0;
  const { host, calls } = setup((_session, endpoint) => endpoint === "studio/onboarding-drafts" && ++count === 1 ? pending.promise : undefined);
  const save = form(host, 0).props.onSubmit; change(host, "Target country", "IN"); save({ preventDefault() {} }); await host.settle();
  const stale = drafts(); stale.suggestions.forEach(item => { item.name = "Stale Spain preview"; }); pending.resolve(stale); await host.settle();
  assert.equal(previews(calls).length, 2); assert.equal(previews(calls)[0][4].aborted, true); assert.equal(saves(calls).length, 0);
  assert.doesNotMatch(text(host.tree), /Stale Spain preview/); assert.equal(field(host, "Target country").props.value, "IN");
});


function characterDrafts(country = "ES", language = "en") {
  return { ...drafts(), character_directions: ["everyday", "studio", "editorial"].map((id, index) => ({
    id, label: ["Everyday guide", "Studio presenter", "Editorial storyteller"][index],
    description: ["Everyday clothing with natural daylight.", "A simple jacket and soft studio light.", "Smart casual styling with editorial light."][index],
    character_direction: `Original fictional adult AI creator. Audience country: ${country}. Content language: ${language}. Style: ${id}. No ethnicity is inferred.`,
    language, target_country: country,
  })) };
}
function contextualCharacters(_session, endpoint, _method, payload) { return endpoint === "studio/onboarding-drafts" ? characterDrafts(payload.target_country, payload.language) : undefined; }

test("three character briefs are prepared with the country and language and neutral adult default", async () => {
  const { host, calls } = setup(contextualCharacters); await host.settle();
  const choices = elements(host.tree).find(node => node.props["aria-label"] === "Suggested character directions");
  assert.ok(choices); assert.match(text(choices), /Optional template briefs/); assert.match(text(choices), /not generated portraits/);
  assert.equal(previews(calls)[0][3].target_country, "ES");
  assert.equal(field(host, "Character direction").props.value, characterDrafts().character_directions[0].character_direction);
  assert.equal(button(host, "Use Everyday guide").props["aria-pressed"], true); assert.equal(saves(calls).length, 0);
});

test("review keeps target choices in optional customization while preserving changes before creation", async () => {
  const v = setup(); await v.host.settle();
  const options = customize(v.host);
  assert.equal(options.props.open, false);
  assert.equal(elements(v.host.tree).filter(node => node.type === "label" && text(node).startsWith("Target country")).length, 1);
  assert.ok(elements(options).some(node => node.type === "label" && text(node).startsWith("Target country")));
  options.props.onToggle({ currentTarget: { open: true } }); v.host.render();
  change(v.host, "Target country", "IN"); await v.host.settle();
  assert.equal(previews(v.calls).at(-1)[3].target_country, "IN");
  submit(v.host, 0); await v.host.settle(); assert.equal(saves(v.calls)[0][3].target_country, "IN"); v.host.unmount();
});

test("the default creation path keeps alternative appearance choices inside optional customization", async () => {
  const { host, calls } = setup(contextualCharacters); await host.settle();
  const optional = customize(host);
  assert.equal(optional.props.open, false);
  assert.ok(elements(optional).some(node => node.props["aria-label"] === "Suggested character directions"));
  assert.equal(button(host, "Create influencer").props.disabled, false);
  submit(host, 0); await host.settle();
  assert.equal(saves(calls).length, 1);
  assert.equal(saves(calls)[0][3].character_direction, characterDrafts().character_directions[0].character_direction);
});

test("explicit character selection saves the exact brief without generating any media", async () => {
  const { host, calls } = setup(contextualCharacters); await host.settle();
  button(host, "Use Studio presenter").props.onClick(); host.render();
  assert.equal(button(host, "Use Studio presenter").props["aria-pressed"], true);
  submit(host, 0); await host.settle();
  assert.equal(saves(calls)[0][3].character_direction, characterDrafts().character_directions[1].character_direction);
  assert.ok(calls.every(call => ["billing/summary", "studio/onboarding-drafts", "studio/influencers"].includes(call[1])));
});

test("a selected style is refreshed for a new country and language without assuming ethnicity", async () => {
  const { host, calls } = setup(contextualCharacters); await host.settle();
  button(host, "Use Studio presenter").props.onClick(); host.render();
  change(host, "Target country", "IN"); await host.settle();
  assert.equal(field(host, "Character direction").props.value, characterDrafts("IN").character_directions[1].character_direction);
  change(host, "Content language", "es"); await host.settle();
  assert.equal(field(host, "Character direction").props.value, characterDrafts("IN", "es").character_directions[1].character_direction);
  submit(host, 0); await host.settle();
  assert.equal(saves(calls)[0][3].target_country, "IN"); assert.equal(saves(calls)[0][3].language, "es");
  assert.match(saves(calls)[0][3].character_direction, /No ethnicity is inferred/);
});

test("an explicit appearance preference survives country and language suggestions unchanged", async () => {
  const { host } = setup(contextualCharacters); await host.settle();
  const own = "An original South Asian adult presenter with short curls and a casual jacket.";
  change(host, "Character direction", own); change(host, "Target country", "IN"); await host.settle();
  change(host, "Content language", "es"); await host.settle();
  assert.equal(field(host, "Character direction").props.value, own);
  assert.equal(button(host, "Use Everyday guide").props["aria-pressed"], false);
});

for (const [name, mutate] of [
  ["wrong country", data => { data.character_directions.forEach(item => { item.target_country = "US"; }); }],
  ["wrong language", data => { data.character_directions.forEach(item => { item.language = "es"; }); }],
  ["unknown country", data => { data.character_directions.forEach(item => { item.target_country = "ZZ"; }); }],
  ["duplicate style", data => { data.character_directions[1].id = "everyday"; }],
  ["oversized direction", data => { data.character_directions[1].character_direction = "x".repeat(501); }],
  ["incomplete styles", data => { data.character_directions.pop(); }],
  ["control characters", data => { data.character_directions[1].description += "\nInjected"; }],
]) test(`invalid ${name} character preview cannot populate or save onboarding`, async () => {
  const { host, calls } = setup((_session, endpoint) => { if (endpoint !== "studio/onboarding-drafts") return; const data = characterDrafts(); mutate(data); return data; }); await host.settle();
  assert.match(text(host.tree), /character suggestions could not be validated/); assert.equal(field(host, "Character direction").props.value, "");
  submit(host, 0); await host.settle(); assert.equal(saves(calls).length, 0);
});

test("a captured character choice cannot change a new country preview", async () => {
  const { host } = setup(contextualCharacters); await host.settle();
  const stale = button(host, "Use Editorial storyteller").props.onClick;
  change(host, "Target country", "IN"); await host.settle(); stale(); host.render();
  assert.equal(field(host, "Character direction").props.value, characterDrafts("IN").character_directions[0].character_direction);
});

function identityDrafts(payload) {
  const indian = payload.target_country === "IN";
  const names = indian ? { MASCULINE: "Arjun", FEMININE: "Ananya", NEUTRAL: "Kiran" } : { MASCULINE: "Alex", FEMININE: "Maya", NEUTRAL: "Morgan" };
  const choices = ["MASCULINE", "FEMININE", "NEUTRAL"];
  return { ...characterDrafts(payload.target_country, payload.language), suggestions: ["practical", "explainer", "community"].map((id, index) => {
    const presentation = payload.character_presentation ?? choices[index];
    return { id, label: id, name: payload.name ?? names[presentation], character_presentation: presentation, audience: ["Curious learners"], objective: `Help curious learners explore ${id} ideas with sources and human review.` };
  }) };
}
function contextualIdentities(_session, endpoint, _method, payload) { return endpoint === "studio/onboarding-drafts" ? identityDrafts(payload) : undefined; }

test("changing the target from a saved US preview to India replaces automatic Alex with Arjun", async () => {
  const { host, calls } = setup(contextualIdentities, { chooseCountry: false });
  change(host, "Target country", "US"); await host.settle();
  assert.equal(field(host, "Creator name").props.value, "Alex");
  change(host, "Target country", "IN"); await host.settle();
  const latest = previews(calls).at(-1)[3];
  assert.equal(latest.target_country, "IN"); assert.equal("name" in latest, false);
  assert.equal(field(host, "Creator name").props.value, "Arjun");
  assert.equal(field(host, "Character presentation").props.value, "MASCULINE");
  submit(host, 0); await host.settle();
  assert.equal(saves(calls)[0][3].name, "Arjun"); assert.equal(saves(calls)[0][3].character_presentation, "MASCULINE");
});

test("explicit feminine presentation refreshes an automatically named masculine India preview", async () => {
  const { host, calls } = setup(contextualIdentities, { chooseCountry: false });
  change(host, "Target country", "IN"); await host.settle();
  assert.equal(field(host, "Creator name").props.value, "Arjun");
  change(host, "Character presentation", "FEMININE"); await host.settle();
  const latest = previews(calls).at(-1)[3];
  assert.equal(latest.character_presentation, "FEMININE"); assert.equal("name" in latest, false);
  assert.equal(field(host, "Creator name").props.value, "Ananya");
  assert.equal(field(host, "Character presentation").props.value, "FEMININE");
  assert.equal(saves(calls).length, 0);
});

test("a deliberately edited name survives country and presentation changes without demographic guesses", async () => {
  const { host, calls } = setup(contextualIdentities); await host.settle();
  change(host, "Creator name", "My chosen Alex");
  change(host, "Target country", "IN"); await host.settle();
  change(host, "Character presentation", "FEMININE"); await host.settle();
  assert.equal(field(host, "Creator name").props.value, "My chosen Alex");
  assert.equal(previews(calls).at(-1)[3].name, "My chosen Alex");
  assert.equal(previews(calls).at(-1)[3].character_presentation, "FEMININE");
  submit(host, 0); await host.settle();
  assert.equal(saves(calls)[0][3].name, "My chosen Alex");
  assert.equal(saves(calls)[0][3].character_presentation, "FEMININE");
});

test("returning presentation to let AI decide restores an explicit suggested profile", async () => {
  const { host, calls } = setup(contextualIdentities, { chooseCountry: false });
  change(host, "Target country", "IN"); await host.settle();
  change(host, "Character presentation", "FEMININE"); await host.settle();
  change(host, "Character presentation", ""); await host.settle();
  assert.equal("character_presentation" in previews(calls).at(-1)[3], false);
  assert.equal(field(host, "Character presentation").props.value, "MASCULINE");
  assert.equal(field(host, "Creator name").props.value, "Arjun");
  assert.equal(saves(calls).length, 0);
});
