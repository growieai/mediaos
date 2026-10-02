// Offline guidance and real event-handler checks; no backend or provider calls.
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, change } = require("./component-harness.cjs");

const compiled = ts.transpileModule(fs.readFileSync(path.join(__dirname, "../app/studio/types.ts"), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const typeModule = { exports: {} };
new Function("require", "module", "exports", compiled)(() => { throw new Error("Unexpected import"); }, typeModule, typeModule.exports);
const panes = Object.fromEntries(["VisualReview", "SocialPanel", "MediaPanel", "CommunityReview", "ConversionPanel"].map(name => {
  const pane = () => null; pane.displayName = name; return [`../${name}`, { default: pane }];
}));
const block = text => ({ text, kind: "CREATIVE", fact_ids: [] });

function fixture({ state = "AWAITING_APPROVAL", roles = ["OPERATOR", "APPROVER"], source = {}, readiness = {}, artifacts = {}, replace = true } = {}) {
  const drafted = !["CREATED", "SOURCE_CAPTURED"].includes(state);
  const run = { id: "run", influencer_id: "creator", mission_id: "mission", state, source_snapshot_id: "source", asset_version_id: drafted ? "asset" : null, research_version_id: drafted ? "research" : null, qa_report_id: drafted ? "qa" : null, title: "Saved story" };
  const saved = {
    source_snapshots: [{ id: "source", title: "Recorded source", raw_content: "Exact evidence", verification_status: "VERIFIED", is_fixture: false, ...source }],
    qa_reports: drafted ? [{ id: "qa", asset_version_id: "asset", research_version_id: "research", payload: { status: "PASS", findings: [] } }] : [],
    content_asset_versions: drafted ? [{ id: "asset", payload: { slides: [{ headline: block("Opening"), body: block("Supported body") }], caption: block("Caption"), cta: block("Next step"), disclosure: "AI creator" } }] : [],
    ...artifacts,
  };
  const score = readiness === null ? null : { score: drafted ? 80 : null, gate: "NOT_READY", current_ids: { asset_version_id: run.asset_version_id, research_version_id: run.research_version_id, qa_report_id: run.qa_report_id, render_run_id: null }, components: [], blockers: [], summary: "Saved checks", disclaimer: "No reach prediction", ...readiness };
  const calls = [], replacements = [];
  const props = { session: { tenant: "tenant", token: "test-only-token" }, initialRun: run, roles, onClose() {}, onChange: async () => {}, ...(replace ? { onReplace() { replacements.push(true); } } : {}) };
  const request = async (...args) => {
    calls.push(args); const route = args[1];
    if (args[2] === "POST") return {};
    if (route.endsWith("/artifacts")) return saved;
    if (route.endsWith("/audit")) return [];
    if (route.endsWith("/readiness")) return score;
    return run;
  };
  const Component = load("studio/ContentDetail.tsx", { ...panes, "./types": { ...typeModule.exports, request }, "./Icons": { default: () => null }, "./Modal": { default: () => null } });
  return { host: mount(Component, props), calls, replacements, props, run, score };
}
function guide(host) { return elements(host.tree).find(node => node.props["aria-label"] === "Story next step"); }
function primary(host) {
  const buttons = elements(guide(host)).filter(node => node.type === "button");
  assert.equal(buttons.length, 1); return buttons[0];
}
function button(host, label) {
  const result = elements(host.tree).find(node => node.type === "button" && text(node) === label);
  assert.ok(result, label); return result;
}
function step(host) { return text(elements(guide(host)).find(node => node.type === "li" && node.props["aria-current"] === "step")); }
function posts(calls) { return calls.filter(call => call[2] === "POST"); }

test("awaiting approval guides to exact review without approving or starting generation", async () => {
  const { host, calls } = fixture(); await host.settle();
  assert.match(step(host), /Review/); assert.equal(text(primary(host)), "Review this content");
  assert.equal(button(host, "Preview carousel design").props.disabled, false);
  primary(host).props.onClick(); await host.settle();
  assert.equal(posts(calls).length, 0); assert.equal(button(host, "Approve this content").props.disabled, true);
  change(host, "Review note", "Reviewed every slide and its exact evidence.");
  change(host, "I reviewed the exact content and source evidence.", true);
  assert.equal(button(host, "Approve this content").props.disabled, false);
  button(host, "Approve this content").props.onClick(); await host.settle();
  assert.deepEqual(posts(calls)[0].slice(1, 4), ["workflow-runs/run/approve", "POST", { asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", comment: "Reviewed every slide and its exact evidence." }]);
  host.unmount();
});

test("an awaiting draft opens the exact design before approval without a mutation", async () => {
  const { host, calls } = fixture(); await host.settle();
  assert.match(text(host.tree), /Story text preview.*not the final graphic/);
  button(host, "Preview carousel design").props.onClick(); await host.settle();
  assert.ok(elements(host.tree).some(node => node.type?.displayName === "VisualReview"));
  assert.equal(posts(calls).length, 0);
  button(host, "Content").props.onClick(); await host.settle();
  assert.equal(button(host, "Approve this content").props.disabled, true);
  assert.match(text(host.tree), /Caption & disclosure/); host.unmount();
});

for (const changed of ["tenant", "role", "unmount"]) {
  test(`captured design-preview handler is invalid after ${changed}`, async () => {
    const { host, props, calls } = fixture(); await host.settle();
    const open = button(host, "Preview carousel design").props.onClick;
    if (changed === "unmount") host.unmount();
    else host.render({ ...props, ...(changed === "tenant" ? { session: { tenant: "new-tenant", token: "new-test-token" } } : { roles: ["APPROVER"] }) });
    open(); await host.settle();
    if (changed !== "unmount") assert.ok(!elements(host.tree).some(node => node.type?.displayName === "VisualReview"));
    assert.equal(posts(calls).length, 0); host.unmount();
  });
}

for (const state of ["BLOCKED", "REVISION_REQUIRED", "FAILED"]) {
  test(`${state} guides to replacement and retains the saved story`, async () => {
    const { host, calls, replacements } = fixture({ state, readiness: { gate: "BLOCKED", blockers: [{ code: "STALE", message: "The source date has expired." }] } });
    await host.settle(); assert.equal(text(primary(host)), "Create replacement story");
    assert.match(text(guide(host)), /source date has expired/);
    primary(host).props.onClick(); await host.settle();
    assert.equal(replacements.length, 1); assert.equal(posts(calls).length, 0);
    assert.match(text(host.tree), /fresh QA and approval/); host.unmount();
  });
}

test("a blocking current gate overrides an old awaiting-approval PASS", async () => {
  const { host, calls } = fixture({ readiness: { gate: "BLOCKED" } }); await host.settle();
  assert.equal(text(primary(host)), "Create replacement story");
  change(host, "Review note", "Reviewed"); change(host, "I reviewed the exact content and source evidence.", true);
  assert.equal(button(host, "Approve this content").props.disabled, true);
  button(host, "Approve this content").props.onClick(); await host.settle();
  assert.equal(posts(calls).length, 0); host.unmount();
});

for (const source of [{ is_fixture: true }, { source_type: "GENERATED", metadata: { source_draft_policy: "studio-source-draft-v1" } }]) {
  test(`practice evidence stays at Source and never offers drafting: ${JSON.stringify(source)}`, async () => {
    const { host, calls, replacements } = fixture({ state: "SOURCE_CAPTURED", source }); await host.settle();
    assert.match(step(host), /Source/); assert.match(text(guide(host)), /test material.*cannot be approved/);
    assert.equal(text(primary(host)), "Create replacement story");
    assert.ok(!elements(host.tree).some(node => node.type === "button" && text(node) === "Generate / resume draft"));
    primary(host).props.onClick(); await host.settle();
    assert.equal(replacements.length, 1); assert.equal(posts(calls).length, 0); host.unmount();
  });
}

test("fixture evidence cannot inherit approval from a saved PASS", async () => {
  const { host, calls } = fixture({ source: { is_fixture: true } }); await host.settle();
  change(host, "Review note", "Reviewed fixture"); change(host, "I reviewed the exact content and source evidence.", true);
  assert.equal(button(host, "Approve this content").props.disabled, true);
  button(host, "Approve this content").props.onClick(); await host.settle();
  assert.equal(posts(calls).length, 0); host.unmount();
});

test("verified real evidence offers one explicit draft action and deduplicates clicks", async () => {
  const { host, calls } = fixture({ state: "SOURCE_CAPTURED" }); await host.settle();
  assert.match(step(host), /Draft/); assert.equal(text(primary(host)), "Generate / resume draft");
  assert.equal(primary(host).props.disabled, false); assert.equal(posts(calls).length, 0);
  const act = primary(host).props.onClick; act(); act(); await host.settle();
  assert.deepEqual(posts(calls).map(call => call[1]), ["workflow-runs/run/execute"]); host.unmount();
});

test("a reviewer without operator access sees why generation is unavailable", async () => {
  const { host, calls } = fixture({ state: "SOURCE_CAPTURED", roles: ["APPROVER"] }); await host.settle();
  assert.equal(primary(host).props.disabled, true); assert.match(text(guide(host)), /your current role cannot start generation/);
  primary(host).props.onClick(); await host.settle(); assert.equal(posts(calls).length, 0); host.unmount();
});

test("source-review guidance cannot submit human attestation on its own", async () => {
  const { host, calls } = fixture({ state: "SOURCE_CAPTURED", source: { verification_status: "UNVERIFIED" } }); await host.settle();
  assert.match(step(host), /Source/); assert.equal(text(primary(host)), "Review source evidence");
  primary(host).props.onClick(); await host.settle(); assert.equal(posts(calls).length, 0);
  const verify = button(host, "Verify source evidence"); assert.equal(verify.props.disabled, true);
  verify.props.onClick(); await host.settle(); assert.equal(posts(calls).length, 0);
  change(host, "Review note", "Checked the exact source and classification."); change(host, "I reviewed the exact content and source evidence.", true);
  button(host, "Verify source evidence").props.onClick(); await host.settle();
  assert.deepEqual(posts(calls).map(call => call[1]), ["source-snapshots/source/verify"]); host.unmount();
});

test("operator-only approval guidance explains the reviewer requirement", async () => {
  const { host, calls } = fixture({ roles: ["OPERATOR"] }); await host.settle();
  assert.match(text(guide(host)), /Your current role cannot approve content/);
  primary(host).props.onClick(); await host.settle();
  assert.ok(!elements(host.tree).some(node => node.type === "button" && text(node) === "Approve this content"));
  assert.equal(posts(calls).length, 0); host.unmount();
});

test("approved content opens design while explaining separate video and spending approvals", async () => {
  const { host, calls } = fixture({ state: "APPROVED" }); await host.settle();
  assert.match(step(host), /Ready/); assert.equal(text(primary(host)), "Review the design");
  assert.match(text(guide(host)), /Video scripts and finished videos have separate approvals/);
  primary(host).props.onClick(); await host.settle();
  assert.ok(elements(host.tree).some(node => node.type?.displayName === "VisualReview"));
  assert.equal(posts(calls).length, 0); host.unmount();
});

test("missing saved checks offers refresh without a generation path", async () => {
  const { host, calls } = fixture({ state: "SOURCE_CAPTURED", readiness: null }); await host.settle();
  assert.equal(text(primary(host)), "Refresh saved story"); primary(host).props.onClick(); await host.settle();
  assert.equal(posts(calls).length, 0); host.unmount();
});

test("stale approval revisions explain why review cannot approve", async () => {
  const { host } = fixture({ readiness: { current_ids: { asset_version_id: "old-asset", research_version_id: "research", qa_report_id: "qa" } } }); await host.settle();
  assert.match(text(guide(host)), /matching saved revisions are required/);
  change(host, "Review note", "Reviewed"); change(host, "I reviewed the exact content and source evidence.", true);
  assert.equal(button(host, "Approve this content").props.disabled, true); host.unmount();
});

for (const changed of ["tenant", "role", "unmount"]) {
  test(`captured guided generation is invalid after ${changed}`, async () => {
    const { host, props, calls } = fixture({ state: "SOURCE_CAPTURED" }); await host.settle();
    const old = primary(host).props.onClick;
    if (changed === "unmount") host.unmount();
    else host.render({ ...props, ...(changed === "tenant" ? { session: { tenant: "new-tenant", token: "new-test-token" } } : { roles: ["APPROVER"] }) });
    old(); await host.settle(); assert.equal(posts(calls).length, 0); host.unmount();
  });
}

const writer = overrides => ({ id: "writer", workflow_run_id: "run", skill_identifier: "content.carousel", status: "SUCCEEDED", asset_version_id: "asset", execution_mode: "DETERMINISTIC", is_mock: false, ...overrides });

for (const mode of [{ execution_mode: "MOCK", is_mock: false }, { execution_mode: "MOCK", is_mock: true }, { execution_mode: "DETERMINISTIC", is_mock: true }]) {
  test(`current mock writer output is identified as a template rehearsal: ${JSON.stringify(mode)}`, async () => {
    const { host, calls } = fixture({ artifacts: { skill_runs: [writer(mode)] } }); await host.settle();
    assert.match(text(guide(host)), /Template rehearsal.*mock writer/);
    assert.doesNotMatch(text(guide(host)), /Deterministic template/);
    assert.equal(posts(calls).length, 0); host.unmount();
  });
}

test("current deterministic writer labels the template honestly without changing approval", async () => {
  const { host, calls } = fixture({ artifacts: { skill_runs: [writer({})] } }); await host.settle();
  assert.match(text(guide(host)), /Deterministic template.*saved source evidence.*No live AI writer was used/);
  assert.doesNotMatch(text(guide(host)), /mock writer/);
  assert.equal(posts(calls).length, 0);
  change(host, "Review note", "Reviewed every slide and source evidence.");
  change(host, "I reviewed the exact content and source evidence.", true);
  assert.equal(button(host, "Approve this content").props.disabled, false); host.unmount();
});

test("historical mock and deterministic attempts do not label the current real writer as a template", async () => {
  const { host, calls } = fixture({ artifacts: { skill_runs: [writer({ id: "old-mock", asset_version_id: "old-asset", execution_mode: "MOCK", is_mock: true }), writer({ id: "old-template", asset_version_id: "old-asset" }), writer({ id: "current-real", execution_mode: "MODEL" })] } }); await host.settle();
  assert.doesNotMatch(text(guide(host)), /Template rehearsal|mock writer|Deterministic template|No live AI writer/);
  assert.equal(posts(calls).length, 0); host.unmount();
});

for (const unrelated of [{ asset_version_id: "old-asset" }, { workflow_run_id: "other-run" }, { skill_identifier: "research.extract" }, { status: "FAILED" }, { status: "RUNNING" }]) {
  test(`unrelated or unfinished attempt cannot supply the current writer label: ${JSON.stringify(unrelated)}`, async () => {
    const { host } = fixture({ artifacts: { skill_runs: [writer({ execution_mode: "MOCK", is_mock: true, ...unrelated })] } }); await host.settle();
    assert.doesNotMatch(text(guide(host)), /Template rehearsal|mock writer|Deterministic template|No live AI writer/); host.unmount();
  });
}
