# Workflow state and recovery

## Creator Studio entry points

Category → identity/audience → mission creates a persisted influencer behind the creator flag
and OPERATOR/ADMIN role. Concurrent matching requests recover the same identity; changing the
payload for a used key conflicts. Creating an influencer does not execute any AI provider.

The source form captures exact Unicode code-point evidence spans and a stable request key/time.

When source text is empty, **Generate draft → Use draft** provides an editable mock writing starter.
Preview is read-only and never selects evidence or attests a fact. Saving preserves generated
provenance as an immutable internal fixture (migration `0020`); it cannot pass source verification
or approval. Starting again with real source clears unsaved generated text and excerpts. For a
saved draft, a replacement story creates a new WorkflowRun with its own original evidence and QA.

Source review, research, brief, content and QA use the existing state machine below. Discovery
is available only for missions with editorial policy and remains manually bounded/resumable.

The story modal separates Content, Design, Video, Publish and Activity. Content and visual
approval remain separate. The current v2 design can render while content awaits approval;
visual approval and download still require the existing exact content approval. A new design
configuration needs a new render and fresh visual review. Content readiness cannot authorize
publication; stale evidence or revisions are rechecked at the protected transition.

## Speaking video and manual handoff

The content state machine below is unchanged. A separately approved content revision can
start a media run: `CREATED → SPEECH_READY → IMAGE_READY → ASSETS_READY → AVATAR_PENDING →
AVATAR_READY → AWAITING_APPROVAL → APPROVED/REJECTED`. `BLOCKED`, `FAILED` and
`UNKNOWN_OUTCOME` remain distinct. SQL derives narration from selected approved text paths;
operators cannot introduce unsupported claims through a free-form script.

Media creation is tenant-idempotent. Calls reserve a job/SkillRun/cost before network work;
receipts recover committed local results, and uncertain submissions are never blindly replayed.
Provider cooldown and bounded attempts are persisted. Fresh source/content/profile and exact
manifest checks protect approval/download. See [full semantics](SPEAKING_VIDEO.md).

Conversion requests require explicit separately captured consent, exact approver attestation,
current revisions and unexpired/unrevoked consent. Export is idempotent and produces a saved
manual receipt with `delivered=false`; see [conversion workflow](CONVERSION_TESTING.md).

## State machine

```text
CREATED → SOURCE_CAPTURED → RESEARCHING → RESEARCH_COMPLETE
→ BRIEFING → BRIEF_COMPLETE → CONTENT_GENERATING → CONTENT_COMPLETE
→ QA_RUNNING → AWAITING_APPROVAL → APPROVED
             ↘ REVISION_REQUIRED
             ↘ BLOCKED
active execution → FAILED
```

PASS is a QA result, not a workflow approval. Only the guarded human decision function can reach APPROVED. Human rejection from AWAITING_APPROVAL creates a REJECT approval record and moves to REVISION_REQUIRED.

A content revision can start from AWAITING_APPROVAL, APPROVED, REVISION_REQUIRED or BLOCKED. In one transaction it enters CONTENT_GENERATING, inserts a new immutable version, clears the current QA pointer and commits CONTENT_COMPLETE. Old QA/approval IDs fail approval. Fresh QA and approval are required.

SOURCE_CAPTURED precedes the optional source-attestation request. Executing unverified/fixture evidence is allowed for inspection, but deterministic QA BLOCKS it. Attestation cannot be changed after execution starts; correcting evidence requires a new run.

Every transition is guarded in PostgreSQL and creates an audit event. Generic checkpoint calls cannot request AWAITING_APPROVAL or APPROVED. QA and approval functions own those transitions.

## Idempotency

Creation requires an idempotency key. The canonical JSON input hash excludes the key, includes all source/configuration-selection input, sorts keys and uses explicit JSON representations. A tenant/key unique constraint handles concurrency.

Same tenant/key/input returns the original run. Different input produces HTTP 409. Different tenants may independently use the same key. Source and initial workflow checkpoint commit atomically; no partially created source is returned.

## Retries

A session-level PostgreSQL advisory lock prevents concurrent execution of the same run. Each attempt is committed as RUNNING before skill work. Successful artifact writes, attempt completion and checkpoint updates commit together. A partial failed transaction cannot leave a committed duplicate artifact.

