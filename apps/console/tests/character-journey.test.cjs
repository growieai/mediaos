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
function run(extra = {}) { return { schema_version: 2, id: id(6), influencer_id: creator.id, character_config_version_id: creator.character_config_version_id, visual_config_version_id: creator.visual_config_version_id, mode: "UPLOAD", status: "AWAITING_APPROVAL", current: true, manifest: { schema_version: 1, angle: "PORTRAIT", image_sha256: digest, size_bytes: bytes.length, mime_type: "image/png", width: 512, height: 512 }, manifest_hash: "b".repeat(64), resulting_visual_config_version_id: null, reconciliation_id: null, replacement_run_id: null, error_category: null, created_at: "2026-10-01T00:00:00Z", jobs: [], ...extra }; }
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
function portrait(host) { const node = elements(host.tree).find(row => row.type === "img"); assert.ok(node, "the saved portrait image is rendered"); return node; }
function decodedPortrait(host) { const node = portrait(host); node.props.onLoad({ currentTarget: { src: node.props.src, naturalWidth: 512, naturalHeight: 512 } }); host.render(); }
function completeReview(host) { for (let i = 0; i < 4; i++) { const node = elements(host.tree).filter(node => node.type === "input" && node.props.type === "checkbox")[i]; node.props.onChange({ target: { checked: true } }); host.render(); } }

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
    completeReview(v.host); assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true);
    decodedPortrait(v.host); completeReview(v.host);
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

for (const [status, message] of [["FAILED", /Portrait creation failed/], ["BLOCKED", /appearance is blocked/], ["UNKNOWN_OUTCOME", /appearance result is uncertain/]]) {
  test(`generation ${status} reports its actual outcome without inviting review of a nonexistent portrait`, async () => {
    const prior = global.fetch; let previews = 0; global.fetch = async () => { previews++; throw new Error("Unexpected portrait fetch"); };
    try {
      const v = studio((_s, route, method) => method === "GET" ? collection([], { generation_available: true, offer: includedOffer }) : run({ mode: "GENERATE", status: route.endsWith("/execute") ? status : "CREATED", manifest: null, manifest_hash: null }));
      await v.host.settle(); button(v.host, "Generate portrait").props.onClick(); await settlePortrait(v.host);
      assert.match(text(v.host.tree), message); assert.doesNotMatch(text(v.host.tree), /Review this exact portrait/);
      assert.equal(elements(v.host.tree).some(node => node.type === "img" || node.type === "fieldset"), false);
      assert.equal(previews, 0); assert.deepEqual(v.approved, []); v.host.unmount();
    } finally { global.fetch = prior; }
  });
  test(`saved execution and recovery retain truthful ${status} notices without another generation`, async () => {
    for (const action of ["Start saved portrait", "Recover saved appearance · no new generation"]) {
      const existing = run({ mode: "GENERATE", status: action === "Start saved portrait" ? "CREATED" : "UNKNOWN_OUTCOME", manifest: null, manifest_hash: null });
      const v = studio((_s, _route, method) => method === "GET" ? collection([existing], { generation_available: true, offer: includedOffer }) : run({ mode: "GENERATE", status, manifest: null, manifest_hash: null }));
      await v.host.settle(); button(v.host, action).props.onClick(); await v.host.settle();
      assert.match(text(v.host.tree), message); assert.doesNotMatch(text(v.host.tree), /Review this exact portrait/);
      assert.equal(elements(v.host.tree).some(node => node.type === "img"), false);
      const mutations = v.calls.filter(call => call[2] === "POST"); assert.equal(mutations.length, 1);
      assert.equal(mutations[0][1].endsWith(action === "Start saved portrait" ? "/execute" : "/resume-free"), true);
      v.host.unmount();
    }
  });
}

