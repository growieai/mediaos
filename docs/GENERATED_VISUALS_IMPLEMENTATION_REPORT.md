# Generated visuals implementation report

Report date: 2026-10-01. This report describes the current local implementation and its verification evidence. The operating contracts are documented in [Generated story cutaways](GENERATED_VISUALS.md).

## Status and scope

The optional Gemini-to-Higgsfield cutaway workflow is implemented locally, with persisted stages, private previews, separate human image and animation decisions, and a binding to the existing speaking-video compositor. It has not been deployed to a hosted environment, exercised through paid provider generation, or demonstrated to produce publishable live media.

| Area | Status |
| --- | --- |
| Local implementation | Implemented and locally verified; full backend/frontend suites and quality checks passed. |
| Real provider generation | No paid image, animation, speech or presenter generation was performed for this slice. |
| Provider output quality | Unverified: likeness, animation continuity and a completed live composite still require a paid sample and human review. |
| Hosted deployment | Not performed. This report does not establish that migration `0034` or the application changes have been applied to a hosted database or service. |
| Live activation | `GENERATED_VISUAL_LIVE_ENABLED=false` and `MEDIA_LIVE_ENABLED=false` remain the default/off gates. Account funding and credential import do not activate them. |
| Product scope | Illustrative video cutaways only. This is not a completed AI character angle library, AI carousel redesign, paid video quality test or hosted deployment. |

The user's USD 10 total sample budget remains a ceiling for a later explicitly authorized sample. Generated images, animation and the existing speech/presenter reservations must all fit the shared parent spending policy. Funding is a prerequisite, not authorization to exceed that ceiling or enable live generation. This report does not mark any original project milestone newly complete.

## Implemented review and composition flow

The child attaches to an existing current speaking-video request that already pins an approved video plan, exact script, character configuration, media profile and owned portrait. It selects one or two distinct existing `PRESENTER` or `FACT_CARD` blocks, each with a five-second duration and a bounded editable illustrative direction. The UI defaults to one suggested fact-card cutaway. Backend prompts retain the pinned script and character context; directions do not create factual claims or change narration.

| Step | Persisted result and gate |
| --- | --- |
| Profile and child creation | An `ADMIN` creates a versioned profile for the current visual revision with freshly reviewed explicit ceilings. An `OPERATOR` creates an immutable child using an idempotency key. |
| Gemini keyframes | Explicit paid consent precedes execution. Accepted images are fully decoded, single-frame PNG, JPEG or WEBP; the complete selected image bundle reaches `IMAGE_REVIEW`. |
| First human decision | An `APPROVER` decides the exact image-manifest hash and confirms identity, illustrative/non-factual treatment, no text or logos, and story fit. Approval produces `IMAGE_APPROVED`. |
| Higgsfield animation | A separate explicit paid consent precedes animation. The service uploads the approved bytes, checks an authenticated estimate against the saved ceiling, and submits the pinned Kling 3.0 Pro image-to-video body: five seconds, sound off, `cfg_scale=0.5`, `multi_shots=false`. |
| Second human decision | Only validated clips reach `AWAITING_APPROVAL`. An `APPROVER` decides the exact video-manifest hash with the four image checks plus motion and continuity. Approval produces `APPROVED`. |
| Parent composition and final decision | The existing compositor requires the current approved child and records its exact manifest and video approval. The completed speaking video still needs its existing final human approval. |

The two child decisions do not replace content approval, video-plan approval or final speaking-video approval. Every selected preview must finish loading and rendering before its review controls are enabled. A manifest/phase change resets consent and checks; stale scope, late requests and altered private bytes cannot carry an earlier approval forward. Failed, rejected, blocked, uncertain or stale children block parent generation/composition. Changing an immutable child's direction requires a new reviewed parent request.

The cutaway occupies its selected narration block as an illustrative underlay. Exact approved speech, deterministic factual overlays, captions, source lineage and AI disclosure remain in the existing composition. There is no automatic publication path added by this slice.

## Migration and persisted boundaries

[Migration `0034`](../backend/migrations/versions/0034_generated_visuals.py) follows `0033` and installs [the SQL guards](../backend/migrations/versions/0034_generated_visuals.sql) for five tables:

| Table | Purpose |
| --- | --- |
| `generated_visual_profiles` | Immutable visual/configuration revision, reviewed provider ceilings, payload hash and creator. |
| `generated_visual_runs` | One child per parent, tenant-scoped idempotency, pinned lineage/request/input hash, stage state and image/video manifests. |
| `generated_visual_jobs` | Stage attempts, derived provider/model/input, reservation, nullable actual cost, skill telemetry, provider request ID, bounded usage, result hash and recovery state. |
| `generated_visual_approvals` | Immutable human decision for an exact child phase and manifest hash, with required checks and approver. |
| `generated_visual_compositions` | Immutable binding from a parent composition attempt to the exact approved child manifest and video decision. |

All five tables use forced tenant row-level security. Runtime grants are SELECT-only; guarded functions perform mutations, derive trusted provider inputs and prices, enforce roles and current lineage, and coordinate spending/quota locks. SQL and service checks agree that a valid canceled Higgsfield poll is `CANCELED` with `GENERATION_CANCELED`; an unrecognized or malformed provider status remains an invalid output rather than an accepted cancellation.

Downgrade is deliberately unavailable without a coordinated backup/recovery procedure. Deployment requires backing up database records and private media together, then applying the migration and application changes as one reviewed rollout. The current implementation runs synchronously with durable database/file checkpoints; it does not provide a production multi-host durable worker or public media store.

## Spending, quota and unknown charges

Paid stages require an enabled, unexpired administrator-approved media spending policy and provider price review no older than 30 days. Generated image/animation attempts and existing speech/presenter attempts share tenant locking, the per-parent ceiling and the UTC-day ceiling. There are no seeded animation rates: an administrator must supply a freshly reviewed positive video-per-second ceiling.

| Stage | Reservation behavior |
| --- | --- |
| `IMAGE_GENERATE` | At least USD 4.20 per image attempt. This is a conservative maximum reservation, not a typical price or observed charge. |
| `VIDEO_SUBMIT` | Five seconds multiplied by the explicit video-per-second ceiling. The estimate must fit that saved reservation. |
| Upload, polling and local validation | No additional generation reservation or content unit. These stages still enforce their saved checkpoints and dependencies. |

The image ceiling covers conservative bounds of 131,072 input tokens, 65,536 model-output tokens and 65,536 possible separate thought tokens at the reviewed reservation rates. The typed Gemini request uses one `9:16`, `1K` image and `maxOutputTokens=4096`; that request setting is not treated as proof that all billable output/thought usage fits 4,096 tokens. The authenticated model metadata returned the current 65,536 output capacity, so the implementation uses the USD 4.20 floor rather than relying on older lower capacity documentation. Changes in provider rates/capacities can require a higher ceiling.

The provider boundary uses Pydantic input/result/usage contracts and bounded HTTP clients through a typed REST adapter. Its authenticated Gemini model-metadata GET runs before paid image reservation and checks the generation method and capacity limits. It is a non-generative access/capacity check, not proof of account balance, image quota or output quality.

Provider `actual_cost` and corresponding cost events remain **NULL** without authoritative charged amounts. Absent usage counters remain unknown; bounded returned token/modality counters and safe finish/block reasons are retained separately. A reservation is never copied into an actual charge, and missing billing evidence is never reported as a zero-cost provider generation. Deterministic local validation keeps the existing zero-cost convention.

For enrolled customers, the first Gemini keyframe reserves the same parent `VIDEO` allowance operation used by later speech. It does not create a second video unit. Failed/retried provider attempts retain their spending reservations. Definite failure can release the allowance through the existing guarded parent failure path, while uncertain paid work in either ledger holds that allowance for maintenance reconciliation. Sandbox billing accounts cannot invoke real providers; owner exemption does not bypass spending policy, currentness, QA or review.

## Recovery and private media

Each stage commits its immutable typed input, hash, attempt, skill telemetry and reservation before provider I/O. Higgsfield submission also saves the exact request body and stable child/block idempotency key. No automatic paid POST retry is introduced. Ambiguous submission, interrupted paid execution or uncertain response handling stops in `UNKNOWN_OUTCOME`, with no blind resubmission. Only an explicitly rejected rate limit permits a manually requested bounded retry, with a new retained reservation and cooldown.

