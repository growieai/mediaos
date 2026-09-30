# Reviewed video planning

This slice replaces new excerpt requests with a persisted narrative plan. It does not enable
provider spending, social video publishing, portrait generation or generated B-roll.

## Responsibilities and checkpoints

| Skill | Responsibility | Required outcome | Independent gate |
| --- | --- | --- | --- |
| `video.build_brief` | Load audience, objective, angle, language, duration, disclosure and research uncertainty | Complete typed brief pinned to approved parent revisions | Database current-parent checks |
| `video.write_script` | Draft hook, sourced body, takeaway, action and disclosure | Exact evidence quotes; typed creative blocks; bounded narration | Deterministic evidence validator and human non-factual classification |
| `video.direct` | Preserve explicit presenter/card choices and purpose | One ordered shot per block; no unsupported visual claims | Typed assembly and database shot checks |
| `video.validate` | Check evidence, required roles, disclosure, assembly and estimated duration | PASS, BLOCKED or REVISION_REQUIRED with reasons | Cannot approve its own output |
| Media execution | Audition voice, submit presenter and compose exact captions/cards | Hash-pinned receipts and measured readable timing | Existing separate final-media QA and human approval |

These are contract outcomes rather than claims about retention or virality. Real delivery,
pronunciation, likeness, lip sync and editorial craft must be accepted by a person watching the
exact output. Neither a supervisor nor a schema pass can waive that review.

## State and revision semantics

The parent WorkflowRun remains persisted and APPROVED. Its video plan has its own lineage and
states: CREATED → AWAITING_APPROVAL → APPROVED/REJECTED, or BLOCKED/REVISION_REQUIRED/FAILED.
Four steps commit their SkillRun before work. Free deterministic checkpoints safely recompute
after interruption; invalid output records a failed step and plan, without retry. An unresolved
paid script attempt is held for reconciliation. A new plan requires new approval and supersedes
all previous plans and legacy media requests for that workflow. Completed payloads, claims and
approval records are immutable. Historical requests are still inspectable.

Approved factual claims are the intersection of the ResearchPack, relational content claims and
actual FACT blocks in the current approved carousel. Dangling claims or unused research facts
do not inherit content QA. Factual narration quotes one allowed statement verbatim; arbitrary
paraphrase is deliberately absent. Novel creative prose requires exact human classification as
non-factual, plus evidence/story/shot/disclosure checks. A plan approval does not approve an MP4.

## Tenant and approval protection

New tables have composite ownership keys, RLS and FORCE RLS. The restricted runtime gets SELECT
and guarded functions, not direct protected writes. Guards lock workflow → plan → step/attempt,
recheck current content QA, source eligibility and exact revisions, and record decisions against
the exact payload hash. OPERATOR cannot approve. Cross-tenant IDs cannot retrieve, review or
prepare media. New media links immutably to its approved video plan.

## Model and cost controls

Mock writing is the default and explicitly records mock/zero cost. Real writing needs an OpenAI
key, enabled dated administrator text policy, `AI_MOCK_MODE=false`, and user consent pinned to
that exact policy ID and maximum USD. Carousel/video reservations share limits. The single
structured call runs outside a transaction after reservation; no automatic paid replay occurs.
Source/persona data are untrusted context. See [real execution](REAL_MODEL_EXECUTION.md).

Server media estimates use configured dated rates, exact character count and then measured
audio duration. They round conservatively like reservation guards, retain failed reservations
and expose blockers. They are provisional, not invoices or execution authorization. Actual
stage guards recheck spending, quotas, latest profiles and source/currentness before a charge.

## Timing and provider recovery

New schema-3 composition sidecars pin `speech-readable-v1`. A fact card uses its entire aligned
spoken interval and must fit/read within it (at least one second and non-whitespace characters
divided by 20). Overflow, unsupported glyphs, missing/overlapping alignment or insufficient time
fails closed with actionable block findings before presenter upload/submission. Explicit
presenter shots support long exact facts without forcing them into a card. The optional static
layout helper is separate from persisted SQL validation; actual speech preflight is mandatory.
Historical schema-1/2 receipts and hashes are unchanged.

HeyGen polling records observations with bounded exponential delay; observation count cannot
invent provider failure. A known provider failure can still fail the run. The first paid submit
pins endpoint, exact payload, hash, idempotency key and a 24-hour replay window. Only a definite
retryable response within that contract may retry. Ambiguous POST responses, old unkeyed
submissions or expired contracts cannot replay automatically. See the official
[HeyGen create-video contract](https://developers.heygen.com/reference/create-video).

## Internal APIs

- GET/POST `/v1/workflow-runs/{id}/video-plans`
- POST `/v1/video-plans/{id}/execute`
- POST `/v1/video-plans/{id}/review`
- POST `/v1/video-plans/{id}/media-runs` (preparation only)
- GET `/v1/video-plans/{id}/estimates/{profile_id}`
- GET `/v1/media-runs/{id}/estimate`

All use existing tenant authentication. Cookie writes retain origin/CSRF protections. Secrets
never travel through these request payloads. Paid execution remains a separate explicit action.

## Remaining acceptance

Automated fixtures prove contracts and synthetic composition, not provider quality. The first
real accepted voice/video sample, native-language craft benchmark, account rights/rate checks,
advanced delivery controls, generated cutaways and social video publishing remain separate work.
Migrations 0025–0027 intentionally disable destructive downgrade: restore coordinated database,
private asset/config backup and previous exact images if rollback is required after migration.
