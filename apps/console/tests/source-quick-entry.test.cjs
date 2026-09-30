// Offline exact-source selection; no HTTP, generation or verification calls.
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, field, change, form, submit, deferred } = require("./component-harness.cjs");
const source = fs.readFileSync(path.join(__dirname, "../app/studio/SourceComposer.tsx"), "utf8");
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText;
const helpers = { exports: {} };
new Function("require", "module", "exports", compiled)(() => ({}), helpers, helpers.exports);
const { sourceParagraphs, selectedParagraphEvidence, suggestedSourceTitle } = helpers.exports;
const identity = { id: "creator-a", mission_id: "mission-a", name: "Local educator", language: "en" };
const session = { tenant: "tenant-a", token: "offline-fixture" };
function setup(handler) {
  const calls = [], created = [];
  const props = { session, creators: [identity], initialCreatorId: identity.id, mockMode: true, onClose() {}, onCreated: async value => { created.push(value); } };
  const component = load("studio/SourceComposer.tsx", { "./types": { request: async (...args) => { calls.push(args); return handler ? handler(...args) : { id: "saved", state: "SOURCE_CAPTURED" }; } }, "./Icons": { default: () => null }, "./Modal": { default: () => null } });
  return { calls, created, props, host: mount(component, props) };
}
function button(host, label) { return elements(host.tree).find(node => node.type === "button" && text(node).trim() === label); }
function details(host, label) { return elements(host.tree).find(node => node.type === "details" && elements(node).some(child => child.type === "summary" && text(child).startsWith(label))); }
function fillDetails(host) {
  change(host, "Story / source title", "A sourced story");
  change(host, "Source URL or origin", "https://example.invalid/source");
  change(host, "Publisher", "Source publisher");
  change(host, "Claim type", "GENERAL_EVERGREEN");
  change(host, "Source relationship", "PRIMARY");
}
function attest(host) { change(host, "I confirm these excerpts are evergreen general facts", true); }
function exact(raw, fact) { assert.equal(Array.from(raw).slice(fact.start, fact.end).join(""), fact.statement); }

test("complete paragraphs preserve interior line breaks, qualifiers and Unicode offsets", () => {
  const raw = " \r\n🌍 Intro.\r\n\r\n  Advice applies only to trained teams.  \r\nKeep the full condition.\r\n \t\r\nFinal 🪴 note.  ";
  const paragraphs = sourceParagraphs(raw);
  assert.equal(paragraphs.length, 3);
  assert.equal(paragraphs[1].statement, "Advice applies only to trained teams.  \r\nKeep the full condition.");
  paragraphs.forEach(item => exact(raw, item));
  const selected = selectedParagraphEvidence(raw, [paragraphs[2].start, paragraphs[1].start], "GENERAL_EVERGREEN", true);
  assert.deepEqual(selected.map(item => item.statement), [paragraphs[1].statement, paragraphs[2].statement]);
  selected.forEach(item => exact(raw, item));
});

test("choosing a repeated paragraph retains the chosen occurrence rather than first indexOf", () => {
  const raw = "🌍 Heading.\n\nAn exact repeated statement.\n\nAn exact repeated statement.";
  const paragraphs = sourceParagraphs(raw);
  const [selected] = selectedParagraphEvidence(raw, [paragraphs[2].start], "GENERAL_EVERGREEN", true);
  exact(raw, selected);
  assert.equal(selected.start, paragraphs[2].start);
  assert.notEqual(selected.start, paragraphs[1].start);
});

test("oversized paragraphs are not shortened or split into apparently complete evidence", () => {
  const raw = `${"x".repeat(2001)} Only under the stated condition.`;
  const [paragraph] = sourceParagraphs(raw);
  assert.equal(paragraph.statement, raw);
  assert.equal(paragraph.selectable, false);
  assert.throws(() => selectedParagraphEvidence(raw, [paragraph.start], "GENERAL_EVERGREEN", true), /exceeds 2,000/);
  assert.equal(sourceParagraphs("🪴".repeat(2000))[0].selectable, true);
  assert.equal(sourceParagraphs("🪴".repeat(2001))[0].selectable, false);
});

test("empty, stale, duplicate and excessive paragraph selections fail closed", () => {
  const raw = Array.from({ length: 21 }, (_, i) => `Exact paragraph ${i}.`).join("\n\n");
  const starts = sourceParagraphs(raw).map(item => item.start);
  for (const selected of [[], [1], [starts[0], starts[0]], starts]) assert.throws(() => selectedParagraphEvidence(raw, selected, "GENERAL_EVERGREEN", true));
  assert.throws(() => selectedParagraphEvidence(raw, [0], "", true), /Choose/);
  assert.throws(() => selectedParagraphEvidence(raw, [0], "GENERAL_EVERGREEN", false), /Confirm/);
});

