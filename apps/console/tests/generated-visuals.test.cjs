const assert = require("node:assert/strict");
const test = require("node:test");
const { createHash } = require("node:crypto");
const { load, mount, elements, text, field, change, submit, deferred } = require("./component-harness.cjs");

// These bytes and provider replies are offline fixtures, never generated media.
const component = load("GeneratedVisuals.tsx");
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const hash = letter => letter.repeat(64);
const parent = { id: "media", status: "CREATED", video_plan_id: "plan", script_hash: hash("a"), visual_config_version_id: "portrait", manifest_hash: null, script: { text: "Approved narration", disclosure: "AI presenter", blocks: [{ id: "fact_one", role: "FACT", text: "Approved fact" }, { id: "takeaway", role: "TAKEAWAY", text: "Approved takeaway" }, { id: "disclosure", role: "DISCLOSURE", text: "AI presenter" }], shots: [{ block_id: "takeaway", kind: "PRESENTER", purpose: "Calm closing scene" }, { block_id: "fact_one", kind: "FACT_CARD", purpose: "A conceptual landscape" }, { block_id: "disclosure", kind: "PRESENTER", purpose: "Disclosure" }] } };
const profile = () => ({ id: "profile", version: 1, visual_config_version_id: "portrait", content_hash: hash("b"), payload: { schema_version: 1, image_model: "gemini-3.1-flash-image", video_model: "kling-video/v3.0/pro/image-to-video", image_usd_per_image: "4.20", video_usd_per_second: "0.3", price_reference: "Offline account-price fixture", price_checked_at: new Date(Date.now() - 60000).toISOString() } });
const scenes = [{ block_id: "fact_one", direction: "Illustrative scene: A conceptual landscape", duration_seconds: 5 }, { block_id: "takeaway", direction: "Illustrative scene: Calm closing scene", duration_seconds: 5 }];
const media = Object.fromEntries(scenes.map(scene => [scene.block_id, { image: Buffer.from(`offline image ${scene.block_id}`), video: Buffer.from(`offline clip ${scene.block_id}`) }]));
function run(status = "CREATED", stage = "IMAGE_GENERATE") {
  const value = { id: "visual", media_run_id: "media", video_plan_id: "plan", visual_config_version_id: "portrait", script_hash: parent.script_hash, profile_id: "profile", current: true, status, input_hash: hash("c"), request: { schema_version: 1, shots: structuredClone(scenes) }, image_manifest: null, image_manifest_hash: null, manifest: null, manifest_hash: null, next_stage: stage, next_poll_at: null, error_category: null, jobs: [], approvals: [] };
  if (["IMAGE_REVIEW", "IMAGE_APPROVED", "AWAITING_APPROVAL", "APPROVED"].includes(status)) {
    value.image_manifest_hash = hash("d"); value.image_manifest = { schema_version: 1, generated_visual_run_id: value.id, media_run_id: parent.id, video_plan_id: parent.video_plan_id, script_hash: parent.script_hash, illustrative: true, shots: scenes.map(scene => ({ ...scene, image: { block_id: scene.block_id, image_sha256: sha(media[scene.block_id].image), image_size_bytes: media[scene.block_id].image.length, mime_type: "image/png", width: 1080, height: 1920 } })) };
  }
  if (["AWAITING_APPROVAL", "APPROVED"].includes(status)) {
    value.manifest_hash = hash("e"); value.manifest = { schema_version: 1, generated_visual_run_id: value.id, media_run_id: parent.id, video_plan_id: parent.video_plan_id, script_hash: parent.script_hash, image_manifest_hash: value.image_manifest_hash, illustrative: true, qa_status: "PASS", shots: scenes.map(scene => ({ block_id: scene.block_id, duration_seconds: 5, image_sha256: sha(media[scene.block_id].image), video: { block_id: scene.block_id, image_sha256: sha(media[scene.block_id].image), video_sha256: sha(media[scene.block_id].video), video_size_bytes: media[scene.block_id].video.length, duration_seconds: 5, width: 1080, height: 1920, fps: 24, video_codec: "h264", audio_present: false, qa_status: "PASS" } })) };
  }
  return value;
}
function collection(visual = null) { return { profiles: [profile()], run: visual, dependencies: { live_enabled: true, gemini_configured: true, higgsfield_configured: true, upload_hosts_configured: true, public_hosts_configured: true, output_hosts_configured: true, automatic_publishing: false } }; }
function button(host, label) { const found = elements(host.tree).find(node => node.type === "button" && text(node).trim() === label); assert.ok(found, `button exists: ${label}`); return found; }
function click(host, label) { button(host, label).props.onClick(); host.render(); }
const checks = ["Character identity", "Every scene is illustrative", "The scenes contain no generated text", "Each scene fits"];
const motionChecks = [...checks, "The motion is coherent", "The clip preserves"];
function environment(saved = collection(), overrides = {}) {
  const calls = [], previewCalls = [], updates = [], created = [], revoked = [];
  const original = { create: URL.createObjectURL, revoke: URL.revokeObjectURL };
  URL.createObjectURL = blob => { const url = `blob:offline-${created.length + 1}`; created.push({ url, blob }); return url; };
  URL.revokeObjectURL = url => revoked.push(url);
  const state = { saved, jsonOverride: null, previewOverride: null };
  const json = async (path, method = "GET", body, signal) => {
    const call = { path, method, body, signal }; calls.push(call);
    if (state.jsonOverride) { const result = await state.jsonOverride(call); if (result !== undefined) return result; }
    if (method === "GET") return structuredClone(state.saved);
    if (path === "media-runs/media/generated-visuals") { state.saved.run = run(); state.saved.run.request = structuredClone(body.request); return structuredClone(state.saved.run); }
    if (path.endsWith("/generated-visual-profiles")) { const next = { ...profile(), version: state.saved.profiles.length + 1, payload: body.payload }; state.saved.profiles.unshift(next); return next; }
    if (path.endsWith("/review")) { state.saved.run = body.phase === "IMAGE" ? run(body.decision === "APPROVE" ? "IMAGE_APPROVED" : "REJECTED", body.decision === "APPROVE" ? "IMAGE_UPLOAD" : null) : run(body.decision === "APPROVE" ? "APPROVED" : "REJECTED", null); return structuredClone(state.saved.run); }
    if (path.endsWith("/resume-free")) { state.saved.run = run("IMAGE_APPROVED", "VIDEO_SUBMIT"); return structuredClone(state.saved.run); }
    if (path.endsWith("/execute")) { state.saved.run = state.saved.run.next_stage === "IMAGE_GENERATE" ? run("IMAGE_REVIEW", null) : run("IMAGE_APPROVED", "VIDEO_POLL"); return structuredClone(state.saved.run); }
    throw new Error(`Unexpected offline route: ${path}`);
  };
  const request = async (path, method, body, signal) => {
    const call = { path, method, body, signal }; previewCalls.push(call);
    if (state.previewOverride) return state.previewOverride(call);
    const [, , , phase, block] = path.split("/");
    return new Response(media[block][phase === "IMAGE" ? "image" : "video"], { headers: { "Content-Type": phase === "IMAGE" ? "image/png" : "video/mp4" } });
  };
  const props = { workflowId: "workflow", influencerId: "creator", parent: structuredClone(parent), configurationId: "portrait", current: true, operator: true, approver: true, admin: false, json, request, onUpdated: async () => updates.push("updated"), ...overrides };
  const host = mount(component, props);
  return { host, state, calls, previewCalls, updates, created, revoked, async refresh() { click(host, "Refresh generated scenes"); await host.settle(); }, close() { host.unmount(); URL.createObjectURL = original.create; URL.revokeObjectURL = original.revoke; } };
}
async function renderPreviews(view, phase = "IMAGE") {
  for (const scene of scenes) {
    const before = view.created.length;
    click(view.host, `Load exact ${phase === "IMAGE" ? "image" : "clip"} for ${scene.block_id}`);
    await settleUntil(view, () => view.created.length > before);
    const node = elements(view.host.tree).filter(node => node.type === (phase === "IMAGE" ? "img" : "video")).at(-1);
    assert.ok(node, "digest-checked private preview exists");
    if (phase === "IMAGE") node.props.onLoad({ currentTarget: { naturalWidth: 1080, naturalHeight: 1920 } });
    else node.props.onLoadedData({ currentTarget: { videoWidth: 1080, videoHeight: 1920 } });
    view.host.render();
  }
}
function allChecks(view, phase = "IMAGE") { (phase === "IMAGE" ? checks : motionChecks).forEach(label => change(view.host, label, true)); }