test("preview timeout gives a retry of the same saved bytes without generation or approval", async () => {
  const prior = { fetch: global.fetch, setTimeout: global.setTimeout, clearTimeout: global.clearTimeout }; const timers = [], pending = deferred(), previews = [];
  global.setTimeout = (work, delay) => { const timer = { work, delay, active: true }; timers.push(timer); return timer; };
  global.clearTimeout = timer => { if (timer) timer.active = false; };
  global.fetch = async (url, options) => { previews.push({ url, options }); return previews.length === 1 ? pending.promise : imageResponse(); };
  let v;
  try {
    v = studio(() => collection([run()])); await v.host.settle();
    const deadline = timers.find(timer => timer.active && timer.delay === 30000); assert.ok(deadline); deadline.work(); v.host.render();
    assert.match(text(v.host.tree), /saved portrait preview took too long/); assert.doesNotMatch(text(v.host.tree), /Loading the exact portrait/);
    assert.equal(previews[0].options.signal.aborted, true); assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true);
    button(v.host, "Retry saved portrait preview").props.onClick(); await settlePortrait(v.host);
    assert.equal(previews.length, 2); assert.equal(previews[0].url, previews[1].url); assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET");
    const current = portrait(v.host).props.src; pending.resolve(imageResponse()); await settlePortrait(v.host); assert.equal(portrait(v.host).props.src, current);
    decodedPortrait(v.host); assert.equal(elements(v.host.tree).find(node => node.type === "fieldset").props.disabled, false);
    assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true); assert.deepEqual(v.approved, []);
  } finally { v?.host.unmount(); global.fetch = prior.fetch; global.setTimeout = prior.setTimeout; global.clearTimeout = prior.clearTimeout; }
});

test("an invalid uncertain provider result preserves the attempt and never invites portrait review or regenerates", async () => {
  const v = studio((_s, route, method) => method === "GET" ? collection([], { generation_available: true, offer: includedOffer }) : run({ mode: "GENERATE", status: route.endsWith("/execute") ? "UNKNOWN_OUTCOME" : "CREATED", manifest: null, manifest_hash: null, error_category: route.endsWith("/execute") ? "INVALID_OUTPUT" : null }));
  await v.host.settle(); button(v.host, "Generate portrait").props.onClick(); await v.host.settle();
  assert.match(text(v.host.tree), /generation result could not be validated.*no portrait to review.*uncertain.*support must review the saved attempt/);
  assert.doesNotMatch(text(v.host.tree), /Review this exact portrait/); assert.equal(elements(v.host.tree).some(node => node.type === "img" || node.type === "fieldset"), false);
  assert.equal(button(v.host, "Generate portrait").props.disabled, true); const calls = v.calls.length;
  button(v.host, "Generate portrait").props.onClick(); await v.host.settle(); assert.equal(v.calls.length, calls); assert.deepEqual(v.approved, []); v.host.unmount();
});

test("the preview deadline also covers image decoding and a successful decoded image clears it", async () => {
  const prior = { fetch: global.fetch, setTimeout: global.setTimeout, clearTimeout: global.clearTimeout }; const timers = [];
  global.setTimeout = (work, delay) => { const timer = { work, delay, active: true }; timers.push(timer); return timer; };
  global.clearTimeout = timer => { if (timer) timer.active = false; };
  global.fetch = async () => imageResponse(); let v;
  try {
    v = studio(() => collection([run()])); await settlePortrait(v.host); portrait(v.host);
    const deadline = timers.find(timer => timer.active && timer.delay === 30000); assert.ok(deadline); deadline.work(); v.host.render();
    assert.match(text(v.host.tree), /saved portrait preview took too long/); assert.equal(elements(v.host.tree).some(node => node.type === "img"), false);
    assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true);
    button(v.host, "Retry saved portrait preview").props.onClick(); await settlePortrait(v.host); decodedPortrait(v.host);
    assert.equal(timers.some(timer => timer.active), false); assert.equal(v.calls.length, 1); assert.deepEqual(v.approved, []);
  } finally { v?.host.unmount(); global.fetch = prior.fetch; global.setTimeout = prior.setTimeout; global.clearTimeout = prior.clearTimeout; }
});

