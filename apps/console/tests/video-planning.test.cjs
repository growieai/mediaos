const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, field, change, submit, deferred } = require("./component-harness.cjs");
const VideoPlanning = load("VideoPlanning.tsx");
const MediaPanel = load("MediaPanel.tsx", { "./MediaSetup": { default: () => null }, "./VideoPlanning": { default: VideoPlanning }, "./GeneratedVisuals": { default: () => null } });
const button = (host, label) => elements(host.tree).find(node => node.type === "button" && text(node) === label);
const workflow = { id: "workflow", state: "APPROVED", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa" };
const brief = { audience: "Small business owners", objective: "Understand one useful source-backed next step", angle: "", language: "es", disclosure: "Soy una creadora de IA.", target_duration_seconds: 30, uncertainty: [], opportunity_context: null };
const blocks = [
  { id: "hook", role: "HOOK", kind: "CREATIVE", text: "¿Qué necesitas comprobar?", fact_ids: [] },
  { id: "fact", role: "BODY", kind: "FACT", text: "Texto exacto de la fuente.", fact_ids: ["fact-a"] },
  { id: "takeaway", role: "TAKEAWAY", kind: "CREATIVE", text: "Revisa la información con calma.", fact_ids: [] },
  { id: "cta", role: "CTA", kind: "CREATIVE", text: "Consulta la fuente original.", fact_ids: [] },
  { id: "disclosure", role: "DISCLOSURE", kind: "CREATIVE", text: brief.disclosure, fact_ids: [] },
];
const saved = (status = "AWAITING_APPROVAL", overrides = {}) => ({
  id: "plan", version: 1, status, plan_hash: "a".repeat(64), current: true, asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", approvals: [], steps: [],
  payload: { schema_version: 1, brief, script: { schema_version: 2, language: "es", disclosure: brief.disclosure, text: blocks.map(block => block.text).join("\n"), blocks, shots: blocks.map(block => ({ block_id: block.id, kind: block.kind === "FACT" ? "FACT_CARD" : "PRESENTER", purpose: "Explain this exact block", overlay_text: block.kind === "FACT" ? block.text : null })) }, validation: { status: "PASS", findings: [], estimated_duration_seconds: 26.3, creative_review_required: ["hook", "takeaway", "cta"], notice: "Independent rule checks; human creative review required." } }, ...overrides,
});
const estimated = { schema_version: 1, characters: 180, estimated_duration_seconds: 26.3, measured_duration_seconds: null, speech_usd: "0.036", presenter_usd: "2.7", total_usd: "2.736", profile_id: "profile", policy_id: "policy", eligible: true, blockers: [], notice: "Nominal upper-bound rate-card estimate." };
const allowance = { schema_version: 1, status: "UNENROLLED", plan: null, max_duration_seconds: 60, max_narration_characters: null, remaining: null, reservation_status: null, can_plan: true, can_use_paid_model: true, can_generate: true, platform_managed: false, blockers: [] };

async function environment(work, options = {}) {
  let plans = options.plans ?? [saved()]; let estimate = options.estimate ?? estimated;
  let generation = options.generation ?? { mode: "mock", notice: "No paid text model was called.", configured: false, policy_id: null, policy_limit_usd: null };
  let currentAllowance = options.allowance ?? allowance;
  const calls = [], prepared = []; let intercept;
  const collection = () => ({ schema_version: 1, defaults: options.defaults ?? { ...brief, target_duration_seconds: Math.min(30, currentAllowance.max_duration_seconds) }, facts: [{ id: "fact-a", statement: blocks[1].text, fact_type: "GENERAL", grant: null }], plans, generation, allowance: currentAllowance });
  const json = async (path, method = "GET", body, signal) => {
    calls.push({ path, method, body, signal });
    if (intercept) { const response = intercept(path, method, body); if (response !== undefined) return response; }
    if (path.includes("/estimates/")) return structuredClone(estimate);
    if (method === "POST" && path.endsWith("/review")) { plans = plans.map(plan => plan.id === path.split("/")[1] ? { ...plan, status: body.decision === "APPROVE" ? "APPROVED" : "REJECTED" } : plan); return structuredClone(plans[0]); }
    if (method === "POST" && path.endsWith("/media-runs")) return { id: "media-from-plan" };
    if (method === "POST") { const plan = saved(); plans = [plan]; return structuredClone(plan); }
    return structuredClone(collection());
  };
  const props = { run: workflow, operator: true, approver: true, json, profileId: "profile", configurationKey: "profile:visual:policy", onPrepared: async id => { prepared.push(id); }, ...options.props };
  const host = mount(VideoPlanning, props); await host.settle();
  async function refresh(nextPlans = plans, nextEstimate = estimate, nextGeneration = generation, nextAllowance = currentAllowance) { plans = nextPlans; estimate = nextEstimate; generation = nextGeneration; currentAllowance = nextAllowance; button(host, "Refresh video plans").props.onClick(); await host.settle(); }
  try { await work({ host, calls, prepared, props, refresh, intercept: value => { intercept = value; } }); }
  finally { host.unmount(); }
}
function review(host) {
  for (const block of blocks.filter(block => block.kind === "CREATIVE" && block.role !== "DISCLOSURE")) change(host, `I checked that this creative line adds no factual claim: “${block.text}”`, true);
  for (const label of ["I checked the facts", "The opening, takeaway", "Each planned shot", "The exact narration"]) change(host, label, true);
  change(host, "Script review note", "Verified the exact claims, creative wording, pacing and disclosure.");
}
function click(host, label) { const node = button(host, label); assert.ok(node, label); assert.ok(!node.props.disabled, `${label} must be enabled`); node.props.onClick(); host.render(); }

test("brief draft, independent validation, exact script approval and media preparation make no paid calls", async () => environment(async ({ host, calls, prepared }) => {
  assert.equal(field(host, "Target length in seconds").props.value, "30");
  assert.match(text(host.tree), /Template drafting · no live AI writing call/);
  submit(host, 0); await host.settle();
  const creation = calls.find(call => call.method === "POST");
  assert.equal(creation.path, "workflow-runs/workflow/video-plans");
  assert.equal(creation.body.audience, brief.audience); assert.equal(creation.body.target_duration_seconds, 30);
  assert.equal(creation.body.allow_model_spend, false); assert.equal(creation.body.model_policy_id, null); assert.equal(creation.body.model_policy_limit_usd, undefined); assert.ok(!text(host.tree).includes("Use AI to draft this exact video story"));
  assert.ok(creation.body.idempotency_key); assert.equal(creation.body.angle, "");
  assert.match(text(host.tree), /Independent validation: PASS/);
  assert.equal(button(host, "Approve exact script and shots").props.disabled, true);
  assert.equal(button(host, "Prepare approved video (no paid calls)").props.disabled, true);
  review(host); click(host, "Approve exact script and shots"); await host.settle();
  const approval = calls.find(call => call.path.endsWith("/review"));
  assert.deepEqual(approval.body.checks, { evidence: true, story: true, shot_plan: true, disclosure: true, creative_is_non_factual: true });
  assert.equal(approval.body.plan_hash, "a".repeat(64));
  assert.match(text(host.tree), /180 characters · estimated 26.3s/); assert.doesNotMatch(text(host.tree), /US\$|2\.736|speech_usd|presenter_usd/);
  click(host, "Prepare approved video (no paid calls)"); await host.settle();
  const preparation = calls.find(call => call.path.endsWith("/media-runs"));
  assert.equal(preparation.path, "video-plans/plan/media-runs");
  assert.equal(preparation.body.plan_hash, "a".repeat(64)); assert.equal(preparation.body.profile_id, "profile");
  assert.deepEqual(prepared, ["media-from-plan"]);
  assert.ok(calls.every(call => !/\/(?:audition|execute)$/.test(call.path)));
}, { plans: [] }));

test("every non-disclosure creative line needs its own attestation", async () => environment(async ({ host }) => {
  review(host);
  change(host, `I checked that this creative line adds no factual claim: “${blocks[0].text}”`, false);
  assert.equal(button(host, "Approve exact script and shots").props.disabled, true);
  const attestations = elements(host.tree).filter(node => node.type === "label" && text(node).startsWith("I checked that this creative line"));
  assert.equal(attestations.length, 3); assert.ok(attestations.every(node => !text(node).includes(brief.disclosure)));
}));

for (const status of ["BLOCKED", "REVISION_REQUIRED"]) {
  test(`${status} validation cannot be approved or prepared`, async () => {
    const plan = saved(status); plan.payload = { ...plan.payload, validation: { ...plan.payload.validation, status, findings: [{ code: "DURATION", message: "Shorten the story before approval.", field: "script" }] } };
    await environment(async ({ host, calls }) => {
      assert.match(text(host.tree), /Shorten the story before approval/);
      assert.equal(button(host, "Approve exact script and shots").props.disabled, true);
      assert.equal(button(host, "Prepare approved video (no paid calls)").props.disabled, true);
      assert.ok(calls.every(call => call.method === "GET"));
    }, { plans: [plan] });
  });
}

test("operator can inspect a plan but cannot approve its script", async () => environment(async ({ host }) => {
  assert.ok(!button(host, "Approve exact script and shots"));
  assert.match(text(host.tree), /An authorized reviewer must approve/);
  assert.equal(button(host, "Prepare approved video (no paid calls)").props.disabled, true);
}, { props: { approver: false } }));

test("reviewer can approve exact script but cannot draft or prepare media", async () => environment(async ({ host }) => {
  assert.ok(!button(host, "Draft video plan")); assert.ok(!button(host, "Prepare approved video (no paid calls)"));
  review(host); assert.equal(button(host, "Approve exact script and shots").props.disabled, false);
}, { props: { operator: false } }));

test("a changed exact plan hash clears checks and invalidates a captured approval", async () => environment(async ({ host, calls, refresh }) => {
  review(host); const stale = button(host, "Approve exact script and shots").props.onClick;
  await refresh([saved("AWAITING_APPROVAL", { plan_hash: "b".repeat(64) })]);
  assert.equal(field(host, "I checked the facts").props.checked, false);
  assert.equal(field(host, "Script review note").props.value, "");
  stale(); await host.settle(); assert.ok(calls.every(call => call.method === "GET"));
}));

for (const changed of ["workflow", "authentication", "permission"]) {
  test(`captured script approval cannot cross a ${changed} change`, async () => environment(async ({ host, calls, props }) => {
    review(host); const stale = button(host, "Approve exact script and shots").props.onClick;
    host.render({ ...props, ...(changed === "workflow" ? { run: { ...workflow, id: "other-workflow" } } : changed === "permission" ? { approver: false } : { json: async (...args) => props.json(...args) }) });
    await host.settle(); stale(); await host.settle();
    assert.ok(calls.every(call => call.method === "GET"));
  }));
}

for (const mismatch of [{ current: false }, { asset_version_id: "stale-asset" }, { research_version_id: "stale-research" }, { qa_report_id: "stale-qa" }]) {
  test(`historical plan cannot prepare with ${JSON.stringify(mismatch)}`, async () => environment(async ({ host }) => {
    assert.equal(button(host, "Prepare approved video (no paid calls)").props.disabled, true);
    assert.match(text(host.tree), /Historical or unapproved parent revisions/);
  }, { plans: [saved("APPROVED", mismatch)] }));
}

test("budget/live blockers are disclosed but do not block saving an approved request", async () => environment(async ({ host, calls }) => {
  assert.match(text(host.tree), /Spending policy is disabled/); assert.match(text(host.tree), /Paid execution is disabled/);
  click(host, "Prepare approved video (no paid calls)"); await host.settle();
  assert.deepEqual(calls.filter(call => call.method === "POST").map(call => call.path), ["video-plans/plan/media-runs"]);
}, { plans: [saved("APPROVED")], estimate: { ...estimated, eligible: false, execution_enabled: false, blockers: ["Spending policy is disabled", "Paid execution is disabled"] } }));

test("current voice profile is required for preparation, without losing script approval", async () => environment(async ({ host, props, calls }) => {
  const stale = button(host, "Prepare approved video (no paid calls)").props.onClick;
  host.render({ ...props, profileId: "", configurationKey: "new-visual:no-profile" }); await host.settle();
  assert.equal(button(host, "Prepare approved video (no paid calls)").props.disabled, true);
  stale(); await host.settle(); assert.ok(calls.every(call => call.method === "GET"));
  assert.match(text(host.tree), /Version 1 · APPROVED/);
}, { plans: [saved("APPROVED")] }));

test("same preparation is single-flight and preserves its idempotency key for recovery", async () => environment(async ({ host, calls, intercept }) => {
  const delayed = deferred(); intercept((path, method) => method === "POST" && path.endsWith("/media-runs") ? delayed.promise : undefined);
  const handler = button(host, "Prepare approved video (no paid calls)").props.onClick; handler(); handler();
  assert.equal(calls.filter(call => call.method === "POST").length, 1);
  delayed.reject(new Error("Network interrupted; refresh saved state.")); await host.settle();
  intercept(null); click(host, "Prepare approved video (no paid calls)"); await host.settle();
  const writes = calls.filter(call => call.method === "POST"); assert.equal(writes.length, 2);
  assert.equal(writes[0].body.idempotency_key, writes[1].body.idempotency_key);
}, { plans: [saved("APPROVED")] }));

test("late preparation does not open media in a changed workflow", async () => environment(async ({ host, props, prepared, intercept }) => {
  const delayed = deferred(); intercept((path, method) => method === "POST" && path.endsWith("/media-runs") ? delayed.promise : undefined);
  click(host, "Prepare approved video (no paid calls)");
  host.render({ ...props, run: { ...workflow, id: "another-workflow" } }); await host.settle();
  delayed.resolve({ id: "old-media" }); await host.settle(); assert.deepEqual(prepared, []);
}, { plans: [saved("APPROVED")] }));

test("late preparation does not select media after a voice-profile change", async () => environment(async ({ host, props, prepared, intercept }) => {
  const delayed = deferred(); intercept((path, method) => method === "POST" && path.endsWith("/media-runs") ? delayed.promise : undefined);
  click(host, "Prepare approved video (no paid calls)");
  host.render({ ...props, profileId: "new-profile", configurationKey: "new-profile:visual:policy" }); await host.settle();
  delayed.resolve({ id: "old-profile-media" }); await host.settle(); assert.deepEqual(prepared, []);
}, { plans: [saved("APPROVED")] }));

test("malformed saved plan fails closed before any review controls", async () => environment(async ({ host, calls }) => {
  assert.match(text(host.tree), /could not be validated/); assert.ok(!button(host, "Approve exact script and shots"));
  assert.ok(calls.every(call => call.method === "GET"));
}, { plans: [saved("AWAITING_APPROVAL", { plan_hash: "wrong" })] }));

test("narration that differs from the displayed blocks cannot be reviewed", async () => {
  const plan = saved(); plan.payload = { ...plan.payload, script: { ...plan.payload.script, text: "Unexpected alternative narration" } };
  await environment(async ({ host }) => {
    assert.match(text(host.tree), /exact narration, disclosure and ordered shots do not match/);
    assert.ok(!button(host, "Approve exact script and shots"));
  }, { plans: [plan] });
});

test("refresh reloads cost eligibility even when the plan hash is unchanged", async () => environment(async ({ host, refresh }) => {
  await refresh([saved()], { ...estimated, eligible: false, blockers: ["Current budget expired"] });
  assert.match(text(host.tree), /Current budget expired/);
}));

const modelGeneration = { mode: "model-opt-in", notice: "A configured text model can draft an evidence-bound script after explicit authorization.", configured: true, policy_id: "11111111-1111-4111-8111-111111111111", policy_limit_usd: "0.20" };
test("AI drafting needs exact consent and never shows or submits provider rates", async () => environment(async ({ host, calls }) => {
  assert.doesNotMatch(text(host.tree), /US\$|spending cap|provider charge|0\.20|2\.736/);
  assert.equal(button(host, "Draft video plan").props.disabled, true);
  submit(host, 0); await host.settle(); assert.ok(calls.every(call => call.method === "GET"));
  change(host, "Use AI to draft this exact video story", true); submit(host, 0); await host.settle();
  assert.equal(calls.filter(call => call.method === "POST").length, 1);
  assert.equal(calls.find(call => call.method === "POST").body.allow_model_spend, true);
  assert.equal(calls.find(call => call.method === "POST").body.model_policy_id, modelGeneration.policy_id);
  assert.equal(calls.find(call => call.method === "POST").body.model_policy_limit_usd, undefined);
  assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
  assert.equal(button(host, "Draft video plan").props.disabled, true);
}, { generation: modelGeneration }));

test("changed brief or reviewed generation policy invalidates captured AI consent", async () => environment(async ({ host, calls, refresh }) => {
  change(host, "Use AI to draft this exact video story", true);
  const stale = elements(host.tree).find(node => node.type === "form").props.onSubmit;
  change(host, "Story angle", "A fresh question");
  assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
  change(host, "Story angle", "");
  assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
  stale({ preventDefault() {} }); await host.settle(); assert.ok(calls.every(call => call.method === "GET"));
  change(host, "Use AI to draft this exact video story", true);
  await refresh(undefined, undefined, { ...modelGeneration, policy_id: "33333333-3333-4333-8333-333333333333" });
  assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
  assert.equal(button(host, "Draft video plan").props.disabled, true);
}, { generation: modelGeneration }));

for (const generation of [{ ...modelGeneration, configured: false }, { ...modelGeneration, configured: false, policy_id: null }, { ...modelGeneration, policy_id: null }]) {
  test(`unavailable model configuration cannot be authorized: ${JSON.stringify(generation)}`, async () => environment(async ({ host, calls }) => {
    assert.equal(field(host, "Use AI to draft this exact video story").props.disabled, true);
    assert.equal(button(host, "Draft video plan").props.disabled, true);
    submit(host, 0); await host.settle(); assert.ok(calls.every(call => call.method === "GET"));
  }, { generation }));
}

test("a same-cap policy replacement revokes consent and pins fresh consent to its exact ID", async () => environment(async ({ host, calls, refresh }) => {
  change(host, "Use AI to draft this exact video story", true);
  const stale = elements(host.tree).find(node => node.type === "form").props.onSubmit;
  const replaced = { ...modelGeneration, policy_id: "22222222-2222-4222-8222-222222222222" };
  await refresh(undefined, undefined, replaced);
  assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
  stale({ preventDefault() {} }); await host.settle(); assert.ok(calls.every(call => call.method === "GET"));
  change(host, "Use AI to draft this exact video story", true); submit(host, 0); await host.settle();
  assert.equal(calls.find(call => call.method === "POST").body.model_policy_id, replaced.policy_id);
  assert.equal(calls.find(call => call.method === "POST").body.model_policy_limit_usd, undefined);
}, { generation: modelGeneration }));

test("a failed model draft needs new consent and reuses its request key", async () => environment(async ({ host, calls, intercept }) => {
  intercept((path, method) => method === "POST" && path.endsWith("/video-plans") ? Promise.reject(new Error("Provider outcome must be recovered")) : undefined);
  change(host, "Use AI to draft this exact video story", true); submit(host, 0); await host.settle();
  assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
  submit(host, 0); await host.settle(); assert.equal(calls.filter(call => call.method === "POST").length, 1);
  intercept(null); change(host, "Use AI to draft this exact video story", true); submit(host, 0); await host.settle();
  const writes = calls.filter(call => call.method === "POST"); assert.equal(writes.length, 2);
  assert.equal(writes[0].body.idempotency_key, writes[1].body.idempotency_key);
}, { generation: modelGeneration }));

test("a fresh draft attempt changes the recovery key only after explicit user action", async () => environment(async ({ host, calls }) => {
  change(host, "Use AI to draft this exact video story", true); submit(host, 0); await host.settle();
  change(host, "Use AI to draft this exact video story", true); click(host, "Start a fresh draft attempt");
  assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
  assert.equal(calls.filter(call => call.method === "POST").length, 1);
  change(host, "Use AI to draft this exact video story", true); submit(host, 0); await host.settle();
  const writes = calls.filter(call => call.method === "POST"); assert.equal(writes.length, 2);
  assert.notEqual(writes[0].body.idempotency_key, writes[1].body.idempotency_key);
}, { generation: modelGeneration }));

for (const status of ["CREATED", "FAILED"]) {
  test(`an incomplete ${status} plan remains inspectable without review or media actions`, async () => environment(async ({ host, calls }) => {
    assert.match(text(host.tree), /no complete, validated script/);
    assert.match(text(host.tree), /Script generation attempt: UNKNOWN_OUTCOME/);
    assert.ok(!button(host, "Approve exact script and shots")); assert.ok(!button(host, "Prepare approved video (no paid calls)"));
    assert.ok(calls.every(call => call.method === "GET" && !call.path.includes("/estimates/")));
  }, { plans: [saved(status, { payload: null, plan_hash: null, model_attempt: { status: "UNKNOWN_OUTCOME", error_category: "TIMEOUT", expected_max_cost: "0.20" } })] }));
}

test("reviewable state with missing script fails closed", async () => environment(async ({ host }) => {
  assert.match(text(host.tree), /could not be validated/); assert.ok(!button(host, "Approve exact script and shots"));
}, { plans: [saved("APPROVED", { payload: null, plan_hash: null })] }));

test("refresh and draft notify the parent to invalidate superseded media", async () => {
  const notices = [];
  await environment(async ({ host }) => {
    assert.deepEqual(notices, [false]);
    submit(host, 0); await host.settle();
    assert.deepEqual(notices, [false, true]);
  }, { plans: [], props: { onPlansChanged: async hasPlans => { notices.push(hasPlans); } } });
});

test("approved planning integrates with saved media without starting paid execution", async () => {
  const original = global.fetch; const calls = []; let media = null;
  const plan = saved("APPROVED");
  global.fetch = async (url, options) => {
    calls.push({ url, options }); let payload;
    if (url === "/api/internal/video-plans/plan/media-runs" && options.method === "POST") {
      assert.equal(JSON.parse(options.body).plan_hash, plan.plan_hash);
      media = { id: "new-media", sequence: 1, status: "CREATED", video_plan_id: plan.id, plan_current: true, profile_id: "profile", visual_config_version_id: "visual", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", script_hash: "script", script: plan.payload.script, manifest_hash: null, jobs: [], approvals: [], preflight: { schema_version: 1, action: "AUDITION", allowed: false, auto_resume: false, blockers: [{ code: "MEDIA_SETUP_REQUIRED", message: "Paid execution is disabled" }], allowance } }; payload = media;
    } else if (url.endsWith("/renders")) payload = { configurations: [{ id: "visual", version: 1 }] };
    else if (url.endsWith("/video-plans")) payload = { schema_version: 1, defaults: brief, facts: [], plans: [plan], allowance, generation: { mode: "mock", notice: "No live writing model.", configured: false, policy_id: null, policy_limit_usd: null } };
    else if (url.includes("/estimates/") || url.endsWith("/estimate")) payload = { ...estimated, eligible: false, blockers: ["Paid execution is disabled"] };
    else if (url.endsWith("/media-runs")) payload = { profiles: [{ id: "profile", version: 1, visual_config_version_id: "visual", reviewed: true }], spend_policies: [], dependencies: { live_enabled: false }, allowance, runs: media ? [media] : [] };
    else throw new Error(`Unexpected flow request ${url}`);
    return new Response(JSON.stringify(payload), { headers: { "Content-Type": "application/json" } });
  };
  let parent, child;
  try {
    parent = mount(MediaPanel, { tenant: "tenant", token: "", run: { ...workflow, influencer_id: "influencer" }, operator: true, approver: true, admin: false, choices: [] }); await parent.settle();
    const component = elements(parent.tree).find(node => node.type === VideoPlanning); assert.ok(component);
    child = mount(VideoPlanning, component.props); await child.settle();
    click(child, "Prepare approved video (no paid calls)"); await child.settle(); await parent.settle();
    assert.match(text(parent.tree), /CREATED/); assert.match(text(parent.tree), /new-media/);
    assert.match(text(parent.tree), /estimated 26.3s/);
    assert.match(text(parent.tree), /This workflow now uses approved video plans/);
    assert.ok(!button(parent, "Generate voice preview"));
    assert.deepEqual(calls.filter(call => call.options.method === "POST").map(call => call.url), ["/api/internal/video-plans/plan/media-runs"]);
  } finally { child?.unmount(); parent?.unmount(); global.fetch = original; }
});

const freeAllowance = { ...allowance, status: "ENROLLED", plan: "FREE", max_duration_seconds: 15, max_narration_characters: 150, remaining: 1, platform_managed: true };

test("free video planning defaults to its server 15-second allowance with optional brief edits", async () => environment(async ({ host, calls }) => {
  assert.equal(field(host, "Target length in seconds").props.value, "15");
  assert.equal(field(host, "Target length in seconds").props.min, 5); assert.equal(field(host, "Target length in seconds").props.max, 15);
  const customize = elements(host.tree).find(node => node.type === "details" && [].concat(node.props.children).some(item => item?.type === "summary" && text(item).startsWith("Customize video direction")));
  assert.equal(customize.props.open, undefined); assert.match(text(host.tree), /15-second story for Small business owners/); assert.match(text(host.tree), /up to 150 narration characters/);
  assert.ok(calls.every(call => call.method === "GET")); submit(host, 0); await host.settle();
  const creation = calls.find(call => call.method === "POST"); assert.equal(creation.body.target_duration_seconds, 15); assert.equal(creation.body.audience, brief.audience); assert.equal(creation.body.objective, brief.objective);
  assert.equal(creation.body.allow_model_spend, false); assert.equal(creation.body.proposal, undefined);
}, { plans: [], allowance: freeAllowance }));

test("paid planning uses the server 30-second default and refuses a longer edited target", async () => environment(async ({ host, calls }) => {
  assert.equal(field(host, "Target length in seconds").props.value, "30"); assert.equal(field(host, "Target length in seconds").props.max, 30);
  change(host, "Target length in seconds", "31"); assert.equal(button(host, "Draft video plan").props.disabled, true); submit(host, 0); await host.settle();
  assert.ok(calls.every(call => call.method === "GET")); assert.match(text(host.tree), /Choose a target from 5 to 30 seconds/);
  change(host, "Target length in seconds", "5"); assert.equal(button(host, "Draft video plan").props.disabled, false);
}, { plans: [], allowance: { ...freeAllowance, plan: "PAID", max_duration_seconds: 30, max_narration_characters: 300 } }));

for (const reason of ["The video trial is exhausted.", "The subscription is inactive.", "Payment review is required."]) test(`server planning blocker prevents direct draft submission: ${reason}`, async () => environment(async ({ host, calls }) => {
  assert.match(text(host.tree), new RegExp(reason.replaceAll(".", "\\."))); assert.equal(button(host, "Draft video plan").props.disabled, true);
  submit(host, 0); await host.settle(); assert.ok(calls.every(call => call.method === "GET"));
}, { plans: [], allowance: { ...freeAllowance, can_plan: false, remaining: 9, blockers: [{ code: "ENTITLEMENT", message: reason }] } }));

test("planning follows the server boolean rather than inferring eligibility from remaining units", async () => environment(async ({ host, calls }) => {
  assert.equal(button(host, "Draft video plan").props.disabled, false); submit(host, 0); await host.settle(); assert.equal(calls.filter(call => call.method === "POST").length, 1);
}, { plans: [], allowance: { ...freeAllowance, remaining: 0, can_plan: true, can_generate: false } }));

test("a sandbox paid-model prohibition remains binding even with a configured spend policy", async () => environment(async ({ host, calls }) => {
  const consent = field(host, "Use AI to draft this exact video story"); assert.equal(consent.props.disabled, true);
  consent.props.onChange({ target: { checked: true } }); host.render(); submit(host, 0); await host.settle();
  assert.equal(button(host, "Draft video plan").props.disabled, true); assert.ok(calls.every(call => call.method === "GET")); assert.match(text(host.tree), /does not permit AI script drafting/);
}, { plans: [], generation: modelGeneration, allowance: { ...freeAllowance, can_use_paid_model: false, can_generate: false, blockers: [{ code: "SANDBOX", message: "Sandbox billing cannot authorize paid generation." }] } }));

test("an allowance change invalidates captured draft and paid-model consent", async () => environment(async ({ host, calls, refresh }) => {
  change(host, "Use AI to draft this exact video story", true); const stale = elements(host.tree).find(node => node.type === "form").props.onSubmit;
  await refresh([], estimated, modelGeneration, { ...freeAllowance, can_plan: false, can_use_paid_model: false, blockers: [{ code: "EXHAUSTED", message: "No video units remain." }] });
  stale({ preventDefault() {} }); await host.settle(); assert.ok(calls.every(call => call.method === "GET")); assert.equal(field(host, "Use AI to draft this exact video story").props.checked, false);
}, { plans: [], generation: modelGeneration, allowance: freeAllowance }));

test("an unverifiable allowance refresh clears old permissions and cannot keep stale consent", async () => environment(async ({ host, calls, refresh }) => {
  change(host, "Use AI to draft this exact video story", true); const stale = elements(host.tree).find(node => node.type === "form").props.onSubmit;
  await refresh([], estimated, modelGeneration, { ...freeAllowance, can_use_paid_model: "yes" }); stale({ preventDefault() {} }); await host.settle();
  assert.match(text(host.tree), /allowance could not be verified/); assert.equal(button(host, "Draft video plan").props.disabled, true); assert.ok(calls.every(call => call.method === "GET"));
}, { plans: [], generation: modelGeneration, allowance: freeAllowance }));

test("source text that cannot fit the allowance stays exact and blocked rather than truncated", async () => {
  const plan = saved("BLOCKED"); plan.payload.brief = { ...brief, target_duration_seconds: 15 };
  plan.payload.validation = { ...plan.payload.validation, status: "BLOCKED", findings: [{ code: "ALLOWANCE_CHARACTERS", message: "Complete source evidence and disclosure cannot fit the 150-character allowance." }] };
  await environment(async ({ host, calls }) => {
    const exactScript = elements(host.tree).find(node => node.props["aria-label"] === "Exact spoken script"); assert.ok(exactScript); assert.match(text(exactScript), /Texto exacto de la fuente\./);
    assert.match(text(host.tree), /cannot fit the 150-character allowance/); assert.equal(button(host, "Approve exact script and shots").props.disabled, true); assert.equal(button(host, "Prepare approved video (no paid calls)").props.disabled, true);
    assert.ok(calls.every(call => call.method === "GET"));
  }, { plans: [plan], allowance: freeAllowance });
});

test("generation allowance blockers do not prevent inspecting or preparing an already approved exact plan", async () => environment(async ({ host, calls, prepared }) => {
  assert.match(text(host.tree), /Paid execution remains disabled/); assert.equal(button(host, "Prepare approved video (no paid calls)").props.disabled, false);
  click(host, "Prepare approved video (no paid calls)"); await host.settle(); assert.deepEqual(prepared, ["media-from-plan"]);
  assert.ok(calls.every(call => !/\/(audition|execute)$/.test(call.path)));
}, { plans: [saved("APPROVED")], allowance: { ...allowance, can_generate: false, blockers: [{ code: "EXECUTION", message: "Paid execution remains disabled." }] } }));

for (const invalid of [undefined, { ...freeAllowance, max_duration_seconds: 61 }, { ...freeAllowance, can_plan: undefined }]) test(`invalid video allowance fails closed: ${JSON.stringify(invalid)}`, async () => environment(async ({ host, calls, intercept }) => {
  intercept((path, method) => method === "GET" && path.endsWith("/video-plans") ? { schema_version: 1, defaults: brief, facts: [], plans: [], generation: { mode: "mock", notice: "No model", configured: false, policy_id: null, policy_limit_usd: null }, allowance: invalid } : undefined);
  click(host, "Refresh video plans"); await host.settle(); submit(host, 0); await host.settle();
  assert.match(text(host.tree), /allowance could not be verified/); assert.equal(button(host, "Draft video plan").props.disabled, true); assert.ok(calls.every(call => call.method === "GET"));
}, { plans: [] }));