async function settleUntil(view, ready) {
  for (let attempt = 0; attempt < 100; attempt++) {
    await view.host.settle();
    if (ready()) return;
    await new Promise(resolve => setTimeout(resolve, 5));
  }
  assert.ok(ready(), "private preview work completes within the bounded offline wait");
}

function cooldownClock() {
  let now = Date.now(), sequence = 0;
  const timers = new Map(), cleared = [];
  const original = { now: Date.now, set: global.setTimeout, clear: global.clearTimeout };
  Date.now = () => now;
  global.setTimeout = (callback, delay) => {
    const id = ++sequence;
    timers.set(id, { id, callback, delay, due: now + delay });
    return id;
  };
  global.clearTimeout = id => { cleared.push(id); timers.delete(id); };
  return {
    timers, cleared, now: () => now,
    advance(milliseconds) {
      now += milliseconds;
      for (const timer of [...timers.values()]) {
        if (timer.due > now) continue;
        timers.delete(timer.id); timer.callback();
      }
    },
    close() { Date.now = original.now; global.setTimeout = original.set; global.clearTimeout = original.clear; },
  };
}

test("planned script suggestions default to one shot and allow two with stable retry keys and no paid call", async () => {
  const view = environment();
  try {
    await view.host.settle(); assert.ok(!text(view.host.tree).includes("Disclosure")); assert.equal(button(view.host, "Prepare generated scenes (no paid calls)").props.disabled, false);
    assert.equal(field(view.host, "A conceptual landscape").props.checked, true); assert.equal(field(view.host, "Calm closing scene").props.checked, false);
    assert.match(text(view.host.tree), /Image reservation maximum: US\$4.200000 for 1 image/);
    change(view.host, "Calm closing scene", true);
    let fail = true; view.state.jsonOverride = call => { if (call.method === "POST" && call.path.startsWith("media-runs/") && fail) throw new Error("Lost local reply"); };
    click(view.host, "Prepare generated scenes (no paid calls)"); await view.host.settle(); click(view.host, "Prepare generated scenes (no paid calls)"); await view.host.settle();
    const prepared = view.calls.filter(call => call.method === "POST"); assert.equal(prepared.length, 2); assert.deepEqual(prepared[0].body, prepared[1].body); assert.deepEqual(prepared[0].body.request.shots, scenes); assert.match(prepared[0].body.idempotency_key, /^[\x21-\x7e]{1,128}$/);
    change(view.host, "Illustrative direction for fact_one", "An edited illustrative scene"); fail = false; click(view.host, "Prepare generated scenes (no paid calls)"); await view.host.settle();
    const final = view.calls.filter(call => call.method === "POST").at(-1); assert.notEqual(final.body.idempotency_key, prepared[0].body.idempotency_key); assert.equal(final.body.request.shots[0].direction, "An edited illustrative scene");
    assert.ok(view.calls.every(call => !call.path.endsWith("/execute"))); assert.equal(field(view.host, "I authorize this exact saved Gemini").props.checked, false);
  } finally { view.close(); }
});

