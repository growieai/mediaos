# Video quality audit — 30 September 2026

## Decision

Do not add provider balance on the assumption that the product is ready to produce premium,
autonomous end-user videos. The existing system has substantial evidence, persistence and
approval controls, but its creative pipeline remains an excerpt-based talking-presenter
baseline. A small explicitly reviewed integration audition is a different acceptance goal
from a polished customer video. No paid calls were made during this audit.

Three independent code reviews covered script/skills, media/providers, and the creator journey.
The root review checked current hosted dependencies, ran isolated PostgreSQL regressions and
reproduced a card-timing defect. Actual runtime code was reviewed, not just the roadmap or
agent names. Initial backend source was `0595de9`; repository documentation head was `78e6d39`.

## Current complete path

| Stage | What actually runs | Quality/operational limit |
| --- | --- | --- |
| Create influencer | Tenant-owned profile, mission and versioned configuration | No self-service face/reference generator; no automatic voice creation |
| Find stories | Bounded deterministic official Spanish business-source discovery and editorial rules | Other categories do not automatically acquire research coverage; missing grant evidence has an incomplete manual UI handoff |
| Research and evidence | Typed facts, exact spans, source verification, freshness, conflict and tenant checks | This establishes attribution/eligibility, not narrative usefulness |
| Brief and draft | Deterministic brief and mock excerpt carousel; optional paid selector can order fact/template IDs | No novel video script; opportunity angle/uncertainty is not fully carried into the writing context |
| Script preparation | User selects existing approved carousel paths; SQL joins them and appends disclosure | No target duration, completeness or shot-plan contract |
| Voice | ElevenLabs timestamped speech from text and model ID | No pinned delivery/pronunciation controls; real Sara sample remains unheard |
| Presenter | HeyGen Avatar IV using exact portrait and uploaded audio | No reusable provider avatar setup or directed motion in this path |
| Editing | FFmpeg composition with exact narration, aligned captions and factual cards | Card timing is fixed, no generated B-roll, no verified audio/video offset |
| QA and approval | Structural validation plus exact human media approval | Human checks do not yet record story/craft scores; no completed perceptual benchmark |
| Delivery | Approved MP4 download | Video social publishing is unimplemented; the connected publication UI is carousel-only |

The 30 September hosted read-only check at 18:15 IST found mock text mode, live media and social
execution disabled, zero media profiles, zero spend policies and zero workflow runs in the
checked workspace. Local keys are not deployed keys. The last credential check on 29 September
confirmed HeyGen account-read access; ElevenLabs reported missing `user_read` and `voices_read`.
Those permissions were not rechecked during this audit. The previously authorized USD 10 total
pilot and existing Sofía portrait remain recorded; no charge or runtime spend policy was created.

## Material findings

### 1. The writing contract cannot author a good original video script

`backend/app/ai/structured.py:57` allows only fact/template IDs. Its system prompt at line 346
explicitly prohibits authoring text. Sofía's `characters/sofia/runtime.json:23` supplies only
two creative strings. `backend/migrations/versions/0007_media.sql:212` assembles selected
carousel excerpts, not a purpose-written video narrative. A model upgrade or longer persona
prompt cannot overcome this schema/approval boundary.

`backend/app/skills/editor.py:10` also drops the opportunity-specific recommended angle and
uncertainty from the brief; the selector receives fact IDs/text without the complete structured
editorial context. The evidence still exists, but the writer cannot use all of it to preserve
qualifications and explain relevance.

Required next implementation: a separate immutable `VideoBrief` and `VideoScriptProposal`
with audience, purpose, exact claim references, hook, spoken blocks, qualifications, CTA,
duration target and shot intentions. Novel creative copy needs independent validation and an
explicit reviewed approval contract. Keep deterministic tenant/revision/evidence/date checks;
do not simply exempt generated copy from current QA or let its author certify its own claims.

### 2. Digital silence passed the speech checkpoint

