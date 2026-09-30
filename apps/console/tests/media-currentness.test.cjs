const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, field, change } = require("./component-harness.cjs");
const MediaPanel = load("MediaPanel.tsx", { "./MediaSetup": { default: () => null } });
const button = (host, label) => elements(host.tree).find(node => node.type === "button" && text(node) === label);
const profile = (id, version, visual = "visual") => ({ id, version, visual_config_version_id: visual, payload: { voice_id: "voice", presenter_provider: "heygen" } });
const policy = { id: "policy", version: 1, enabled: true, per_run_usd: "2", per_day_usd: "5", expires_at: new Date(Date.now() + 3600000).toISOString() };
async function environment(work, status = "AVATAR_PENDING", policies = [policy]) {
  const original = global.fetch; const calls = [];
  let configurations = [{ id: "visual", version: 1 }];
  let data = {
    profiles: [profile("profile", 1)], spend_policies: policies,
    dependencies: { live_enabled: true, elevenlabs_configured: true, heygen_configured: true, ffmpeg_available: true, ffprobe_available: true },
    runs: [{ id: "media", sequence: 1, status, profile_id: "profile", visual_config_version_id: "visual", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", script: { text: "Approved script", disclosure: "AI disclosure" }, manifest_hash: status === "APPROVED" || status === "AWAITING_APPROVAL" ? "manifest" : null, qa_result: { status: "PASS", findings: [] }, approvals: [], jobs: [{ stage: "SPEECH", status: "SUCCEEDED", result: { audio_sha256: "a".repeat(64) } }] }],
  };
  global.fetch = async (url, options) => {
    calls.push({ url, options });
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
      assert.deepEqual(calls.filter(call => call.options.method === "POST").map(call => call.url), ["/api/internal/media-runs/media/execute"]);
    }, status, policies));
  }
}

for (const status of ["CREATED", "SPEECH_READY", "IMAGE_READY", "ASSETS_READY"]) {
  test(`${status} still requires an enabled budget before paid progress`, async () => environment(async ({ host, calls }) => {
    assert.ok(!button(host, "Generate voice preview")); assert.ok(!button(host, "Continue to paid video"));
    assert.ok(!button(host, "Resume paid video")); assert.ok(!button(host, "Resume video processing"));
    assert.ok(calls.every(call => call.options.method === "GET"));
  }, status, [{ ...policy, enabled: false }]));
}

test("free resume retains execution-flag and dependency gates", async () => environment(async ({ host, data, refresh }) => {
  await refresh({ dependencies: { ...data.dependencies, live_enabled: false } });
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
