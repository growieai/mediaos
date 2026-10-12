# Local development

The console root is the public marketing site. Use `/login` for an administrator-invited
account and `/app` for the protected workspace. Keep `AUTH_PUBLIC_ORIGIN` equal to the exact
browser origin and `INTERNAL_API_URL` equal to the server-side API address. The authenticated
page fails closed if the backend cannot validate the session. See [public site](PUBLIC_SITE_AND_LAUNCH_READINESS.md).

For the source-draft helper, run `python scripts/dev.py migrate` (migration `0020`), rebuild the
console and restart the API/console. No package, external service or credential is added. Keep
`AI_MOCK_MODE=true` to use the optional **Create content → Customize → I have my own source**
draft helper. Enter a story title, then choose **Generate draft → Use draft**. The
preview uses local templates. Its saved source is always test material and cannot be approved;
paste real source evidence into a new story for the normal publication workflow.

The current schema head is 0040. Run migrate and seed after updating this branch, then rebuild
and restart the API/console. Seed creates `.local/media` and `.local/social` for private bind mounts; no paid
profile or budget is seeded. On this prepared Windows host the standalone PostgreSQL service
uses port 55432 and `mediaos_dev`; the Docker example uses port 55433 and database `mediaos`.
These are different standalone environments. Keep the environment URLs consistent with the
chosen one and never substitute an existing Growie production URL.

The default creator journey is category + explicit country/language → complete preview and
optional appearance direction → **Create influencer** → **Character library / Speaking voice**
→ **Auto mode → Prepare my next story**, or **CEO mode → Your topic → Prepare this topic**.
CEO also offers **Suggest topics** followed by exact topic selection. The manual source form
is an explicit optional research path, not a requirement during identity creation. Mock character
suggestions are saved text directions, not generated face/angle assets. English and Spanish are
currently supported creation languages. Automatic factual topics still require reviewed
category/country coverage. An administrator configures its versioned default with
`POST /v1/organization/research-defaults`; chosen countries cannot inherit unrelated coverage.
The optional coordinated generation shortcut remains deterministic and starts no paid calls.
Topic selection uses the existing configured writing mode and its exact quota/provider guards.
See [identity setup](CREATOR_IDENTITY_SETUP.md) for the typed readiness contract and missing
self-service angle-library capabilities. [Speaking voice choices](VOICE_SELECTION.md) now use
maintenance-reviewed samples inside the application. Insights reads saved observations;
refreshing this view does not contact Meta.

Migration 0039 persists mode and preferred format in immutable editorial profiles and pins
them to research requests. Save an explicit choice before starting a new mode-aware request.
The console's four stages are **Review story → Final video/carousel → Post → Results**; reopening
a saved workflow restores the format from its original cycle/profile. Legacy requests remain
replayable with their original hashes and have no invented historical mode. Mode is separate
from the deterministic execution policy and never enables spending or approval.

To check this slice locally, run the existing migrate/test/check commands below. Focused
backend coverage is in `test_creation_intent_unit.py` and `test_creation_intent_integration.py`;
the latter uses only the configured disposable `mediaos_test` database and recorded source
transport. These checks do not fund providers, deploy a release or establish live video quality.
The source-backed draft remains separate from paid script/media generation and the exact human
review gates. A continuous automatic finished-video loop is not implemented.

`python scripts/dev.py check` includes the offline console behavior tests. In **Speaking voice**,
listen to the small shortlist and choose **Save voice & continue**. Customers do not supply provider
IDs or prices. Maintenance publishes current voice metadata and reviewed prices; an authorized
administrator separately configures an explicit expiring generation budget. Saving a voice does
not generate audio or video. Keep provider keys in the ignored environment file. Historical Sara
Martin notes remain in `characters/sofia/voice_selection.md`; a similarly named library voice is
not automatically substituted for an unavailable ID.