Before the audit fix, `backend/app/media/files.py` checked MP3 streams, duration and alignment,
but not decoded sound. A synthetic MP3 with 44,100 decoded samples, all zero, was accepted as
successful speech with valid four-character timestamps. The original execute API can continue
directly to presenter generation, so browser listening alone does not protect that path.

This audit adds a narrow bounded decoded-speech guard for complete digital silence/decode
failure, including recovered speech before a paid presenter reservation. Audio bytes and
existing receipt schemas are retained. This is not an intelligibility, loudness, clipping or
pronunciation certificate; those checks remain required before production quality claims.

### 3. Cards can disappear before they are useful

`backend/app/media/files.py` limits each whole fact card to two seconds, regardless of reading
length, and omits cards that overflow the layout. The independent synthetic reproduction used
an 83-character Spanish fact: it fits five lines and has 4.98 seconds of aligned speech, yet
is displayed for two seconds (41.5 characters/second). No real grant claim was created or
submitted by this fixture.

Use a new versioned timeline tied to the approved speech and readable text duration, or a
separately validated short factual highlight. Preview the timeline and report omitted cards.
Do not change interval recomputation for historical manifests in place: old receipts and
approvals must remain tied to their original bytes and semantics. This timing fix remains open.

### 4. Delivery direction is descriptive, not an executable production contract

`backend/app/media_providers/elevenlabs.py:34` sends text/model only. Sofía's voice prose does
not become pinned speed, style, pronunciation or model settings. The current timestamp API
supports request-level voice settings and versioned pronunciation dictionaries, but controls
are model-dependent; language enforcement is not supported by Multilingual v2. Test supported
settings with the selected voice before promoting a profile. [ElevenLabs speech contract](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps).

