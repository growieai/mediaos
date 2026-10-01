const assert = require("node:assert/strict");
const test = require("node:test");
const { load, mount, elements, text, field, change, deferred } = require("./component-harness.cjs");
const MediaPanel = load("MediaPanel.tsx", { "./MediaSetup": { default: () => null }, "./VideoPlanning": { default: () => null }, "./GeneratedVisuals": { default: () => null } });
const digest = "a".repeat(64);
const workflow = { id: "workflow", influencer_id: "influencer", state: "APPROVED", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa" };
const saved = status => ({ preflight: { schema_version: 1, action: status === "CREATED" ? "AUDITION" : "CONTINUE_PAID", allowed: true, auto_resume: false, blockers: [] }, id: "11111111-1111-4111-8111-111111111111", sequence: 1, status, video_plan_id: null, plan_current: true, profile_id: "profile", visual_config_version_id: "visual", asset_version_id: "asset", research_version_id: "research", qa_report_id: "qa", script_hash: "script", script: { text: "Approved evidence. AI disclosure.", disclosure: "AI disclosure." }, manifest_hash: null, manifest: null, qa_result: null, next_poll_at: null, error_category: null, approvals: [], jobs: status === "CREATED" ? [] : [{ stage: "SPEECH", status: "SUCCEEDED", result: { audio_sha256: digest } }] });
const button = (host, label) => elements(host.tree).find(node => node.type === "button" && text(node) === label);
function click(host, label) { const node = button(host, label); assert.ok(node, label); assert.ok(!node.props.disabled, `${label} enabled`); node.props.onClick(); host.render(); }
async function environment(work, status = "CREATED", heygen = false) {
  const original = global.fetch; const calls = []; let current = saved(status); let delayed;
  const props = { tenant: "tenant", token: "", run: workflow, operator: true, approver: true, admin: false, choices: [] };
  global.fetch = async (url, options) => {
    calls.push({ url, options });
    if (url.endsWith("/renders")) return new Response(JSON.stringify({ configurations: [{ id: "visual", version: 1 }] }), { headers: { "Content-Type": "application/json" } });
    if (url.endsWith("/estimate")) return new Response(JSON.stringify({ schema_version: 1, characters: 120, estimated_duration_seconds: 25, measured_duration_seconds: current.status === "CREATED" ? null : 27.2, speech_usd: "0.024", presenter_usd: "2.8", total_usd: "2.824", profile_id: "profile", policy_id: "policy", eligible: true, blockers: [], notice: "Server rate-card estimate." }), { headers: { "Content-Type": "application/json" } });
    if (url.includes("/audio/")) return delayed ?? new Response(new Blob(["synthetic-audio"]), { headers: { "Content-Type": "audio/mpeg" } });
    if (url.endsWith("/audition")) current = saved("SPEECH_READY");
    const payload = url.endsWith("/media-runs") ? { profiles: [{ id: "profile", version: 1, visual_config_version_id: "visual", payload: { voice_id: "voice", presenter_provider: "heygen" } }], spend_policies: [{ id: "policy", version: 1, enabled: true, per_run_usd: "2", per_day_usd: "5", expires_at: new Date(Date.now() + 3600000).toISOString() }], dependencies: { live_enabled: true, elevenlabs_configured: true, heygen_configured: heygen, ffmpeg_available: true, ffprobe_available: true }, runs: [current] } : current;
    return new Response(JSON.stringify(payload), { headers: { "Content-Type": "application/json" } });
  };
  const host = mount(MediaPanel, props); await host.settle();
  try { await work({ host, calls, props, delayAudio: promise => { delayed = promise; } }); }
  finally { host.unmount(); global.fetch = original; }
}

test("voice-only audition works without HeyGen and never starts avatar generation", async () => environment(async ({ host, calls }) => {
  assert.match(text(host.tree), /ElevenLabs credential: Configured \(access unverified\)/);
  assert.match(text(host.tree), /HeyGen credential: Missing/);
  assert.match(text(host.tree), /Generating speech reserves this request’s video allowance, including a free video trial/);
  assert.equal(button(host, "Generate voice preview").props.disabled, true);
  assert.ok(!button(host, "Continue to paid video"));
  change(host, "I authorize this exact saved voice preview", true);
  click(host, "Generate voice preview"); await host.settle();
  assert.deepEqual(calls.filter(call => call.options.method === "POST").map(call => call.url), ["/api/internal/media-runs/11111111-1111-4111-8111-111111111111/audition"]);
  assert.ok(button(host, "Load exact voice preview"));
  assert.ok(!button(host, "Continue to paid video"));
  assert.match(text(host.tree), /measured speech 27.2s/);
  assert.match(text(host.tree), /presenter: US\$2.8/);
}));

for (const scopeChange of ["tenant", "token", "workflow", "permission"]) {
  test(`captured paid audition handler cannot run after ${scopeChange} changes`, async () => environment(async ({ host, calls, props }) => {
    change(host, "I authorize this exact saved voice preview", true);
    const stale = button(host, "Generate voice preview").props.onClick;
    host.render({ ...props, ...(scopeChange === "tenant" ? { tenant: "other" } : scopeChange === "token" ? { token: "other" } : scopeChange === "permission" ? { operator: false } : { run: { ...workflow, asset_version_id: "changed" } }) });
    await host.settle(); stale(); await host.settle();
    assert.ok(calls.every(call => call.options.method === "GET"));
  }));
}

test("audition is single flight and a revoked spend acknowledgement invalidates captured clicks", async () => environment(async ({ host, calls }) => {
  change(host, "I authorize this exact saved voice preview", true);
  const revoked = button(host, "Generate voice preview").props.onClick;
  change(host, "I authorize this exact saved voice preview", false); revoked(); await host.settle();
  assert.ok(calls.every(call => call.options.method === "GET"));
  change(host, "I authorize this exact saved voice preview", true);
  const twice = button(host, "Generate voice preview").props.onClick; twice(); twice(); await host.settle();
  assert.equal(calls.filter(call => call.options.method === "POST").length, 1);
}));

test("avatar continue needs exact audio playback, explicit voice choice and fresh spend acknowledgement", async () => environment(async ({ host, calls }) => {
  assert.equal(button(host, "Continue to paid video").props.disabled, true);
  assert.equal(field(host, "I listened to this exact voice preview").props.disabled, true);
  click(host, "Load exact voice preview"); await host.settle();
  const audio = elements(host.tree).find(node => node.type === "audio");
  assert.ok(audio); assert.equal(audio.props.autoPlay, undefined);
  assert.ok(calls.some(call => call.url.endsWith(`/audio/${digest}`)));
  change(host, "I authorize this exact saved video", true);
  assert.equal(button(host, "Continue to paid video").props.disabled, true);
  audio.props.onEnded(); host.render();
  change(host, "I listened to this exact voice preview", true);
  click(host, "Continue to paid video"); await host.settle();
  assert.equal(calls.filter(call => call.options.method === "POST").length, 1);
  assert.ok(calls.some(call => call.url.endsWith("/execute")));
  assert.equal(field(host, "I authorize this exact saved video").props.checked, false);
}, "SPEECH_READY", true));

test("audio playback failure resets authorization and cannot continue paid video", async () => environment(async ({ host }) => {
  click(host, "Load exact voice preview"); await host.settle();
  let audio = elements(host.tree).find(node => node.type === "audio"); audio.props.onEnded(); host.render();
  change(host, "I authorize this exact saved video", true); change(host, "I listened to this exact voice preview", true);
  audio.props.onError(); host.render();
  assert.equal(button(host, "Continue to paid video").props.disabled, true);
  assert.equal(field(host, "I listened to this exact voice preview").props.checked, false);
}, "SPEECH_READY", true));

test("late audio and previous playback cannot cross workflow revisions", async () => environment(async ({ host, props, delayAudio }) => {
  const waiting = deferred(); delayAudio(waiting.promise);
  click(host, "Load exact voice preview");
  host.render({ ...props, run: { ...workflow, asset_version_id: "new-asset", state: "AWAITING_APPROVAL" } }); await host.settle();
  waiting.resolve(new Response("stale-audio", { headers: { "Content-Type": "audio/mpeg" } })); await host.settle();
  assert.ok(!elements(host.tree).some(node => node.type === "audio"));
  assert.ok(!button(host, "Continue to paid video"));
}, "SPEECH_READY", true));

test("stale playback completion cannot unlock the same media after changing tenant", async () => environment(async ({ host, props }) => {
  click(host, "Load exact voice preview"); await host.settle();
  const ended = elements(host.tree).find(node => node.type === "audio").props.onEnded;
  host.render({ ...props, tenant: "other-tenant" }); await host.settle();
  ended(); host.render();
  assert.equal(field(host, "I listened to this exact voice preview").props.disabled, true);
  assert.equal(button(host, "Continue to paid video").props.disabled, true);
}, "SPEECH_READY", true));
