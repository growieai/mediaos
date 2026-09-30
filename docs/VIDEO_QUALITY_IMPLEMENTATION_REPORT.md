# Video quality implementation — 30 September 2026

The next slice after [the quality audit](VIDEO_QUALITY_AUDIT.md) is implemented and tested.
It adds a purpose-written, reviewable video plan before voice spending, readable factual-card
timing and conservative provider recovery. It does not certify a real premium provider video.

## Changed files

- `backend/app/video/{schemas,skills,model,service,routes}.py`: typed brief/script/shot contract,
  checkpointed orchestration, optional structured writer, independent validation, exact script
  review, preparation and provisional estimates.
- `backend/migrations/versions/0025_*`, `0026_*`, `0027_*`: provider recovery, protected video
  planning and shared-budget model attempts; readiness revision is now 0027.
- `backend/app/media/{timeline,files,service}.py` and provider adapters: actual aligned reading
  intervals, actionable fail-closed preflight, exact submission identity and pending recovery.
- `apps/console/app/VideoPlanning.tsx`, `MediaPanel.tsx`, `studio/TestingGuide.tsx`: draft → exact
  script/shot review → free preparation → voice audition → presenter → separate final approval.
- New backend video planning/model/timing/recovery tests and frontend contract/currentness tests.
- README, architecture/data/workflow/security docs, testing guide, real-model guide and
  [video planning reference](VIDEO_PLANNING.md).

## Persistence and invariants

New tables: `video_plans`, `video_plan_steps`, `video_plan_claims`, `video_plan_approvals`,
`video_model_attempts`. Media runs gain an immutable optional `video_plan_id`. All new tables
use tenant composite keys, FORCE RLS, restricted runtime privileges and guarded mutations.

The parent WorkflowRun and its approval invariant are preserved. Video states are separately
CREATED, AWAITING_APPROVAL, APPROVED, REJECTED, BLOCKED, REVISION_REQUIRED and FAILED. A successful
validator cannot grant approval. Human script approval binds exact hash and parent revisions;
final media requires a separate immutable approval. New plans make old/legacy requests stale.

Facts are limited to the current ResearchPack and actual approved factual asset blocks, with
relational claim linkage; dangling paths and unused pack facts are excluded. Source eligibility,
dates and parent currentness remain deterministic. Creative text requires a distinct human
non-factual classification and evidence/story/shot/disclosure review.

Tenant idempotency serializes creation, conflicts reject changed payloads, and each stage has
one persisted checkpoint. Interrupted free steps resume without duplicate artifacts; invalid
free output records FAILED. A real writer reserves one call with SkillRun/CostEvent/audit before
I/O. Consent binds exact policy ID and maximum USD. Carousel/video calls and reservations share
limits, including failures and UNKNOWN outcomes; paid writer attempts never replay automatically.
Mock work records zero cost; actual provider billing is never invented from usage metadata.

New composition sidecars use schema 3 and `speech-readable-v1`, preserving old receipts/hashes.
Fact cards need their full aligned interval and sufficient reading time; explicit presenter
shots preserve long facts without forcing cards. Static layout and measured timing are checked
before paid voice/presenter stages. Slow polling persists backoff rather than inventing failure
after 90 observations. Exact HeyGen submission body/hash/key/window is pinned before spending;
ambiguous, changed, expired or historical unkeyed requests cannot automatically replay.

## Verification

- Full backend in an isolated internal Docker network with a disposable PostgreSQL database:
  **1,958 passed**, one upstream TestClient deprecation warning, 526.06 seconds. Empty-database
  migrations to 0027 passed; Ruff lint/format and mypy across 140 source files passed.
- Full frontend: **401 passed**; production Next.js build passed. The first Windows build hit a
  sandbox process-spawn EPERM; the same authorized build passed after local process escalation.
- Pure writer/director checks: 40 passed locally; these are also part of the Linux full suite.
- Independent reviews checked backend/model/recovery, frontend consent/currentness and the
  migration-aware activation helper. Material findings were fixed before final verification.
- Synthetic acceptance proves exact script approval, schema-2 media preparation, all media
  checkpoints and protected final approval. Real FFmpeg fixtures verify composition/readability.
  Negative cases cover unsupported evidence, missing body/disclosure, stale revisions, tenancy,
  immutable records, direct approval bypass, budget races, retry estimates and interruption.

No paid provider call, real generated customer MP4, social publishing, or new hosted GitHub CI
run is claimed by these results. The full-suite source snapshot matches the implemented source
files byte-for-byte. The committed production image also passed **218 focused backend checks**
plus lint/format/mypy, and the Linux console image passed all **401 frontend tests**.

## Private hosted release

Activated at **20:12 IST on 30 September 2026** at https://mediaos.growie.ai, from source commit
`121d56a65445161b22fea6b9e184aac894515f85`, on schema **0027**. This report's subsequent documentation
commit does not change the deployed application images.

- API image: `sha256:0c7fa4850baebb9678d3aee288a3328f973d574714c559aec3251bd916a2dc8b`
- Console image: `sha256:a29edb5d7221bb5b01f2eab0d02354d896d1e1e73cfa965782ef905fb63ac5be`
- Source archive SHA256: `23590a2607fadf1d620cd99cc2af40bc11579e0ed582317e650fa59e6eb5dc40`
- Private receipt: `/srv/mediaos/artifacts/release-121d56a.json`
- Quiesced verified database/asset backup: `/srv/mediaos/backups/before-121d56a`

An isolated old-image migration/seed at 0024 followed by upgrade to 0027 preserved seeded public
data counts and hashes and verified new forced-RLS/read-only runtime privileges and no unscoped
tenant visibility. Its initial helper failed on a Docker logging-driver option before migration;
the corrected isolated rehearsal passed and removed its resources. No production database was
used by that test. The production rollout then migrated only the standalone Media OS database;
API/console health and authenticated readiness passed. Identity/image/start time for the five
protected PostgreSQL/ingress/existing Growie containers stayed unchanged.

Post-release HTTPS smoke checks: **94 passed** (54 public/auth/marketing and 40 authenticated
platform/readiness/private-route checks). Paid model/media execution, provider credentials and
social execution remain disabled/absent under the existing runtime policy. No new credentials,
spend policy, fake production evidence, approval or social post was created by the rollout.

## Testing and remaining dependencies

In the hosted workspace, open an approved sourced story → Video → Draft video plan. Audience
and objective start from the influencer configuration. Review the brief, complete script,
shots and findings, then have an approver approve the exact plan. Preparing its media request
makes no paid call. See [the full testing flow](CONTENT_AND_VIDEO_TESTING.md).

Mock drafting works without keys. A real sample still needs reviewed provider access/rights,
current administrator rates, a bounded expiring spend policy and a separately reviewed runtime
configuration change. The deployed secret/feature policy deliberately keeps real model/media
execution off. ElevenLabs voice access and the chosen Sara Martin delivery remain unverified by
a real audition. Generated B-roll, new portrait generation, advanced motion/pronunciation controls,
perceptual quality benchmarks, and video social publishing remain deferred. Do not add balance
on the assumption that fixture success proves those outcomes.

Local commands remain `docker compose up -d`, `make migrate`, `make seed`, `make test`, `make dev`;
backend checks use Ruff and mypy, frontend checks use `npm test` and `npm run build`. Use only the
standalone Media OS/test databases. Migrations 0025–0027 disable destructive downgrade; a
post-migration rollback needs coordinated database/private-files/config and exact image restore.