RetryableSkillError, TimeoutError and ConnectionError default to three attempts with persisted exponential backoff (1 and 2 seconds before subsequent attempts). Configuration is bounded to at most five attempts; the persisted retry time is honored. Validation, policy and deterministic execution failures do not retry. Exhaustion produces FAILED. QA BLOCKED/REVISION_REQUIRED are policy results, not execution errors.

After interruption, POST execute resumes the last committed state. Successful step keys return their stored typed output. An orphan RUNNING attempt becomes INTERRUPTED and a new bounded attempt is recorded. A process dying after the final allowed attempt results in FAILED on resume. No background scheduler is included; an operator must resume interrupted runs.

Network loss with an uncertain commit requires reconnect/resume; it must not cause blind external side-effect replay. There are no external side effects in M1.

## Internal API

All business routes require Authorization: Bearer plus X-Tenant-ID. Health is intentionally unauthenticated and contains no tenant data. Readiness is authenticated and checks the restricted database role and schema access.

- POST/GET /v1/workflow-runs
- GET /v1/workflow-runs/{id}
- GET /v1/workflow-runs/{id}/artifacts
- GET /v1/workflow-runs/{id}/audit
- POST /v1/workflow-runs/{id}/execute
- POST /v1/source-snapshots/{id}/verify
- POST /v1/workflow-runs/{id}/revisions
- POST /v1/workflow-runs/{id}/approve
- POST /v1/workflow-runs/{id}/reject
- GET /v1/context, /v1/health, /v1/readiness

Approval/rejection requires asset_version_id, research_version_id and qa_report_id. Revision accepts the complete strict CarouselDraft payload.

## Observability

Structured application logs include correlation ID, tenant, workflow, skill attempt and state; only allowlisted fields are logged. Audit, skill and cost tables provide persisted workflow/skill latency, retries, failures, blocked QA, approval wait time and model-usage telemetry. No external monitoring service is connected.

## Official-source workflow (M2)

`MANUAL request → CREATED ingestion → RUNNING → discover page → commit RAW snapshot → normalize → deduplicate/link → version/change events → verify → score audiences → editorial decision → existing M1 workflow → QA → AWAITING_APPROVAL`. Only an authorized approver can then create APPROVED. SCHEDULE_READY identifies an invocable mode, not a running scheduler.

Ingestion terminal states are SUCCEEDED or FAILED. Page references, next cursor and document offset are persisted. A process interruption leaves RUNNING with the last committed offset; execute resumes it. The source's advisory lock prevents concurrent ingestion for that tenant/source. Canonical ownership constraints and opportunity-row locks serialize cross-source normalization. HTTP attempts retain retry timing and error categories; request retries are bounded at three. Long Retry-After values are persisted and stop the cycle instead of being ignored. Repeating a successful ingestion idempotency key returns that ingestion. A changed payload conflicts.

A successful unchanged fetch records a new observation. A changed document produces a version and typed deterministic change events. Date-based status is reevaluated on ingestion; approval always checks the current date even between ingestion cycles. Missing deadline, expiry, stale research, newer opportunity revision, unverified/fixture source or unresolved official conflict blocks approval. Unknown opening dates are never described as applications being open.

The editor can CREATE_CONTENT, WATCH, IGNORE or HUMAN_REVIEW. Broad programme fit is not a promise that an individual business qualifies. Duplicate recent coverage becomes WATCH. An explicit low brand-fit weight prevents promotion from dominating the initial score. No score or model confidence overrides deterministic source eligibility.

M1 state transitions are unchanged. Opportunity checks extend the original QA function and also run in an approval INSERT trigger. Ingestion and approval lock the same Opportunity row, preventing a concurrent source change from slipping through approval. Refreshing evidence requires a new workflow/ResearchPack binding; an old approval never transfers.

## Visual workflow (M3)

`current QA PASS → RenderRun CREATED → RENDERING → PASS / REVISION_REQUIRED / BLOCKED / FAILED`.
PASS means deterministic visual checks passed, not human approval. With exact content APPROVED,
an authorized human reviews the images/caption and creates a separate VisualApprovalRecord.
Only a current, visually approved render can pass the ZIP export guard.

