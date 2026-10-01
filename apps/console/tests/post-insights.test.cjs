const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const session = { tenant: id(1), token: "offline" };
const empty = () => ({ schema_version: 1, posts: [], limit: 50, network_performed: false, notice: "Saved observations; missing values are unknown." });
function result(observed = true) { return { ...empty(), posts: [{ publish_run_id: id(2), workflow_run_id: id(3), influencer_id: id(4), influencer_name: "Creator", title: "A reviewed post", platform: "INSTAGRAM", username: "account", post_id: "123456789", published_at: "2026-10-01T08:00:00Z", observation_status: observed ? "OBSERVED" : "NOT_OBSERVED", snapshot_id: observed ? id(5) : null, captured_at: observed ? "2026-10-01T09:00:00Z" : null, provenance: observed ? "PLATFORM" : null, metrics: { reach: observed ? 0 : null, views: observed ? 125 : null, saved: null, shares: null, comments: null, follows: null, likes: null }, definitions: observed ? { views: "Lifetime views", reach: "Lifetime reach" } : {} }] }; }
function setup(handler = () => empty(), extra = {}) {
  const calls = [], opened = []; const props = { session, onOpenStory: id => opened.push(id), ...extra };
  const component = load("studio/PostInsights.tsx", { "./types": { request: async (...args) => { calls.push(args); return handler(...args); } }, "./Icons": { default: () => null } });
  return { host: mount(component, props), calls, opened, props };
}
function button(host, name) { const found = elements(host.tree).find(node => node.type === "button" && text(node).trim() === name); assert.ok(found, name); return found; }
function click(host, name) { button(host, name).props.onClick(); host.render(); }