test("mount, refresh and strict effect replay never perform paid generation", async () => {
  const view = environment(collection(run()));
  try { await view.host.settle(); view.host.replayEffects(); await view.host.settle(); await view.refresh(); assert.ok(view.calls.every(call => call.method === "GET")); assert.equal(button(view.host, "Generate selected scene images").props.disabled, true); }
  finally { view.close(); }
});

test("each exact paid phase requires explicit consent, consumes it once and rejects stale handlers", async () => {
  const view = environment(collection(run()));
  try {
    await view.host.settle(); click(view.host, "Generate selected scene images"); await view.host.settle(); assert.equal(view.calls.filter(call => call.path.endsWith("/execute")).length, 0);
    change(view.host, "I authorize this exact saved Gemini", true); const captured = button(view.host, "Generate selected scene images").props.onClick;
    change(view.host, "I authorize this exact saved Gemini", false); captured(); view.host.render(); await view.host.settle(); assert.equal(view.calls.filter(call => call.path.endsWith("/execute")).length, 0);
    change(view.host, "I authorize this exact saved Gemini", true); const pending = deferred(); view.state.jsonOverride = call => call.path.endsWith("/execute") ? pending.promise : undefined;
    const paid = button(view.host, "Generate selected scene images").props.onClick; paid(); paid(); view.host.render(); assert.equal(view.calls.filter(call => call.path.endsWith("/execute")).length, 1);
    pending.reject(new Error("Unknown provider submission; refresh saved state")); await view.host.settle(); assert.equal(field(view.host, "I authorize this exact saved Gemini").props.checked, false); assert.equal(button(view.host, "Generate selected scene images").props.disabled, true);
  } finally { view.close(); }
});

