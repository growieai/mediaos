# Growie Media OS

**Create your AI influencer. Build a digital presence for your business or your clients.**
The public story now leads with this outcome, with the live pilot and upcoming video/social
capabilities distinguished. The [quality-first model strategy](docs/QUALITY_FIRST_MODEL_STRATEGY.md)
defines the first finished-video target, candidate providers, evaluation criteria and the
implementation gaps; it is not a claim that paid model quality has been demonstrated.

The public website now presents the product at `/`, proposed plan structure at `/pricing`,
and seven policy pages. `/login` leads to the server-authenticated `/app` workspace.
Public pricing remains under review: see the [unit economics and model strategy](docs/UNIT_ECONOMICS_AND_MODEL_STRATEGY.md)
before changing the existing billing contract or enabling checkout. The operator is Techizta
Services Private Limited, with support/privacy contact `info@techizta.com`.
See the [public site implementation report](docs/PUBLIC_SITE_IMPLEMENTATION_REPORT.md) for
the deployed revision, tests, auth acceptance and remaining commercial launch dependencies.

The primary interface is [Creator Studio](docs/CREATOR_STUDIO.md): select a category,
country and content language, review the suggested editorial and character direction, then
**Create influencer**. Its saved identity opens **Character library → Speaking voice → Topics**;
source passages are not part of influencer creation. **Suggest topics** offers up to five
qualified source-backed choices before **Create story** creates a carousel draft. The optional
one-action generation path remains available under Customize. Review factual content, exact
rendered media and the connected publishing package separately. **Insights** shows confirmed
posts and their saved platform observations; it invents neither posts nor engagement.
See [creator identity setup](docs/CREATOR_IDENTITY_SETUP.md) and the [progressive journey report](docs/PROGRESSIVE_CREATOR_JOURNEY_IMPLEMENTATION_REPORT.md)
for actual capabilities and remaining character/provider/social dependencies. Character directions
are template briefs in mock mode, not generated portraits or evidence. Country does not imply
ethnicity. [Content readiness](docs/CONTENT_READINESS.md) is guidance, not predicted virality.

Migrate through `0035` and seed, enable `ENABLE_EXTERNAL_CREATORS=true` for authenticated
creator setup, then rebuild/restart. The [agent organization](docs/AGENT_ORGANIZATION.md)
prepares sourced story recommendations from supported connectors, with versioned editorial
preferences, measured outcomes and independent validation. The manual source form remains optional.
Public signup remains deferred. [Paddle billing](docs/BILLING.md) is gated pending account setup
and live acceptance; no subscription charge occurs with the default configuration. Mock operation
needs no AI credentials; source discovery still requires a configured trusted ingestion identity.

The console's **AI team**, **Plan & usage**, and **Channels → Platform formats** screens show
current capabilities and dependencies. [Platform media rules](docs/PLATFORM_MEDIA_POLICIES.md)
check actual saved media and keep unsupported publishing integrations visibly deferred.

