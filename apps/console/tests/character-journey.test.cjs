// Offline identity and appearance receipts. No provider calls or shared database.
const assert = require("node:assert/strict");
const test = require("node:test");
const crypto = require("node:crypto");
const { load, mount, elements, text, change, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const creator = { id: id(1), name: "Arjun", character_presentation: "MASCULINE", language: "en", mission_id: id(4), character_config_version_id: id(2), visual_config_version_id: id(3), influencer_version_id: id(8), target_country: "IN", audience: ["Indian founders"] };
const session = { tenant: id(5), token: "offline-fixture" };
const bytes = Buffer.from("offline PNG fixture bytes; backend performs actual pixel decoding");
const digest = crypto.createHash("sha256").update(bytes).digest("hex");
function run(extra = {}) { return { schema_version: 2, id: id(6), influencer_id: creator.id, character_config_version_id: creator.character_config_version_id, visual_config_version_id: creator.visual_config_version_id, mode: "UPLOAD", status: "AWAITING_APPROVAL", current: true, manifest: { schema_version: 1, angle: "PORTRAIT", image_sha256: digest, size_bytes: bytes.length, mime_type: "image/png", width: 512, height: 512 }, manifest_hash: "b".repeat(64), resulting_visual_config_version_id: null, error_category: null, created_at: "2026-10-01T00:00:00Z", jobs: [], ...extra }; }
const includedOffer = { status: "OWNER_INCLUDED", offer_id: id(10), customer_price_cents: 0, currency: "USD", label: "Included for platform administrator" };
function collection(runs = [], extra = {}) { return { schema_version: 2, runs, dependencies: { import_available: true, generation_available: false, notice: "You can import an authorized portrait now.", angle_library_available: false, offer: { status: "UNAVAILABLE", offer_id: null, customer_price_cents: null, currency: "USD", label: "Appearance creation is unavailable" }, ...extra } }; }
function studio(handler, extra = {}) {
  const calls = [], approved = [];
  const props = { session, creator, direction: "Original adult presenter", canCreate: true, canApprove: true, onApproved: async id => { approved.push(id); }, ...extra };
  const component = load("studio/CharacterStudio.tsx", { "./types": { request: async (...args) => { calls.push(args); return handler ? handler(...args) : collection(); } } });
  return { host: mount(component, props), props, calls, approved };
}
function button(host, name) { const node = elements(host.tree).find(row => row.type === "button" && text(row).trim() === name); assert.ok(node, name); return node; }
function imageResponse(data = bytes) { return new Response(data, { headers: { "Content-Type": "image/png" } }); }
async function settlePortrait(host) { for (let i = 0; i < 4; i++) await host.settle(); }

test("appearance readiness does not generate or charge automatically and import is a real separate path", async () => {
  const v = studio(); await v.host.settle(); assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET");
  assert.match(text(v.host.tree), /masculine/); assert.match(text(v.host.tree), /full angle library is still pending/);
  const generate = button(v.host, "Generate portrait"); assert.equal(generate.props.disabled, true);
  assert.match(text(v.host.tree), /not ready for this workspace.*Contact support/);
  const help = elements(v.host.tree).find(node => node.props.id === generate.props["aria-describedby"]); assert.ok(help);
  generate.props.onClick(); await v.host.settle(); assert.equal(v.calls.length, 1);
  const upload = elements(v.host.tree).find(node => node.type === "input" && node.props.type === "file"); assert.ok(upload); assert.equal(upload.props.disabled, false);
  const nodes = elements(v.host.tree), advanced = nodes.find(node => node.type === "details" && text(node).includes("Adjust appearance direction"));
  assert.ok(nodes.indexOf(generate) < nodes.indexOf(upload) && nodes.indexOf(upload) < nodes.indexOf(advanced)); assert.equal(advanced.props.open, undefined); v.host.unmount();
});

for (const [name, readiness, reason] of [
  ["generation service", {}, /not ready for this workspace.*Contact support/],
  ["customer plan", { offer: { status: "PRICING_NOT_CONFIGURED", offer_id: null, customer_price_cents: null, currency: "USD", label: "Portrait pricing is not configured" } }, /not available on your plan yet.*Contact support/],
  ["workspace activation", { offer: includedOffer }, /not ready for this workspace.*Contact support/],
]) test(`unavailable ${name} keeps Generate visible and guarded while import still works`, async () => {
  const v = studio((_s, _path, method) => method === "GET" ? collection([], readiness) : run()); await v.host.settle();
  const generate = button(v.host, "Generate portrait"); assert.equal(generate.props.disabled, true); assert.match(text(v.host.tree), reason);
  generate.props.onClick(); await v.host.settle(); assert.equal(v.calls.length, 1);
  const upload = elements(v.host.tree).find(node => node.type === "input" && node.props.type === "file"); assert.equal(upload.props.disabled, false);
  const prior = global.fetch; global.fetch = async () => imageResponse();
  try { upload.props.onChange({ target: { files: [new File([bytes], "owned.png", { type: "image/png" })], value: "owned.png" } }); await settlePortrait(v.host); assert.equal(v.calls[1][3].mode, "UPLOAD"); assert.equal(v.calls[1][3].maximum_cost_usd, undefined); assert.equal(v.calls.some(call => call[1].endsWith("/execute")), false); } finally { v.host.unmount(); global.fetch = prior; }
});

test("unavailable generation does not suggest importing when import is unavailable", async () => {
  const v = studio(() => collection([], { import_available: false })); await v.host.settle();
  assert.equal(button(v.host, "Generate portrait").props.disabled, true); assert.doesNotMatch(text(v.host.tree), /import a portrait below/);
  assert.equal(elements(v.host.tree).some(node => node.type === "input" && node.props.type === "file"), false); v.host.unmount();
});

test("creation permission keeps the prominent generation action guarded", async () => {
  const v = studio(() => collection([], { generation_available: true, offer: includedOffer }), { canCreate: false }); await v.host.settle();
  const generate = button(v.host, "Generate portrait"); assert.equal(generate.props.disabled, true); assert.match(text(v.host.tree), /Ask your workspace administrator for access/);
  generate.props.onClick(); await v.host.settle(); assert.equal(v.calls.length, 1);
  assert.equal(elements(v.host.tree).find(node => node.type === "input" && node.props.type === "file").props.disabled, true); v.host.unmount();
});

test("uploaded candidate requires checked bytes and all four human checks before exact approval", async () => {
  const prior = global.fetch; global.fetch = async () => imageResponse();
  try {
    const v = studio((_s, route, method) => method === "GET" ? collection() : route.endsWith("/review") ? run({ status: "APPROVED", resulting_visual_config_version_id: id(9) }) : run()); await v.host.settle();
    const upload = elements(v.host.tree).find(node => node.type === "input" && node.props.type === "file");
    upload.props.onChange({ target: { files: [new File([bytes], "owned.png", { type: "image/png" })], value: "owned.png" } }); await settlePortrait(v.host);
    assert.equal(v.calls[1][3].mode, "UPLOAD"); assert.equal(v.calls[1][3].maximum_cost_usd, undefined); assert.equal(v.calls[1][3].image_base64, bytes.toString("base64"));
    assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true);
    for (let i = 0; i < 4; i++) { const node = elements(v.host.tree).filter(node => node.type === "input" && node.props.type === "checkbox")[i]; node.props.onChange({ target: { checked: true } }); v.host.render(); }
    assert.equal(button(v.host, "Use this appearance & continue").props.disabled, false);
    button(v.host, "Use this appearance & continue").props.onClick(); await v.host.settle();
    const call = v.calls.find(call => call[1].endsWith("/review")); assert.equal(call[3].manifest_hash, "b".repeat(64)); assert.equal(call[3].decision, "APPROVE"); assert.equal(Object.values(call[3].checks).every(Boolean), true);
    assert.deepEqual(v.approved, [id(9)]); assert.equal(v.calls.some(call => call[1].endsWith("/execute")), false); v.host.unmount();
  } finally { global.fetch = prior; }
});

