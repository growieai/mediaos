# Public website, login boundary and pricing research

Verified on **2026-09-29**. Deployed application source:
`77384938689a4202cf69d16daeb0b26e7e975487`.

The console was subsequently updated to `70eb1629801a6ab712d23cdc06a6ff9d7d4822ea`
on the same date. The API remains at the above revision. See the positioning follow-up
below; the original implementation and verification evidence is retained as historical evidence.

## Delivered

- Public product homepage with eight agent roles, workflow explanation, labeled design
  illustrations, supported format guidance, FAQs and early-access contact.
- Public pricing page that makes the proposed structure clear without selling an unapproved
  $49 offer or enabling checkout. Existing enrolled billing contracts are unchanged; owner
  and unenrolled screens explicitly mark the proposal as provisional.
- Terms, Privacy, Acceptable Use, Billing/Refunds, Cookies, Security and AI Disclosure pages.
  Operator: Techizta Services Private Limited. Public contact: `info@techizta.com`.
- A dedicated `/login` page and server-validated `/app` workspace. A forged cookie cannot
  render product UI. Revoked/expired access redirects to sign-in; authentication outages
  fail closed. API tenant/role authorization remains independent.
- Compatible legacy invitation fragments; new invites and resets use `/login#setup=…`.
  Existing accounts and passwords were preserved.
- Public metadata, OG image, icon, sitemap and robots rules. Private pages remain no-store
  and noindex. No advertising, analytics, external fonts or paid-provider scripts added.
- A sourced [unit economics/model decision document](UNIT_ECONOMICS_AND_MODEL_STRATEGY.md)
  separating actual published supplier prices from planning assumptions and unmeasured quality.

## Main files

| Area | Files |
| --- | --- |
| Marketing/pricing | `apps/console/app/page.tsx`, `marketing/*`, `pricing/page.tsx` |
| Policies | `app/policies/*`, `app/[policy]/page.tsx` |
| Authentication | `app/app/page.tsx`, `app/auth/*`, `app/login/*`, `studio/CreatorStudio.tsx`, `studio/types.ts`, `backend/app/auth_admin.py` |
| Metadata/security | `app/layout.tsx`, `icon.svg`, `opengraph-image.tsx`, `robots.ts`, `sitemap.ts`, `next.config.ts` |
| Pilot pricing wording | `studio/Billing.tsx` |
| Regression coverage | `tests/public-auth-boundary.test.cjs`, `public-marketing.test.cjs`, `public-policies.test.cjs`, `agent-organization.test.cjs`, `backend/tests/test_browser_auth_unit.py` |
| Documentation | README, architecture, local development, security, user login, launch readiness and economics |

Paths without a prefix in this table are within `apps/console`. Next.js generated local
`apps/console/AGENTS.md` and `CLAUDE.md`; its bundled framework instructions are retained.
No runtime dependency or database migration was added. Schema head remains **0023**.

## Verification

- **1,762 backend tests passed** in an isolated Linux Docker/PostgreSQL environment against
  the exact committed source. The run migrated an empty test database through 0023. It used
  separate containers, network, credentials and volumes; no hosted application data was tested
  destructively. One upstream AnyIO alias deprecation warning; no failures or skips.
- **320 frontend tests passed**, including 22 new authentication tests, four public marketing
  tests, three policy/route tests and two provisional billing-display tests.
- Ruff lint and formatting passed; mypy passed across 133 backend source files. Frontend
  TypeScript and production builds passed locally and in the release Docker build.
- Production npm audit reported **zero known vulnerabilities** at verification time. This is
  an npm advisory check, not a claim that every layer has undergone a security audit.
- Independent application and deployment reviews reported no material findings.
- Local production-build browser checks passed for desktop and 390px mobile: homepage,
  pricing, privacy, navigation, FAQ expansion, keyboard skip link and no horizontal overflow
  or browser console errors. Hosted browser reinspection was unavailable because the CUA
  browser provider disconnected; it is not represented as a completed hosted visual check.
- **111 hosted HTTPS/API/ingress checks passed:** 47 public routes/metadata/auth-boundary,
  19 temporary-account setup/login/logout/revocation/CSRF/tenant checks, 29 existing platform
  contracts and 16 ingress/provider-gate checks. Valid cookie sessions opened `/app`; missing,
  forged and revoked sessions were redirected. Unknown public routes returned 404.
- Both temporary verification accounts were revoked. The first attempt hit a Windows private
  folder permission error before setup; its cleanup still ran. The separate successful retry
  completed all 19 checks and unconditional revocation. No editorial content was created,
  approved or published during these authentication checks.
- Real paid generation, checkout and social transport remain disabled. Existing owner fee
  exemption, mock mode, RLS, approvals and tenant authorization remain effective.

## Deployment and recovery evidence

The application was quiesced for a database/private-assets backup. The PostgreSQL archive
listing, all tar payloads and streaming checksums were verified before activation. This was
a backup-integrity check, not a new restore rehearsal. Images were pinned and checked against
the source revision; the unchanged schema was verified before and after the idempotent migration.