The new [signed handoff](CONVERSION_DELIVERY.md) requires an explicitly provisioned destination,
reviewed business/consent and separate outbound authorization. Keep `CONVERSION_DELIVERY_ENABLED=false`
for ordinary local testing. Its normal tests use signed synthetic HTTP responses. The
[standalone Linux scaffold](STANDALONE_DEPLOYMENT.md) is separate from this development environment.

For the speaking-video setup, keys, voice/rate profile, budgets and manual test sequence, see
[SPEAKING_VIDEO.md](SPEAKING_VIDEO.md). Keep `MEDIA_LIVE_ENABLED=false` until paid execution is
authorized. Pure provider tests use recorded HTTP responses; media-file tests use a local
synthetic clip. They do not prove a real provider's lip sync. FFmpeg/FFprobe are needed for
media encoding; Docker installs them. Normal mock text workflows still need no AI credentials.

For opt-in real text see [real model execution](REAL_MODEL_EXECUTION.md); for connected Instagram
setup see [social integration](SOCIAL_INTEGRATION.md). Keep all external flags off for local
fixture tests. The seed writes a separate server-only `.local/social-credentials.json`; never
paste that connector credential into the console. [Operations](OPERATIONS.md) covers an isolated
backup/restore rehearsal with PostgreSQL client tools and all application writers stopped.

The optional [generated visual flow](GENERATED_VISUALS.md) uses `GEMINI_API_KEY` and either a full
opaque `HF_API_KEY` or the legacy Higgsfield ID/secret pair. Keep
`GENERATED_VISUAL_LIVE_ENABLED=false` during ordinary development. Exact upload/public/output
host settings default empty and fail closed. No provider profile, price or budget is seeded.
Recorded adapter tests and local synthetic FFmpeg clips require no paid account. These tests
do not establish live image quality, identity consistency or provider video quality.

For M3 rendering, run migration and seed after pulling the visual-production branch. Setup/seed create
`.local/renders` as the current user; Compose refuses to auto-create that bind mount as root.
Run `python scripts/dev.py visual-acceptance` for persisted render/approval/ZIP checks. See
`VISUAL_TESTING.md` for the one-screen testing procedure. Native Windows/WSL use the same
standalone database and private render directory; no AI credentials are required in mock mode.

Use a fresh standalone database. No Growie production credentials or services are involved.

## Windows and WSL

Install Python 3.12+, Node 24+ and Docker Desktop with Compose. In PowerShell or WSL, run from the repository root:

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

On WSL use python3 if python is not configured. Make targets invoke the same commands.

Setup creates random local database passwords and installs the Python/frontend lockfiles. Existing non-placeholder .env files are preserved. PostgreSQL starts separately so migrations and seed complete before API/console use it.

Host tools use 127.0.0.1:55433. Containers receive postgres:5432 through explicit environment overrides. Console uses api:8000 inside Compose and 127.0.0.1:8000 when run on the host. This distinction is intentional.

The only required dependency for M0/M1 is PostgreSQL 18.4. Redis, object storage and Temporal are deferred until needed. Their absence does not weaken the PostgreSQL transaction/approval guarantees.

## Host application commands

```bash
cd backend
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
```

For WSL use .venv/bin/python. In another terminal:

```bash
cd apps/console
npm run dev
```

Full container maintenance is also available:
`docker compose run --rm migrate`, then `docker compose run --rm seed`, then `docker compose up -d api console`.

The seed reads the four Sofía Markdown files and runtime.json. Repeat it safely; changed character data creates a new immutable version.

## Creator workspace flow

Set `ENABLE_EXTERNAL_CREATORS=true` in the ignored local `.env` and restart the API to enable
authenticated creator setup. No AI/provider key is needed. The example keeps creation off for
deployments that have not enabled this feature.

1. Select **Sign in** and use an administrator-provisioned email/password account; see
   [user sign-in](USER_LOGIN.md) for account setup. Use `http://127.0.0.1:3000` consistently;
   a different origin must match `AUTH_PUBLIC_ORIGIN` on both API and console.
   Advanced access still accepts `tenant_id` and a human token from `.local/credentials.json`.
   OPERATOR creates, APPROVER reviews, and ADMIN can exercise both capabilities locally.
   Never use server-only INGESTOR or SOCIAL credentials in the browser.
