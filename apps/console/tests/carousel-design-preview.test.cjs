// Exact private artwork preview: no providers, paid generation or publication.
const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, field, change, deferred } = require("./component-harness.cjs");
const digest = "a".repeat(64);
const run = { id: "run", state: "AWAITING_APPROVAL", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa" };
const configuration = (id = "visual", version = 3, portrait = false) => ({ id, version, created_at: "2026-10-01T00:00:00Z", payload: { display_name: "Your creator", template_version: version === 3 ? "social-studio-v3" : "social-editorial-v2", required_disclosure: "AI creator" }, reference_sha256: portrait ? digest : null, reference_metadata: {} });
const render = (id = "design", sequence = 1, overrides = {}) => ({ id, sequence, asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", visual_config_version_id: "visual", status: "PASS", created_at: "2026-10-01T00:00:00Z", manifest_hash: `${id}-hash`, error_category: null, approvals: [], manifest: { status: "PASS", reference_sha256: null, caption: { text: "Exact saved caption", fact_ids: ["fact"] }, findings: [], slides: [1, 2, 3].map(index => ({ index, sha256: digest, width: 1080, height: 1350, overflow: false })) }, ...overrides });
const json = value => new Response(JSON.stringify(value), { headers: { "content-type": "application/json" } });
const png = value => new Response(value, { headers: { "content-type": "image/png" } });
function button(host, label) { const node = elements(host.tree).find(node => node.type === "button" && (node.props["aria-label"] === label || text(node) === label)); assert.ok(node, label); return node; }
function gallery(host) { return elements(host.tree).find(node => node.props["aria-label"] === "Exact rendered carousel"); }
function mainImage(host) { return elements(gallery(host)).find(node => node.type === "img" && node.props.alt); }
async function visual({ collection = { configurations: [configuration()], renders: [render()] }, handler, props = {} } = {}, work) {
  const prior = global.fetch, create = URL.createObjectURL, revoke = URL.revokeObjectURL;
  const calls = [], created = [], revoked = [];
  global.fetch = async (url, options = {}) => { calls.push([url, options]); const result = handler?.(url, options, calls); return result === undefined ? url.endsWith("/renders") ? json(collection) : png(`private ${url}`) : result; };
  URL.createObjectURL = blob => { const url = `blob:private-exact-${created.length + 1}`; created.push([url, blob]); return url; };
  URL.revokeObjectURL = url => revoked.push(url);
  const Component = load("VisualReview.tsx", { "./DeliveryPreflight": { default: () => null }, "./MetricsReview": { default: () => null } });
  const input = { token: "test-only-token", tenant: "tenant", run, operator: true, approver: true, refresh: async () => {}, ...props };
  const host = mount(Component, input);
  try { await work({ host, props: input, calls, created, revoked }); } finally { host.unmount(); global.fetch = prior; URL.createObjectURL = create; URL.revokeObjectURL = revoke; }
}

test("latest studio identity is automatic and a missing portrait is explicit", async () => {
  await visual({ collection: { configurations: [configuration("old", 2), configuration()], renders: [] } }, async ({ host, calls }) => {
    await host.settle(); assert.equal(field(host, "Visual configuration").props.value, "visual");
    assert.match(text(host.tree), /Social studio.*1080 × 1350/);
    assert.match(text(host.tree), /No owned character portrait.*does not invent a face or borrow/);
    assert.equal(button(host, "Generate carousel").props.disabled, false);
    assert.ok(calls.every(([, options]) => options.method === "GET"));
  });
});

test("a refreshed visual identity gets a new request key instead of reusing a committed render input", async () => {
  let latest = { configurations: [configuration("first", 2)], renders: [] };
  await visual({ handler: (url, options) => options.method === "POST" ? json({ id: "saved-design" }) : url.endsWith("/renders") ? json(latest) : undefined }, async ({ host, calls }) => {
    await host.settle(); button(host, "Generate carousel").props.onClick(); await host.settle();
    latest = { configurations: [configuration("first", 2), configuration()], renders: [] };
    button(host, "Refresh visual status").props.onClick(); await host.settle();
    assert.equal(field(host, "Visual configuration").props.value, "visual");
    button(host, "Generate carousel").props.onClick(); await host.settle();
    const inputs = calls.filter(([, options]) => options.method === "POST").map(([, options]) => JSON.parse(options.body));
    assert.equal(inputs.length, 2); assert.equal(inputs[0].visual_config_version_id, "first"); assert.equal(inputs[1].visual_config_version_id, "visual");
    assert.notEqual(inputs[0].idempotency_key, inputs[1].idempotency_key);
  });
});

test("large artwork and slide controls display the exact authenticated PNGs", async () => {
  await visual({}, async ({ host, calls, created, revoked }) => {
    await host.settle(); assert.ok(gallery(host)); assert.match(text(gallery(host)), /Exact saved artwork/);
    const image = mainImage(host); assert.equal(image.props.src, created[0][0]); assert.equal(image.props.width, 1080); assert.equal(image.props.height, 1350); assert.equal(image.props.style.height, "auto");
    assert.equal(button(host, "Previous slide").props.disabled, true); button(host, "Next slide").props.onClick(); host.render();
    assert.equal(mainImage(host).props.src, created[1][0]); button(host, "View rendered slide 3").props.onClick(); host.render();
    assert.equal(mainImage(host).props.src, created[2][0]); assert.equal(button(host, "Next slide").props.disabled, true);
    assert.match(text(host.tree), /Exact saved caption/); assert.equal(button(host, "Approve exact render").props.disabled, true);
    const slides = calls.filter(([url]) => url.includes("/slides/")); assert.equal(slides.length, 3);
    for (const [, options] of slides) { assert.equal(options.headers["X-Tenant-ID"], "tenant"); assert.equal(options.headers.Authorization, "Bearer test-only-token"); assert.equal(options.credentials, "same-origin"); }
    assert.ok(calls.every(([, options]) => options.method === "GET")); host.unmount(); assert.deepEqual(revoked, created.map(([url]) => url));
  });
});

test("the first exact slide appears while later slides load, but approval stays disabled", async () => {
  const pending = deferred();
  await visual({ props: { run: { ...run, state: "APPROVED" } }, handler: url => url.endsWith("/slides/2") ? pending.promise : undefined }, async ({ host }) => {
    await host.settle(); assert.ok(mainImage(host)); assert.match(mainImage(host).props.alt, /slide 1/);
    assert.equal(button(host, "Approve exact render").props.disabled, true);
    const acknowledgement = field(host, "I reviewed every slide"); assert.equal(acknowledgement.props.disabled, true);
    pending.resolve(png("second exact image")); await host.settle();
    assert.equal(field(host, "I reviewed every slide").props.disabled, false);
    assert.equal(button(host, "Approve exact render").props.disabled, true);
  });
});

test("a failed slide load releases partial private URLs and cannot leave a false complete preview", async () => {
  await visual({ handler: url => url.endsWith("/slides/2") ? new Response("missing", { status: 404 }) : undefined }, async ({ host, created, revoked }) => {
    await host.settle(); assert.equal(created.length, 1); assert.deepEqual(revoked, [created[0][0]]);
    assert.equal(mainImage(host), undefined); assert.ok(button(host, "Reload preview"));
    assert.equal(button(host, "Approve exact render").props.disabled, true);
  });
});

test("only the exact rendered identity hash can claim an included character portrait", async () => {
  const r = render(); r.manifest.reference_sha256 = digest;
  await visual({ collection: { configurations: [configuration("visual", 3, true)], renders: [r] } }, async ({ host }) => {
    await host.settle(); assert.match(text(gallery(host)), /Character portrait is pinned to this render/);
    assert.doesNotMatch(text(gallery(host)), /no character portrait is included/);
  });
  const mismatched = render(); mismatched.manifest.reference_sha256 = "b".repeat(64);
  await visual({ collection: { configurations: [configuration("visual", 3, true)], renders: [mismatched] } }, async ({ host }) => {
    await host.settle(); assert.doesNotMatch(text(gallery(host)), /Character portrait is pinned/);
    assert.match(text(gallery(host)), /no character portrait is included/);
  });
});

test("choosing a historical render resets the slide and keeps approval and export blocked", async () => {
  await visual({ collection: { configurations: [configuration()], renders: [render("old", 1, { asset_version_id: "old-asset" }), render("current", 2)] }, props: { run: { ...run, state: "APPROVED" } } }, async ({ host, calls }) => {
    await host.settle(); button(host, "Next slide").props.onClick(); host.render();
    change(host, "Render history", "old"); await host.settle();
    assert.match(text(gallery(host)), /Historical artwork/); assert.match(mainImage(host).props.alt, /slide 1/);
    assert.equal(button(host, "Approve exact render").props.disabled, true);
    assert.equal(button(host, "Download approved carousel ZIP").props.disabled, true);
    assert.ok(calls.every(([, options]) => options.method === "GET"));
  });
});

test("partial previews cannot leak after the tenant changes", async () => {
  const pending = deferred();
  await visual({ handler: (url, options) => options.headers["X-Tenant-ID"] === "tenant-b" ? json({ configurations: [], renders: [] }) : url.endsWith("/slides/2") ? pending.promise : undefined }, async ({ host, props, created, revoked }) => {
    await host.settle(); assert.ok(mainImage(host)); assert.equal(created.length, 1);
    host.render({ ...props, tenant: "tenant-b", token: "other-test-only-token" }); await host.settle();
    assert.equal(gallery(host), undefined); assert.deepEqual(revoked, [created[0][0]]);
    pending.resolve(png("old tenant image")); await host.settle(); assert.equal(created.length, 1); assert.equal(gallery(host), undefined);
  });
});