- API: `sha256:22e7d9116317de298737a07c7b8e7d7d4393a559f34afd8313f0bd40c452aaab`
- Console: `sha256:09fc442ccd61a530f82acf9a408e3831f5988d863245f4f24cdc2530f3b9f034`

The exact app and infrastructure images are also archived on the host, SHA-256
`7ba3bf135a11a274686bfa1907fbf6ce57d5c688ed5daa55d51bff6a73556e9d`, 549,012,655 bytes.
There is no off-host copy yet. Media OS PostgreSQL remained running; the three pre-existing
Growie staging containers retained their four-day uptime. Only Media OS API, console and
ingress were replaced. Authenticated readiness, expected contracts and trusted hostname TLS
passed afterward.

Hosted GitHub CI for this release has **not run**. Automatic approval review previously rejected
export of the newer platform source/history to the public repository because earlier public
branch permissions did not cover it. Private deployment to the already-authorized server is
separate. No public push was used to bypass that restriction.

## How to test

Open `https://mediaos.growie.ai/`, inspect Pricing and the footer policies, then choose Sign in.
Use the existing invited account. Directly opening `/app` without a valid session returns to
`/login`. Sign-out revokes the session. There is no public signup or payment action.

For local verification, use the normal documented `python scripts/dev.py` workflow with the
standalone database, then `npm test`, `npm run typecheck` and `npm run build` in `apps/console`.
The exact browser origin must match `AUTH_PUBLIC_ORIGIN`; the server-only API address belongs
in `INTERNAL_API_URL`. See [local development](LOCAL_DEVELOPMENT.md).

## Remaining commercial work

This is a deployed public website and authenticated pilot, **not an unrestricted paid launch**.
Final prices, measured real-media quality/costs, licensed provider access, Paddle and social
acceptance, legal/business details and market-specific policy review, support-email operation,
off-site recovery and alerting remain separate gates. See
[launch readiness](PUBLIC_SITE_AND_LAUNCH_READINESS.md) for the complete list.

No Wan model has been downloaded or benchmarked; no commercial quality or profitability claim
is established by supplier pricing alone. The cost model recommends evaluating a $49 editorial
tier plus metered premium video against a higher ten-video bundle before approving a public price.

## Positioning follow-up: create your AI influencer

Console source `70eb1629801a6ab712d23cdc06a6ff9d7d4822ea` is deployed. The public
homepage now leads with **Create your AI influencer** and **Build a digital presence for
your business or your clients**. The FAQ, page title, social-share image and README use
the same creation wording. The product journey covers identity, content, review, social
delivery and learning, with current availability shown beside the vision.

The hero includes the existing fictional Sofía portrait in a **static concept storyboard**.
Its caption explicitly says it is not a generated video or published post. The original
2,137,617-byte PNG is served unchanged; SHA-256
`93255d07d569fd4c27c9f99f5d98bd3745462e10c3f5d8265a0a40ab95043572`.
The runtime reference pack's proposed approval status is unchanged. The image is served
as a static Next.js import without a runtime image-cache write. Its roughly 2.1 MB transfer
is a documented performance tradeoff; build-time optimized variants remain future work.

Verification of this follow-up:

- **322 frontend tests passed**, including six marketing checks. Production Docker build
  and TypeScript checks passed against the exact committed source. A post-build label-display
  command initially used incorrect Go-template syntax; the build succeeded, the helper was
  corrected, and the activation independently validated the actual image's revision label.
- **83 hosted checks passed**: 54 public-page/metadata/asset/auth-boundary checks plus
  29 existing authenticated platform contracts. This includes the exact new headline, static
  portrait hash, anonymous/forged workspace denial, cross-tenant API denial, mock mode and
  disabled checkout/social flags. No provider generation or publishing was exercised.
- Independent application and deployment review found no remaining material findings.
  The rollback guard was corrected before activation to cover the configuration-swap window.
- Only the console was replaced. API, Media OS PostgreSQL, ingress and the three existing
  Growie staging containers retained their IDs, images and start timestamps. Schema remains
  **0023**; no backend, migration, role, approval, entitlement or secret change was made.
- New console: `sha256:495c687f404f7c89297d0da668d26c12cce6d2dc26b39b04d276f1bb51b967f9`.
  Previous image and private deployment configuration are retained for recovery. The host
  receipt records verification at `2026-09-29T15:35:22Z`.
- The prior backend suite results above were not rerun for this frontend-only follow-up.
  Fresh browser visual inspection was unavailable because the browser provider was
  disconnected; SSR/build/hosted HTTP verification is not a fresh visual certification.
  Hosted GitHub CI remains pending the previously requested public source/history approval.

The [quality-first strategy](QUALITY_FIRST_MODEL_STRATEGY.md) now identifies provider
candidates, a blind comparison and acceptance criteria, actual creative-copy/composition
gaps, and a cost-per-accepted-output measurement plan. This is researched guidance, not
a completed model benchmark. No paid provider was enabled or invoked, no model default
was promoted, and no generated video quality claim is established by this marketing change.