Free continuation resumes saved upload/poll/validation checkpoints and returns the saved state when it reaches a new paid boundary. Private durable receipts can recover an interrupted database completion only after receipt integrity and underlying bytes pass validation. Missing or corrupt media cannot become approved through a receipt alone.

API hosts are fixed; storage uses separate exact upload, public-reference and output hostname allowlists. HTTPS, public DNS validation with pinned addresses/TLS hostname, restricted signed-upload headers, no redirects, bounded bodies and no provider credentials on storage requests are enforced. Missing allowlists fail closed. Browser previews use authenticated local routes, exact phase/block/digest paths, bounded MIME/size, no-store/nosniff responses and revoked object URLs; provider storage URLs are not exposed in the console.

The backend saves original video bytes, checksum and native dimensions alongside a normalized silent five-second H.264 clip at 1080×1920 and 24 fps. It validates duration, dimensions, rotation/audio constraints and source/output hashes. A 720p source normalized to a 1080p canvas is not proof of native provider resolution or human-approved quality. The immutable composition record and captions sidecar checksum pin the selected clips, placement and lineage without weakening the existing final manifest contract.

## Verification evidence

These checks validate local behavior and synthetic contracts. Adapter fixtures, SQL receipts and FFmpeg fixture media are not real paid-provider outputs.

| Check | Recorded result |
| --- | --- |
| Focused generated-visual backend checks | 218 passed. This recorded focused run preceded the final invalid-output classification adjustment; the full run below includes the later regressions. |
| Full console test suite | 647 passed, including generated-visual UI, private-preview proxy and cooldown lifecycle cases. |
| Console TypeScript check | Passed. |
| Console production build | Passed locally. |
| Backend Ruff | Application, tests and migrations passed. |
| Backend formatting | 272 files reported formatted/unchanged by the format check. |
| Backend mypy | Passed for 153 source files. |
| Local migration and seed | Applied `0034` and seeded only the verified `127.0.0.1:55432/mediaos_dev` standalone database after the full suite. |
| Persisted foundation acceptance | Passed the operator/approver API simulation, guarded approval, idempotency, cross-tenant rejection, stale revision and unsupported-claim block checks. Report saved privately in `.local/acceptance-report.json`. |
| Final full backend suite | 2,730 passed, 3 skipped, zero failures in 1,155 seconds. Includes migrations from an empty disposable PostgreSQL schema and tenant seed fixtures. |

`FINAL_FULL_BACKEND_RESULT: 2730 PASSED, 3 SKIPPED, 0 FAILED`

The three skipped cases are opt-in/live or environment-dependent cases; this result is not a
live-provider quality demonstration. Two dependency deprecation warnings remain (Starlette's
AnyIO portal alias and a Pillow test pixel accessor); neither was a failed check.

Meaningful coverage includes:

- Disabled live gates, missing dependencies, incompatible free model capacity and invalid owned portraits blocking paid reservation/calls; complete pinned prompts and strict typed usage/output handling.
- Exact four-check image and six-check video decisions, all selected private previews, stale configuration/manifest invalidation, tenant RLS and roles, immutable child/composition bindings, and preservation of the final parent review gate.
- Concurrent idempotent creation/reservation, changed-body key conflicts, shared parent/day spend across both ledgers, retained failed spend, a single parent video allowance, uncertain-outcome holds and guarded definite-failure release.
- Signed-upload header/host/DNS/redirect restrictions, safe lifecycle URLs, stable submit keys, known cancellation classification, malformed provider outcomes, receipt integrity and recovery without paid replay.
- Fully decoded PNG/JPEG/WEBP, truncated/animated image rejection, bounded private downloads, checksum tampering, actual local FFmpeg normalization/composition fixtures, and pinned clip windows/disclosure/narration.
- UI paid opt-in, stable request keys, scope/epoch aborts, late response rejection, preview-render requirements, URL cleanup, unknown-charge/quota notices, and proxy phase/hash/path/MIME boundaries.
- Local cooldown expiry reenables free continuation without an extra refresh or any automatic provider call. Seven fake-clock cases cover exact expiry, long timers and stale snapshot/account/unmount cleanup.