`backend/app/media_providers/heygen.py:56` sends the portrait, audio and output format. That
payload matches the current API. Its image path does not expose the documented motion and
expressiveness controls of a registered Photo Avatar. Avatar registration, versioned provider
identity and reviewed directing controls are separate work; no real-person identity or consent
should be fabricated to obtain another engine. [HeyGen image/Photo Avatar distinction](https://developers.heygen.com/image-to-video).

### 5. Synchronization is assumed from duration

The compositor discards the provider's audio and remuxes the exact original speech at time zero.
It compares total duration within 0.5 seconds, but does not measure an offset or retiming between
the source video and submitted track. This is a validation gap, not evidence that an actual
generated sample is out of sync. Preserve approved narration, validate alignment and inspect
mouth synchronization on the actual output; do not silently stretch or rewrite speech.

### 6. Paid-job recovery has an avoidable hard stop

`backend/migrations/versions/0007_media.sql:465` can mark a still-pending provider job failed
after 90 polls. The minimum poll interval is two seconds, so the limit is not a reliable
generation-time budget. The media executor then treats the failed run as terminal. Change
this through a reviewed migration to time-based backoff and a resumable wait/reconciliation
state that retains the exact provider job; never recover by automatically paying for a new job.

Current [HeyGen Create Video documentation](https://developers.heygen.com/reference/create-video)
also supports an idempotency key with a 24-hour replay window and an in-flight conflict. Our
submission adapter does not send one and intentionally holds ambiguous requests without replay.
That existing behavior avoids blind duplicate charges, but it misses a documented recovery aid.
Persist the key, request hash and first-submission time before adding controlled reconciliation;
do not merely enable retries or reuse keys for changed content. Live account behavior is untested.

### 7. Two UI recovery/currentness bugs

The old Video panel required an active spending policy even for already-paid polling and local
composition, and could retain a stale voice profile after new profile/reference versions.
This audit fixes those gates and adds regression tests. Free resume remains restricted to
`AVATAR_PENDING`/`AVATAR_READY`; other paid stages retain budget, identity and execution checks.
Historical profiles remain visible but cannot be used for a new current request. Changing
profile/reference clears selection/listening/review state. The server remains authoritative.

### 8. End-user setup and revision remain incomplete

New creators cannot upload/generate/review their identity reference in the product. The manual
source form blocks funding/date claims and directs users to a typed-evidence workflow which
has no complete console handoff. This restriction must stay until the real form exists.

Starting an audition consumes the customer's video allowance. Replacing the voice/request
does not transfer or refund it. There is no complete estimate screen showing script length,
expected duration, speech cost and then the measured presenter cost before each paid step.
Those limitations should be resolved before opening paid customer enrollment. Owner billing
exemption is not exemption from provider costs.

### 9. A technical pass is not creative quality

The current readiness heuristic gives maximum hook points to any 1–12 word headline, including
the generic configured headline. It is explicitly not a prediction of reach. Human media
approval requires identity, voice, lip-sync, captions and disclosure checks, but does not yet
record usefulness, opening strength, pacing, visual purpose or originality. A dull video can
pass every existing implemented check. Preserve safety QA and add a separate creative rubric.

## Prompts, skills and responsibilities

The organization registry is metadata over bounded execution. Its supervisor, researcher,
editor and evidence validator are deterministic; they are not independent reasoning models.
The CEO can coordinate work and expose missing inputs, but must not override evidence, budgets
or human approvals. Runtime skills must be measured by produced artifacts, not their names.

| Responsibility | Current execution | Next required outcome and validator |
| --- | --- | --- |
| Supervisor | Bounded research-cycle planning/resume | Select the next authorized action and explain blocked dependencies; validate state, tenant and budget deterministically |
| Researcher | Official-source discovery, facts and evidence | Complete source-backed story pack; evidence validator checks every material claim and qualification |
| Editor | Rule-based audience/eligibility selection | Versioned video brief with one audience problem and angle; separate usefulness/editorial review |
| Scriptwriter | Fact/template selection; no bespoke authoring | Spoken narrative, claim spans, hook and CTA; independent claim checks plus exact human script approval |
| Director | Not implemented as a production skill | Time-bounded shot plan, identity continuity, visual purpose and readable overlays; timeline validator and human preview |
| Voice producer | Fixed voice/model speech request | Exact readable narration with pinned delivery/pronunciation settings; decoded audio checks and native-language audition |
| Presenter/editor | Photo/audio provider plus deterministic compositor | Exact approved identity/audio, synchronized video and designed cuts; technical checks plus audiovisual review |
| Creative critic | Not implemented beyond simple heuristics/human checkboxes | Structured rejection reasons for story, delivery, identity, sync and craft; cannot override evidence or approve itself |
| Publisher/analyst | Controlled carousel path; manual/connected metric foundations | Video publishing remains deferred; use real post receipts and observed retention/saves/shares, never invented viral scores |

Suggested KPIs for the quality extension are accepted-output rate, first-audition acceptance,
revisions per accepted video, unsupported-claim count (must be zero), paid duplicate count
(must be zero), time to accepted preview, and total provider cost per accepted video including
failed attempts. No current measurements or promised conversion/virality rates are invented.

## Smallest sequence before the first meaningful paid video

1. Finish recovery fixes and a versioned readable-card timeline. Preserve old approved media.
2. Prepare one 20–30 second Spanish script and shot plan, retaining exact facts and explicit
   AI disclosure. Implement the versioned authorship/validation boundary before expecting the
   agents to generate new copy automatically. Review the exact script before spending.
3. Pin the approved portrait, Sara voice, tested delivery settings and current rates. Show
   estimated cost; configure an expiring policy that respects the USD 10 **total pilot**, not
   a daily allowance which can reset and silently expand that authorization.
4. Generate one voice audition only. Check names, numbers, pacing, accent, clarity and pauses.
   Reject silence, wrong delivery or unintelligible speech before paying for a presenter.
5. Generate one presenter using the accepted exact audio, compose the reviewed timeline,
   inspect sound-on and muted phone playback, and approve only the exact final MP4.

Before promoting a production default, repeat across several representative scripts with a
native Spain-Spanish reviewer. The proposed minimum is no factual/identity/audio/layout hard
failure; a useful opening in the first three seconds; one clear takeaway and next action;
natural speech; readable captions; stable identity and no obvious lip-sync defects. These are
acceptance requirements to implement/record, not claims that an ungenerated video passed.

## Verification and release record

The initial isolated Linux recheck passed 502 tests across 14 backend suites, clean migrations
through 0024, Ruff, formatting and mypy. It used a disposable PostgreSQL database and an
internal Docker network with no provider credentials or Internet access. That passing baseline
did not cover the newly discovered digital-silence and UI cases.

The fixes are committed as `4571b03a15a2b42d0bdd9d92d528cd4b5ead1b47`. Verification of that
exact source on 30 September:

| Check | Result |
| --- | --- |
| Empty disposable PostgreSQL database | All migrations through `0024` applied successfully |
| Full backend suite in isolated Linux Docker | **1,807 passed**, no skips/failures; 437.52 seconds |
| Backend Ruff and formatting | Passed; 216 files already formatted |
| Backend mypy | Passed; 133 source files |
| Full frontend suite | **359 passed**, no skips/failures, on both Windows and Linux Docker |
| Frontend TypeScript and production Docker build | Passed; all 15 static pages generated |
| Independent fix review | Backend and frontend changes reviewed; material review findings resolved before release |
| Hosted authenticated read-only checks | **35/35 passed** |
| Hosted public/authentication-boundary checks | **54/54 passed** |

The backend run emitted one upstream Starlette/AnyIO deprecation warning. It was not a failed
test. The fixes add 17 backend and 15 frontend regression cases compared with the prior full
suite. No test made a paid provider call. This was direct Linux Docker verification, not a
claim that a new hosted GitHub CI run occurred.

Changed code: `apps/console/app/MediaPanel.tsx`, `backend/app/media/files.py`, and
`backend/app/media/service.py`. Regression coverage is in the media audition/setup/currentness
frontend tests and backend media-files/media-service tests. `docs/SPEAKING_VIDEO.md` explains
the new checks and their limits. No migration, provider configuration or approval contract
changed.

The exact tested images were activated at **18:37 IST on 30 September 2026**:

- API: `sha256:6fa2651dfaa7b312a101ed0a43f3cbbd1fd96f7e2742e19ee8ecceba9c4f7dda`
- Console: `sha256:587408abf3629a918c525bd177416718a4ccdb0b8357f197498d7ff9d38460b8`

Deployment preserved schema `0024` and verified the previous and new migration trees were
identical. A quiesced database/assets backup was checked before replacing only API and console.
Media OS PostgreSQL, ingress and the three existing Growie staging containers retained their
exact container IDs, images and start times. No existing Growie database was queried. Runtime
credentials and paid/provider flags were unchanged. The rollback procedure is application-only
and refuses an old-code restart if schema `0024` cannot be confirmed.

Post-deployment checks at 18:37 IST confirmed HTTPS, role/tenant boundaries, API contracts,
private audio protections and the disabled paid-generation flags. The checked workspace still
has no media profile, spend policy or workflow run; FFmpeg/FFprobe are available. Consequently
no real final video or private signed-in media journey is represented as accepted.

Private operational evidence remains under `/srv/mediaos/artifacts/`: release receipt
`release-4571b03.json`, backend log `check-4571b03-audit-r1.log`, frontend log
`check-console-4571b03-audit-r1.log`, and both image build logs. The reviewed backup is
`/srv/mediaos/backups/before-4571b03`. Sanitized smoke results and reproduction evidence are
retained locally under ignored `.local/hosting/` and `.local/video-quality-audit-*` paths.

No provider balance was added, media uploaded, voice generated or video submitted during the
audit. Hosted generation stays disabled. Signed-in browser acceptance and actual native-language
audio/video quality remain unverified. A mocked response or synthetic encoding is not a final
AI influencer demonstration.