test("free reference progress stops at motion submission and requires a separate paid opt-in", async () => {
  const view = environment(collection(run("IMAGE_APPROVED", "IMAGE_UPLOAD")));
  try { await view.host.settle(); click(view.host, "Resume scene processing (no new generation)"); await view.host.settle(); assert.equal(view.calls.filter(call => call.path.endsWith("/resume-free")).length, 1); assert.equal(button(view.host, "Generate silent cutaway clip").props.disabled, true); assert.equal(view.calls.filter(call => call.path.endsWith("/execute")).length, 0); change(view.host, "I authorize this exact saved Higgsfield", true); click(view.host, "Generate silent cutaway clip"); await view.host.settle(); assert.equal(view.calls.filter(call => call.path.endsWith("/execute")).length, 1); }
  finally { view.close(); }
});

test("saved clip cooldown reenables only the manual resume button at its due time", async () => {
  const clock = cooldownClock(); const saved = collection(run("IMAGE_APPROVED", "VIDEO_POLL"));
  saved.run.next_poll_at = new Date(clock.now() + 5000).toISOString(); const view = environment(saved);
  try {
    await view.host.settle(); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, true);
    assert.equal(clock.timers.size, 1); const timer = [...clock.timers.values()][0]; assert.equal(timer.delay, 5000);
    const initialCalls = view.calls.length; view.host.render(); assert.equal([...clock.timers.keys()][0], timer.id, "ordinary renders keep the same one-shot timer");
    clock.advance(4999); assert.equal(view.host.dirty, false); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, true);
    clock.advance(1); assert.equal(view.host.dirty, true, "timer schedules a React render without a request"); view.host.render();
    assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, false); assert.equal(clock.timers.size, 0);
    assert.equal(view.calls.length, initialCalls); assert.equal(view.previewCalls.length, 0); assert.ok(view.calls.every(call => call.method === "GET"));
  } finally { view.close(); clock.close(); }
});

test("an explicitly authorized submission arms the accepted cooldown without automatic progress", async () => {
  const clock = cooldownClock(); const view = environment(collection(run("IMAGE_APPROVED", "VIDEO_SUBMIT")));
  try {
    await view.host.settle(); assert.equal(clock.timers.size, 0);
    view.state.jsonOverride = call => {
      if (!call.path.endsWith("/execute")) return;
      const saved = run("IMAGE_APPROVED", "VIDEO_POLL"); saved.next_poll_at = new Date(clock.now() + 5000).toISOString(); return saved;
    };
    change(view.host, "I authorize this exact saved Higgsfield", true); click(view.host, "Generate silent cutaway clip"); await view.host.settle();
    assert.equal(view.calls.filter(call => call.path.endsWith("/execute")).length, 1); assert.equal(clock.timers.size, 1);
    assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, true);
    const callCount = view.calls.length; clock.advance(5000); assert.equal(view.host.dirty, true); view.host.render();
    assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, false); assert.equal(view.calls.length, callCount);
    assert.equal(view.calls.filter(call => call.path.endsWith("/resume-free")).length, 0); assert.equal(view.previewCalls.length, 0);
  } finally { view.close(); clock.close(); }
});

