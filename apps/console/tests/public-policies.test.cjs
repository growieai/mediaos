const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const root = path.resolve(__dirname, "../app");
function load(file) {
  const absolute = path.resolve(root, file);
  const compiled = ts.transpileModule(fs.readFileSync(absolute, "utf8"), { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText;
  const result = { exports: {} };
  new Function("require", "module", "exports", compiled)(name => {
    if (["react", "react/jsx-runtime"].includes(name)) return require(name);
    if (name === "next/navigation") return { notFound() { throw new Error("NOT_FOUND"); } };
    if (name === "next/link") return { default: props => React.createElement("a", props) };
    if (name.endsWith(".module.css")) return { default: {} };
    assert.ok(name.startsWith("."), "Unexpected external dependency: " + name);
    const target = path.resolve(path.dirname(absolute), name);
    return load(target + (fs.existsSync(target + ".ts") ? ".ts" : ".tsx"));
  }, result, result.exports);
  return result.exports;
}
const { policies, legalIdentity } = load("policies/content.ts");
const route = load("[policy]/page.tsx");
test("all policy routes resolve to readable public pages with working section links", async () => {
  assert.equal(policies.length, 7);
  assert.equal(new Set(policies.map(value => value.slug)).size, policies.length);
  for (const policy of policies) {
    const html = renderToStaticMarkup(await route.default({ params: Promise.resolve({ policy: policy.slug }) }));
    assert.equal((html.match(/<main\b/g) || []).length, 1);
    assert.equal((html.match(/<h1\b/g) || []).length, 1);
    assert.match(html, /Techizta Services Private Limited/);
    assert.match(html, /mailto:info@techizta.com/);
    assert.ok(html.includes(legalIdentity.version));
    for (const link of html.matchAll(/href="#([^"]+)"/g)) assert.ok(html.includes(`id="${link[1]}"`), link[1]);
    assert.doesNotMatch(html, /<script\b|<iframe\b|<form\b/);
    const metadata = await route.generateMetadata({ params: Promise.resolve({ policy: policy.slug }) });
    assert.equal(metadata.alternates.canonical, "/" + policy.slug);
  }
});
test("unknown and product slugs cannot be rendered through the public policy route", async () => {
  for (const name of ["app", "studio", "billing", "workflow-runs", "made-up-policy"]) await assert.rejects(() => route.default({ params: Promise.resolve({ policy: name }) }), /NOT_FOUND/);
  assert.equal(route.dynamicParams, false);
  assert.deepEqual(route.generateStaticParams().map(value => value.policy).sort(), policies.map(value => value.slug).sort());
});
test("public sitemap excludes private workspace and sign-in", () => {
  const items = load("sitemap.ts").default();
  assert.deepEqual(items.map(value => new URL(value.url).pathname).sort(), ["/", "/pricing", ...policies.map(value => "/" + value.slug)].sort());
  const robots = load("robots.ts").default();
  assert.ok(robots.rules.disallow.includes("/app"));
  assert.ok(robots.rules.disallow.includes("/login"));
});
