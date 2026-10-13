# Data model

Portrait reconciliation (`0041`) adds forced-RLS, SELECT-only runtime tables:
`character_reconciliations` pins the exact uncertain run, attempt, input hash, active
owner, current spend policy, bounded combined reservation and expiry. Its immutable
acknowledgement accepts an unknown charge without editing the old attempt.
`character_replacements` links one reconciliation to one new run with composite tenant,
influencer and lineage foreign keys and unique single-use constraints. Both retain their
own immutable audit events. Generation, candidate review and visual-reference approval
use the existing guarded boundaries. Customer views contain only safe linkage IDs.

## Named user sessions (0021)

`private.user_logins` maps a normalized unique email to an existing tenant/principal membership,
with a password verifier and credential generation. `private.login_setups` stores only the
hash of an expiring one-time setup secret. `private.browser_sessions` stores session hashes,
the pinned tenant/principal/generation, expiry and revocation. No session or setup secret is
persisted in plaintext. `private.login_throttles` and `private.auth_audit` hold admission counters
and authentication outcomes separately from editorial workflow audit events.

These identity tables are inaccessible to direct runtime SQL. Security-definer functions with
fixed search paths verify credentials and constrain session issuance. `authenticate()` accepts
valid sessions as well as existing internal bearer tokens and retains the transaction-bound
private request context. Business RLS and exact approval/revision guards are unchanged. Account
provisioning, role assignment, reset and revocation use the separate maintenance identity.
See [user sign-in](USER_LOGIN.md) for operational commands and limitations.

## Generated source drafts (0020)

`source_snapshots.source_type` also accepts `GENERATED`. A database CHECK requires generated
sources, reserved `generated:` origins and `source_draft_policy` metadata to be `INTERNAL`
fixtures. Existing immutable-source, tenancy, evidence, QA and guarded approval constraints
remain unchanged. Draft previews create no records; an explicit save uses the existing
WorkflowRun/source transaction and idempotency key. A new real-source story gets a new snapshot
and workflow rather than modifying or promoting a generated snapshot.

## Creator setup and social design (0018–0019)

`studio_creations` is an immutable creation receipt with tenant-composite ownership of the
influencer, influencer version, mission and character version. `(tenant_id, idempotency_key)`
is unique. Its strict input payload and canonical input hash bind retries to exactly one
creator; changed payloads conflict. The guarded creation transaction writes the identity,
mission, character configuration and initial visual configuration atomically. A retry after
an interrupted response recovers that exact creator through its immutable receipt.

The category is versioned creator configuration, not a hard-coded workflow branch. Generated
policy uses only predefined non-factual creative text and mandatory disclosure. Every new
business row follows forced RLS and the existing authenticated membership context.

0019 extends the guarded render manifest validator with fixed geometry selected by the exact
visual template version. It adds no mutable approval escape hatch. Existing visual versions,
content/QA bindings, hashes and approvals retain their original meaning. Readiness is a typed
read-only snapshot, not a persisted permission or an invented performance observation.

## Handoff and media follow-up (0016–0017)

`business_identities` and `business_identity_reviews` preserve exact versioned registry evidence
and a separate human attestation. This remains reviewed operator evidence, not automatically
verified identity or consent. `conversion_transports` pins an administrator-provisioned HTTPS
endpoint/protocol to a destination revision; its HMAC verification key lives in a private table
unreadable by the runtime role.

`conversion_deliveries`, `conversion_delivery_decisions`, `conversion_delivery_attempts` and
`conversion_delivery_results` preserve exact SEND/REVOKE payloads, approvals, committed network
intent and signed receipts. Tenant-composite foreign keys, forced RLS, immutable rows and
security-definer guards enforce lineage. A new key cannot replay an uncertain/sent request.
Attempts retain SkillRun, CostEvent and AuditEvent linkage. Expiry bounds permitted use and
requests remote retention; it does not implement local physical erasure.