test("a hash-checked PNG must decode before review; a decode error retries only the saved preview", async () => {
  const prior = global.fetch; let previews = 0; global.fetch = async () => { previews++; return imageResponse(); };
  try {
    const v = studio(() => collection([run()])); await settlePortrait(v.host);
    const original = portrait(v.host), capturedApproval = button(v.host, "Use this appearance & continue").props.onClick;
    completeReview(v.host); capturedApproval(); await v.host.settle(); assert.equal(v.calls.length, 1);
    original.props.onError({ currentTarget: { src: original.props.src } }); v.host.render();
    assert.match(text(v.host.tree), /image could not be displayed/); assert.equal(elements(v.host.tree).some(node => node.type === "img"), false);
    assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true);
    button(v.host, "Retry saved portrait preview").props.onClick(); await settlePortrait(v.host);
    assert.equal(previews, 2); const fresh = portrait(v.host);
    original.props.onLoad({ currentTarget: { src: original.props.src, naturalWidth: 512, naturalHeight: 512 } }); v.host.render();
    assert.equal(elements(v.host.tree).find(node => node.type === "fieldset").props.disabled, true);
    decodedPortrait(v.host); assert.equal(elements(v.host.tree).find(node => node.type === "fieldset").props.disabled, false);
    assert.equal(portrait(v.host).props.src, fresh.props.src); assert.equal(v.calls.length, 1); assert.deepEqual(v.approved, []); v.host.unmount();
  } finally { global.fetch = prior; }
});

test("an existing preview completing during file reading cannot silently cancel a valid upload", async () => {
  const prior = global.fetch, preview = deferred(), fileBytes = deferred(); let previews = 0;
  global.fetch = async () => ++previews === 1 ? preview.promise : imageResponse();
  try {
    const v = studio((_s, _route, method) => method === "GET" ? collection([run()]) : run({ id: id(7) })); await v.host.settle();
    const file = new File([bytes], "replacement.png", { type: "image/png" }); file.arrayBuffer = () => fileBytes.promise;
    elements(v.host.tree).find(node => node.type === "input" && node.props.type === "file").props.onChange({ target: { files: [file], value: "replacement.png" } }); await v.host.settle();
    preview.resolve(imageResponse()); await settlePortrait(v.host); decodedPortrait(v.host);
    fileBytes.resolve(Uint8Array.from(bytes).buffer); await settlePortrait(v.host);
    const uploads = v.calls.filter(call => call[2] === "POST"); assert.equal(uploads.length, 1);
    assert.equal(uploads[0][3].mode, "UPLOAD"); assert.equal(uploads[0][3].image_base64, bytes.toString("base64"));
    assert.equal(v.calls.some(call => call[1].endsWith("/execute") || call[1].endsWith("/review")), false);
    assert.deepEqual(v.approved, []); v.host.unmount();
  } finally { global.fetch = prior; }
});

test("a current approved appearance restores its image through the resulting visual revision without another approval or generation", async () => {
  const prior = global.fetch; let previews = 0; global.fetch = async () => { previews++; return imageResponse(); };
  try {
    const currentCreator = { ...creator, visual_config_version_id: id(9) };
    const v = studio(() => collection([run({ status: "APPROVED", resulting_visual_config_version_id: id(9) })]), { creator: currentCreator }); await settlePortrait(v.host); decodedPortrait(v.host);
    assert.match(text(v.host.tree), /This appearance is saved/); assert.doesNotMatch(text(v.host.tree), /Review this exact portrait|Loading the exact portrait/);
    assert.equal(elements(v.host.tree).some(node => node.type === "fieldset"), false); assert.equal(previews, 1); assert.match(portrait(v.host).props.alt, /Saved appearance/);
    assert.equal(elements(v.host.tree).some(node => node.type === "button" && /Reject portrait|Use this appearance/.test(text(node))), false);
    assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET"); assert.deepEqual(v.approved, []); v.host.unmount();
    const stale = studio(() => collection([run({ status: "APPROVED", resulting_visual_config_version_id: id(21) })]), { creator: currentCreator }); await stale.host.settle();
    assert.doesNotMatch(text(stale.host.tree), /This appearance is saved/); assert.equal(previews, 1); assert.equal(elements(stale.host.tree).some(node => node.type === "img"), false); stale.host.unmount();
  } finally { global.fetch = prior; }
});

test("decoded dimensions must match the immutable portrait manifest", async () => {
  const prior = global.fetch; global.fetch = async () => imageResponse();
  try {
    const v = studio(() => collection([run()])); await settlePortrait(v.host); const node = portrait(v.host);
    node.props.onLoad({ currentTarget: { src: node.props.src, naturalWidth: 0, naturalHeight: 0 } }); v.host.render();
    assert.match(text(v.host.tree), /image could not be displayed/); assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true);
    assert.equal(v.calls.every(call => call[2] === "GET"), true); v.host.unmount();
  } finally { global.fetch = prior; }
});