- `GET/POST /v1/workflow-runs/{id}/renders` lists configurations/history or creates and executes a render.
- `GET /v1/renders/{id}` returns the persisted render and visual decisions.
- `POST /v1/renders/{id}/execute` resumes CREATED/RENDERING with a bounded attempt history.
- `GET /v1/renders/{id}/slides/{index}` returns an authenticated PNG preview.
- `POST /v1/renders/{id}/approve` or `/reject` records an exact manifest-hash decision.
- `GET /v1/renders/{id}/export` rechecks approvals/freshness and returns checked PNGs, manifest and caption.

Creation requires asset_version_id, visual_config_version_id and idempotency_key. Repeating identical
input returns the same RenderRun; a different payload conflicts. A terminal failed/rejected render
needs an explicit new request key after correction. A process interruption can resume an already
written immutable output after checksum validation; it never duplicates a committed successful artifact.

Changing content requires the existing new QA/content approval flow and a new render/visual approval.
Changing canonical visual configuration or creating a newer render makes older exports invalid.
An interrupted render that becomes stale is marked FAILED. A failed visual check never advances
the content workflow to APPROVED, and a pre-existing content approval never bypasses visual review.

## Delivery preflight (partial M6)

`CREATED → VALIDATING → DRY_RUN_COMPLETE | BLOCKED | RETRY_WAIT | FAILED`.
A due RETRY_WAIT may enter VALIDATING again. Maximum attempts: three; transient local failures
schedule 1s/2s backoff. Early execution returns the saved waiting state. Policy/freshness failures
are BLOCKED; damaged packages and malformed adapter output fail without retry. Interrupted RUNNING
SkillRuns become INTERRUPTED on resume. A session advisory lock prevents concurrent execution, and
the existing one-success-per-step constraint prevents duplicate committed success.

- `GET /v1/delivery-targets` lists owned target revisions.
- `POST /v1/renders/{id}/deliveries` takes only target_id, idempotency_key and optional mode=DRY_RUN.
- `GET /v1/workflow-runs/{id}/deliveries` lists saved requests/receipts.
- `GET /v1/deliveries/{id}` returns the request and its SkillRun attempts.
- `POST /v1/deliveries/{id}/execute` executes/resumes an eligible saved request.

Writes require OPERATOR. The current exact content and visual approvals are checked on start,
claim and completion; actual bytes are checked before receipt commit. A changed request under the
same tenant/key conflicts. Identical replay returns the historical result; it does not perform a
new check. A terminal failure needs correction and an explicit new request. Nothing is posted.

## Historical metrics workflow (partial M7)

`historically approved render → MANUAL/SELF_REPORTED or FIXTURE subject → immutable observations
→ descriptive comparison`. This flow leaves the original WorkflowRun state and editorial policy
unchanged. It does not require current export eligibility: an expired source or newer asset revision
does not invalidate the historical association. It cannot grant permission for a new dispatch.

- `POST/GET /v1/workflow-runs/{id}/metric-subjects` registers or lists historical associations.
- `GET /v1/metric-subjects/{id}` returns the subject and its saved observations/reports.
- `POST /v1/metric-subjects/{id}/snapshots` imports a typed, explicitly manual or fixture observation.
- `POST/GET /v1/metric-subjects/{id}/learning-reports` creates or lists descriptive comparisons.

Writes require OPERATOR and authenticated tenant context. Observation provenance is inherited from
the immutable subject. Learning accepts only two snapshots of that subject with matching scope and
definitions and strictly increasing UTC times. It subtracts reported counters without turning
unknowns into zeros. Negative differences remain visible as possible corrections; neither positive
nor negative differences establish what caused an outcome. There is no cross-post ranking or
automatic policy update.

Each operation uses a tenant-scoped key and canonical input hash. An identical replay returns the
saved row; changed input conflicts. The learning function computes and commits the report, completed
`learning.describe` attempt, zero-cost telemetry and audit event in one SQL transaction. Validation
rejection or transaction failure rolls back the entire operation; it does not fabricate persisted
failed-attempt history. After an operational interruption or uncertain response, retry the same
request/key to recover the committed result or execute an uncommitted operation once. There is no
external side effect, background retry scheduler or live insights fetch in this slice.

## Internal reply review (partial M8)