Migration 0017 adds nullable bounded `media_jobs.failure_request_id` and guarded media rate
freshness checks. Terminal failure IDs cannot be changed and confer no retry authorization.

Migration 0007 adds `media_profiles`, `media_spend_policies`, `media_runs`, `media_jobs` and
`media_approval_records`. Profiles pin an influencer/visual revision, authorized voice and
dated rate card. Media runs pin exact content/research/QA/approval lineage. Jobs pin hashes,
provider attempts and expected-cost reservations; actual paid cost remains nullable when
unknown. Approval pins the exact final manifest and independent human quality attestations.

Migration 0008 adds `conversion_destinations`, `conversion_requests`,
`conversion_attestations`, `conversion_revocations`, `conversion_exports`. Opaque subject
references and explicit consent evidence are distinct from content attribution. Consent
expiry, series revocation, exact hashes and current destination/request revisions are checked
at review/export. These ten tables have forced tenant RLS and guarded runtime writes.

All entity primary keys are UUIDs. Tenant-owned rows have tenant_id and UNIQUE(tenant_id,id). Composite foreign keys preserve ownership and lineage independently of application filters. Timestamps are timezone-aware; business date rules use UTC. Audit events also have an ordered sequence because several transitions can commit in one transaction.

## Tables

| Group | Tables |
|---|---|
| Identity | tenants, principals, tenant_memberships |
| Configuration | influencers, influencer_versions, missions, character_config_versions |
| Evidence | source_snapshots, facts, research_packs, research_pack_versions, research_pack_sources, research_pack_facts |
| Content | content_briefs, brief_facts, content_assets, content_asset_versions, content_claims |
| Workflow | workflow_runs, skill_runs, qa_reports, approval_records, audit_events |
| Operations | cost_events |

The private.request_context table is inaccessible to runtime SQL. It binds authenticated tenant/principal identity to a database backend and transaction, not caller-writable session variables.

## Evidence lineage

SourceSnapshot stores raw content, SHA-256 checksum, origin/URL, publisher, classification, capture/submission times, environment, fixture flag and submitter. Capture data is immutable to runtime. The guarded source-attestation function sets verification status/reviewer/time/comment exactly once, before execution.

Facts contain stable UUIDs derived from snapshot, span and statement. Offsets are zero-based Unicode code-point offsets with an exclusive end. Out-of-bounds and duplicate spans are rejected before creating a run. Both input validation and a database trigger verify the exact source span. Normalized statements in M1 are verbatim excerpts with ASCII spaces trimmed consistently with PostgreSQL; arbitrary paraphrases are intentionally unsupported.

ResearchPack versions link to permitted snapshots and facts. Brief fact membership is constrained to the exact research revision. Content claim rows bind an asset revision, field path and fact to the brief's allowed facts. Fabricated, cross-tenant and unrelated references fail database constraints.

Grant data includes optional amount/currency, geographies, business types, opening date, deadline, required evidence, eligibility status and per-field evidence quotations. Mandatory dates and eligibility evidence must exist; supplied structured values must occur in their source quotation. UTC date logic rejects expired/inverted deadlines. Grant metadata cannot be labeled GENERAL. Confidence cannot override these checks.

## Revisions

Character, influencer, research and content versions are immutable. Version numbers are positive and unique within their parent. Typed payloads carry schema_version=1 and content hashes. PostgreSQL columns and foreign keys, rather than JSON alone, enforce current artifact ownership and lineage.

Research and brief generation currently create one immutable research version and brief per run. Correcting source/research requires a new idempotency key and run; content-only changes create a new ContentAsset version in the existing run.

QA binds to a content/research revision and policy version. Approval binds to the exact run, content version, research version and QA report. Historical approvals remain immutable but are never inherited by new revisions.

## Costs