test("paragraph convenience cannot remove financial or temporal qualifications", () => {
  const raw = "A quiet place supports focused reading.\n\nOnly eligible applicants can apply before the deadline.";
  const paragraphs = sourceParagraphs(raw);
  assert.equal(selectedParagraphEvidence(raw, [0], "GENERAL_EVERGREEN", true).length, 1);
  assert.throws(() => selectedParagraphEvidence(raw, [paragraphs[1].start], "GENERAL_EVERGREEN", true), /structured verification/);
  assert.throws(() => selectedParagraphEvidence(raw, [0], "GRANT_OR_TIME_SENSITIVE", true), /structured verification/);
});

test("title suggestion is an exact bounded first line and never truncates long source text", () => {
  assert.equal(suggestedSourceTitle("\n  A useful 🪴 heading  \nMore source text."), "A useful 🪴 heading");
  assert.equal(suggestedSourceTitle("x".repeat(201) + "\nShort second line"), "");
  assert.equal(suggestedSourceTitle("\n\t\n"), "");
  assert.equal(suggestedSourceTitle("A\u0000bad heading"), "");
});

test("paste once then select saves only exact selected paragraphs and makes no generation call", async () => {
  const { host, calls } = setup();
  const raw = "A source heading.\n\n🌍 A complete sourced statement.\n\n🌍 A complete sourced statement.";
  change(host, "Original source text", raw);
  fillDetails(host);
  assert.equal(field(host, "Evidence 1").props.required, false);
  change(host, "Paragraph 3", true); attest(host);
  assert.equal(button(host, "Save source for review").props.disabled, false);
  submit(host, 0); await host.settle();
  assert.equal(calls.length, 1);
  assert.equal(calls[0][1], "workflow-runs");
  const source = calls[0][3].source;
  assert.equal(source.raw_content, raw); assert.equal(source.is_fixture, false);
  assert.equal(source.classification, "PRIMARY"); assert.equal(source.source_type, "MANUAL");
  assert.equal(source.evidence.length, 1); exact(raw, source.evidence[0]);
  assert.equal(source.evidence[0].start, sourceParagraphs(raw)[2].start);
  assert.equal(source.verification_status, undefined);
});

test("editing raw source clears evidence and attestation and revokes captured select and save handlers", async () => {
  const { host, calls } = setup();
  change(host, "Original source text", "A complete sourced statement."); fillDetails(host);
  change(host, "Paragraph 1", true); attest(host);
  const staleSelect = field(host, "Paragraph 1").props.onChange;
  const staleSave = form(host, 0).props.onSubmit;
  change(host, "Original source text", "A changed source statement.");
  staleSelect({ target: { checked: true } }); staleSave({ preventDefault() {} }); await host.settle();
  assert.equal(calls.length, 0);
  assert.equal(field(host, "Paragraph 1").props.checked, false);
  assert.equal(field(host, "I confirm these excerpts are evergreen general facts").props.checked, false);
  assert.equal(button(host, "Save source for review").props.disabled, true);
});

test("manual fallback replaces paragraph evidence and still checks exact source text", async () => {
  const { host, calls } = setup();
  const raw = "A complete paragraph. Every condition remains relevant.";
  change(host, "Original source text", raw); fillDetails(host); change(host, "Paragraph 1", true);
  change(host, "Evidence 1", "Every condition remains relevant."); attest(host);
  assert.equal(details(host, "Enter exact excerpts").props.open, true);
  assert.equal(field(host, "Paragraph 1").props.checked, false);
  submit(host, 0); await host.settle();
  assert.equal(calls[0][3].source.evidence.length, 1);
  assert.equal(calls[0][3].source.evidence[0].statement, "Every condition remains relevant.");
});

test("oversized paragraph shows explicit manual alternative without a selectable partial claim", () => {
  const { host } = setup();
  change(host, "Original source text", "x".repeat(2001) + " Only if every condition applies.");
  assert.equal(field(host, "Paragraph 1").props.disabled, true);
  assert.match(text(host.tree), /Nothing has been shortened/);
  assert.ok(details(host, "Enter exact excerpts"));
});

test("source metadata and classification remain explicit and are not inferred from pasted text", async () => {
  const { host, calls } = setup();
  change(host, "Original source text", "A source heading.\n\nA complete statement.");
  assert.equal(field(host, "Publisher").props.value, "");
  assert.equal(field(host, "Source URL or origin").props.value, "");
  assert.equal(field(host, "Source relationship").props.value, "");
  assert.equal(field(host, "Claim type").props.value, "");
  button(host, "Use first line as title").props.onClick(); host.render();
  assert.equal(field(host, "Story / source title").props.value, "A source heading.");
  change(host, "Paragraph 2", true); submit(host, 0); await host.settle();
  assert.equal(calls.length, 0);
});

