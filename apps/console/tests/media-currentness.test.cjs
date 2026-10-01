const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, field, change } = require("./component-harness.cjs");
const MediaPanel = load("MediaPanel.tsx", { "./MediaSetup": { default: () => null }, "./VideoPlanning": { default: () => null }, "./GeneratedVisuals": { default: () => null } });
const button = (host, label) => elements(host.tree).find(node => node.type === "button" && text(node) === label);
const profile = (id, version, visual = "visual") => ({ id, version, visual_config_version_id: visual, payload: { voice_id: "voice", presenter_provider: "heygen" } });
const policy = { id: "policy", version: 1, enabled: true, per_run_usd: "2", per_day_usd: "5", expires_at: new Date(Date.now() + 3600000).toISOString() };
async function environment(work, status = "AVATAR_PENDING", policies = [policy]) {
  const original = global.fetch; const calls = [];
  let configurations = [{ id: "visual", version: 1 }];
  let data = {
    profiles: [profile("profile", 1)], spend_policies: policies,
    dependencies: { live_enabled: true, elevenlabs_configured: true, heygen_configured: true, ffmpeg_available: true, ffprobe_available: true },
    runs: [{ preflight: { schema_version: 1, action: status === "CREATED" ? "AUDITION" : ["AVATAR_PENDING", "AVATAR_READY"].includes(status) ? "RESUME_FREE" : "CONTINUE_PAID", allowed: true, auto_resume: false, blockers: [] }, id: "media", sequence: 1, status, video_plan_id: null, plan_current: true, profile_id: "profile", visual_config_version_id: "visual", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", script: { text: "Approved script", disclosure: "AI disclosure" }, manifest_hash: status === "APPROVED" || status === "AWAITING_APPROVAL" ? "manifest" : null, qa_result: { status: "PASS", findings: [] }, approvals: [], jobs: [{ stage: "SPEECH", status: "SUCCEEDED", result: { audio_sha256: "a".repeat(64) } }] }],
  };
  global.fetch = async (url, options) => {
    calls.push({ url, options });
    if (url.endsWith("/estimate")) return new Response(JSON.stringify({ schema_version: 1, characters: 120, estimated_duration_seconds: 25, measured_duration_seconds: 26, speech_usd: "0.024", presenter_usd: "2.6", total_usd: "2.624", profile_id: "profile", policy_id: data.spend_policies[0]?.id ?? null, eligible: !!data.spend_policies[0]?.enabled, blockers: [], notice: "Server rate-card estimate." }), { headers: { "Content-Type": "application/json" } });
    const payload = url.endsWith("/renders") ? { configurations } : data;
    return new Response(JSON.stringify(payload), { headers: { "Content-Type": "application/json" } });
  };
  const host = mount(MediaPanel, { tenant: "tenant", token: "", run: { id: "workflow", influencer_id: "influencer", state: "APPROVED", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa" }, operator: true, approver: true, admin: false, choices: [{ path: "caption", text: "Approved script", kind: "CREATIVE" }] });
  await host.settle();
  async function refresh(update = {}, visual) { data = { ...data, ...update }; if (visual) configurations = visual; button(host, "Refresh videos and dependencies").props.onClick(); await host.settle(); }
  try { await work({ host, calls, data, refresh }); }
  finally { host.unmount(); global.fetch = original; }
}

for (const status of ["AVATAR_PENDING", "AVATAR_READY"]) {
  for (const [kind, policies] of [["expired", [{ ...policy, expires_at: "2020-01-01T00:00:00Z" }]], ["disabled", [{ ...policy, enabled: false }]], ["missing", []]]) {
    test(`${status} can resume already-paid processing with ${kind} budget`, async () => environment(async ({ host, calls }) => {
      const resume = button(host, "Resume video processing"); assert.ok(resume); assert.ok(!resume.props.disabled);
      assert.ok(!text(host.tree).includes("I authorize this exact saved video"));
      resume.props.onClick(); await host.settle();
      assert.deepEqual(calls.filter(call => call.options.method === "POST").map(call => call.url), ["/api/internal/media-runs/media/resume-free"]);
    }, status, policies));
  }
}

test("automatic progress uses only the free endpoint and stops after capability revocation", async () => {
  const timers = new Map(); const originalSet = global.setTimeout; const originalClear = global.clearTimeout;
  let counter = 0;
  global.setTimeout = (callback, delay) => { const id = ++counter; timers.set(id, { callback, delay }); return id; };
  global.clearTimeout = id => timers.delete(id);
  try { await environment(async ({ host, calls, data, refresh }) => {
    await refresh({ runs: data.runs.map(row => ({ ...row, next_poll_at: new Date(Date.now() + 60000).toISOString(), preflight: { ...row.preflight, auto_resume: true } })) });
    assert.equal(timers.size, 1);
    const scheduled = [...timers.values()][0]; assert.ok(scheduled.delay >= 59000);
    timers.clear(); scheduled.callback(); await host.settle();
    assert.deepEqual(calls.filter(call => call.options.method === "POST").map(call => call.url), ["/api/internal/media-runs/media/resume-free"]);
    const stale = [...timers.values()][0]?.callback;
    await refresh({ runs: data.runs.map(row => ({ ...row, preflight: { ...row.preflight, allowed: false, auto_resume: false, blockers: [{ code: "STALE_MEDIA", message: "Review the new source." }] } })) });
    stale?.(); await host.settle();
    assert.equal(calls.filter(call => call.options.method === "POST").length, 1);
  }); } finally { global.setTimeout = originalSet; global.clearTimeout = originalClear; }
});

test("missing server capability fails closed for paid execution", async () => environment(async ({ host, data, refresh, calls }) => {
  await refresh({ runs: data.runs.map(row => ({ ...row, preflight: undefined })) });
  assert.ok(!button(host, "Generate voice preview"));
  assert.match(text(host.tree), /next permitted action could not be verified/);
  assert.ok(calls.every(call => call.options.method === "GET"));
}, "CREATED"));

test("a confirmed duration failure exposes only local recovery", async () => environment(async ({ host, data, refresh, calls }) => {
  await refresh({ runs: data.runs.map(row => ({ ...row, preflight: { ...row.preflight, action: "RECORD_FAILURE", allowed: true } })) });
  assert.ok(!button(host, "Continue to paid video"));
  button(host, "Record confirmed failure (no paid calls)").props.onClick(); await host.settle();
  assert.deepEqual(calls.filter(call => call.options.method === "POST").map(call => call.url), ["/api/internal/media-runs/media/check-layout"]);
}, "SPEECH_READY"));

for (const status of ["CREATED", "SPEECH_READY", "IMAGE_READY", "ASSETS_READY"]) {
  test(`${status} still requires an enabled budget before paid progress`, async () => environment(async ({ host, calls }) => {
    assert.ok(!button(host, "Generate voice preview")); assert.ok(!button(host, "Continue to paid video"));
    assert.ok(!button(host, "Resume paid video")); assert.ok(!button(host, "Resume video processing"));
    assert.ok(calls.every(call => call.options.method === "GET"));
  }, status, [{ ...policy, enabled: false }]));
}

test("free completion follows the server capability when new paid generation is disabled", async () => environment(async ({ host, data, refresh }) => {
  await refresh({ dependencies: { ...data.dependencies, live_enabled: false } });
  assert.ok(button(host, "Resume video processing"));
  await refresh({ runs: data.runs.map(row => ({ ...row, preflight: { ...row.preflight, allowed: false, blockers: [{ code: "MEDIA_SETUP_REQUIRED", message: "Status access unavailable." }] } })) });
  assert.ok(!button(host, "Resume video processing"));
}));

test("a new voice profile replaces stale selection, clears excerpts and invalidates old execution", async () => environment(async ({ host, calls, refresh }) => {
  change(host, "caption · Approved script", true);
  const oldResume = button(host, "Resume video processing").props.onClick;
  await refresh({ profiles: [profile("profile", 1), profile("new-profile", 2)] });
  assert.equal(field(host, "Voice / presenter profile").props.value, "new-profile");
  assert.equal(field(host, "caption · Approved script").props.checked, false);
  assert.equal(elements(host.tree).find(node => node.type === "option" && node.props.value === "profile").props.disabled, true);
  assert.ok(text(host.tree).includes("voice profile or character reference has changed"));
  assert.ok(!button(host, "Resume video processing")); assert.ok(!button(host, "Load exact voice preview"));
  oldResume(); await host.settle(); assert.ok(calls.every(call => call.options.method === "GET"));
}));

test("a new character reference requires a matching new profile and fresh request", async () => environment(async ({ host, refresh }) => {
  change(host, "caption · Approved script", true);
  await refresh({}, [{ id: "visual", version: 1 }, { id: "new-visual", version: 2 }]);
  assert.equal(field(host, "Voice / presenter profile").props.value, "");
  assert.equal(button(host, "Save / recover video request (no paid calls)").props.disabled, true);
  assert.ok(!button(host, "Resume video processing"));
  await refresh({ profiles: [profile("profile", 1), profile("new-profile", 2, "new-visual")] });
  assert.equal(field(host, "Voice / presenter profile").props.value, "new-profile");
  assert.equal(field(host, "caption · Approved script").props.checked, false);
  assert.ok(!button(host, "Resume video processing"));
}));

for (const status of ["AWAITING_APPROVAL", "APPROVED"]) {
  test(`${status} cannot review or download after the profile changes`, async () => environment(async ({ host, refresh }) => {
    await refresh({ profiles: [profile("new-profile", 2)] });
    assert.ok(!button(host, "Approve exact video"));
    assert.equal(button(host, "Load exact video preview").props.disabled, true);
    assert.equal(button(host, "Download human-approved MP4").props.disabled, true);
  }, status));
}

for (const videoPlanId of [null, "plan"]) {
  for (const planCurrent of [false, undefined]) {
    test(`media with plan ${videoPlanId} fails closed when plan_current is ${planCurrent}`, async () => environment(async ({ host, calls, data, refresh }) => {
      const staleResume = button(host, "Resume video processing").props.onClick;
      await refresh({ runs: data.runs.map(run => ({ ...run, video_plan_id: videoPlanId, plan_current: planCurrent })) });
      assert.ok(!button(host, "Resume video processing")); assert.ok(!button(host, "Load exact voice preview"));
      assert.match(text(host.tree), /exact approved video plan is no longer current or could not be verified/);
      staleResume(); await host.settle(); assert.ok(calls.every(call => call.options.method === "GET"));
    }));
  }
}

for (const status of ["AWAITING_APPROVAL", "APPROVED"]) {
  test(`${status} cannot preview, approve or export media from a superseded plan`, async () => environment(async ({ host, data, refresh }) => {
    await refresh({ runs: data.runs.map(run => ({ ...run, video_plan_id: "plan", plan_current: false })) });
    assert.ok(!button(host, "Approve exact video"));
    assert.equal(button(host, "Load exact video preview").props.disabled, true);
    assert.equal(button(host, "Download human-approved MP4").props.disabled, true);
  }, status));
}

test("current approved plan still permits already-paid processing", async () => environment(async ({ host, calls, data, refresh }) => {
  await refresh({ runs: data.runs.map(run => ({ ...run, video_plan_id: "plan", plan_current: true })) });
  button(host, "Resume video processing").props.onClick(); await host.settle();
  assert.deepEqual(calls.filter(call => call.options.method === "POST").map(call => call.url), ["/api/internal/media-runs/media/resume-free"]);
}));