Each SkillRun records skill/schema versions, provider/model/adapter, attempt, hash, timing, status, retryability, output and artifact references. Prompt version is null because no model prompts run. Mock execution is explicitly provider=mock, cost=0, is_mock=true. CostEvent records zero token usage, USD and mock-zero-v1 pricing. No fabricated estimates are used.

## Milestone 2 additions

Migration 0002 adds source_definitions, ingestion_runs, ingestion_attempts, raw_source_documents, source_observations, opportunities, opportunity_versions, source_links, opportunity_facts, verification_conflicts, change_events, duplicate_candidates, audience_segments, mission_editorial_policies, relevance_scores, editorial_decisions and workflow_opportunities. Every table is tenant-owned with forced RLS and composite ownership foreign keys.

SourceSnapshot now also supports ingestion outside a WorkflowRun. RAW snapshots preserve the exact UTF-8 official response and checksum before parsing. NORMALIZED snapshots retain typed-parser text and a parent pointer to the raw snapshot. Workflow source copies link to the normalized parent; relational evidence spans continue to target their exact text. The original response is always retrievable through raw_document_id. A parser failure still leaves a raw snapshot. M1 manual submission remains limited to 100,000 characters; bounded HTTP responses are limited to 2 MB.

Opportunity is a stable tenant/canonical-ID root. Its versions, links, facts, change events and conflicts are immutable. The optional grant profile distinguishes UNKNOWN eligibility from YES/NO, programme budget from applicant maximum, and recorded dates from unresolved relative rules. Repeated identical captures add observations without changing evidence or manufacturing an Opportunity revision.

One Opportunity can reference multiple original sources. BDNS identifiers are canonical when explicitly present; BOE/Cámara cross-references must be explicit and unambiguous. Similar titles create POSSIBLE_DUPLICATE records only. Conflicting known date/amount/eligibility fields retain both sources and block factual approval. Conflicts currently require investigation; automatic conflict resolution is deliberately absent.

Relevance scores store eligibility separately from weighted component scores. Mission policies and segments are versioned/admin-seeded data. Editorial decisions include mission objective, content mix, history references, evidence context and reasons. Workflow bindings pin exact opportunity/source/editorial revisions and a database-capped evidence expiry.

## M3 additions

Migration 0003 adds `visual_config_versions`, `render_runs` and `visual_approval_records`, all with
forced tenant RLS and composite ownership constraints. Visual configurations contain typed layout,
font hashes and optional exact character-reference hash/provenance. They are immutable, consecutive
admin-seeded revisions. A newer canonical visual configuration makes earlier renders stale.

RenderRun records exact workflow/content/research/QA/configuration IDs, tenant-scoped idempotency,
input hash, ordered sequence, state, timestamps, error category and immutable terminal manifest.
The manifest covers PNG checksums/dimensions, exact text coverage/fact IDs, fonts, portrait, renderer
version and visual findings. Files live privately under tenant/render UUID paths in local development.

VisualApprovalRecord pins the exact render manifest and matching immutable Content ApprovalRecord,
approver, decision and timestamp. Runtime cannot directly insert or modify protected visual tables.
New content, QA, visual configuration or render revisions cannot inherit an earlier visual approval.

`visual.render` records a deterministic SkillRun and zero-cost CostEvent. Interrupted attempts are
preserved. Imported reference images record provider/tool and prompt provenance separately; their
unreported model/tokens/cost are null. They are not represented as zero-cost runtime model calls.

## Delivery preflight (0004)

`delivery_targets` stores immutable, consecutive configuration versions scoped by tenant and logical
target key. Only DRY_RUN mode and the typed dry-run adapter configuration are accepted. New versions
can disable a target; execution requires its latest enabled version. There are no credentials here.

`delivery_runs` pins the exact render manifest, target version, workflow, asset/research/QA revisions,
content approval and visual approval. Composite foreign keys enforce ownership and approval lineage.
Tenant/key uniqueness plus a canonical request hash make creation idempotent. State, attempt count,
retry timestamp, errors and timestamps persist before work. A terminal successful run stores immutable
schema-versioned plan and receipt payloads with canonical hashes. No external post exists.