`manual event → CREATED → CLASSIFYING → CLASSIFIED → DRAFTING → DRAFT_COMPLETE → QA_RUNNING
→ AWAITING_REVIEW → human decision → REVIEWED_DRAFT / REJECTED`.
Unrecognized input or missing policy ends at HUMAN_REVIEW without a generated reply. Deterministic
QA branches to BLOCKED or REVISION_REQUIRED. Transient execution failures use RETRY_WAIT; exhausted
or non-retryable failures become FAILED. These are community states, not new carousel states.

The `community.classify`, `community.draft` and `community.qa` skills have committed attempt rows
before work begins. Each stage permits three attempts with persisted 1s/2s backoff. Resume marks
orphan attempts INTERRUPTED; a session lock prevents concurrent execution. Exact successful
checkpoints are immutable and never committed twice. Unknown intent and QA findings are policy
results, not reasons to repeatedly retry. No parent WorkflowRun state is changed by this flow.

- `POST/GET /v1/workflow-runs/{id}/community-events` saves/lists observations.
- `GET /v1/community-events/{id}` includes immutable review history.
- `POST /v1/community-events/{id}/reviews` creates and executes a review using selected fact IDs.
- `GET /v1/community-reviews/{id}` returns checkpoints, claims, attempts and decisions.
- `POST /v1/community-reviews/{id}/execute` resumes a saved review.
- `POST /v1/community-reviews/{id}/approve` or `/reject` requires exact draft/QA hashes and APPROVER.

Creation is tenant/key/hash idempotent. An explicit new key creates a new review revision. Approval
locks the workflow then its event/review, checks the latest review and pinned parent revisions,
and reruns the parent evidence QA including official-source conflicts and freshness. It never
inherits an older decision or allows a fixture through. A reviewed draft alone cannot be sent.

## Signed handoff and media follow-up (0016–0017)

Handoff: reviewed business identity + exact reviewed consent → immutable SEND intent →
AWAITING_AUTHORIZATION → separate APPROVER decision → AUTHORIZED → committed attempt →
signed RECEIVED or UNKNOWN_OUTCOME. The runtime verifies receipt HMAC independently in PostgreSQL.
Read reconciliation can recover an old receipt after consent expiry without resending the payload.
A signed NOT_FOUND result does not authorize a replacement send. Revocation/retention expiry can
create a separate REVOKE intent with its own review and signed REVOKED acknowledgement.

All records retain tenant ownership and immutable hashes. The parent content approval is unchanged;
a destination receipt never means a business audit completed. Endpoints, provisioning and exact
state/recovery semantics are documented in [conversion delivery](CONVERSION_DELIVERY.md).

Voice profiles and budgets can be configured by an ADMIN in the speaking-video panel. Saving
configuration does not generate media. Paid reservations require prices checked within 30 days;
free polls/composition/receipt recovery still work when prices age. Failed provider attempts retain
bounded, sanitized request IDs for investigation without permitting uncertain paid replay.

## Explicit connected-provider flows (0009–0015)

Text creator: `exact current brief → persisted policy/budget reservation → typed provider
selection → deterministic fact/template materialization → existing content QA`. A rate-limit
refusal can retry within its saved cap and cooldown. Unknown provider outcomes require review;
an existing checkpoint cannot silently switch providers. Mock mode stays the default.

Social: `current approved content + visual render → exact JPEG/caption/account plan →
AWAITING_PUBLISH_APPROVAL → separate APPROVER decision → AUTHORIZED → CHILD/CONTAINER/POLL
checkpoints → READY → explicit OPERATOR dispatch → PUBLISHING → PUBLISHED`. BLOCKED, FAILED,
REJECTED and UNKNOWN_OUTCOME remain distinct. No automatic publishing is enabled. Unknown posts
require a persisted approver attestation plus a persisted read of the matching provider object;
they cannot be retried by changing the idempotency key. Historical acknowledgements can recover
from a durable receipt even after current content or connection eligibility changes.

Insights: `confirmed connected post → persisted read attempt → immutable PLATFORM snapshot →
second matching observation → descriptive learning report`. Unknown counters stay null, decreases
remain visible, and comparisons never modify policy or confer publication authority.

