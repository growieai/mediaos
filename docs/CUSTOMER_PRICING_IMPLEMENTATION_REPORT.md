# Customer pricing and private generation costs

Implementation snapshot: local regression verification complete; authenticated hosted
diagnosis and rollout verification pending. This status is not launch acceptance.

## Behavior

Customer journeys show plan allowances and customer-facing offers. Operational provider
rates, spending ceilings, reservations, charges, usage receipts and request identifiers
are excluded from product API responses, including nested generated-scene manifests.
The platform owner sees the same product projections. Separate internal financial controls
require the database-proved stable account owner plus ADMIN permission.

The approved USD 49 per additional influencer/month and ten videos/ten carousels remain
unchanged. The internal calculator now targets 70% modeled contribution, a stricter floor
than provider-only gross margin because fees, modeled losses and operations are included.
Proposed minimum prices round upward to cents and remain unavailable with missing, stale
or infeasible assumptions. They never alter the catalog, invoice a customer or authorize
generation. Existing invoices and generation reservations remain distinct from proposals.

## Database and consent

Migration `0038_customer_price_boundary` adds:

- `billing_platform_operator()`: authenticated stable exempt-account owner plus tenant ADMIN.
- A tightened provider-policy trigger retaining only exact maintenance-curated voice selection.
- Commercial guards on paid character creation and reservation for enrolled customers.
- `start_customer_character_run()`: opaque offer consent; atomic server-derived reservation,
  current-policy locks, exact tenant ownership and preserved idempotent replay limits.

Existing forced RLS, immutable revisions, retained uncertain outcomes and protected human
approval remain intact. Product projections retain exact original approval hashes; they do
not compute a new approval hash from the redacted display manifest. The public video plan
request also derives private limits server-side and preserves the original limit on replay.

Customer portrait retail pricing/allowance is not configured. Generation is included only
for the explicitly enrolled platform-owner workspace; other customers fail closed instead
of being given an invented fee or credit. Authorized portrait import remains available.
The owner exemption never waives provider budgets, evidence, QA or human approval.

## Files and validation

Changed areas: billing response projections; character DTO/service/routes; video consent;
text/media/visual/workflow/research/community/delivery API projections; internal economics;
creator, source, appearance, script, media and billing console views; corresponding tests.
Architecture, data model, workflows, billing, security and character/economics docs updated.

Completed validation:

- 842 console tests, TypeScript and the final Next production build passed (15 pages).
- Full backend suite: 3,198 passed, three Windows filesystem skips, two deprecation
  warnings in 1,090.25 seconds. The full run rebuilt the isolated `mediaos_test` schema
  from zero through migration 0038 and seeded isolated test tenants.
- 170 offline privacy/onboarding/source tests passed; 79 pure economics tests passed.
- Backend Ruff/format checks and mypy over 171 application modules passed.
- The repaired backend regression group passed 120 tests, rebuilding the isolated
  `mediaos_test` schema from zero through migration 0038. Legacy internal-accounting
  fixtures retain exact UUID/Decimal accounting checks separately from public DTOs.
  A short Windows test-temp path avoids the platform filename limit.
- 120 offline security/privacy/economics checks passed inside the built Linux API image,
  including the three filesystem cases skipped on Windows. No provider credentials or
  production database were available to that container.
- Independent review findings fixed: retained script/scene lineage, nested cost receipts,
  story/research attempts, ingestion telemetry and mock preview DTOs. Recheck found no
  remaining material issue; static deployment review is not proof of an actual rollout.

The final database suite also includes a persisted public API script review → media request
→ scene preparation contract check, cross-tenant/role denial, old SQL bypass attempts,
stale/equal-priced offers, idempotency and unchanged customer subscription terms.
No real provider generation, customer payment or social publishing is performed by tests.

## Workspace recovery and rollout status

The user reported a protected workspace bootstrap failure on the existing hosted release.
Credential-free checks found healthy public routing and console-to-API connectivity; they
do not establish that all authenticated workspace requests succeed. The root cause remains
unconfirmed. The diagnostic using the existing server-side admin token requires explicit
permission after automatic approval review rejected reading/reusing that credential.

The unavailable-workspace screen now offers Sign out as well as Retry workspace. A failed
bootstrap cannot trap an authenticated account in a login redirect loop. Sign-out clears
local state immediately, revokes the same-origin cookie session, and redirects only after
confirmed revocation; failures retain a sign-out retry. Late bootstrap responses cannot
restore data. Five new regression cases and the focused 117-test frontend group passed.
This recovery improvement is not represented as a fix for the unconfirmed server request.
An independent read-only review found no material issue in the recovery transition.

The last verified hosted service uses schema 0037. Candidate Docker builds are preparation
only; migration 0038, activation and signed-in customer verification have not been performed.
The final candidate API and console images built successfully from committed source
`1d8a3a0ef58fdc537f9a698f380f087a7117e90c`, including workspace sign-out recovery.
The source archive SHA-256 is
`ef293a4a6ba5e93781c777372020fd50cf34640df056402381788c63cdc371a9`.
Building these private images did not change running services. Hosted CI has not been
verified for these new commits; no public Git push was performed for this slice.

## Remaining commercial dependencies

Live Paddle merchant/catalog/webhook acceptance, a reviewed customer portrait offer,
authoritative provider charge reconciliation and accepted real output quality remain
required. The USD 49 package has not been proven to deliver 70% margin under full usage;
modeled minimums are internal decision inputs, not new customer prices. No new paid call,
customer charge or publishing capability is activated by this slice.