test("a newer accepted snapshot cancels the earlier cooldown even when its callback is already queued", async () => {
  const clock = cooldownClock(); const saved = collection(run("IMAGE_APPROVED", "VIDEO_POLL"));
  saved.run.next_poll_at = new Date(clock.now() + 5000).toISOString(); const view = environment(saved);
  try {
    await view.host.settle(); const stale = [...clock.timers.values()][0];
    view.state.saved.run.next_poll_at = new Date(clock.now() + 20000).toISOString(); await view.refresh();
    assert.ok(clock.cleared.includes(stale.id)); assert.equal(clock.timers.size, 1); assert.equal([...clock.timers.values()][0].delay, 20000);
    const callCount = view.calls.length; stale.callback(); assert.equal(view.host.dirty, false, "replaced snapshot cannot wake the view");
    clock.advance(5000); assert.equal(view.host.dirty, false); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, true);
    clock.advance(15000); assert.equal(view.host.dirty, true); view.host.render(); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, false);
    assert.equal(view.calls.length, callCount); assert.equal(view.previewCalls.length, 0);
  } finally { view.close(); clock.close(); }
});

for (const changeScope of ["account", "parent"]) test(`${changeScope} scope changes revoke queued cooldown callbacks`, async () => {
  const clock = cooldownClock(); const saved = collection(run("IMAGE_APPROVED", "VIDEO_POLL"));
  saved.run.next_poll_at = new Date(clock.now() + 5000).toISOString(); const view = environment(saved);
  try {
    await view.host.settle(); const stale = [...clock.timers.values()][0]; const props = view.host.props;
    view.host.render(changeScope === "account" ? { ...props, workflowId: "another-workflow", influencerId: "another-creator", json: (...args) => props.json(...args) } : { ...props, parent: { ...props.parent, script_hash: hash("f") }, current: false });
    await view.host.settle(); assert.ok(clock.cleared.includes(stale.id)); const callCount = view.calls.length;
    stale.callback(); assert.equal(view.host.dirty, false); assert.equal(view.calls.length, callCount); assert.equal(view.previewCalls.length, 0);
    if (changeScope === "parent") { assert.equal(clock.timers.size, 0); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, true); }
    else { assert.equal(clock.timers.size, 1); assert.notEqual([...clock.timers.keys()][0], stale.id); }
  } finally { view.close(); clock.close(); }
});

test("cooldown timers are bounded to 24 hours and rearm locally for a later saved deadline", async () => {
  const clock = cooldownClock(); const day = 24 * 60 * 60 * 1000; const saved = collection(run("IMAGE_APPROVED", "VIDEO_POLL"));
  saved.run.next_poll_at = new Date(clock.now() + 2 * day + 10).toISOString(); const view = environment(saved);
  try {
    await view.host.settle(); const callCount = view.calls.length; assert.equal([...clock.timers.values()][0].delay, day);
    clock.advance(day); assert.equal(view.host.dirty, true); view.host.render(); assert.equal([...clock.timers.values()][0].delay, day); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, true);
    clock.advance(day); view.host.render(); assert.equal([...clock.timers.values()][0].delay, 10); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, true);
    clock.advance(10); view.host.render(); assert.equal(clock.timers.size, 0); assert.equal(button(view.host, "Resume scene processing (no new generation)").props.disabled, false);
    assert.equal(view.calls.length, callCount); assert.equal(view.previewCalls.length, 0);
  } finally { view.close(); clock.close(); }
});

test("unmount revokes a pending cooldown and its queued callback cannot update the component", async () => {
  const clock = cooldownClock(); const saved = collection(run("IMAGE_APPROVED", "VIDEO_POLL"));
  saved.run.next_poll_at = new Date(clock.now() + 5000).toISOString(); const view = environment(saved);
  try {
    await view.host.settle(); const stale = [...clock.timers.values()][0]; const callCount = view.calls.length;
    view.host.unmount(); assert.ok(clock.cleared.includes(stale.id)); assert.equal(clock.timers.size, 0);
    stale.callback(); assert.equal(view.host.dirty, false); assert.equal(view.calls.length, callCount); assert.equal(view.previewCalls.length, 0);
  } finally { view.close(); clock.close(); }
});