Community: `signed owned-account comment webhook → immutable PLATFORM event → existing reply
classification/draft/QA/review → separate AUTHORIZE_REPLY → explicit send → SENT`. The reply is
rechecked against current parent evidence and exact text while dispatch holds the relevant locks.
Unknown writes stop for investigation. Manual or fixture events cannot enter platform dispatch.

Workflow provider attempts have persisted telemetry before execution. [Social integration](SOCIAL_INTEGRATION.md)
and [real model execution](REAL_MODEL_EXECUTION.md) document setup, bounded recovery and endpoints.

Rate-limit cooldowns are stored per tenant/account and survive new keys, exhausted attempts and
reconnections. Contradictory unknown/retry flags are rejected by PostgreSQL. Workflow locks precede
account and attempt locks to prevent cycles with audit/evidence constraints. Webhook intake commits
before linking acquires workflow locks; retries recover any persisted but unlinked event.

Account IDs provide stable historical post/comment identity across connection versions. A new reply
intent may use the current connection for an existing reviewed comment, but needs new outbound
authorization. Existing decisions never transfer; a SENT or uncertain reply cannot be repeated by
reconnecting the account. Historical published media IDs are unique within their tenant/account.

Historical reads reserve and pin the latest compatible connection for the original account,
influencer and API version. Revoked, incompatible or changed credentials prevent the read;
an existing durable provider receipt can still recover independently of current credentials.
An approver may reject a stale AWAITING_PUBLISH_APPROVAL or AUTHORIZED plan only before any
provider job exists. This releases the undispatched plan for replacement without losing history.

After publication becomes confirmed, saved comments are linked in bounded local batches.
Immutable links are per-event checkpoints. An interrupted batch can be resumed through
`POST /v1/social-publishes/{id}/comments/relink`; only an OPERATOR may request it. Relinking
makes no provider/model call and grants no reply authorization. A relinking failure leaves
the confirmed post intact and reports RETRY_REQUIRED.


## Research organization

`EditorialProfile revision -> QUEUED -> RUNNING -> supervisor.plan -> research.discover ->
editor.select -> validator.evidence -> COMPLETED / NEEDS_INPUT`.

Retryable failures enter RETRY_WAIT with a bounded persisted retry time; deterministic failures
enter FAILED. Attempts and checkpoints survive interruption. Unsupported categories or missing
credentials become explicit next actions. A manual request is tenant-idempotent; the optional
bounded CLI can resume work but does not install a production scheduler.

A verified proposal becomes a draft only through the existing opportunity-to-WorkflowRun path.
Exact profile, opportunity and evidence revisions must still be current. Independent evidence
validation may block the editor's recommendation. The carousel still needs factual QA, human
content approval, visual review and a separately authorized exact platform publish plan.
Research success never grants publication permission.

Paddle allowances are reserved before enrolled-customer generation. Definitive failures can release
unused allowance; uncertain provider outcomes retain it. Platform-format validation runs before
publishing and again on every retry, and binds the current policy hash to the persisted attempt.
See [organization](AGENT_ORGANIZATION.md), [billing](BILLING.md) and
[format policies](PLATFORM_MEDIA_POLICIES.md) for state/validation contracts.

## Speech audition before presenter generation

The optional audition action stops the existing media executor at `SPEECH_READY`. It commits
the speech attempt, usage/reservation and immutable audio/alignment result before returning;
it does not upload to or submit a presenter job. Repeating audition at the saved checkpoint
does not generate speech again. A separate explicit continuation reuses those exact bytes.

The authenticated audio route is bound to the successful speech hash and migration 0024's
current tenant/source/content/profile guard. Changed parent content, a newer media/profile
revision, revoked evidence or an ineligible terminal state blocks preview. Browser listening
and acknowledgement are not a new approval record. The original internal execute route and
final media QA → human media approval → approved export remain unchanged.

New composition sidecars pin `vertical-safe-v2`, font hashes and measured text bounds. Old
schema-1 receipts remain historical; successful recovery never relabels their layout or moves
their approval onto new bytes. See [the test flow](CONTENT_AND_VIDEO_TESTING.md).

## Video plan and independent approval

Migrations 0025–0027 add exact provider submission recovery, immutable tenant-owned video
plans/steps/claims/approvals and one-shot structured model attempts. Script approval is separate
from parent content and final media approval. Mock mode and guarded tenant/evidence/spending
controls remain intact. See [video planning](VIDEO_PLANNING.md) for contracts, states, API routes and
remaining real-quality acceptance.