test("incorrect image hash cannot enable appearance approval", async () => {
  const prior = global.fetch; global.fetch = async () => imageResponse(Buffer.alloc(bytes.length));
  try { const v = studio(() => collection([run()])); await settlePortrait(v.host); assert.match(text(v.host.tree), /does not match this image revision/); assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true); assert.deepEqual(v.approved, []); v.host.unmount(); } finally { global.fetch = prior; }
});

test("included customer offer starts only on click and uncertain execution is never repeated", async () => {
  let executes = 0;
  const v = studio((_s, path, method) => method === "GET" ? collection([], { generation_available: true, offer: includedOffer }) : path.endsWith("/execute") ? (++executes, Promise.reject(new Error("Provider result uncertain"))) : run({ mode: "GENERATE", status: "CREATED", manifest: null, manifest_hash: null }));
  await v.host.settle(); assert.equal(v.calls.length, 1);
  const click = button(v.host, "Generate portrait").props.onClick; click(); click(); await v.host.settle();
  assert.equal(executes, 1); assert.equal(v.calls[1][3].offer_id, includedOffer.offer_id); assert.equal(v.calls[1][3].maximum_cost_usd, undefined); assert.match(text(v.host.tree), /Included for platform administrator/); assert.doesNotMatch(text(v.host.tree), /\$4\.20|provider cost|Actual usage/); assert.match(text(v.host.tree), /Refresh the existing|uncertain attempt|Provider result uncertain/);
  assert.equal(button(v.host, "Generate portrait").props.disabled, true); click(); await v.host.settle(); assert.equal(executes, 1); v.host.unmount();
});