test("image review requires every digest-checked rendered preview before four exact checks", async () => {
  const view = environment(collection(run("IMAGE_REVIEW", null)));
  try {
    await view.host.settle(); assert.equal(field(view.host, checks[0]).props.disabled, true); change(view.host, checks[0], true); assert.equal(field(view.host, checks[0]).props.checked, false);
    click(view.host, "Load exact image for fact_one"); await settleUntil(view, () => elements(view.host.tree).some(node => node.type === "img")); const img = elements(view.host.tree).find(node => node.type === "img"); assert.ok(img); assert.equal(field(view.host, checks[0]).props.disabled, true);
    img.props.onLoad({ currentTarget: { naturalWidth: 1080, naturalHeight: 1920 } }); view.host.render(); assert.equal(field(view.host, checks[0]).props.disabled, true);
    click(view.host, "Load exact image for takeaway"); await settleUntil(view, () => elements(view.host.tree).filter(node => node.type === "img").length === 2); const second = elements(view.host.tree).filter(node => node.type === "img").at(-1); second.props.onLoad({ currentTarget: { naturalWidth: 1080, naturalHeight: 1920 } }); view.host.render(); allChecks(view);
    assert.equal(button(view.host, "Approve exact scene images").props.disabled, false); click(view.host, "Approve exact scene images"); await view.host.settle();
    const review = view.calls.find(call => call.path.endsWith("/review")); assert.deepEqual(review.body, { phase: "IMAGE", manifest_hash: hash("d"), decision: "APPROVE", checks: { identity: true, illustrative_non_factual: true, no_text_or_logos: true, story_fit: true }, comment: null }); assert.equal(view.updates.length, 0); assert.deepEqual(view.revoked, view.created.map(item => item.url));
    assert.ok(view.previewCalls.every(call => call.path.includes("/preview/IMAGE/") && !call.path.includes("?") && call.signal instanceof AbortSignal));
  } finally { view.close(); }
});

test("silent clip review requires six fresh checks and reloads the parent only after final approval", async () => {
  const view = environment(collection(run("AWAITING_APPROVAL", null)));
  try { await view.host.settle(); await renderPreviews(view, "VIDEO"); allChecks(view); assert.equal(button(view.host, "Approve exact silent clips").props.disabled, true); change(view.host, "The motion is coherent", true); change(view.host, "The clip preserves", true); click(view.host, "Approve exact silent clips"); await view.host.settle(); const review = view.calls.find(call => call.path.endsWith("/review")); assert.equal(review.body.phase, "VIDEO"); assert.equal(review.body.manifest_hash, hash("e")); assert.deepEqual(Object.keys(review.body.checks).sort(), ["continuity", "identity", "illustrative_non_factual", "motion", "no_text_or_logos", "story_fit"]); assert.ok(Object.values(review.body.checks).every(Boolean)); assert.equal(view.updates.length, 1); assert.match(text(view.host.tree), /finished MP4 still needs final review/); }
  finally { view.close(); }
});

test("a changed exact manifest revokes previews, clears checks and prevents captured approval", async () => {
  const view = environment(collection(run("IMAGE_REVIEW", null)));
  try { await view.host.settle(); await renderPreviews(view); allChecks(view); const prior = button(view.host, "Approve exact scene images").props.onClick; view.state.saved.run.image_manifest_hash = hash("f"); await view.refresh(); prior(); view.host.render(); await view.host.settle(); assert.equal(view.calls.filter(call => call.path.endsWith("/review")).length, 0); assert.equal(field(view.host, checks[0]).props.checked, false); assert.equal(field(view.host, checks[0]).props.disabled, true); assert.equal(elements(view.host.tree).filter(node => node.type === "img").length, 0); assert.deepEqual(view.revoked, view.created.map(item => item.url)); }
  finally { view.close(); }
});

