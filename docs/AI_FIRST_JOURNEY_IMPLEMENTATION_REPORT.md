# AI-first creator journey

Status: application code verified and privately deployed. Influencer creation and a live official-source Business/Spain carousel were demonstrated without topic or source entry, reaching QA PASS and human review. Broader category coverage, real provider output, checkout and publishing acceptance remain incomplete.

## User journey

1. Choose a category. The console prepares a complete named influencer direction: audience, language, tone and editorial mission. Review the preview and press **Create influencer**. All manual fields live under optional **Customize**.
2. Press **Generate stories** for the saved influencer. With configured official research, one server request discovers, verifies, ranks, selects and drafts a story, then runs QA. The resulting exact workflow opens for human review. No topic, source title or publisher entry is required in this supported path.
3. Review the carousel before approving it. Design, video-script approval, voice acceptance, final-video approval and publishing permission retain their separate guards.
4. Video planning starts from the saved brief and current allowance. A customer trial supports up to 15 seconds; a paid influencer supports up to 30 seconds. Complete evidence and disclosure must fit the allowance. The system reports a revision requirement instead of cutting factual qualifiers.

The preview and coordinated carousel currently use zero-cost deterministic/template execution. This is an orchestration improvement, not a claim that a live portrait, voice or talking video was generated. Creator creation never initiates checkout. Customer entitlement remains server-controlled.

## Research defaults and coordinator

`POST /v1/organization/story-generations` takes `creator_id`, a tenant-scoped `idempotency_key` and an optional topic. It persists `execution_mode=DETERMINISTIC` in the existing immutable research cycle. Both the runner and a database trigger prohibit paid text execution for that bound carousel. An advisory lock and exact proposal binding prevent concurrent selection of different stories for one operation.

Selection uses current verified sources, exact fact spans/checksums, source freshness, unresolved conflicts, policy, application window and audience ranking. Binding and QA recheck the authoritative invariants after selection. Replay returns or resumes the pinned workflow; it never approves it. A changed request with the same key conflicts.

Responses are typed: `READY_FOR_REVIEW`, `NEEDS_INPUT`, `RETRY_WAIT` or `FAILED`. Only exact `AWAITING_APPROVAL` yields `READY_FOR_REVIEW`. Missing coverage, configuration, exhausted allowance and stale evidence return actionable blockers. The console retains keys after interruption/backoff, discards late responses after workspace/direction changes and refreshes profiles after server default adoption.

The server's checkpoints and keyed replay are durable. The current modal retains its operation key while mounted; reopening the modal exposes saved cycles in the optional recovery controls. Browser reload does not automatically restore a coordinated generation key. A deliberate new search is a new operation and can consume another allowance. Automatic scheduling remains deferred.

`POST /v1/organization/research-defaults` lets an administrator approve a versioned category/country default with an exact owned policy and audience segments. A new creator can inherit only a unique, current, compatible binding. Explicit geography and audience choices are preserved. Unsupported categories do not inherit an unrelated country's grant policy. Profile reads expose readiness without configuration writes.

## Payment and final-media boundaries

Planning receives a read-only, server-derived allowance snapshot. New plans pin that snapshot; historical plans retain their previous validator behavior. Paid script calls recheck the live allowance. Provider budgets, customer units and subscriptions are separate controls; separate text and media limits do not constitute a single combined spending promise.

Definite pre-presenter timeline/duration failure is persisted and audited. Recovery preserves provider costs and rejects release when a provider job is running or uncertain, or an avatar submission exists. Status-observation errors after an accepted submission hold the customer unit until reconciliation or a verified terminal provider result.

Automatic progression uses only the dedicated `/resume-free` endpoint for polling an already-submitted avatar or local composition. That endpoint cannot submit speech or a new avatar. It honors persisted backoff, current approvals, revisions and reservations. New spending still requires explicit authorization. Customer administrators do not receive platform-maintenance provider configuration controls.

## Migrations

- `0028`: immutable video allowance snapshots, allowance-aware planning/model gates, guarded preflight failure and completion telemetry.
- `0029`: immutable free coordinator identity, single proposal/workflow selection, database-level prohibition on paid carousel text calls.
- `0030`: tenant-owned, immutable research default versions with forced RLS and guarded administrator configuration/operator application.

All existing evidence, approval, tenant RLS and content revision guards remain in force.

## Verification

- Full backend/PostgreSQL suite: **2,013 passed**, no skips; one existing Starlette/AnyIO deprecation warning. Final run: 585.34 seconds, isolated internal Docker network and disposable PostgreSQL. No production database or provider was used by the tests.
- Focused migration, coordinator, allowance, video-model and checkpoint tests: **162 passed** before the full suite.
- Clean migration through `0030`: passed. Separate seeded `0027 → 0030` rehearsal passed, with existing public rows unchanged, forced RLS and denied runtime writes/role escalation verified. Its application/migration source is identical to the final tested source; the only later backend edit corrected an authenticated fixture audit actor.
- Backend Ruff lint/format: passed, 239 Python files formatted. Mypy: passed, 142 application files.
- Frontend: **506 passed**, no skips; TypeScript and local production build passed. Production console Docker build plus offline container tests also passed with 506 tests.
- Independent reviews covered the UI/coordinator, approval and allowance boundaries, accepted-provider uncertainty, script checkpoints and private rollout safeguards. Material findings were fixed before the final regression run; no remaining material findings were reported.
- Controlled HTTP/database tests demonstrate one coordinated call reaching exact `AWAITING_APPROVAL`, zero paid text calls, no automatic approval, immutable provenance, retry/idempotent replay, incompatible/default isolation, quota blocks, uncertain submission holds and free completion after subscription expiry.