Both tables force RLS and grant runtime SELECT only. Guarded functions perform writes. Terminal
deliveries and all target versions are immutable. `delivery.dry_run` SkillRun attempts and CostEvents
explicitly record provider=mock, zero tokens and zero cost; audit events record each transition.

## Historical metrics foundation (0005, partial M7)

`metric_subjects` pins the workflow, exact content/research/QA revisions, render manifest hash and
historical content and visual approval records. MANUAL requires an operator-supplied external
reference and records SELF_REPORTED verification. FIXTURE requires a null external reference and
retains FIXTURE verification. The server derives ownership and lineage; callers cannot supply
approval IDs or relabel an existing subject. A manual platform/reference pair is unique per tenant.

`metric_snapshots` retains immutable schema-versioned input, supplied evidence text, metric-definition
notes, canonical content hash, observation time, receipt time (`created_at`) and creator. Reach,
saves, shares, comments and follows are explicit nonnegative integers or null; null means unknown,
whereas zero is a reported value. Counts are capped at the JavaScript safe-integer limit. Timestamps
must be UTC and cannot be in the future. The only supported scope is LIFETIME_CUMULATIVE. Evidence
is retained as an operator assertion, not independently verified platform data.

`learning_reports` binds two snapshots through composite foreign keys to the same subject. It stores
their exact IDs/hashes, the deterministic algorithm version, typed comparisons, provenance and
limitations. Matching definitions and scope are mandatory; the second observation must be later.
Missing values produce unknown deltas, and no comparable values yields INSUFFICIENT_DATA. Decreases
are preserved, not clamped or presented as proven audience loss. Reports explicitly record
`causal_claim=false` and `policy_updated=false`.

All three tables are immutable, force tenant RLS and allow runtime SELECT only. Guarded functions
enforce tenant-scoped idempotency and append workflow audit events. A successful learning report,
its deterministic `learning.describe` SkillRun and its zero-token, zero-cost CostEvent commit in one
transaction. No model call or paid usage is represented by this computation.

## Internal community review (0006, partial M8)

`community_events` stores immutable manual/fixture input with origin, opaque participant reference,
exact comment, capture/receipt timestamps, content hash, creator and tenant-scoped idempotency.
MANUAL is an operator assertion, not verified platform provenance. FIXTURE is permanent.

`community_reviews` stores consecutive event review revisions, exact parent asset/research/QA/
content approval and influencer/configuration references, selected facts, policy hash, execution
state, retry metadata and immutable typed classification/draft/QA checkpoints. Each stage has
separate persisted SkillRun attempts; failures do not change the parent WorkflowRun.

`community_reply_claims` links reply fact blocks to exact current-parent content_claims and
brief_facts with composite foreign keys. Factual text is copied verbatim from those fact records.
`community_decisions` binds an immutable human decision to the exact review, parent revisions,
draft hash and QA hash. A new reply creates a new review revision, never overwrites a decision.

All four tables force tenant RLS and deny direct runtime writes. Guarded functions validate
ownership, state transitions, typed output, current source eligibility and permission. The optional
community policy is versioned inside CharacterConfig; older pinned configurations remain unchanged.

## Connected model and social extensions (0009–0015)

`text_ai_policies` holds immutable tenant rates, models, bounded call/spend limits and expiry.
`text_ai_attempts` pins the exact current research/brief/configuration, request hash and policy
before a real request. Unreported usage/cost remain null; reserved limits are not actual charges.

`social_oauth_states`, `social_connections` and `social_revocations` capture account lifecycle.
Encrypted provider tokens live in private, non-readable `social_credentials`; the external vault
key is never stored in the database. Global account ownership prevents cross-tenant attachment.
Only the tenant's restricted SOCIAL service identity can decrypt through a guarded function.