test("practice example is secondary and closed while real source entry is first", () => {
  const { host } = setup();
  const practice = details(host, "Try a practice example");
  assert.ok(practice); assert.equal(practice.props.open, undefined);
  assert.ok(elements(practice).includes(button(host, "Generate draft")));
  assert.equal(elements(host.tree).find(node => node.type === "textarea"), field(host, "Original source text"));
});

test("switching authenticated workspace clears selected evidence and rejects old handlers", async () => {
  const { host, calls, props } = setup();
  change(host, "Original source text", "A complete statement."); fillDetails(host);
  change(host, "Paragraph 1", true); attest(host);
  const select = field(host, "Paragraph 1").props.onChange;
  const save = form(host, 0).props.onSubmit;
  host.render({ ...props, session: { ...session, tenant: "tenant-b" } });
  select({ target: { checked: true } }); save({ preventDefault() {} }); await host.settle();
  assert.equal(calls.length, 0); assert.equal(field(host, "Original source text").props.value, "");
  assert.equal(button(host, "Save source for review").props.disabled, true);
});

for (const manual of [false, true]) for (const outcome of ["success", "failure"]) {
  test(`${manual ? "closing" : "opening"} manual excerpts during a pending ${outcome} cannot change evidence or deadlock save`, async () => {
    const pending = deferred(); let count = 0;
    const { host, calls, created } = setup(() => ++count === 1 ? pending.promise : { id: "recovered" });
    change(host, "Original source text", "A complete sourced statement."); fillDetails(host);
    if (manual) change(host, "Evidence 1", "A complete sourced statement.");
    else change(host, "Paragraph 1", true);
    attest(host);
    const toggle = details(host, "Enter exact excerpts").props.onToggle;
    submit(host, 0);
    assert.equal(calls.length, 1);
    const target = { open: !manual };
    toggle({ currentTarget: target }); host.render();
    assert.equal(target.open, manual, "native details state is restored to the selected mode");
    assert.equal(details(host, "Enter exact excerpts").props.open, manual);
    assert.equal(field(host, "I confirm these excerpts are evergreen general facts").props.checked, true);
    submit(host, 0); assert.equal(calls.length, 1, "pending request remains single-flight");
    if (outcome === "success") pending.resolve({ id: "saved" });
    else pending.reject(new Error("Save interrupted; retry the same source."));
    await host.settle();
    assert.equal(button(host, "Save source for review").props.disabled, false, "settled request releases busy state");
    if (outcome === "success") assert.equal(created.length, 1);
    else {
      assert.equal(created.length, 0); assert.match(text(host.tree), /Save interrupted/);
      submit(host, 0); await host.settle();
      assert.equal(calls.length, 2); assert.equal(calls[0][3].idempotency_key, calls[1][3].idempotency_key);
      assert.equal(created.length, 1);
    }
  });
}

test("invalidating a pending result still releases its form lifetime lock", async () => {
  const pending = deferred();
  const { host, calls, created } = setup(() => pending.promise);
  change(host, "Original source text", "A complete sourced statement."); fillDetails(host);
  change(host, "Paragraph 1", true); attest(host);
  const edit = field(host, "Story / source title").props.onChange;
  submit(host, 0);
  // Defensive lifecycle check: even an unexpected captured handler cannot hold the lock forever.
  edit({ target: { value: "A changed title" } }); host.render();
  pending.resolve({ id: "saved-old-input" }); await host.settle();
  assert.equal(created.length, 0, "old-input result does not open the current story");
  assert.equal(button(host, "Save source for review").props.disabled, false);
  submit(host, 0); await host.settle();
  assert.equal(calls.length, 2); assert.notEqual(calls[0][3].idempotency_key, calls[1][3].idempotency_key);
});

test("a captured title suggestion cannot rewrite an in-flight reviewed request", async () => {
  const pending = deferred();
  const { host, created } = setup(() => pending.promise);
  change(host, "Original source text", "A suggested first line.");
  const suggest = button(host, "Use first line as title").props.onClick;
  fillDetails(host); change(host, "Paragraph 1", true); attest(host);
  submit(host, 0); suggest(); host.render();
  assert.equal(field(host, "Story / source title").props.value, "A sourced story");
  pending.resolve({ id: "saved" }); await host.settle();
  assert.equal(created.length, 1); assert.equal(button(host, "Save source for review").props.disabled, false);
});