test("source or account scope changes abort pending private bytes and clear prior paid consent", async () => {
  const view = environment(collection(run("IMAGE_REVIEW", null))); const pending = deferred();
  try { await view.host.settle(); view.state.previewOverride = () => pending.promise; click(view.host, "Load exact image for fact_one"); const oldSignal = view.previewCalls[0].signal; view.host.render({ ...view.host.props, workflowId: "new-workflow", parent: { ...parent, script_hash: hash("f") }, current: false }); await view.host.settle(); assert.equal(oldSignal.aborted, true); pending.resolve(new Response(media.fact_one.image, { headers: { "Content-Type": "image/png" } })); await view.host.settle(); assert.equal(view.created.length, 0); assert.match(text(view.host.tree), /historical/); assert.equal(view.calls.filter(call => call.method === "POST").length, 0); }
  finally { view.close(); }
});

test("late paid responses after a source change cannot update or approve the new parent", async () => {
  const view = environment(collection(run())); const pending = deferred();
  try { await view.host.settle(); change(view.host, "I authorize this exact saved Gemini", true); view.state.jsonOverride = call => call.path.endsWith("/execute") ? pending.promise : undefined; click(view.host, "Generate selected scene images"); const call = view.calls.find(call => call.path.endsWith("/execute")); view.host.render({ ...view.host.props, current: false }); await view.host.settle(); assert.equal(call.signal.aborted, true); pending.resolve(run("IMAGE_REVIEW", null)); await view.host.settle(); assert.equal(view.updates.length, 0); assert.ok(!elements(view.host.tree).some(node => node.type === "button" && text(node).trim() === "Generate selected scene images")); }
  finally { view.close(); }
});

for (const [name, response, expected] of [
  ["wrong MIME", () => new Response(media.fact_one.image, { headers: { "Content-Type": "text/html" } }), /unexpected media type/],
  ["corrupted bytes", () => new Response(Buffer.alloc(media.fact_one.image.length), { headers: { "Content-Type": "image/png" } }), /saved digest/],
  ["empty bytes", () => new Response("", { headers: { "Content-Type": "image/png" } }), /empty/],
  ["oversized header", () => new Response("small", { headers: { "Content-Type": "image/png", "Content-Length": "20000001" } }), /size limit/],
]) test(`private image ${name} never becomes an approvable preview`, async () => {
  const view = environment(collection(run("IMAGE_REVIEW", null)));
  try { await view.host.settle(); view.state.previewOverride = response; click(view.host, "Load exact image for fact_one"); await view.host.settle(); assert.match(text(view.host.tree), expected); assert.equal(view.created.length, 0); assert.equal(field(view.host, checks[0]).props.disabled, true); }
  finally { view.close(); }
});

test("failed rendering or replacing a preview clears checks and revokes all object URLs on unmount", async () => {
  const view = environment(collection(run("IMAGE_REVIEW", null)));
  try { await view.host.settle(); await renderPreviews(view); allChecks(view); const img = elements(view.host.tree).find(node => node.type === "img"); img.props.onError(); view.host.render(); assert.equal(field(view.host, checks[0]).props.checked, false); assert.equal(button(view.host, "Approve exact scene images").props.disabled, true); click(view.host, "Load exact image for fact_one"); await view.host.settle(); assert.ok(view.revoked.includes(img.props.src)); img.props.onLoad({ currentTarget: { naturalWidth: 1080, naturalHeight: 1920 } }); view.host.render(); assert.equal(field(view.host, checks[0]).props.disabled, true); view.host.unmount(); assert.ok(view.created.every(item => view.revoked.includes(item.url))); }
  finally { view.close(); }
});

test("unavailable or malformed approved shot metadata offers no generated request", async () => {
  for (const script of [{ text: "Approved narration", disclosure: "AI" }, { ...parent.script, blocks: null, shots: {} }, { ...parent.script, blocks: [null], shots: [null] }]) {
    const view = environment(collection(), { parent: { ...parent, script } });
    try { await view.host.settle(); assert.match(text(view.host.tree), /approved narration blocks and shot purposes are unavailable/); assert.equal(button(view.host, "Prepare generated scenes (no paid calls)").props.disabled, true); assert.ok(view.calls.every(call => call.method === "GET")); }
    finally { view.close(); }
  }
});