test("stale and cross-influencer character receipts fail closed", async () => {
  for (const patch of [{ influencer_id: id(99) }, { character_config_version_id: "fabricated" }, { status: "PUBLISHED" }, { manifest_hash: null }]) {
    const v = studio(() => collection([run(patch)])); await v.host.settle(); assert.ok(elements(v.host.tree).some(row => row.props.role === "alert")); assert.equal(elements(v.host.tree).some(row => row.type === "input" && row.props.type === "file"), false); assert.deepEqual(v.approved, []); v.host.unmount();
  }
});

test("a late appearance collection and captured action are discarded after tenant changes", async () => {
  const pending = deferred(); let first = true;
  const v = studio(() => first ? (first = false, pending.promise) : collection());
  v.host.render({ ...v.props, session: { ...session, tenant: id(20) } }); await v.host.settle(); pending.resolve(collection([run()])); await v.host.settle();
  assert.equal(elements(v.host.tree).some(row => row.type === "fieldset" && text(row).includes("Review before saving")), false); assert.equal(v.calls.every(call => call[2] === "GET"), true); v.host.unmount();
});

test("operator can upload but cannot approve a portrait without approval permission", async () => {
  const prior = global.fetch; global.fetch = async () => imageResponse();
  try { const v = studio(() => collection([run()]), { canApprove: false }); await settlePortrait(v.host); assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true); assert.match(text(v.host.tree), /authorized approver/); v.host.unmount(); } finally { global.fetch = prior; }
});

test("an unconfigured customer portrait price stays unavailable rather than using provider cost as retail price", async () => {
  const v = studio(() => collection([], { generation_available: false, generation_maximum_cost_usd: "4.20", offer: { status: "PRICING_NOT_CONFIGURED", offer_id: null, customer_price_cents: null, currency: "USD", label: "Not available yet" } }));
  await v.host.settle(); assert.equal(button(v.host, "Generate portrait").props.disabled, true); assert.match(text(v.host.tree), /not available on your plan yet/); assert.doesNotMatch(text(v.host.tree), /4\.20|\$|provider cost|spending limit/);
  button(v.host, "Generate portrait").props.onClick(); await v.host.settle(); assert.ok(v.calls.every(call => call[2] === "GET")); v.host.unmount();
});

test("malformed or unavailable customer offers cannot enable portrait generation", async () => {
  for (const offer of [{ ...includedOffer, customer_price_cents: "0" }, { ...includedOffer, customer_price_cents: 420 }, { ...includedOffer, currency: "EUR" }, { ...includedOffer, offer_id: null }, { ...includedOffer, status: "PRICING_NOT_CONFIGURED" }]) {
    const v = studio(() => collection([], { generation_available: true, offer })); await v.host.settle(); assert.match(text(v.host.tree), /creation options could not be validated/); assert.ok(v.calls.every(call => call[2] === "GET")); assert.equal(elements(v.host.tree).some(node => node.type === "input" && node.props.type === "file"), false); v.host.unmount();
  }
});

test("saved portrait execution uses its existing offer without redisplaying or resubmitting provider amounts", async () => {
  const saved = run({ mode: "GENERATE", status: "CREATED", manifest: null, manifest_hash: null });
  const v = studio((_s, _path, method) => method === "GET" ? collection([saved], { generation_available: true, offer: includedOffer }) : run({ mode: "GENERATE", status: "FAILED", manifest: null, manifest_hash: null })); await v.host.settle();
  assert.equal(button(v.host, "Generate portrait").props.disabled, true); assert.doesNotMatch(text(v.host.tree), /\$|cost|charge/);
  const start = button(v.host, "Start saved portrait").props.onClick; start(); start(); await v.host.settle(); assert.equal(v.calls.filter(call => call[2] === "POST").length, 1); assert.deepEqual(v.calls[1][3], {}); v.host.unmount();
});