for (const [name, changes] of [
  ["tenant", { session: { ...session, tenant: id(20) } }],
  ["session", { session: { ...session, token: "different-offline-session" } }],
  ["visual revision", { creator: { ...creator, visual_config_version_id: id(21) } }],
  ["approval permission", { canApprove: false }],
]) test(`late image load and captured approval cannot cross a ${name} change`, async () => {
  const prior = global.fetch; global.fetch = async () => imageResponse();
  try {
    const v = studio(() => collection([run()])); await settlePortrait(v.host); const old = portrait(v.host);
    decodedPortrait(v.host); completeReview(v.host); const approve = button(v.host, "Use this appearance & continue").props.onClick;
    v.host.render({ ...v.props, ...changes }); await settlePortrait(v.host);
    old.props.onLoad({ currentTarget: { src: old.props.src, naturalWidth: 512, naturalHeight: 512 } }); v.host.render();
    approve(); await v.host.settle(); assert.ok(v.calls.every(call => call[2] === "GET")); assert.deepEqual(v.approved, []);
    const fresh = elements(v.host.tree).find(node => node.type === "img"); if (fresh) assert.notEqual(fresh.props.src, old.props.src);
    v.host.unmount();
  } finally { global.fetch = prior; }
});

function uncertainRun(extra = {}) { return run({ mode: "GENERATE", status: "UNKNOWN_OUTCOME", manifest: null, manifest_hash: null, error_category: "INVALID_OUTPUT", ...extra }); }

test("reconciliation alone preserves the uncertain attempt without enabling a paid replacement", async () => {
  const v = studio(() => collection([uncertainRun({ reconciliation_id: id(30) })], { generation_available: true, offer: includedOffer }));
  await v.host.settle(); assert.match(text(v.host.tree), /uncertain attempt has been reviewed and preserved.*No replacement portrait is saved yet/);
  assert.equal(button(v.host, "Generate portrait").props.disabled, true);
  button(v.host, "Generate portrait").props.onClick(); await v.host.settle();
  assert.equal(elements(v.host.tree).some(node => node.type === "img" || node.type === "fieldset"), false);
  assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET"); assert.deepEqual(v.approved, []); v.host.unmount();
});

test("a separately saved replacement portrait is visible and only its exact decoded revision can be approved", async () => {
  const prior = global.fetch, previews = []; global.fetch = async url => { previews.push(url); return imageResponse(); };
  try {
    const replacement = run({ id: id(31), mode: "GENERATE", manifest_hash: "c".repeat(64), created_at: "2026-10-02T00:00:00Z" });
    const old = uncertainRun({ reconciliation_id: id(30), replacement_run_id: replacement.id });
    const v = studio((_s, route, method) => method === "GET" ? collection([old, replacement]) : route.endsWith("/review") ? { ...replacement, status: "APPROVED", resulting_visual_config_version_id: id(9) } : Promise.reject(new Error("Unexpected mutation")));
    await settlePortrait(v.host); assert.match(text(v.host.tree), /Review this exact portrait/); assert.doesNotMatch(text(v.host.tree), /support must review|uncertain attempt will not/);
    assert.deepEqual(previews, [`/api/internal/studio/character-runs/${replacement.id}/portrait`]);
    assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true); completeReview(v.host);
    assert.equal(button(v.host, "Use this appearance & continue").props.disabled, true);
    decodedPortrait(v.host); completeReview(v.host); assert.equal(button(v.host, "Use this appearance & continue").props.disabled, false);
    button(v.host, "Use this appearance & continue").props.onClick(); await v.host.settle();
    const mutation = v.calls.find(call => call[2] === "POST"); assert.ok(mutation); assert.equal(mutation[1], `studio/character-runs/${replacement.id}/review`);
    assert.equal(mutation[3].manifest_hash, replacement.manifest_hash); assert.equal(mutation[3].decision, "APPROVE"); assert.deepEqual(v.approved, [id(9)]);
    assert.equal(v.calls.some(call => call[1].endsWith("/execute") || call[1].endsWith("/resume-free")), false); v.host.unmount();
  } finally { global.fetch = prior; }
});

