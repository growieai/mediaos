const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, change } = require("./component-harness.cjs");

const guide = load("studio/TestingGuide.tsx", {
  "./Modal": { default: function Modal() {} },
  "./types": { label: value => value.toLowerCase().replaceAll("_", " ").replace(/^./, letter => letter.toUpperCase()) },
  "./testing-guide.module.css": { default: {} },
});
const creator = { id: "creator-a", name: "Creator A", portrait_available: false };
const second = { id: "creator-b", name: "Creator B", portrait_available: true };
const story = { id: "story-a", influencer_id: creator.id, title: "Evidence-backed story", state: "APPROVED" };
const blocked = { id: "story-b", influencer_id: second.id, title: "Unverified story", state: "BLOCKED" };
function view(overrides = {}) {
  const actions = [];
  const props = { creators: [creator, second], runs: [story, blocked], operator: true, creationEnabled: true, textMode: "mock", onAction: action => actions.push(action), onClose() {}, ...overrides };
  return { host: mount(guide, props), actions };
}
function button(host, name) {
  const node = elements(host.tree).find(row => row.type === "button" && text(row) === name);
  assert.ok(node, name); return node;
}
function click(host, name) {
  const node = button(host, name); assert.ok(!node.props.disabled, name); node.props.onClick(); host.render();
}

test("guide distinguishes persisted identities, practice source text and paid media without automatic actions", () => {
  const { host, actions } = view();
  assert.equal(host.tree.props.title, "Test your first creation");
  assert.equal(elements(host.tree).filter(row => row.type === "li").length, 5);
  assert.match(text(host.tree), /Text drafting: mock mode/);
  assert.match(text(host.tree), /Voice and video each require your confirmation/);
  assert.match(text(host.tree), /It does not generate a face, voice or video/);
  assert.match(text(host.tree), /Creator A: identity saved\. No portrait reference configured/);
  assert.match(text(host.tree), /cannot become verified evidence or pass publication approval/);
  assert.match(text(host.tree), /must approve the exact script and shots before Prepare approved video/);
  assert.match(text(host.tree), /Approval and downloading do not post anything/);
  assert.match(text(host.tree), /does not publish videos to social channels/);
  assert.equal(elements(host.tree).filter(row => ["form", "video", "audio", "iframe"].includes(row.type)).length, 0);
  assert.deepEqual(actions, []);
});

test("guide configured and unknown text modes never imply successful generation", () => {
  const { host } = view({ textMode: "configured" });
  assert.match(text(host.tree), /does not confirm a successful model call, voice or video/);
  host.render({ ...host.props, textMode: undefined });
  assert.match(text(host.tree), /Text drafting mode is unavailable/);
  assert.doesNotMatch(text(host.tree), /Text drafting: mock mode/);
});

test("guide opens explicit existing destinations and selected creator without saving content", () => {
  const { host, actions } = view();
  click(host, "Create new"); click(host, "View influencers"); click(host, "Create content");
  click(host, "Browse saved stories"); click(host, "Check channel setup");
  assert.deepEqual(actions, [{ type: "create" }, { type: "navigate", page: "Influencers" }, { type: "content", influencerId: creator.id }, { type: "navigate", page: "Content studio" }, { type: "navigate", page: "Channels" }]);
});

test("story selection stays tied to its influencer and cannot carry approval to another story", () => {
  const { host, actions } = view();
  assert.equal(button(host, "Open saved story").props.disabled, true);
  assert.doesNotMatch(text(host.tree), /Unverified story/);
  change(host, "Saved story to test", story.id);
  assert.match(text(host.tree), /Content is approved; the video plan, voice audition and finished output each have separate review steps/);
  click(host, "Open saved story"); assert.deepEqual(actions, [{ type: "story", workflowId: story.id }]);
  change(host, "Follow an influencer", second.id);
  assert.equal(button(host, "Open saved story").props.disabled, true);
  assert.match(text(host.tree), /Portrait reference present; approval is separate/);
  assert.doesNotMatch(text(host.tree), /Evidence-backed story/);
  change(host, "Saved story to test", story.id);
  assert.equal(button(host, "Open saved story").props.disabled, true, "an unrelated story id cannot be used");
  change(host, "Saved story to test", blocked.id);
  assert.match(text(host.tree), /Story: Blocked\. Content must pass QA and human approval/);
  assert.doesNotMatch(text(host.tree), /Content is approved/);
});

test("reviewers can inspect saved stories but cannot start creation from the guide", () => {
  const { host, actions } = view({ operator: false });
  for (const name of ["Create new", "Create content"]) {
    assert.equal(button(host, name).props.disabled, true);
    button(host, name).props.onClick();
  }
  assert.deepEqual(actions, []);
  change(host, "Saved story to test", story.id); click(host, "Open saved story");
  assert.deepEqual(actions, [{ type: "story", workflowId: story.id }]);
});

test("empty and feature-disabled workspaces retain honest navigation and cannot create missing content", () => {
  const { host, actions } = view({ creators: [], runs: [], creationEnabled: false });
  assert.match(text(host.tree), /No influencer selected/);
  assert.match(text(host.tree), /Influencer creation is not enabled/);
  for (const name of ["Create new", "Create content", "Open saved story"]) {
    assert.equal(button(host, name).props.disabled, true); button(host, name).props.onClick();
  }
  assert.deepEqual(actions, []);
  click(host, "Browse saved stories"); assert.deepEqual(actions, [{ type: "navigate", page: "Content studio" }]);
});

test("guide describes audition before video spend and exact output review before download", () => {
  const { host } = view(); const copy = text(host.tree);
  assert.ok(copy.indexOf("Draft video plan") < copy.indexOf("approve the exact script and shots"));
  assert.ok(copy.indexOf("Prepare approved video (no paid calls)") < copy.indexOf("Generate voice preview"));
  assert.ok(copy.indexOf("Generate voice preview") < copy.indexOf("Load exact voice preview"));
  assert.ok(copy.indexOf("Load exact voice preview") < copy.indexOf("Continue to video"));
  assert.match(copy, /source facts, disclosure, shot plan and independent validation findings/);
  assert.match(copy, /saved speaking voice and an available video unit/);
  assert.match(copy, /Load exact video preview/);
  assert.match(copy, /face, voice, lip sync, captions and AI disclosure/);
});