`social_publish_runs` pins all original content/visual revisions and approvals plus the exact
JPEG plan/account. `social_publish_decisions` adds a separate human authorization.
`social_publish_jobs` stores each reserved provider attempt. Partial uniqueness prevents a new key
from repeating a pending, uncertain or completed render/account post. `social_reconcile_requests`
records immutable approver assertions before provider reads. `social_insight_snapshots` retains
typed metrics and response provenance; `social_learning_reports` holds deterministic comparisons.

`social_webhook_events` preserves signed, normalized inbound comment evidence. `social_comment_links`
ties that evidence to a confirmed owned post and immutable community event. `social_reply_runs`,
`social_reply_decisions` and `social_reply_jobs` preserve exact reviewed text, send authorization,
attempts and acknowledgements. No operator API can label arbitrary manual text as PLATFORM.

Every tenant-owned addition forces RLS and denies direct runtime writes. Composite ownership
constraints and guarded functions enforce linkage; model/platform telemetry continues to use
SkillRun, CostEvent and AuditEvent. See [social integration](SOCIAL_INTEGRATION.md).

`private.social_account_cooldowns` stores bounded shared Retry-After state independently of
caller-selected keys. Migration 0014 derives stable account IDs on existing comment/reply lineage,
keeps historical connection evidence immutable, and adds account-scoped confirmed-post and
uncertain/sent-reply uniqueness. It does not rewrite prior approvals or provider acknowledgements.

Migration 0015 pins `read_connection_id` on each INSIGHTS/RECONCILE job. A historical post keeps
its original account, influencer and API-version provenance while a read may use a compatible
current connection. Dispatch approvals never transfer. A plan with no provider jobs may receive
an immutable REJECT after authorization; the prior authorization stays in history.


## Agent organization (0022)

`organization_skills` is the versioned capability/outcome/KPI registry. Maintenance-controlled
`organization_source_coverage` maps generic category/country to supported connector types.
Tenant-owned `organization_profiles` hold immutable editorial revisions. `organization_cycles`
pin the profile, request hash and idempotency key; attempts and immutable attempt results retain
each checkpoint. `organization_ingestions` links real ingestion runs without copying evidence.
`organization_proposals` pins the evaluated opportunity and audience, verification outcome,
expiry and recommended action. `organization_proposal_workflows` binds a durable content workflow
per proposal. `organization_audit` records transitions. Runtime writes are guarded and tenant
tables force RLS with composite tenant/parent ownership constraints.

## Customer entitlements (0023)

Billing accounts are maintenance-enrolled and linked to stable tenant/principal identities.
Influencer slots record free/paid/owner entitlement independently from tenant ADMIN. Plan versions
are immutable. Paddle customers, subscriptions, event receipts and checkout attempts retain provider
IDs and environment. Signed events and chronology establish paid access; UI callbacks cannot.
Usage reservations serialize allowance consumption per account/influencer/period and hold unknown
provider outcomes. Database triggers enforce quotas at existing content/media execution boundaries,
including direct runtime SQL attempts. See [billing](BILLING.md) for exact tables, settlement,
sandbox isolation, owner exemptions and maintenance recovery.

## Exact speech preview (0024)

`check_media_audio_access(uuid)` is a restricted security-definer read guard, not a new approval
transition. It checks authenticated tenant ownership, locks the existing workflow/media rows,
reuses current source/content/profile validation, and returns only the hash-validated successful
SPEECH job result for an eligible run. The API additionally requires the exact requested audio
hash and verifies bounded private MP3 bytes. It cannot read another tenant's speech, accept
stale content, approve a media run or authorize spending. No tables or workflow states are added.

## Video planning persistence