## AI-first story coordination (0029–0030)

A tenant-scoped story request pins DETERMINISTIC execution in its immutable research cycle.
It uses configured research defaults only when uniquely compatible, checks allowance, then
selects current verified evidence and reuses the existing proposal-to-workflow boundary.
Same-key resume reuses the pinned operation and workflow; QA never becomes human approval.
Selection first prefers `CREATE_CONTENT` with `POTENTIALLY_ELIGIBLE` for each opportunity,
then applies the same preference before the overall story limit. Relevance scores rank
within that class; persisted audience/version IDs make ties deterministic. A high-scoring
unknown audience cannot hide a qualified audience or crowd out another qualified opportunity.
The exact database evidence checks still run after selection. If nothing qualifies, saved
blocked recommendations remain available for review. Existing successful selection checkpoints
replay their original decision; this bug fix only changes fresh selection steps.
Discovery preserves an explicit topic first, then saved content pillars. If neither exists,
it uses a valid curated keyword from a configured, tenant-owned audience for the source's
exact country, preferring an audience without sector restrictions and then a stable ID.
This is a bounded discovery hint, not an eligibility determination or new source coverage.
The actual request is persisted in the ingestion run. Interrupted legacy blank searches keep
their original request/hash after source, key, window, page-bound and mode validation;
same-key resume does not substitute a new query. Successful saved steps replay unchanged.
Typed blockers separate missing input, retry backoff, execution failure and ready-for-review.
Video planning pins current allowances; only already submitted work may automatically poll
or compose through the free-only endpoint. Uncertain provider outcomes retain their unit.
See [the journey report](AI_FIRST_JOURNEY_IMPLEMENTATION_REPORT.md).

## Progressive creator-to-post journey

Country/language/category → review character/editorial suggestions → guarded influencer creation
→ saved reference and voice status → up to five sourced topic choices → exact proposal selection
→ persisted carousel workflow and QA → human content approval → exact carousel/video review
→ separate publishing authorization → explicit dispatch → saved observation → return Insights.

Missing prerequisites preserve the saved influencer. Unsupported research does not redirect
identity creation into source submission; an operator may explicitly bring a source under
Customize. Character directions are text briefs, not a face/angle pack or voice audition. A
portrait alone does not establish complete angle coverage. Topic selection checks current profile
and expiry. Research retry after default adoption reuses the same cycle. Changing upstream
content/configuration requires fresh downstream checks. Insights loads saved observations only;
the existing explicit platform-observation action remains separate.

Source normalization recovery preserves the original raw response and historical evidence.
Corrected normalization creates a new immutable source revision and opportunity version.
The operator requests fresh topics, selects a current proposal and generates a fresh story
with fresh QA. A legacy incompatible evidence span returns an actionable conflict rather
than an internal error or silently altered evidence. Reusing one normalization revision
with different evidence fails closed. This recovery never carries an old approval forward.

## Visual-first carousel review

After content QA, **Preview carousel design** opens the design workspace before content approval.
The latest visual configuration is selected automatically. **Generate carousel** creates/reuses
the existing persisted deterministic render request; it performs no paid model call and grants no
approval. The viewer shows the authenticated exact PNG, with previous/next and direct slide
selection. Loading all slides remains necessary for visual acknowledgement.

The v3 template uses the pinned owned character portrait and its checksum; missing portraits are
explicit. Overflow or failed disclosure/contrast/glyph checks yields no publishable PNGs. Old
configurations/renders stay historical. Content approval, exact visual approval and platform
publishing authorization remain separate, and revision/freshness guards recheck each boundary.

## Optional generated scenes for speaking video

After approving the exact script/shot plan, select one or two illustrative scenes in the saved
speaking-video request. Saving does not generate anything. Explicit paid image execution stops at
`IMAGE_REVIEW`; an authorized approver reviews the exact image bundle. `IMAGE_APPROVED` permits
reference upload and an explicitly authorized animation submission. Free polling/validation
stops at `AWAITING_APPROVAL`. Exact motion review produces `APPROVED` for the visual bundle only.
The existing parent compositor then reuses exact speech, captions, factual overlays and disclosure,
and requires the existing final media QA and human approval. Stale, rejected, blocked or unknown
visual dependencies cannot be composed or approved downstream. See [details](GENERATED_VISUALS.md).