test("unknown submissions expose reconciliation without any resubmit or retry action", async () => {
  const saved = collection(run("UNKNOWN_OUTCOME", "VIDEO_SUBMIT")); saved.run.error_category = "UNKNOWN_POST_OUTCOME"; const view = environment(saved);
  try { await view.host.settle(); assert.match(text(view.host.tree), /Administrative reconciliation is required/); assert.ok(!elements(view.host.tree).some(node => node.type === "button" && /Generate|Resume/.test(text(node)))); await view.refresh(); assert.ok(view.calls.every(call => call.method === "GET")); }
  finally { view.close(); }
});

test("missing dependencies, stale prices and historical parents cannot start paid work", async () => {
  for (const kind of ["disabled", "gemini", "prices", "parent", "role"]) {
    const saved = collection(run()); const overrides = {};
    if (kind === "disabled") saved.dependencies.live_enabled = false;
    if (kind === "gemini") saved.dependencies.gemini_configured = false;
    if (kind === "prices") saved.profiles[0].payload.price_checked_at = "2000-01-01T00:00:00Z";
    if (kind === "parent") overrides.current = false;
    if (kind === "role") overrides.operator = false;
    const view = environment(saved, overrides);
    try { await view.host.settle(); assert.ok(!elements(view.host.tree).some(node => node.type === "button" && text(node) === "Generate selected scene images")); assert.ok(view.calls.every(call => call.method === "GET")); }
    finally { view.close(); }
  }
});

test("admin prices are blank until explicitly supplied, fresh, acknowledged and saved without generation", async () => {
  const saved = collection(); saved.profiles = []; const view = environment(saved, { admin: true });
  try { await view.host.settle(); assert.equal(field(view.host, "Image reservation ceiling").props.value, ""); assert.equal(field(view.host, "Silent clip reservation ceiling").props.value, ""); change(view.host, "Image reservation ceiling", "4.19"); change(view.host, "Silent clip reservation ceiling", "0.3"); change(view.host, "Scene price reference", "Verified offline fixture"); change(view.host, "Scene prices checked at", new Date(Date.now() - 60000).toISOString().slice(0, 16)); change(view.host, "I verified these exact scene ceilings", true); submit(view.host, 0); await view.host.settle(); assert.equal(view.calls.filter(call => call.method === "POST").length, 0); change(view.host, "Image reservation ceiling", "4.20"); assert.equal(field(view.host, "I verified these exact scene ceilings").props.checked, false); change(view.host, "I verified these exact scene ceilings", true); submit(view.host, 0); await view.host.settle(); const posted = view.calls.find(call => call.method === "POST"); assert.equal(posted.path, "influencers/creator/generated-visual-profiles"); assert.equal(posted.body.visual_config_version_id, "portrait"); assert.equal(posted.body.payload.image_usd_per_image, "4.20"); assert.equal(posted.body.payload.video_usd_per_second, "0.3"); assert.ok(posted.body.payload.price_checked_at.endsWith("Z")); assert.equal(view.calls.filter(call => call.path.endsWith("/execute")).length, 0); }
  finally { view.close(); }
});

test("quota and attempt notices distinguish reserved ceilings, unknown charges and retained spending", async () => {
  const saved = collection(run()); saved.run.jobs = [{ id: "attempt", block_id: "fact_one", stage: "IMAGE_GENERATE", status: "FAILED", attempt: 1, provider: "gemini", expected_max_cost: "4.20", actual_cost: null, retryable: true, retry_at: null, error_category: "GENERATION_FAILED" }];
  const view = environment(saved, { allowance: { remaining: 1, blockers: [], reservation_status: null } });
  try { await view.host.settle(); const shown = text(view.host.tree); assert.match(shown, /first paid image phase reserves this parent request’s video allowance/); assert.match(shown, /free trial/); assert.match(shown, /do not automatically refund quota or provider spend/); assert.match(shown, /Current video allowance remaining: 1/); assert.match(shown, /Image reservation maximum: US\$8.400000/); assert.match(shown, /silent-motion maximum: US\$3.000000/); assert.match(shown, /actual unknown/); assert.match(shown, /Configured \(access unverified\)/); }
  finally { view.close(); }
});