2. Choose **Create new**, select a category, and enter name, audience, language, tone and mission.
   **Suggest with AI** and **Draft mission with AI** offer editable mock starter drafts without
   provider credentials. Choose a suggestion explicitly; only the final **Create new** saves it.
3. Under **Content studio**, choose **Create content** and submit source text with exact factual excerpts.
4. Open the saved story. A reviewer verifies the source; an operator generates the draft.
5. Inspect evidence, each slide, QA and readiness. Approve the exact content revision.
6. In **Design**, generate a current carousel, review each image and approve the exact render.
   Download requires both content and visual approval. Render generation may precede content
   approval; visual approval cannot.
7. **Channels** shows real account setup status. The story's **Publish** tab retains separate
   account, caption, image and dispatch checks. Connecting an account does not publish.

The readiness score is guidance, not a viral prediction. Portrait/voice generation remains
separate from creating an identity. See [CREATOR_STUDIO.md](CREATOR_STUDIO.md) for boundaries.

## Foundation API flow

1. Open .local/credentials.json locally. Enter tenant_id and the OPERATOR token in the console.
2. Submit a strict manual-source JSON request using the seeded influencer_id and mission_id.
3. Switch to the APPROVER token, inspect the source and enter an attestation comment.
4. Switch to OPERATOR and execute.
5. Inspect research, brief, carousel, QA and audit. PASS waits at AWAITING_APPROVAL.
6. Switch to APPROVER and approve or reject the exact displayed revision.

A one-fact request shape:

```json
{
  "influencer_id": "<seeded UUID>",
  "mission_id": "<seeded UUID>",
  "idempotency_key": "<unique key>",
  "source": {
    "source_type": "MANUAL",
    "origin": "internal:policy",
    "title": "Internal approval policy",
    "publisher": "Operations",
    "raw_content": "An OPERATOR cannot approve content.",
    "captured_at": "2026-09-20T00:00:00Z",
    "classification": "INTERNAL",
    "is_fixture": false,
    "evidence": [{"start": 0, "end": 35, "statement": "An OPERATOR cannot approve content."}]
  }
}
```

Use real supplied evidence for non-fixture submissions. For experiments mark is_fixture=true and expect BLOCKED. The captured timestamp must reflect your actual source capture.

## Verification and troubleshooting

Tests require TEST_DATABASE_URL and TEST_MIGRATION_DATABASE_URL, both naming mediaos_test. They rebuild only that explicitly disposable database's public/private schemas. Never point these variables at valuable data. Tests use real PostgreSQL and the restricted runtime role, not SQLite or a migration-role substitute.

Run migrations before readiness. An unknown token/tenant returns 401; missing role returns 403; invisible tenant resources return 404; invariant/idempotency/stale-revision conflicts return 409.

Python dependency refresh: uv pip compile pyproject.toml --extra dev --universal --generate-hashes -o requirements.lock, then review changes. Frontend uses npm ci with its committed lockfile.

On native Windows, keep rendering-test scratch paths short. Long pytest base paths plus nested
tenant/render/attempt UUIDs can exceed Windows path limits and surface as a render
`FileNotFoundError`. Create the parent first, then use a dedicated disposable child directory:

```powershell
New-Item -ItemType Directory -Path C:\mediaos\.tmp -Force | Out-Null
# From backend; pytest may clear this dedicated scratch directory on subsequent runs.
.venv/Scripts/python.exe -m pytest -q --basetemp=C:/mediaos/.tmp/tests
```

Do not use the repository, `.local`, private asset storage or a backup directory as `--basetemp`.

The acceptance harness writes .local/acceptance-report.json and leaves its workflows persisted for console inspection. It tests a real statement sourced from docs/SECURITY.md; approver API requests are simulated by the harness, not presented as a real person's approval.

