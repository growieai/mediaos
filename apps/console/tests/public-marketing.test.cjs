// Public pages are rendered offline: no account, model, checkout or tracking calls.
const assert = require("node:assert/strict");
const test = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const ts = require("typescript");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");

const appRoot = path.resolve(__dirname, "../app");
const cache = new Map();
function load(filename) {
  const absolute = path.resolve(appRoot, filename);
  assert.ok(absolute.startsWith(appRoot + path.sep));
  if (cache.has(absolute)) return cache.get(absolute);
  const source = fs.readFileSync(absolute, "utf8");
  const compiled = ts.transpileModule(source, { compilerOptions: {
    module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022,
  } }).outputText;
  const module = { exports: {} };
  new Function("require", "module", "exports", compiled)(specifier => {
    if (["react", "react/jsx-runtime"].includes(specifier)) return require(specifier);
    if (specifier.endsWith(".module.css")) return { default: new Proxy({}, { get: (_, key) => String(key) }) };
    assert.ok(specifier.startsWith("."), `No external runtime dependency: ${specifier}`);
    return load(path.relative(appRoot, path.resolve(path.dirname(absolute), specifier + ".tsx")));
  }, module, module.exports);
  cache.set(absolute, module.exports);
  return module.exports;
}
function render(filename) { return renderToStaticMarkup(React.createElement(load(filename).default)); }
const pages = ["marketing/MarketingHome.tsx", "pricing/page.tsx"];

test("public marketing renders without a session and has navigable landmarks", () => {
  for (const page of pages) {
    const html = render(page);
    assert.equal((html.match(/<main\b/g) || []).length, 1, page);
    assert.equal((html.match(/<h1\b/g) || []).length, 1, page);
    assert.match(html, /href="#main-content"/);
    assert.match(html, /<main id="main-content" tab[Ii]ndex="-1">/);
    assert.match(html, /aria-label="Main navigation"/);
    assert.match(html, /aria-label="Mobile navigation"/);
    assert.match(html, /<details class="mobileMenu"><summary aria-label="Open navigation">/);
  }
});

test("public navigation exposes only public content, login and explicit contact links", () => {
  const publicPaths = new Set(["/", "/pricing", "/login", "/privacy", "/terms", "/acceptable-use", "/refunds", "/cookies", "/security", "/ai-disclosure"]);
  for (const page of pages) {
    const html = render(page);
    const hrefs = [...html.matchAll(/\bhref="([^"]+)"/g)].map(match => match[1]);
    for (const href of hrefs) {
      if (href.startsWith("mailto:")) {
        assert.ok(href === "mailto:info@techizta.com" || href.startsWith("mailto:info@techizta.com?subject="), href);
      } else {
        assert.ok(href.startsWith("#") || publicPaths.has(href.split("#")[0]), href);
      }
    }
    for (const policy of [...publicPaths].filter(value => !["/", "/pricing", "/login"].includes(value))) {
      assert.ok(hrefs.includes(policy), `Policy reachable from ${page}: ${policy}`);
    }
    assert.ok(hrefs.includes("/login"));
    assert.match(html, /Techizta Services Private Limited/);
    assert.doesNotMatch(html, /<form\b|<iframe\b|<script\b|\bsrc="https?:\/\//i);
  }
});

test("homepage labels illustrative concepts and unavailable production capabilities", () => {
  const html = render("marketing/MarketingHome.tsx");
  assert.match(html, /Design illustration · not a generated result or published post/);
  assert.match(html, /ILLUSTRATIVE FORMAT PRESETS/);
  assert.match(html, /Live Instagram activation is pending/);
  assert.match(html, /No tool can promise a viral result/);
  assert.match(html, /Invitation-only pilot/);
  assert.match(html, /BDNS and BOE/);
  assert.match(html, /Early access uses mock generation by default/);
  assert.match(html, /cannot overrule a block/);
  assert.doesNotMatch(html, /trusted by \d|\d[,.]\d[kK]? followers|guaranteed viral/i);
});

test("unfinalized pricing is not a purchasable offer or unlimited usage claim", () => {
  const html = render("pricing/page.tsx");
  assert.match(html, /No public paid checkout is available yet/);
  assert.match(html, /Rates and limits are not yet an offer/);
  assert.match(html, /Final pricing, taxes, renewal terms and usage rules will be shown before any purchase/);
  assert.match(html, /There is no unlimited-generation promise/);
  assert.doesNotMatch(html, /\$\s*\d|USD\s*\d|paddle\.js|checkout\.paddle|Buy now|Start free trial/i);
  assert.doesNotMatch(html, /<button\b|<form\b/);
});
