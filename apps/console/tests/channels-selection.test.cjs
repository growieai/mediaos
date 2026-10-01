const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, field, change, deferred } = require("./component-harness.cjs");
const session = { tenant: "tenant-a", token: "offline" };
const creators = [{ id: "creator-a", name: "Creator" }, { id: "creator-b", name: "Creator" }];
const oauth = "https://www.instagram.com/oauth/authorize?client_id=fixture&state=fixture";
function setup(extra = {}, handler = async () => ({ authorization_url: oauth })) {
  const calls = [], refreshed = [];
  const props = { session, creators, accounts: { connections: [], revocations: [] }, dependencies: { connect_enabled: true, app_configured: true, vault_configured: true }, admin: true, refresh: async () => { refreshed.push(true); }, ...extra };
  const component = load("studio/Channels.tsx", {
    "./types": { currentConnections: accounts => accounts.connections.filter(row => !accounts.revocations.some(revoked => revoked.connection_id === row.id) && !accounts.connections.some(other => other.account_id === row.account_id && other.version > row.version)), request: async (...args) => { calls.push(args); return handler(...args); } },
    "./Icons": { default: () => null },
  });
  return { host: mount(component, props), props, calls, refreshed };
}
function button(host, name) { const found = elements(host.tree).find(node => node.type === "button" && text(node).trim() === name); assert.ok(found, name); return found; }
function click(host, name) { button(host, name).props.onClick(); host.render(); }
test("channels follows the selected owned influencer without starting OAuth", async () => {
  const v = setup({ initialCreatorId: "creator-b" }); await v.host.settle();
  assert.equal(field(v.host, "Influencer").props.value, "creator-b"); assert.equal(v.calls.length, 0);
  click(v.host, "Connect Instagram"); await v.host.settle();
  assert.deepEqual(v.calls[0].slice(1, 4), ["social/connect", "POST", { influencer_id: "creator-b" }]); v.host.unmount();
});
test("invalid supplied influencer never falls back or starts OAuth", async () => {
  for (const initialCreatorId of ["other-tenant-creator", ""]) {
    const v = setup({ initialCreatorId }); await v.host.settle();
    assert.equal(field(v.host, "Influencer").props.value, ""); assert.equal(button(v.host, "Connect Instagram").props.disabled, true);
    click(v.host, "Connect Instagram"); await v.host.settle(); assert.equal(v.calls.length, 0); v.host.unmount();
  }
});
test("changing selected influencer revokes captured OAuth and refresh actions", async () => {
  const v = setup({ initialCreatorId: "creator-a" });
  const priorConnect = button(v.host, "Connect Instagram").props.onClick;
  const priorRefresh = button(v.host, "Refresh accounts").props.onClick;
  const priorSelection = field(v.host, "Influencer").props.onChange;
  v.host.render({ ...v.props, initialCreatorId: "creator-b" }); priorConnect(); priorRefresh(); priorSelection({ target: { value: "creator-a" } }); await v.host.settle();
  assert.equal(field(v.host, "Influencer").props.value, "creator-b"); assert.equal(v.calls.length, 0); assert.equal(v.refreshed.length, 0);
  click(v.host, "Connect Instagram"); await v.host.settle(); assert.equal(v.calls[0][3].influencer_id, "creator-b"); v.host.unmount();
});
test("pending authorization cannot appear after parent influencer changes", async () => {
  const response = deferred(); const v = setup({ initialCreatorId: "creator-a" }, () => response.promise);
  click(v.host, "Connect Instagram"); v.host.render({ ...v.props, initialCreatorId: "creator-b" });
  response.resolve({ authorization_url: oauth }); await v.host.settle();
  assert.equal(v.calls[0][4].aborted, true); assert.ok(!elements(v.host.tree).some(node => node.type === "a")); v.host.unmount();
});
test("removed or cross-tenant influencer invalidates former connection actions", async () => {
  const v = setup({ initialCreatorId: "creator-b" }); const prior = button(v.host, "Connect Instagram").props.onClick;
  v.host.render({ ...v.props, creators: [creators[0]] }); prior(); await v.host.settle();
  assert.equal(field(v.host, "Influencer").props.value, ""); assert.equal(v.calls.length, 0);
  v.host.render({ ...v.props, session: { tenant: "tenant-b", token: "other" }, creators: [] }); prior(); await v.host.settle();
  assert.equal(v.calls.length, 0); v.host.unmount();
});
test("connection list belongs to exact selected influencer, not matching name", async () => {
  const connection = (id, influencer_id, username) => ({ id, influencer_id, username, account_id: id, version: 1 });
  const v = setup({ initialCreatorId: "creator-b", accounts: { connections: [connection("a", "creator-a", "first-account"), connection("b", "creator-b", "selected-account")], revocations: [] } }); await v.host.settle();
  assert.ok(text(v.host.tree).includes("@selected-account")); assert.ok(!text(v.host.tree).includes("@first-account")); assert.equal(v.calls.length, 0); v.host.unmount();
});
test("late refresh errors do not leak into a different selection", async () => {
  const response = deferred(); const v = setup({ initialCreatorId: "creator-a", refresh: () => response.promise });
  click(v.host, "Refresh accounts"); v.host.render({ ...v.props, initialCreatorId: "creator-b" });
  response.reject(new Error("Old account refresh failed")); await v.host.settle();
  assert.ok(!text(v.host.tree).includes("Old account refresh failed")); v.host.unmount();
});
test("unavailable connection gives a platform action without customer technical setup", async () => {
  const v = setup({ initialCreatorId: "creator-a", admin: false, dependencies: {} }); await v.host.settle();
  assert.match(text(v.host.tree), /platform administrator needs to activate/);
  for (const phrase of ["Meta app", "token storage", "HTTPS callback"]) assert.ok(!text(v.host.tree).includes(phrase));
  click(v.host, "Connect Instagram"); await v.host.settle(); assert.equal(v.calls.length, 0); v.host.unmount();
});
test("changing local influencer still requires a fresh explicit OAuth action", async () => {
  const v = setup({ initialCreatorId: "creator-a" }); change(v.host, "Influencer", "creator-b"); await v.host.settle();
  assert.equal(v.calls.length, 0); assert.equal(field(v.host, "Influencer").props.value, "creator-b");
  change(v.host, "Influencer", "other-tenant-creator"); assert.equal(field(v.host, "Influencer").props.value, "creator-b");
  click(v.host, "Connect Instagram"); await v.host.settle(); assert.equal(v.calls[0][3].influencer_id, "creator-b"); v.host.unmount();
});
test("unmount invalidates selected account actions", async () => {
  const v = setup({ initialCreatorId: "creator-a" });
  const connect = button(v.host, "Connect Instagram").props.onClick;
  const refresh = button(v.host, "Refresh accounts").props.onClick;
  const select = field(v.host, "Influencer").props.onChange;
  v.host.unmount(); connect(); refresh(); select({ target: { value: "creator-b" } }); await v.host.settle();
  assert.equal(v.calls.length, 0); assert.equal(v.refreshed.length, 0);
});
test("explicit owned channel selection updates the parent without automatic connection", async () => {
  const selected = []; const v = setup({ initialCreatorId: "creator-a", onSelectCreator: value => selected.push(value) }); await v.host.settle();
  assert.deepEqual(selected, []); change(v.host, "Influencer", "creator-b");
  assert.deepEqual(selected, ["creator-b"]); assert.equal(v.calls.length, 0);
  change(v.host, "Influencer", "other-tenant-creator"); assert.deepEqual(selected, ["creator-b"]);
  v.host.render({ ...v.props, initialCreatorId: "creator-b" }); await v.host.settle();
  assert.deepEqual(selected, ["creator-b"], "parent-controlled changes do not echo a selection action"); v.host.unmount();
});
for (const [name, changes] of [
  ["tenant", { session: { tenant: "tenant-b", token: "other" } }],
  ["selection", { initialCreatorId: "creator-b" }],
  ["ownership", { creators: [creators[0]] }],
]) test(`captured channel selection cannot update the parent after ${name} changes`, async () => {
  const selected = []; const v = setup({ initialCreatorId: "creator-a", onSelectCreator: value => selected.push(value) });
  const captured = field(v.host, "Influencer").props.onChange;
  v.host.render({ ...v.props, ...changes }); captured({ target: { value: "creator-b" } }); await v.host.settle();
  assert.deepEqual(selected, []); assert.equal(v.calls.length, 0); v.host.unmount();
});
test("unmounted channel selection cannot update the parent", async () => {
  const selected = []; const v = setup({ initialCreatorId: "creator-a", onSelectCreator: value => selected.push(value) });
  const captured = field(v.host, "Influencer").props.onChange; v.host.unmount(); captured({ target: { value: "creator-b" } });
  assert.deepEqual(selected, []); assert.equal(v.calls.length, 0);
});