test("returning insights view reads saved data without provider fetches or sample engagement", async () => {
  const v = setup(); await v.host.settle(); assert.match(text(v.host.tree), /No confirmed posts yet/); assert.match(text(v.host.tree), /Actual platform results only/);
  assert.equal(v.calls.length, 1); assert.equal(v.calls[0][1], "studio/post-insights"); assert.equal(v.calls[0][2], "GET"); assert.deepEqual(v.opened, []); v.host.unmount();
});
test("saved counters preserve known zero, unknown values, observation time and exact post link", async () => {
  const v = setup(() => result()); await v.host.settle(); assert.match(text(v.host.tree), /A reviewed post/); assert.match(text(v.host.tree), /Observed/);
  const counters = elements(v.host.tree).filter(node => node.type === "dd").map(text); assert.deepEqual(counters, ["0", "—", "—", "—", "—", "125", "—"]);
  click(v.host, "Open post & insights"); assert.deepEqual(v.opened, [id(3)]); assert.equal(v.calls.length, 1); v.host.unmount();
});
test("a confirmed post without observations remains visible with unknown counters", async () => {
  const v = setup(() => result(false)); await v.host.settle(); assert.match(text(v.host.tree), /no platform observation/); assert.ok(elements(v.host.tree).filter(node => node.type === "dd").every(node => text(node) === "—")); v.host.unmount();
});
for (const [name, mutate] of [
  ["wrong schema", r => r.schema_version = 2],
  ["implicit live request", r => r.network_performed = true],
  ["missing known counter", r => delete r.posts[0].metrics.reach],
  ["negative counter", r => r.posts[0].metrics.views = -1],
  ["unsafe integer", r => r.posts[0].metrics.views = Number.MAX_SAFE_INTEGER + 1],
  ["string counter", r => r.posts[0].metrics.views = "125"],
  ["missing definition", r => delete r.posts[0].definitions.views],
  ["blank definition", r => r.posts[0].definitions.views = "   "],
  ["missing provenance", r => r.posts[0].provenance = null],
  ["invented unobserved metric", r => { Object.assign(r.posts[0], { observation_status: "NOT_OBSERVED", captured_at: null, snapshot_id: null, provenance: null }); }],
  ["duplicate post", r => r.posts.push(structuredClone(r.posts[0]))],
]) test(`invalid observation cannot show or open: ${name}`, async () => {
  const r = result(); mutate(r); const v = setup(() => r); await v.host.settle(); assert.ok(elements(v.host.tree).some(node => node.props.role === "alert")); assert.deepEqual(v.opened, []); assert.ok(!text(v.host.tree).includes("A reviewed post")); v.host.unmount();
});
test("refresh and workspace changes revoke captured post actions", async () => {
  const pending = deferred(); let first = true; const v = setup(() => { if (first) { first = false; return result(); } return pending.promise; }); await v.host.settle();
  const open = button(v.host, "Open post & insights").props.onClick; click(v.host, "Refresh saved insights"); open(); await v.host.settle(); assert.deepEqual(v.opened, []);
  pending.resolve(result()); await v.host.settle(); open(); assert.deepEqual(v.opened, []);
  const newer = button(v.host, "Open post & insights").props.onClick; v.host.render({ ...v.props, session: { tenant: id(9), token: "other" } }); newer(); assert.deepEqual(v.opened, []); v.host.unmount();
});
test("old results cannot survive unmount or another tenant", async () => {
  const pending = deferred(); const v = setup(() => pending.promise); v.host.render({ ...v.props, session: { tenant: id(9), token: "other" } }); pending.resolve(result()); await v.host.settle(); v.host.unmount();
  assert.equal(v.calls[0][4].aborted, true); assert.deepEqual(v.opened, []);
});
test("selected influencer results match exact IDs, not matching names", async () => {
  const data = result(); const other = structuredClone(data.posts[0]);
  Object.assign(other, { publish_run_id: id(6), workflow_run_id: id(7), influencer_id: id(8), title: "Other influencer post" });
  data.posts.push(other);
  const v = setup(() => data, { influencerId: id(4) }); await v.host.settle();
  assert.match(text(v.host.tree), /A reviewed post/); assert.ok(!text(v.host.tree).includes("Other influencer post"));
  click(v.host, "Open post & insights"); assert.deepEqual(v.opened, [id(3)]);
  assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET"); v.host.unmount();
});
test("changing selected influencer hides prior observations and revokes captured actions", async () => {
  const response = deferred(); let initial = true;
  const v = setup(() => { if (initial) { initial = false; return result(); } return response.promise; }, { influencerId: id(4) }); await v.host.settle();
  const priorOpen = button(v.host, "Open post & insights").props.onClick;
  const priorRefresh = button(v.host, "Refresh saved insights").props.onClick;
  v.host.render({ ...v.props, influencerId: id(8) });
  priorOpen(); priorRefresh(); assert.deepEqual(v.opened, []); assert.ok(!text(v.host.tree).includes("A reviewed post"));
  response.resolve(result()); await v.host.settle();
  assert.match(text(v.host.tree), /No confirmed posts yet/); assert.ok(!text(v.host.tree).includes("A reviewed post"));
  assert.equal(v.calls.length, 2); v.host.unmount();
});
test("unowned or empty selected IDs do not fall back to other influencer observations", async () => {
  for (const influencerId of [id(9), ""]) {
    const v = setup(() => result(), { influencerId }); await v.host.settle();
    assert.match(text(v.host.tree), /No confirmed posts yet/); assert.ok(!text(v.host.tree).includes("A reviewed post"));
    assert.deepEqual(v.opened, []); v.host.unmount();
  }
});
test("empty results have one scoped create action without publishing or fetching metrics", async () => {
  const created = []; const v = setup(() => empty(), { influencerId: id(4), onCreateContent: () => created.push(id(4)) }); await v.host.settle();
  const create = button(v.host, "Create content").props.onClick; create();
  assert.deepEqual(created, [id(4)]); assert.equal(v.calls.length, 1);
  v.host.render({ ...v.props, influencerId: id(8) }); create();
  assert.deepEqual(created, [id(4)]); await v.host.settle(); v.host.unmount(); create(); assert.deepEqual(created, [id(4)]);
});
test("pending selected-influencer read cannot replace a newer selection", async () => {
  const response = deferred(); let initial = true;
  const v = setup(() => { if (initial) { initial = false; return response.promise; } return empty(); }, { influencerId: id(4) });
  v.host.render({ ...v.props, influencerId: id(8) }); await v.host.settle();
  response.resolve(result()); await v.host.settle();
  assert.equal(v.calls[0][4].aborted, true); assert.match(text(v.host.tree), /No confirmed posts yet/); assert.ok(!text(v.host.tree).includes("A reviewed post")); v.host.unmount();
});