The final frontend build and typecheck were repeated after the cooldown review fix. A local
scan of 506 non-ignored source files found no configured provider API credential values.

The verified input upload/public hosts were saved in the ignored local environment file;
the output host remains unset pending verification. These local configuration/migration changes
do not install credentials or activate providers on the hosted service.

## Non-generative provider observations and remaining prerequisites

The following account checks were performed from the authorized Media OS host on 2026-10-01. They do not constitute paid generation or hosted application deployment.

| Provider | Observed evidence and limit |
| --- | --- |
| Gemini | Authenticated model metadata returned HTTP 200 with current generation/capacity metadata. Image output quality and paid quota remain untested. |
| Higgsfield | Authenticated preset metadata and signed-upload contract returned HTTP 200. Funding is owner-reported; no account-balance REST contract was verified. No reference bytes were PUT and no animation was submitted. |
| HeyGen | The newly supplied key was imported locally. Authenticated server metadata returned HTTP 200 and the separate API quota check was positive. A paid presenter render remains untested. |
| ElevenLabs | Authenticated server subscription metadata returned HTTP 200 and a paid tier. The selected `ODO4sbmD3pTjhgRVVRP6` returned HTTP 400 `voice_not_found`; the account voice lookup returned no matching selection. |

The Higgsfield signed-upload response exposed the exact PUT host `fnf-api-input-prod-20250414194641741400000002.s3.amazonaws.com` and public-reference host `d3snorpfx4xhv8.cloudfront.net`. These observations support the input allowlists only. The completed-video output host is still pending verification/configuration; it must not be guessed or replaced with a wildcard.

The public ElevenLabs library contains Sara Martin variants, including “Sara Martin — Gentle and Layered” (`KHCvMklQZZo0O30ERnVn`), but a specific-voice lookup for that ID also returned HTTP 400 `voice_not_found`. No voice was automatically added or substituted. A fresh, account-visible voice selection remains necessary before a speaking-video sample can proceed. Workstation requests returned `ip_not_allowed`; the successful server subscription check did not weaken that restriction.

Before a live quality sample, the selected voice, verified output host, fresh explicit provider ceilings, combined USD 10 sample budget, necessary private dependencies and explicit live activation/paid consent must all be resolved. The exact generated stills, exact animations and complete final video then require their respective human decisions. Hosted migration/deployment and live quality acceptance remain separate unfinished work.

## Changed files by responsibility

| Group | Files |
| --- | --- |
| Generated workflow and storage | New `backend/app/generated_visuals/{__init__,schemas,routes,service,files}.py`; integration in `backend/app/db/repository.py`, `backend/app/main.py`, `backend/app/media/{service,files}.py`. |
| Provider boundaries | New `backend/app/media_providers/gemini.py` and `higgsfield_upload.py`; updates to `higgsfield.py`, `http.py` and `schemas.py` preserve existing credential compatibility and strict shared contracts. |
| Persistence | New `backend/migrations/versions/0034_generated_visuals.py` and `0034_generated_visuals.sql`. |
| Console | New `apps/console/app/GeneratedVisuals.tsx`; narrow integration in `MediaPanel.tsx`; private-preview proxy support in `apps/console/app/api/internal/[...path]/route.ts`. |
| Configuration | `.env.example`, `backend/app/config.py`, `docker-compose.yml`, `deploy/compose.standalone.yml`. Credentials are not part of the committed configuration. |
| Backend verification | New Gemini, Higgsfield cutaway, generated-visual unit/integration/files/regression and media-dependency tests; compatibility assertions in existing provider, invariant and media-failure tests. |
| Frontend verification | New `generated-visuals.test.cjs` and `generated-visual-proxy.test.cjs`; existing media-audition/currentness/setup and video-planning harnesses updated for the optional child panel. |
| Documentation | `GENERATED_VISUALS.md`, this report, related architecture/data-model/development/security/speaking-video/workflow docs and README; `characters/sofia/voice_selection.md` records the unresolved selected voice. |

See [speaking video](SPEAKING_VIDEO.md), [video planning](VIDEO_PLANNING.md) and [billing](BILLING.md) for the existing parent contracts, spending/allowance policies and publication boundaries.
