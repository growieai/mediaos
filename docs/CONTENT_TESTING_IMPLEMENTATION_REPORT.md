# Content and video testing release — 2026-09-29

## Result and scope

Application source `0595de915f87ed95bf635c5d27fab2efbe8a050b` is deployed at
[Media OS](https://mediaos.growie.ai/app). The release adds a guided creator/content test,
an exact private voice audition before presenter generation, and measured caption/disclosure
placement. Database migration `0024` is applied. Paid providers remain disabled.

This is a tested application release, not an accepted real voice/video sample. No provider
calls, social posts, billing enrollment or production test stories were created by this rollout.
The script writer still assembles approved excerpts and configured creative text; bespoke
original script generation and self-service portrait creation remain unfinished.

## Changes

| Area | Implementation |
| --- | --- |
| Testing guide | `TestingGuide.tsx` and its styles/tests, integrated into `CreatorStudio.tsx`: **Test your first creation** presents four stages and rechecks influencer, scope and permission before navigation. It does not create, approve or spend. |
| Speech checkpoint | `backend/app/media/service.py`: the audition action stops at persisted `SPEECH_READY`; continuation reuses successful speech instead of generating it again. ElevenLabs is needed for audition; HeyGen is needed for presenter continuation. |
| Exact audio | `backend/app/media/routes.py`, migration `0024_audio_preview.py` and SQL: authenticated tenant-owned audio is bound to the successful speech digest, current source/content/profile/media revisions and an eligible state; response is private/no-store and limited to 12,000,000 bytes. |
| Database guard | `public.check_media_audio_access(uuid)` is a restricted security-definer read guard. It validates current tenant/principal and current evidence/revisions under workflow/media locks. PUBLIC execution is revoked. No approval-state write permission was added. |
| Browser flow | `MediaPanel.tsx` and internal API proxy: generate speech, load/play exact bytes, acknowledge listening, then explicitly continue to paid presenter generation. Stale callbacks cannot dispatch after scope, role, revision or acknowledgement changes. |
| Spend information | The UI explains before speech generation that an enrolled customer's video/trial allowance is reserved; a replacement voice/request does not automatically refund quota or provider charges. Owner exemption covers customer allowances, not provider costs. |
| Video layout | `backend/app/media/files.py`: new caption sidecar schema 2 pins `vertical-safe-v2`, fonts and measured text bounds. Before initial speech reservation, preflight validates narration glyphs/word widths and mandatory disclosure fit. Timed caption placement is checked during composition; optional fact-card cutaways that cannot fit are omitted intact. No silent factual truncation or font shrinking. |
| Compatibility | Existing schema-1 caption receipts are validated and recovered unchanged. They are not relabeled as having the new layout certification. Final media manifest schema stays 1. |
| Documentation | Testing guide, README, architecture, creator studio, data model, security, speaking-video, testing, quality strategy and workflow documentation explain the exact flow and remaining dependencies. |

The existing tenant RLS, exact-revision QA, immutable approval, cost receipts, retry handling
and human-approved export remain in force. Browser listening is an additional UX step, not
a new database approval. The original internal execute route still supports a complete run.

The compositor uses an editorial safe rectangle from `(72,180)` to `(900,1560)` on a
1080×1920 canvas. This does not certify compatibility with every changing social overlay,
or establish likeness, pronunciation, lip-sync or editorial quality. Current cutaways are
deterministic factual cards, not dispatched Higgsfield B-roll.

## Validation

| Check | Actual result |
| --- | --- |
| Full backend suite, Linux Docker + isolated PostgreSQL | **1,790 passed**, 481.33 seconds; one upstream Starlette/AnyIO deprecation warning |
| Empty database migrations | Passed through **0024** in the isolated full-suite environment |
| Focused native backend persistence/media/security suite | **172 passed** |
| Focused native media file/FFmpeg tests | **79 passed**, one Windows symlink privilege skip; Linux full suite had no skips |
| Full console tests, Windows | **344 passed** |
| Full console tests, exact-release Linux build stage | **344 passed**, zero skipped |
| Ruff / formatting / mypy | Passed locally and in Linux; 216 formatted Python files checked, 133 source files type checked |
| Production API and console images | Both built successfully from exact release; Next.js production build/type checks passed |
| Independent reviews | Two agents reviewed the changes; readiness schema mismatch, a stale paid-action callback and missing pre-spend allowance explanation were fixed; no remaining material finding in reviewed scope |
| Hosted authenticated/API/tenant checks | **35 passed** |
| Hosted public pages/auth gates/metadata/assets | **54 passed** |
| Hosted total | **89 passed**, September 29 at 16:15 UTC |

The full Linux suite includes actual FFmpeg composition tests and database isolation,
approval, audio access, stale revision, retry and immutable artifact checks. Provider responses
in tests are intercepted fixtures. Passing tests does not certify live provider quality.

Three validation setup issues were corrected before the recorded passing runs: a read-only
Linux checkout needed Ruff caching disabled and a writable mypy cache; console fixture tests
needed the canonical character directory mounted read-only at the expected path; an earlier
native test process had imported schema 0023 before the configuration change. Complete
affected suites were rerun against the frozen release.

Hosted GitHub CI has not run for this release. Publishing this newer source/history publicly
remains separately unapproved; no public push was performed. Server Docker validation above
is completed and must not be described as GitHub CI.

## Deployment evidence

Activation completed **2026-09-29T16:15:04Z**. Exact running images:

- API: `sha256:66904fa3a70faf4e7547209a9cf2731ad481ab7be4bc4b215994658f109c4798`
- Console: `sha256:d2d5104f8b15049679ade4608ebaf93295c995f7ed891f8c357f6b8fe7514a65`
- Source archive: `90af7a128adb4005b8fa7b0ca2b9bd9e7b16e4115699ceeeb7dcabb4039e9c1f`

The application was quiesced for a consistent database/assets backup at
`/srv/mediaos/backups/before-0595de9`. PostgreSQL archive listing, all asset tar members and
streaming checksums were verified. Previous configuration and images were retained. Only
the API and console were replaced. The standalone database/ingress and three existing Growie
staging containers retained identical container IDs, images and start times.

Private operational evidence on the host:

- `/srv/mediaos/artifacts/release-0595de9.json`
- `/srv/mediaos/artifacts/check-0595de9-r3.log`
- `/srv/mediaos/artifacts/check-console-0595de9-r2.log`
- `/srv/mediaos/artifacts/build-api-0595de9.log`
- `/srv/mediaos/artifacts/build-console-0595de9.log`

Read-only public smoke reports are in the ignored local hosting directory:
`audition-platform-smoke-0595de9.json` and `create-positioning-smoke-0595de9.json`.
No credentials, cookies or raw private responses are included in this report.

The user browser reached the hosted sign-in page. A signed-in visual rehearsal of the new
guide was not completed because the user's existing password/session was unavailable.
Component tests and authenticated API checks passed; those are not a substitute for claiming
that the complete authenticated user journey was visually exercised.

## What the owner can test and what still needs setup

Follow [Content and video testing](CONTENT_AND_VIDEO_TESTING.md). Sign in, choose
**Test your first creation**, save an influencer, submit/review real evidence, generate its
draft, pass QA, and review/render/download a carousel. New influencer creation currently saves
configuration; it does not generate a face or voice. Generated source starters remain fixtures
and cannot be promoted into factual evidence merely by editing them.

The hosted read-only check at **16:15:50 UTC** found:

- Creator creation enabled; text execution in mock mode.
- FFmpeg and FFprobe installed.
- No ElevenLabs, HeyGen or Higgsfield credentials.
- Zero Sofía media profiles and zero media spend policies.
- Paid media, social connection and social publishing disabled.
- Two influencer profiles and zero workflow runs in the checked workspace.

For the first real video, the remaining steps are:

1. Review and version the character reference; configure the Sara Martin voice
   `ODO4sbmD3pTjhgRVVRP6` and verify account access/current rates.
2. Configure ElevenLabs and HeyGen server-side secrets and an explicit expiring spending
   budget. A reviewed hosted configuration change is required: current deployment policy
   forces mock mode, disables paid execution and rejects provider secrets. Adding keys alone
   will not enable it.
3. Use an approved short script, generate speech, listen to the exact audition, then explicitly
   continue to the presenter. Review pronunciation, pacing, likeness, lip-sync, factual accuracy,
   captions and disclosure on the exact video; reject failures.
4. Approve the reviewed media revision and download the MP4. No Meta approval or Paddle
   checkout is required for this private owner test. Video publishing is separate and unfinished.

Further product work remains for bespoke validated original scripts, self-service portrait
creation/reference review, generative B-roll, provider quality/cost comparisons, and customer
audition replacement/cancellation allowances. A real accepted sample is required before
claiming the desired final influencer/video quality or general launch readiness.