Migrations 0025–0027 add exact provider submission recovery, immutable tenant-owned video
plans/steps/claims/approvals and one-shot structured model attempts. Script approval is separate
from parent content and final media approval. Mock mode and guarded tenant/evidence/spending
controls remain intact. See [video planning](VIDEO_PLANNING.md) for contracts, states, API routes and
remaining real-quality acceptance.


## AI-first allowance and research defaults (0028–0030)

Video plans include immutable allowance snapshots. Historical NULL snapshots retain prior
validation. organization_cycles.request can pin DETERMINISTIC; its identity is immutable,
one proposal workflow is enforced per coordinated cycle, and paid text attempts are denied
at the database boundary. organization_research_defaults stores immutable tenant/category/
country versions, exact policy and audience bindings, administrator and creation timestamp.
Forced RLS and guarded configuration/application follow the existing tenant model. Policy
adoption records retain default_binding_id for lineage. No source-less verified research
mode or automatic approval is introduced.

## Creator targeting and return observations (0031)

`studio_creations.payload` gains optional ISO `target_country` and bounded plain-text
`character_direction`. Both enter the schema-version-1 receipt hash and immutable lineage; absent
fields preserve legacy retries. SQL validates them in guarded creation and receipt constraints.
Appearance direction also remains in the initial immutable character visual policy. The initial
organization profile uses the selected country, as does default selection. Topic-cycle
`profile_id` pins exact editorial preferences. Setup and post-insights are typed projections of
current configuration, `social_publish_runs` and latest exact linked `social_insight_snapshots`;
no generated image, provider job, new metrics table or fabricated engagement is implied.

## Immutable source normalization revisions (0032)

`source_snapshots.normalization_revision` is a bounded positive integer, defaulting to 1
for existing records. RAW and MANUAL captures always use 1. An ingested NORMALIZED snapshot
is unique by tenant, raw document, representation and normalization revision. A corrected
parser therefore creates new evidence from the same unchanged raw capture instead of editing
history. Fact IDs remain bound to the exact snapshot and span; extractor versions include
the normalization revision. Source observations select the latest capture, with revision as
the deterministic tie-breaker for the same raw document.

The guarded opportunity binding propagates the original normalization revision into its
workflow copy while retaining exact checksum and evidence comparison. The runtime gains no
UPDATE or DELETE privilege. An immutable-revision trigger also rejects maintenance rewrites;
its narrow exception is the existing initial MANUAL-to-NORMALIZED workflow binding. A fresh
normalization changes opportunity lineage and requires a fresh topic, ResearchPack and QA.
No old content or approval is transferred.

## Influencer-led visual revisions (0033)

`social-studio-v3` has its own exact database-validated text regions. Its manifest keeps the
original draft, facts, caption, disclosure, font hashes, character checksum and configuration
hash. Larger portraits and geometric decoration do not introduce factual text or verification
badges. Missing references remain null and produce abstract artwork rather than a substituted face.

The migration appends one configuration revision to each influencer whose latest configuration
uses v1/v2, changing only its template identifier. Owner locks serialize allocation; font bytes,
palette, reference metadata and ownership stay unchanged. Existing render/manifests/approval rows
are never modified. New creators use v3. A prior design approval does not authorize the new
configuration; preview, visual QA and a fresh exact visual approval are required before export.

## Generated visual lineage (0034)

Five additional tables use tenant ownership, composite foreign keys and forced RLS:
`generated_visual_profiles`, `generated_visual_runs`, `generated_visual_jobs`,
`generated_visual_approvals` and `generated_visual_compositions`. Profiles are immutable dated
rate/configuration versions. A run pins one media request, current visual revision, exact approved
video plan and script hashes; one bundle is allowed per media request. Job attempts persist exact
inputs, provider submission intent, reservations, results, usage and errors. Image and video
reviews are distinct immutable records referencing exact manifest hashes. Composition bindings
pin the approved visual bundle to the parent composition attempt.