Docker Desktop is required for container validation. Native PostgreSQL can run the same checks by overriding all four database URLs with a separate local server. The implementation session used that fallback; see the implementation report for actual test/build results.

## M2 operation

Run the existing migrate and seed commands again. Seed adds the source registry, seven Spain audience segments, a mission editorial policy and a separate INGESTOR credential. No new service dependency or AI credential is required. The API container mounts only the ingestion credential file read-only; run seed before starting it. Host PostgreSQL and container hostname rules above are unchanged.

From backend, use the platform-specific virtualenv Python:

```bash
.venv/Scripts/python.exe -m app.intelligence.cli ingest --source BDNS --query PYME
.venv/Scripts/python.exe -m app.intelligence.cli ingest --source BOE --since 2026-09-18 --until 2026-09-18 --query ""
.venv/Scripts/python.exe -m app.intelligence.cli draft
.venv/Scripts/python.exe -m app.intelligence.acceptance
```

The dates above are an explicit historical BOE example; choose the desired daily issue. A normal BDNS CLI request defaults to the last 20 days, one page, five records and 1.5-second source spacing. Supply --key to resume/replay a request. Use the one-screen console to inspect source versions, score each audience and create a sourced draft. Final approval uses the same approver identity and exact-revision controls as M1.

The opt-in live acceptance command uses current official responses and writes `.local/milestone-2-acceptance.json`. It creates an isolated verification tenant for controlled fixture changes/conflicts, preserving the real Growie approved workflow. Approver requests are a simulation, not an actual person's sign-off. Normal pytest runs use seven attributed/checksummed official fixtures and never require government websites. Fixtures remain ineligible for approval.

Internal APIs: GET intelligence/sources, GET intelligence/audiences, POST intelligence/ingestions, GET intelligence/ingestions/{id}, POST intelligence/ingestions/{id}/execute, GET intelligence/opportunities, GET intelligence/opportunities/{id}, POST intelligence/opportunities/{id}/evaluate, POST intelligence/opportunities/{id}/workflow, all under /v1. All require authenticated tenant context; writes require OPERATOR.

