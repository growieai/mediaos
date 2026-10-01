const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const { load, mount, elements, text, deferred } = require("./component-harness.cjs");
const id = n => `${String(n).padStart(8, "0")}-0000-4000-8000-000000000000`;
const creator = { id: id(1), name: "Test influencer", category_id: "business", language: "en", tone: "CLEAR", audience: ["Owners"], objective: "Useful stories", mission_id: id(2), influencer_version_id: id(3), character_config_version_id: id(4), visual_config_version_id: id(5), target_country: "ES", created_at: "2026-10-01T00:00:00Z" };
const session = { tenant: id(6), token: "offline-fixture", email: "fixture@example.test" };
function saved(row = creator) { return { schema_version: 1, influencer_id: row.id, configuration_version_id: row.character_config_version_id, target_country: row.target_country, language: row.language, character: { status: "REFERENCE_READY", has_reference: true, visual_config_version_id: row.visual_config_version_id, reference_sha256: "a".repeat(64), angle_coverage: [], persona: "Fictional", visual_policy: "Disclosed AI", direction: null }, voice: { status: "CONFIGURED", current: true, profile_id: id(7), voice_id: "test-choice", model: "mock" }, research: { status: "READY", country: "ES", notice: "Reviewed sources configured" }, dependencies: { character_generation_available: false, angle_library_available: false, voice_selection_available: true, live_media_enabled: false, elevenlabs_configured: false, heygen_configured: false } }; }
function exported(file, imports) {
  const source = fs.readFileSync(path.join(__dirname, "../app/studio", file), "utf8");
  const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText;
  const result = { exports: {} }; new Function("require", "module", "exports", compiled)(name => { if (name in imports) return imports[name]; throw new Error(name); }, result, result.exports); return result.exports;
}
const icons = { default: () => null };
const types = exported("types.ts", {});
const setupHelpers = exported("InfluencerSetup.tsx", { react: {}, "react/jsx-runtime": {}, "./Avatar": icons, "./Icons": icons, "./Modal": icons, "./CharacterStudio": { default: () => null }, "./VoiceChoices": icons, "./CreatorWizard": { targetCountries: ["ES", "IN"] }, "./types": types });
function data(rows = [creator], runs = []) { return { influencers: rows, overview: { workflows: runs }, creationEnabled: true }; }
function run(state = "AWAITING_APPROVAL", row = creator, n = 9) { return { id: id(n), influencer_id: row.id, state, title: "Exact saved story", updated_at: "2026-10-01T00:00:00Z", asset_version_id: id(10), research_version_id: id(11), qa_report_id: id(12) }; }
function view(handler = () => saved(), extra = {}) {
  const calls = [], actions = [];
  const props = { session, data: data(), creatorId: creator.id, operator: true, onSelect: value => actions.push(["select", value]), onCreate: () => actions.push(["create"]), onSetup: (value, stage) => actions.push(["setup", value.id, stage]), onContent: value => actions.push(["content", value]), onStory: value => actions.push(["story", value.id]), onChannels: value => actions.push(["channels", value]), onInsights: value => actions.push(["insights", value]), ...extra };
  const component = load("studio/CreatorHome.tsx", { "./types": { ...types, request: async (...args) => { calls.push(args); return handler(...args); } }, "./InfluencerSetup": setupHelpers, "./Avatar": icons, "./Icons": icons });
  return { host: mount(component, props), props, calls, actions };
}
function button(host, name) { const node = elements(host.tree).find(row => row.type === "button" && text(row).trim() === name); assert.ok(node, name); return node; }
function click(host, name) { const node = button(host, name); assert.ok(!node.props.disabled); node.props.onClick(); host.render(); }
test("empty home has one first action and no fabricated content or metrics", () => {
  const v = view(undefined, { data: data([]), creatorId: "" }); assert.equal(v.calls.length, 0); assert.equal(elements(v.host.tree).filter(row => row.type === "button").length, 1); click(v.host, "Create new"); assert.deepEqual(v.actions, [["create"]]); assert.ok(!text(v.host.tree).includes("Saved story")); v.host.unmount();
});
test("ready influencer has one primary topic action and all navigation stays read-only", async () => {
  const v = view(); await v.host.settle(); assert.equal(v.calls.length, 1); assert.equal(v.calls[0][2], "GET"); click(v.host, "Choose a story topic"); click(v.host, "Social accounts"); click(v.host, "View results"); assert.deepEqual(v.actions, [["content",creator.id],["channels",creator.id],["insights",creator.id]]); assert.equal(elements(v.host.tree).filter(row => row.type === "button" && row.props.className === "button primary").length, 1); v.host.unmount();
});
test("missing portrait gives honest text-story path without claiming media readiness", async () => {
  const value=saved(); value.character={...value.character,status:"REFERENCE_REQUIRED",has_reference:false,reference_sha256:null}; value.voice={status:"NOT_CONFIGURED",current:false,profile_id:null,voice_id:null,model:null}; const v=view(()=>value);await v.host.settle(); assert.match(text(v.host.tree),/not a generated face/);click(v.host,"Choose a story topic");assert.deepEqual(v.actions,[["content",creator.id]]);v.host.unmount();
});
test("portrait with no voice resumes the exact voice step before first story",async()=>{
  const value=saved();value.voice={status:"NOT_CONFIGURED",current:false,profile_id:null,voice_id:null,model:null};const v=view(()=>value);await v.host.settle();click(v.host,"Choose their voice");assert.deepEqual(v.actions,[["setup",creator.id,"Voice"]]);v.host.unmount();
});
for(const [state,action] of [["AWAITING_APPROVAL","Review your draft"],["APPROVED","Finish your content"],["BLOCKED","Continue your story"],["FAILED","Continue your story"]]) test(`${state} keeps saved work in review without granting publish readiness`,async()=>{
 const story=run(state);const v=view(undefined,{data:data([creator],[story])});await v.host.settle();click(v.host,action);assert.deepEqual(v.actions,[["story",story.id]]);assert.ok(!elements(v.host.tree).some(row=>row.type==="button"&&text(row)==="Publish now"));assert.match(text(v.host.tree),/Exact content review required/);v.host.unmount();
});
test("stories for another influencer cannot become this influencer's next step",async()=>{
 const other={...creator,id:id(20),name:"Other"};const v=view(undefined,{data:data([creator,other],[run("APPROVED",other)])});await v.host.settle();click(v.host,"Choose a story topic");assert.ok(!text(v.host.tree).includes("Exact saved story"));v.host.unmount();
});
test("fabricated or stale setup cannot expose a continue action",async()=>{
 for(const change of [{influencer_id:id(20)},{configuration_version_id:id(21)},{language:"es"}]){const v=view(()=>({...saved(),...change}));await v.host.settle();assert.match(text(v.host.tree),/saved influencer setup changed/);assert.ok(!elements(v.host.tree).some(row=>row.type==="button"&&text(row)==="Choose a story topic"));assert.ok(button(v.host,"Retry influencer"));v.host.unmount();}
});
test("switching influencer rejects captured actions and ignores a late setup",async()=>{
 const pending=deferred();const other={...creator,id:id(20),name:"Other",character_config_version_id:id(21),visual_config_version_id:id(22)};const v=view((_s,route)=>route.includes(other.id)?pending.promise:saved(),{data:data([creator,other])});await v.host.settle();const old=button(v.host,"Choose a story topic").props.onClick;v.host.render({...v.props,creatorId:other.id});old();assert.deepEqual(v.actions,[]);v.host.unmount();pending.resolve(saved(other));await v.host.settle();assert.deepEqual(v.actions,[]);
});
test("same-tenant principal change clears setup and blocks old customer actions",async()=>{
 const pending=deferred();let calls=0;const v=view(()=>++calls===1?saved():pending.promise);await v.host.settle();const old=button(v.host,"New story").props.onClick;v.host.render({...v.props,session:{...session,email:"different@example.test"}});old();assert.deepEqual(v.actions,[]);assert.ok(!elements(v.host.tree).some(row=>row.type==="button"&&text(row)==="Choose a story topic"));v.host.unmount();pending.resolve(saved());
});
test("revoked operator role blocks a captured creation action",async()=>{
 const v=view();await v.host.settle();const old=button(v.host,"New story").props.onClick;v.host.render({...v.props,operator:false});old();assert.deepEqual(v.actions,[]);assert.equal(button(v.host,"Choose a story topic").props.disabled,true);v.host.unmount();
});
test("refreshed workspace data invalidates a previously accepted setup action",async()=>{
 let calls=0;const pending=deferred();const v=view(()=>++calls===1?saved():pending.promise);await v.host.settle();const old=button(v.host,"Choose a story topic").props.onClick;v.host.render({...v.props,data:data()});old();assert.deepEqual(v.actions,[]);v.host.unmount();pending.resolve(saved());
});