The runtime role receives scoped reads and guarded function execution, not unrestricted writes.
Existing media spend and customer VIDEO allowances include generated-visual execution. Actual
provider costs remain unknown unless reported; reservations are not presented as actual charges.
Normalized clips retain checksums and native dimensions of the original provider bytes.

## Curated voices — migration 0035

`voice_catalog_versions` records a tenant-owned immutable maintenance catalogue, observed
time, source reference, hash, reason and expiry within seven days. Its
`voice_catalog_entries` retain typed provider metadata and the exact reviewed generation
profile. Runtime has SELECT only; customer ADMIN cannot publish or edit rate cards.

`media_profiles` gains optional composite catalogue/key and character configuration
references. The protected `select_curated_voice` function binds those to the current owned
portrait/character, checks a fresh catalogue and reviewed prices, locks the influencer and
reuses an identical latest selection under concurrency. Language eligibility requires the primary
language or a verified language entry for the exact reviewed speech model. `voice_selection_events` preserve
actor, exact configuration/profile/catalogue, algorithm version and deterministic zero
cost. All three new tables force tenant RLS and immutable history.

The commercial platform-policy trigger allows this exact catalogue-derived payload only;
it continues to reject arbitrary customer prices and operating ceilings. New media needs a
current catalogue selection. Existing media/job execution retains its historical rate card
and existing 30-day price review/currentness/approval rules; a changed character is blocked
before a new job. No voice choice grants human media approval.

## Character identity and first portrait (0036–0037)

Optional explicit character presentation and direction belong to immutable configuration.
`studio_identity_revisions` records guarded edits against exact prior character/visual
revisions. Changed presentation or direction clears the new reference binding; a name-only
edit preserves its owned bytes. Historical stories and approvals remain unchanged.

`character_generation_policies`, `character_runs`, `character_jobs`, `character_approvals`
and `character_events` have forced tenant RLS and runtime SELECT-only table grants.
Candidates pin current configuration and an immutable normalized PNG manifest. Exact
human approval appends a visual configuration revision, invalidating prior voice bindings.
Job telemetry records reservations separately from observed costs. See
[character references](CHARACTER_REFERENCES.md) for recovery and storage boundaries.

## Customer price authority (0038)

This migration adds guarded functions and triggers, not a replacement billing ledger.
`billing_platform_operator()` returns only whether the current authenticated ADMIN is
the stable owner of the current tenant's explicitly exempt account. Private commercial
tables remain inaccessible. Enrolled workspace administrators cannot author provider
policies; exact maintenance-curated voice selection remains the narrow exception.

`start_customer_character_run` accepts an opaque offer identifier and derives the private
reservation from its immutable policy under creation/policy locks. Idempotent replay pins
the original offer and limit; a new request against an old offer fails. Commercial triggers
also reject enrolled customer paid portrait creation/reservation through internal SQL until
a retail offer is configured. Existing tenant RLS, revisions and guarded approvals persist.
Public schema-2 character views omit operational fields and retain original approval hashes.
## Creator mode and output accounting (0039 / 0040)

An organization profile may save paired `creation_mode` (AUTO/CEO) and
`preferred_output_format` (VIDEO/CAROUSEL). A new explicit cycle pins that profile
and expected version. Its API `ProductionIntent` contains the mode, format and
exact profile ID/version. Historical omitted payloads and hashes remain unchanged.
Request intent is not a produced asset or an approval.

`workflow_output_purposes` records only prospective VIDEO_OUTLINE assignments.
Its tenant/WorkflowRun key, exact proposal binding, cycle and creator are enforced
relationally. The immutable assignment is made before research/usage through a
guarded organization binding. It is never inferred from a later profile edit.

`output_purpose` is a separate optional response field. A private video outline
reuses typed, evidence-backed upstream content without spending a carousel unit.
It cannot become a carousel render/export; creating a carousel requires a new
ordinary carousel workflow. The eventual media-run VIDEO reservation, provider
cost ledger and all exact approvals retain their existing semantics.