## Reviewed character setup (0036–0037)

An uncertain portrait remains `UNKNOWN_OUTCOME` with its original reservation. Migration
`0041` permits an explicit owner-reviewed acknowledgement followed by one exact separately
created replacement: `immutable reconciliation → CREATED replacement → committed reserved
attempt → validated private portrait → AWAITING_APPROVAL → human appearance review`.
The acknowledgement pins the old job/input, current identity, current spend policy,
expiry and the total retained original plus replacement ceiling. Ordinary creation and
free recovery cannot use it to replay the old paid attempt. A new uncertain replacement
remains blocked; the reconciliation cannot authorize a third request. The original
charge remains unknown, and no content/video/publishing approval is inherited.

Explicit presentation and editable country-local name suggestions → guarded identity creation
or correction → imported or explicitly generated first portrait candidate → exact human
appearance review → new current visual reference → compatible curated voice → sourced topics.
Changing presentation or direction requires a new portrait; changing identity or its reference
requires a new voice binding. Content, script, final-media and publishing approvals remain
separate. Free recovery cannot replay a paid portrait submission. See
[character references](CHARACTER_REFERENCES.md).

## Customer generation consent (0038)

The product presents customer allowances and a reviewed customer offer; the user explicitly
chooses generation. The server derives its private provider limit and persists the original
request before execution. Replay keeps the same pins and attempts. Portrait import requires
no generation offer; owner-included generation still respects operating limits and human
identity review. Unconfigured customer portrait pricing blocks generation without inventing
a fee. Script, scene, media and publishing reviews keep their exact independent hashes even
when operational cost/usage fields are removed from the displayed response.

## Auto and CEO creation modes (0039)

Create/select influencer and category → save appearance and voice → choose a creation mode
→ prepare a sourced story → **1. Review story → 2. Final video/carousel → 3. Post → 4. Results**.
Advanced source submission and research preferences remain optional tools; unsupported
coverage presents a setup dependency rather than inventing a factual topic.

In **Auto mode**, an explicit request uses saved preferences to select one qualified topic
and prepare the existing story workflow. It does not require a topic field. In **CEO mode**,
the user enters a topic or requests suggestions and chooses an exact proposal. Selecting a
proposal retains its saved ID; its title is not resubmitted as a different search. A typed
explicit CEO generation request requires a nonempty topic, while topic discovery itself can
use the existing research request before the user chooses.

The mode and preferred output are saved together with an expected editorial profile version.
Explicit cycle requests retain those fields and `execution_mode=DETERMINISTIC`; a changed
mode/format with the same idempotency key conflicts. A matching retry resumes its original
cycle, even after preferences change. Proposal drafting and evidence checks still reject
stale upstream revisions. Existing requests with omitted intent keep their original hashes;
newly saved intent is resolved only from their exact pinned profile. Genuine historical
profiles without intent remain unknown.

`ProductionIntent` follows the exact cycle/profile binding through workflow retrieval and
return visits. Selecting VIDEO keeps the journey on video; the saved story draft remains
distinct from a completed script or MP4. Automatic finished-video production is not part of
this implementation. Existing content approval, script approval, explicit generation consent,
final media QA/review and exact publishing authorization still apply. Results require a
confirmed saved publication and actual linked observations. Neither selecting a mode nor
opening a stage starts paid generation, a payment or a social post.
## Prospective video-first accounting

An explicit VIDEO request creates a VIDEO_OUTLINE purpose only while its exact new
workflow is SOURCE_CAPTURED and has no committed artifact/usage. CEO blank-topic
suggestions use the typed SUGGESTIONS request discriminator before exact proposal
selection; entering a topic and selecting a saved proposal remain distinct paths.

Video allowance is checked before research and again at the database boundary.
Planning reserves no video unit; the eventual existing media execution reserves
one VIDEO operation across its stages. Outlines cannot render/export as carousels.
To choose carousel later, create a new carousel story with fresh QA/approval and its
normal allowance. Legacy omitted requests retain their old accounting behavior.
