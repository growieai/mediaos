# AI-first creator journey

Status: application code verified; private hosted rollout and browser acceptance pending. Live provider, checkout and publishing acceptance remain separate dependencies.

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

Pending: immutable committed release build, guarded private rollout, hosted authenticated contract checks and browser acceptance. No real paid video or merchant transaction has been run in this task.

## Remaining dependencies

- Official factual discovery needs configured, qualified source coverage and a reviewed editorial policy for each category/geography. A generic source-less factual story cannot safely bypass these requirements. Unsupported categories retain guided manual source review.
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
