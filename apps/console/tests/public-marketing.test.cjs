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
    if (specifier === "next/image") return { default: ({ src, alt, unoptimized }) => {
      assert.equal(unoptimized, true, "Static concept must not need a writable image optimizer cache");
      return React.createElement("img", { src: src.src, alt });
    } };
    if (specifier === "./sofia-concept.png") return { default: { src: "/_next/static/media/sofia-concept.png", width: 1122, height: 1402 } };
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
    const hrefs = [...html.matchAll(/<a\b[^>]*\bhref="([^"]+)"/g)].map(match => match[1]);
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
  assert.match(html, /Static AI character concept · not a generated video or published post/);
  assert.match(html, /ILLUSTRATIVE FORMAT PRESETS/);
  assert.match(html, /Live Instagram activation is pending/);
  assert.match(html, /No tool can promise a viral result/);
  assert.match(html, /Invitation-only pilot/);
  assert.match(html, /BDNS and BOE/);
  assert.match(html, /Early access uses preview generation by default/);
  assert.match(html, /cannot overrule a block/);
  assert.doesNotMatch(html, /trusted by \d|\d[,.]\d[kK]? followers|guaranteed viral/i);
});

test("outcome-led influencer and video vision keeps current availability beside the hero", () => {
  const html = render("marketing/MarketingHome.tsx");
  const hero = html.match(/<section class="hero">([\s\S]*?)<\/section>/)?.[1];
  assert.ok(hero);
  const headline = hero.match(/<h1>([\s\S]*?)<\/h1>/)?.[1].replace(/<br\s*\/?\s*>/g, " ").replace(/<[^>]+>/g, "");
  assert.equal(headline, "Create your AI influencer.");
  assert.match(html, /What does it mean to create an AI influencer\?/);
  assert.doesNotMatch(html, /hire an AI influencer|employment service|talent booking/i);
  assert.match(hero, /your business or your clients/);
  assert.match(hero, /next video, carousel and social post/);
  assert.match(hero, /Live video and social publishing are not enabled yet/);
  assert.match(hero, /Static AI character concept/);
  assert.match(hero, /<img src="\/_next\/static\/media\/sofia-concept.png" alt="Static AI-generated concept portrait of Sofía, a fictional influencer"/);
  assert.doesNotMatch(hero, /<video\b|<button\b|\bautoplay\b/);
  const journey = html.match(/<ol class="journeyStrip"[^>]*>([\s\S]*?)<\/ol>/)?.[1];
  assert.ok(journey);
  assert.equal((journey.match(/<li>/g) || []).length, 5);
  assert.match(journey, /Carousels today · video ahead/);
  assert.match(journey, /Live activation pending/);
  assert.match(journey, /Connected insights pending/);
  assert.match(html, /Dedicated agency client administration, client billing and approval portals are not included/);
});

test("marketing concept preserves the original fictional character asset bytes", () => {
  const crypto = require("node:crypto");
  const concept = fs.readFileSync(path.join(appRoot, "marketing/sofia-concept.png"));
  const canonical = fs.readFileSync(path.resolve(appRoot, "../../../characters/sofia/references/v1/portrait.png"));
  assert.equal(crypto.createHash("sha256").update(concept).digest("hex"), "93255d07d569fd4c27c9f99f5d98bd3745462e10c3f5d8265a0a40ab95043572");
  assert.deepEqual(concept, canonical);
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