M0/M1 invariants and the M2 tests now pass in [hosted CI](https://github.com/growieai/mediaos/actions/runs/35529691067), including container builds, startup, migration, seed and approval acceptance through the running API. The Windows host still uses native PostgreSQL; its local launcher and prepared human-review flow are documented in TESTING.md. Live-source availability and programme windows can change; acceptance must fail rather than fabricate a qualifying opportunity.

## Visual and delivery testing

M3's [hosted verification](https://github.com/growieai/mediaos/actions/runs/35533385755) passed with
188 tests, clean migrations, frontend build, Docker startup and visual approval/export through the
console proxy. The Windows host continues to use the standalone native PostgreSQL instance.

Run migrate and seed again for migration 0004 and the local DRY_RUN target, then build/restart the
API and console. `python scripts/dev.py delivery-acceptance` exercises the content/visual approval
flow and the saved delivery rehearsal. No additional package, AI key or social account is required.
The report is `.local/delivery-acceptance-report.json`; approval requests in this harness are
simulations, and it leaves a fresh content/render revision for the user's review. See
[DELIVERY_TESTING.md](DELIVERY_TESTING.md) for manual and console-proxy instructions.

## Manual metrics foundation

Migration 0005 adds immutable metric subjects, snapshots and descriptive learning reports. No new
runtime package or external account is needed. Run migrate, seed, build and restart using the same
standalone infrastructure. `python scripts/dev.py metrics-acceptance` runs the existing approval,
render and delivery simulation followed by synthetic metric observations. Its report is
`.local/metrics-acceptance-report.json`. It never contacts a social platform, and does not label
fixture observations as real performance. [METRICS_TESTING.md](METRICS_TESTING.md) describes manual use.

## Internal reply review

Migration 0006 adds the separate community review records. Seed versions the optional community
policy; create a new workflow to use it. Existing workflows retain their original configuration.
Build/restart as usual. `python scripts/dev.py community-acceptance` composes the visual/delivery/
metrics acceptance with internal reply-review checks. Its report explicitly distinguishes internal
operator requests, synthetic controls and simulated approver calls; no external messages are sent.
No new dependency, secret or service is needed. See [COMMUNITY_TESTING.md](COMMUNITY_TESTING.md).


## Agent organization, platform rules and billing

Apply migrations through 0023 using the existing standalone database, rebuild the console and
restart the API. No new runtime package is required. **Create content** opens the story team;
**I have my own source** opens the existing detailed form. Edit multiple categories and content
pillars in **Editorial direction**. **AI team** reports skills, measured outcomes and dependencies.
**Plan & usage** shows server allowances; **Channels** lists platform presets and support status.

For offline verification, run the normal full suite. Focused checks are:

```powershell
cd backend
.venv/Scripts/python.exe -m pytest tests/test_organization.py tests/test_billing_integration.py tests/test_billing_unit.py tests/test_platform_integration.py tests/test_platform_policies.py
cd ../apps/console
npm test
npm run build
```

The PostgreSQL test suite resets only the explicit test database. Run test processes sequentially
against that database. Never use existing Growie infrastructure. Recorded source responses are
fixtures, not production evidence. Offline tests send no social post and take no Paddle payment.

Organization discovery uses the existing dedicated `INTELLIGENCE_TOKENS` mapping. Optional
`ORGANIZATION_TOKENS` supports the bounded operator CLI described in the organization guide.
Both contain server-only tokens. Leave AI mock mode, paid media and social flags at safe defaults.

Keep `BILLING_CHECKOUT_ENABLED=false` until [billing setup](BILLING.md) is complete. Paddle needs a
verified recurring price, account/customer binding, API key, raw webhook signing secret, approved
checkout domain and matching public client token. Configure these only in ignored local/private
server environment files. Sandbox acceptance remains separate from live payment approval.
Never put credentials into screenshots, committed docs or console UI.
# Curated speaking voices

Run migrations through 0035 before using the new voice-choice APIs. A maintenance operator
can publish a reviewed `CatalogImport` JSON document using the separate migration identity:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.voices.admin --tenant <tenant-uuid> --reviewed-catalog <private-reviewed-catalog.json>
```

The catalogue file must contain observed metadata, current reviewed USD rates and an expiry
within seven days. It must stay private/ignored; it is not a browser request. The maintenance
role must bypass RLS, as with existing administrative seeds. Runtime/customer roles cannot
publish catalogues. Collect metadata through the bounded `ElevenLabsVoiceCatalog` adapter
from an authorized provider origin; never weaken an account's IP restriction or silently
generate auditions when discovery fails. The normal tests use explicitly synthetic or
labelled recorded metadata and make no live or paid provider calls.

For first-portrait generation in standalone hosting, configure the separate private
runtime file with `GEMINI_API_KEY` and explicitly enable
`CHARACTER_GENERATION_LIVE_ENABLED` in the deployment file. Run deployment preflight
before restarting the API. This still requires a platform-reviewed generation price
policy and an unexpired tenant media spend policy through the existing guarded
administrator functions. Do not copy other provider keys into that runtime file.
Defaults and mock text remain credential-free. Startup and appearance refresh create
no jobs. **Generate portrait** requires explicit consent to the current customer offer;
private provider reservations and budgets remain server-side. The enrolled platform-owner
workspace has an included offer; ordinary customer portrait pricing is not configured yet.

In the influencer setup, users listen to private existing samples and save a reviewed voice.
Portrait-free browsing is supported; saving requires the current real reference. Successful
selection is not a generated-narration audition. FFmpeg/ffprobe validate downloaded MP3s,
which are bounded to 4 MB and 120 seconds. Cached samples are private under the media storage
root, tenant and catalogue version; stale catalogues cannot serve them. Automated cache-file
retention/eviction is not implemented yet and needs maintenance before broad catalogue rollout.