- Deployed application source: `c6f08313d527112fdd1fb3cad6b2274f4952e03c`, schema `0030`, at `https://mediaos.growie.ai`. The immutable archive matched 366 tested application/configuration/fixture files after Git text line-ending normalization; official recorded responses and binaries were compared exactly. Committed Docker release tests again passed all 506 frontend tests.
- Private rollout: pinned images, authenticated readiness, consistent database/assets backup, unchanged runtime configuration and protected PostgreSQL/ingress/existing Growie container identities verified. Only Media OS API/console were replaced. No public Git push occurred.
- Hosted HTTPS checks: **108/108 passed** (54 public/auth, 40 platform, 14 new contract/role/tenant denials). Denial requests did not create content. Owner subscription exemption remains explicit; paid providers, checkout and publishing remain disabled.
- Configured one versioned `business / ES` default from this workspace's existing reviewed Spain SMB policy and its seven owned Spain audience segments. Existing creators were unchanged by configuration. The new default does not apply to unrelated categories.
- Browser acceptance: selecting **Business & money** produced a complete Alex preview without mandatory fields; **Create influencer** persisted Alex and opened **Generate stories** directly. The first generation inherited the reviewed default without the user configuring audiences, geography or policy. Varie's unsupported education mission remained unchanged.
- Initial live official-source check on `c6f0831`: the one-click search completed with five saved proposals but no qualifying draft. A bounded `pyme` query derived from the saved audience found relevant official programmes, but selected an unknown retail audience for all five. Later inspection established that three records had verified programme-level SME classification and future deadlines; choosing an unresolved sector-specific audience concealed their broad SMB match. Missing opening dates are advisory and prohibit claiming applications are open; they are not independently a mandatory-evidence block. Two other records lacked mandatory deadlines. The saved result correctly remained `NEEDS_INPUT` and created no approval, but its blanket diagnosis of missing evidence was incomplete. The qualification-first selection correction is described below.

No real paid video or merchant transaction has been run in this task. Live official-source coordinated drafting is demonstrated below; writing remains deterministic/template execution. Real writing/visual/video quality acceptance remains pending. Final-media completion is verified with isolated controlled transports and database tests.

## Qualification-first retry correction (2026-10-01)

The previous selector chose the highest relevance score before considering whether the
audience was qualified. An unknown sector-specific audience could hide a qualified broad
SMB audience on a higher score or a tie. The overall story limit could also admit blocked
opportunities ahead of qualified ones.

Fresh selection now validates typed score/decision payloads, prefers `CREATE_CONTENT` plus
`POTENTIALLY_ELIGIBLE` at both levels, and uses persisted audience/version IDs for stable
ties. It retains blocked recommendations when no candidate qualifies. Already committed
selection checkpoints replay their original decisions. No database migration, source-policy
relaxation, factual inference, QA bypass or approval change was introduced.

- Seven new regressions cover higher/tied unknown audiences, blocked fallback, the overall
  story limit, stable ordering and malformed typed assessments.
- Focused PostgreSQL/invariant/organization/coordinator tests: **131 passed**.
- Full backend/PostgreSQL suite: **2,020 passed**, no skips, one existing Starlette/AnyIO
  deprecation warning; 592.72 seconds. Both test containers exited successfully without OOM.
- Clean migration through `0030`, Ruff lint/format (240 files) and mypy (142 files): passed.
  Tests ran on an isolated internal Docker network with disposable PostgreSQL and no
  production configuration or provider credentials.
- Independent application review reported no material findings. A separate rollout review
  found and resolved two archive-integrity gaps in the private helper: proof now includes
  every backend build input, and build/activation compare the expected archive checksum.
- The console and frontend source are unchanged from the previously verified/deployed
  `c6f0831` image. The rollout is API-only and must preserve schema `0030`, runtime policy,
  console/PostgreSQL/ingress identities and existing Growie container identities.

Private API-only deployment of `5c7d7bb7b0af5d9cc9a3040dd09744bf17de03cf` passed authenticated
readiness and **54 hosted checks**. Console, schema, runtime configuration and protected
services remained unchanged; no migration or public Git push occurred.