test("a reserved replacement is never started or approved when appearance loads", async () => {
  const replacement = run({ id: id(31), mode: "GENERATE", status: "CREATED", manifest: null, manifest_hash: null, created_at: "2026-10-02T00:00:00Z" });
  const v = studio(() => collection([uncertainRun({ reconciliation_id: id(30), replacement_run_id: replacement.id }), replacement], { generation_available: true, offer: includedOffer }));
  await v.host.settle(); assert.match(text(v.host.tree), /appearance request is saved/); assert.equal(button(v.host, "Start saved portrait").props.disabled, false);
  assert.equal(button(v.host, "Generate portrait").props.disabled, true); assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET");
  assert.equal(elements(v.host.tree).some(node => node.type === "img" || node.type === "fieldset"), false); assert.deepEqual(v.approved, []); v.host.unmount();
});

test("an approved replacement remains visible after the influencer moves to its resulting visual revision", async () => {
  const prior = global.fetch, previews = []; global.fetch = async url => { previews.push(url); return imageResponse(); };
  try {
    const replacement = run({ id: id(31), mode: "GENERATE", status: "APPROVED", resulting_visual_config_version_id: id(9), created_at: "2026-10-02T00:00:00Z" });
    const v = studio(() => collection([uncertainRun({ current: false, reconciliation_id: id(30), replacement_run_id: replacement.id }), replacement]), { creator: { ...creator, visual_config_version_id: id(9) } });
    await settlePortrait(v.host); decodedPortrait(v.host); assert.match(text(v.host.tree), /This appearance is saved/);
    assert.match(portrait(v.host).props.alt, /Saved appearance/); assert.deepEqual(previews, [`/api/internal/studio/character-runs/${replacement.id}/portrait`]);
    assert.equal(elements(v.host.tree).some(node => node.type === "fieldset" || node.type === "button" && /Use this appearance|Recover saved appearance/.test(text(node))), false);
    assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET"); assert.deepEqual(v.approved, []); v.host.unmount();
  } finally { global.fetch = prior; }
});

test("an uncertain replacement retains its own block and recovery never returns to the original attempt", async () => {
  const replacement = uncertainRun({ id: id(31), created_at: "2026-10-02T00:00:00Z" });
  const v = studio((_s, _route, method) => method === "GET" ? collection([uncertainRun({ reconciliation_id: id(30), replacement_run_id: replacement.id }), replacement], { generation_available: true, offer: includedOffer }) : replacement);
  await v.host.settle(); assert.equal(button(v.host, "Generate portrait").props.disabled, true);
  button(v.host, "Recover saved appearance · no new generation").props.onClick(); await v.host.settle();
  assert.equal(v.calls[1][1], `studio/character-runs/${replacement.id}/resume-free`); assert.equal(v.calls[1][2], "POST");
  assert.equal(v.calls.some(call => call[1].endsWith("/execute") || call[1].endsWith("/review")), false); assert.deepEqual(v.approved, []); v.host.unmount();
});

test("malformed or unrelated reconciliation links cannot hide an uncertain paid attempt", async () => {
  const replacement = run({ id: id(31), mode: "GENERATE", created_at: "2026-10-02T00:00:00Z" });
  const old = uncertainRun({ reconciliation_id: id(30), replacement_run_id: replacement.id });
  const malformed = [
    [uncertainRun({ reconciliation_id: "invalid" })],
    [uncertainRun({ replacement_run_id: replacement.id }), replacement],
    [uncertainRun({ reconciliation_id: id(30), replacement_run_id: id(6) })],
    [old],
    [old, { ...replacement, influencer_id: id(99) }],
    [old, { ...replacement, character_config_version_id: id(99) }],
    [old, { ...replacement, visual_config_version_id: id(99) }],
    [old, { ...replacement, mode: "UPLOAD" }],
    [old, { ...replacement, created_at: "2026-09-30T00:00:00Z" }],
    [old, { ...replacement, reconciliation_id: id(32) }],
    [old, uncertainRun({ id: id(32), reconciliation_id: id(33), replacement_run_id: replacement.id }), replacement],
    [old, uncertainRun({ id: replacement.id, reconciliation_id: id(32), replacement_run_id: old.id })],
  ];
  for (const rows of malformed) {
    const v = studio(() => collection(rows, { generation_available: true, offer: includedOffer })); await v.host.settle();
    assert.ok(elements(v.host.tree).some(node => node.props.role === "alert"));
    assert.equal(elements(v.host.tree).some(node => node.type === "button" && /Generate portrait|Start saved portrait|Use this appearance/.test(text(node))), false);
    assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET"); assert.deepEqual(v.approved, []); v.host.unmount();
  }
});
