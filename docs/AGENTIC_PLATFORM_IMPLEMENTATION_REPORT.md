# Agent organization and platform delivery

This release adds a bounded agent organization, story recommendations, destination media rules,
and a disabled-by-default Paddle entitlement foundation. It preserves the existing evidence,
tenant RLS, content/visual approvals, exact-post authorization and provider budget boundaries.
It does not claim fully autonomous publishing or completed external-provider acceptance.

## User journey

- **Create content** opens the story team instead of the detailed source-entry form.
- An influencer can have multiple categories, audience segments, places and content pillars.
- Supported official-source research runs through persisted supervisor, researcher, editor and
  independent validator steps. Recommendations include reasons, provenance and a next action.
- New missions can explicitly inherit a reviewed workspace research policy through an ADMIN
  action. Unsupported categories remain visible as missing source coverage.
- A current, verified proposal becomes a persisted sourced draft using existing workflow/QA
  infrastructure. Human content, visual and publication approvals remain separate.
- **AI team** shows capability contracts, measured research outcomes and missing dependencies.
- **Channels** shows destination size presets, guideline review dates and publishing limitations.
- **Plan & usage** shows server-enforced allowances and opens Paddle only when fully configured.

## Implementation

Migration **0022** adds immutable editorial profiles, persisted research cycles/attempts/proposals,
source coverage, workflow lineage and audit. It reuses the existing discovery, evidence, scoring,
WorkflowRun, SkillRun and CostEvent services. The supervisor cannot self-authorize publication.

Migration **0023** adds maintenance-enrolled billing accounts, tenant links, free/paid/owner slots,
versioned allowances, usage reservations, Paddle customer/subscription/checkout state and immutable
webhook receipts. Account locks guard concurrency. Signed provider events establish paid access;
browser callbacks cannot. Sandbox entitlements cannot fund real generation. Owner exemption uses
stable maintenance-bound IDs and leaves provider budgets and QA intact.

Platform profiles separate hard format constraints from editorial recommendations and current
documentation limitations. Validation inspects actual persisted media bytes. Rules and policy
hashes are rechecked at Instagram plan authorization and every dispatch attempt. Other platform
publishers are explicitly deferred, even if an offline format assessment passes.

## Validation record

Application commit **147f26e** was deployed to the hosted pilot on **2026-09-29**, with
schema **0023**. Verified results:

- **1,760 backend tests passed** against an empty, separate PostgreSQL database in isolated
  Linux containers, running the exact committed application image and source. The first run
  exhausted its 2 GiB container limit; the complete rerun used a 4 GiB limit and separate
  disk-backed disposable volumes and passed without an OOM. Existing hosted databases were
  never used by the test suite.
- Clean migrations, seed, persisted approval acceptance and community acceptance passed in a
  second isolated container/database run. Approvals in those demonstrations were simulated;
  they did not publish content.
- **289 frontend tests passed**; the Next.js production build and both deployment image builds
  passed. Ruff lint/format checks and mypy passed (133 application source files).
- **29 hosted HTTPS/API checks** passed, including schema readiness, role context, tenant
  rejection, the eight-skill registry, six destination profiles and owner fee exemption.
- **16 hosted ingress checks** passed, including public authenticated console access, restricted
  raw APIs, forged forwarding-header rejection and disabled social/Paddle behavior.
- Browser acceptance verified story-team entry, multiple saved categories, explicit reviewed
  policy adoption for a local test creator, unsupported-category action requests, agent KPIs,
  platform profiles and the hosted owner plan. No browser errors were observed in the local run.

The local and hosted live-source checks each fetched five actual BDNS records through a bounded
research cycle. The hosted cycle completed in about 9.4 seconds, with five persisted skill
attempts and 18 audit events. All five proposals were blocked by missing or unsuitable evidence
or eligibility. This verifies live discovery, persistence and the negative validation path; it
does **not** demonstrate a newly qualified live opportunity reaching approval. The positive
proposal-to-draft path is covered by deterministic fixture regression tests.

Focused regressions cover tenant isolation, quota races, webhook signatures/replay, sandbox
isolation, source provenance, stale profiles, invalid approvals, interruption/retry, platform
rules and browser session isolation. The concurrent Windows run started before a log-field
assertion correction: it finished with 1,753 passes, three platform-specific skips and four
failures using the old assertion. Its corrected logging module separately passed all ten tests.
The complete Linux result above ran the final committed code and had no failures or skips.

Public GitHub publication of this revision is pending explicit approval after automatic approval
review rejected the new public export. Hosted GitHub CI has **not** run for this revision. The
Linux/Docker verification above ran privately on the user-authorized server and is recorded
separately from hosted CI.

Independent reviews found and corrected sandbox-paid-access isolation, released-quota revision
recovery, proposal/version races, nullable action-request expiry and stale browser responses.
No real Paddle payment, paid model/video call or social post is performed by these tests.

## Hosted rollout

A quiesced schema-0021 database/assets backup was created and checked before migration. The
rollout validated exact image identities and authenticated readiness. Only the standalone Media
OS application/ingress containers were updated; its PostgreSQL container and the existing Growie
services were preserved. Exact running images were archived with checksums on the host; off-host
recovery remains pending.

The user-authorized named platform owner was resolved to stable principal and tenant IDs and
maintenance-enrolled with the owner exemption. The private audit receipt and database audit
record preserve this action. Subscription fees and content-unit caps are waived for that account;
provider spending budgets, evidence, QA and publication approval remain enforced. The hosted
pilot remains mock mode with payments, paid generation and social dispatch disabled.

To test, sign in at [mediaos.growie.ai](https://mediaos.growie.ai/), open **AI team**, and choose
**Find the next story**. Review dimensions and supported delivery status in **Channels** and the
owner exemption in **Plan & usage**. A blocked recommendation must be resolved or skipped; it
cannot be promoted by the supervisor.

## Remaining external acceptance

- **Meta:** approved app/account, scoped credentials, selected supported API version, callback and
  webhook setup, then controlled real publish/insights acceptance. Instagram carousel is the
  prepared transport; other networks and video publishing still need dedicated adapters.
- **Paddle:** merchant account, approved domain, matching environment/API and client tokens,
  exact USD49 monthly price, bound customer, webhook signing secret, sandbox lifecycle acceptance,
  commercial allowance sign-off, then explicit live enablement. No checkout is enabled by default.
- **AI/media:** provider credentials, account-specific voice/avatar permissions, reviewed prices
  and bounded spending policies. Existing mock mode remains the default. Live quality acceptance
  is separate from adapter tests and budget safeguards.
- **Research:** BDNS/BOE cover configured Spain business opportunities. Other countries/categories
  need reviewed connectors and mission coverage. Camara access remains a separate dependency.
- **Continuous operation:** the bounded worker is manually runnable. Production scheduling,
  monitored job execution and off-host operational recovery still need provisioning.
- Public signup, customer self-service billing enrollment/portal, and automatic cross-platform
  publishing are not represented as delivered by this release.

See [organization](AGENT_ORGANIZATION.md), [platform policies](PLATFORM_MEDIA_POLICIES.md),
[billing](BILLING.md), and [local development](LOCAL_DEVELOPMENT.md) for exact contracts and commands.