The latest follow-up adds [reviewed signed handoff delivery](docs/CONVERSION_DELIVERY.md),
administrator voice/budget setup and a [standalone deployment scaffold](docs/STANDALONE_DEPLOYMENT.md).
The earlier `42773ea` completion build passed [hosted tests, Docker and API acceptance](https://github.com/growieai/mediaos/actions/runs/35879186753).
Live provider/account/deployment acceptance remains separate from these offline checks.

The current branch includes [speaking-video setup and review](docs/SPEAKING_VIDEO.md),
[consent-aware manual handoff](docs/CONVERSION_TESTING.md), [optional real text generation](docs/REAL_MODEL_EXECUTION.md),
and [separately authorized Instagram posts, insights and replies](docs/SOCIAL_INTEGRATION.md).
The console reports missing credentials and budgets explicitly. See
[completion status](docs/MILESTONE_COMPLETION_REPORT.md) for what is locally verified and what
still needs live accounts. Paid calls and social integrations remain disabled by default.

Migration `0034` adds optional [Gemini images and Higgsfield illustrative video cutaways](docs/GENERATED_VISUALS.md).
Exact image review precedes animation, exact motion review precedes composition, and the existing
final video approval remains required. This flow shares media budgets and VIDEO allowances;
`GENERATED_VISUAL_LIVE_ENABLED` defaults off. Local verification is recorded separately from
paid quality and hosted deployment in the [implementation report](docs/GENERATED_VISUALS_IMPLEMENTATION_REPORT.md).

Migration `0035` adds [in-platform speaking voices](docs/VOICE_SELECTION.md): AI ranks a small
maintenance-reviewed collection against saved language, region and speaking style. Users hear
existing samples and save a recommended voice with **Save voice & continue**; provider IDs and
rate cards stay behind the application. Selection and playback do not trigger paid generation.
The [unit-economics calculator](docs/UNIT_ECONOMICS.md) separates dated reference prices,
explicit assumptions, spending reservations and observed charges. Unknown costs remain unknown;
it does not change subscription allowances or certify profitability.

For the proposed speaking-presenter direction, see [Video preview](docs/VIDEO_PREVIEW.md).
`python scripts/dev.py video-preview` creates a local silent MP4 concept with captions and cutaways;
it does not enable paid AI, speech generation or publishing.

For the prepared M0–M2 review flow and local startup, see [Testing guide](docs/TESTING.md).
For the current hosted profile → carousel → voice audition → final-video steps and real-provider
dependencies, use [Test your first creation](docs/CONTENT_AND_VIDEO_TESTING.md).
For rendered images and separate visual approval, see [Visual testing](docs/VISUAL_TESTING.md).

Standalone, multi-tenant internal media workflow. Growie is the first seed tenant and Sofía the first influencer. Character behavior comes from versioned database configuration.

Milestones 0/1 implement:
`SourceSnapshot → ResearchPack → ContentBrief → CAROUSEL revision → QA → AWAITING_APPROVAL → human approval → APPROVED`.

Every step, attempt, artifact and state change is persisted in PostgreSQL. M2 adds bounded official-source discovery, immutable raw snapshots, opportunity versions, verification, audience scoring and sourced drafts. M3 adds deterministic PNG rendering, visual QA, exact human visual approval and private ZIP export. Text workflows default to deterministic/mock with zero model cost; optional text/media providers require explicit configuration and budgets, with unknown actual charges recorded as unknown. A public post requires a connected account, exact separate authorization and an explicit dispatch action. No live post is claimed by local tests.

Baseline `a021ac1` remains frozen. Its M0/M1 invariants now pass in the M2 integration suite, including [hosted CI and container startup/approval acceptance](https://github.com/growieai/mediaos/actions/runs/35529691067). M2 development is isolated on `milestone-2-spain-intelligence`; Cámara access permission remains outstanding.

## Quick start

Prerequisites: Python 3.12+, Node 24+, Docker with Compose.

```bash
python scripts/dev.py setup
python scripts/dev.py up
python scripts/dev.py migrate
python scripts/dev.py seed
python scripts/dev.py test
python scripts/dev.py check
python scripts/dev.py dev
python scripts/dev.py acceptance
```

Public site: http://127.0.0.1:3000. Workspace: http://127.0.0.1:3000/app.
API: http://127.0.0.1:8000/v1/health.
Use [email/password sign-in](docs/USER_LOGIN.md) with an administrator-provisioned account.
Set `AUTH_PUBLIC_ORIGIN` consistently on API and console if using another origin. The hosted
sign-in screen is accessible from ordinary networks; protected data still requires membership.
Local bearer credentials remain in `.local/credentials.json` for internal tooling and advanced
access. Never commit them. OPERATOR creates/executes; APPROVER attests and approves exact revisions.

The acceptance command simulates separate operator/approver API requests and records evidence in `.local/acceptance-report.json`. It does not represent an actual person's editorial sign-off.

- [Local development](docs/LOCAL_DEVELOPMENT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Data model](docs/DATA_MODEL.md)
- [State machine and recovery](docs/WORKFLOWS.md)
- [Security and approval invariants](docs/SECURITY.md)

Production launch requires the deferred operational work described in the architecture document. Do not point this stack at Growie's existing databases or services.

## Spain intelligence (M2)

After migration and seed, use the console's Official-source intelligence section, or from `backend`:

```bash
.venv/Scripts/python.exe -m app.intelligence.cli ingest --source BDNS --query PYME
.venv/Scripts/python.exe -m app.intelligence.cli draft
.venv/Scripts/python.exe -m app.intelligence.acceptance
```

Use `.venv/bin/python` on WSL/Linux. The last command explicitly performs live official-source requests and simulated approver API calls. Normal tests use recorded fixtures and never contact government sites.

BDNS and BOE public API connectors are enabled. Cámara's recorded-page parser is implemented, but automated access is disabled because its published terms prohibit automation. Permission is needed before enabling live Cámara fetching.

See [M2 implementation report](docs/MILESTONE_2_IMPLEMENTATION_REPORT.md) for its results and remaining limitations. For Cámara permission, use the draft in [Cámara access request](docs/CAMARA_ACCESS_REQUEST.md); no email has been sent automatically.

## Render and review (M3)

After migration and seed, run `python scripts/dev.py visual-acceptance`. It verifies separate content
and visual approvals, checked PNG/ZIP output, stale-revision rejection and blocked claims, then leaves
a fresh render for your review. The report is `.local/visual-acceptance-report.json`; approvals in this
harness are simulations. The one-screen console previews every image and supports exact visual
approval and download. Downloading does not post anything.

The proposed Sofía portrait/reference pack was generated with Codex's built-in image tool and imported
as versioned configuration. Final appearance still needs your review. The application does not require
an AI key to render carousels. As requested, paid model calls stay disabled until you configure them;
Instagram stays disconnected until you connect an account. The structured-output runtime is opt-in
through an expiring tenant policy. See [Build plan](docs/BUILD_PLAN.md) for dependency gates.

## Delivery rehearsal (partial M6)

After migrating and seeding, an operator can run **Delivery preflight** below an approved render in
the console. It validates the exact approved caption and PNG files, then saves a `DRY_RUN_COMPLETE`
receipt. No account is connected and nothing is posted. A previous receipt does not authorize a
future post. Run `python scripts/dev.py delivery-acceptance` for the persisted acceptance simulation.
See [Delivery testing](docs/DELIVERY_TESTING.md) for the controls, limits and remaining dependencies.

## Reported metrics (partial M7)

The console can attach manual self-reported observations or explicitly synthetic fixtures to an
exact historically approved render. Counts remain immutable; unavailable values stay Unknown.
Two observations with matching definitions can produce a saved descriptive comparison, including
reported decreases. This does not fetch Instagram insights, infer causes or update editorial policy.
Run `python scripts/dev.py metrics-acceptance` after migration/seed to exercise the entire local
flow with clearly labelled fixture observations. See [Metrics testing](docs/METRICS_TESTING.md).

## Internal comment reply review (partial M8)

Manually submit a comment, select exact approved source excerpts and inspect a deterministic reply
draft with its own QA and human decision. Unknown requests require human review. Fixture comments,
unsupported claims and stale parent revisions cannot be approved. Every decision ends at a saved
draft; nothing is sent. Run `python scripts/dev.py community-acceptance` after migration/seed.
See [Community testing](docs/COMMUNITY_TESTING.md). No social account or paid AI key is needed.

## Reviewed video planning

Migrations 0025–0027 add exact provider submission recovery, immutable tenant-owned video
plans/steps/claims/approvals and one-shot structured model attempts. Script approval is separate
from parent content and final media approval. Mock mode and guarded tenant/evidence/spending
controls remain intact. See [video planning](docs/VIDEO_PLANNING.md) for contracts, states, API routes and
remaining real-quality acceptance.