A browser retry with the saved broad SMB keyword produced workflow
`8fc5fd94-1662-4e1a-980c-30d2c587820e` from real official BDNS information: ten verified
facts, a ContentBrief, ten structured carousel slides, QA PASS and `AWAITING_APPROVAL`.
All eleven targeted acceptance checks passed: same-cycle replay, no duplicate workflow,
exact QA/artifact lineage, non-fixture evidence, factual references, no automatic approval,
zero persisted provider cost, eleven workflow audit events and cross-tenant denial.
This demonstrated live factual drafting with deterministic writing, not paid video or
production graphic quality. The empty-topic search still used an unrelated general feed,
which motivated the next correction.

### Automatic discovery query

When no explicit or saved topic exists, discovery now chooses a valid curated keyword from
the creator's configured, tenant-owned audience for the source's exact country. A broad
audience without sector restrictions wins before stable audience IDs. Explicit and saved
topics retain precedence. Invalid keywords are skipped; absence of a usable keyword retains
the bounded blank search. No source coverage or eligibility is inferred. BDNS uses this
query; the BOE connector still uses its existing daily-notice discovery.

Interrupted ingestion reuses the exact stored request and hash only after validating the
cycle/source/key/window/page bounds/mode. Legacy blank queries are permitted only when the
original explicit and saved topics were blank. Existing ingestion idempotency and successful
step replay are unchanged.

- Added **27 regressions**, including a real controlled BDNS request URL, stored derived
  query, country/configured-audience isolation, malformed keywords, mismatched lineage/hash,
  keyed replay and interrupted legacy-blank resume.
- Focused PostgreSQL tests: **158 passed**. Full backend/PostgreSQL suite: **2,047 passed**,
  no skips, one existing Starlette/AnyIO warning; 595.85 seconds, no OOM.
- Clean migration through `0030`, Ruff lint/format (241 files), mypy (142 files) and independent
  application/rollout review passed. The frontend is unchanged and reuses its tested image.
- Privately deployed API source: `4fb9e05fd250b488dc79342c8c29386b52e37fa4`. The committed
  archive matched **392** frozen tested application/build/fixture files. Build and activation
  checked its expected checksum. Console remains `c6f0831`, schema remains `0030`, no migration
  ran, and runtime configuration plus protected console/PostgreSQL/ingress/existing Growie
  container identities remained unchanged. No public Git push occurred.
- Final authenticated HTTPS/platform/role/tenant checks: **54/54 passed**.
- Browser acceptance: selected saved Alex, kept **Customize** closed and pressed **Generate
  stories** without any topic or source input. The server derived and persisted the reviewed
  audience's discovery keyword, fetched official BDNS/BOE information and opened workflow
  `e46ccaa6-ee3d-4e67-8458-ff80a477c0fb` for review. It contains the exact ResearchPack,
  ContentBrief and ten-slide carousel revision, QA PASS and `AWAITING_APPROVAL`.
- Final live acceptance: **14/14 passed**. Empty original topic, derived queries, one-page /
  five-document bounds, zero model calls/cost, exact same-cycle replay, no duplicate workflow,
  exact QA/artifact lineage, non-fixture verified evidence, factual references, no automatic
  approval, persisted zero cost, retrievable audit and cross-tenant denial were verified.
- The earlier targeted draft remains a distinct historical workflow. No content was approved,
  rendered, posted or charged during these retries. Both drafts remain available for review.

The supported category/geography requires reviewed research configuration. Other categories
do not gain fictitious coverage. Unknown opening dates still prohibit claiming an application
is open; missing mandatory deadlines or unresolved eligibility/conflicts still block drafting.
The structured draft's reading-density and visual readiness remain incomplete; a factual QA
PASS is not evidence of polished graphics, real model writing or finished video quality.

## Remaining dependencies

- Official factual discovery needs configured, qualified source coverage and a reviewed editorial policy for each category/geography. A generic source-less factual story cannot safely bypass these requirements. Unsupported categories retain guided manual source review.
- Some official Spain records support a verified programme overview and deadline, as demonstrated. Records missing mandatory evidence still need programme-document enrichment, and individual eligibility/opening dates/sector restrictions must remain unknown until supported. A writing model or larger search cannot make missing facts verified. Other content categories still need their own suitable source connectors/policies; the platform is not yet a fully autonomous content engine across every category.
- Real portrait/voice/video generation needs server provider credentials, funded accounts/product access, approved character reference/profile, dated prices and an explicit bounded spending policy. Real pronunciation, expression and lip-sync quality require an actual paid audition and human review.
- Customer payments need verified Paddle merchant/environment/catalog/customer/webhook configuration and live merchant acceptance testing. No charge or subscription was initiated in this task.
- Social connection, platform approval and publishing permissions remain prerequisites for posting. No content was published in this task.

## Local checks

Run the commands in `docs/LOCAL_DEVELOPMENT.md` with a disposable `mediaos_test` database. Never point the test suite at Media OS production or the existing Growie database.

```powershell
cd C:\mediaos\growie-media-os-starter\backend
.venv\Scripts\python.exe -m app.admin migrate
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m ruff format --check .
.venv\Scripts\python.exe -m mypy app
cd ..\apps\console
npm test
npm run typecheck
npm run build
```
