# Architecture — Growie Media OS

## Creator Studio

The primary console is a modal-first creator workspace: Overview, Influencers, Content Studio,
Channels and Insights. Typed category/influencer APIs persist configuration; source forms and
official discovery reuse existing workflow services. Named users sign in through a server-managed
HttpOnly session. Public marketing, pricing and policy pages are separate from `/app`, whose
server page validates the session before rendering. `/login` handles invited account access;
the product route does not expose the old advanced bearer form. Operator APIs retain bearer
support separately. Switching access clears the workspace and aborts pending requests. Source attestation, QA, content approval,
visual approval and exact social dispatch remain separate server-protected steps.

Migration `0021` adds administrator-provisioned email/password accounts, single-use setup links,
tenant-bound expiring sessions, persisted login throttles and authentication audit records.
The console proxy forwards the session cookie; the API and database revalidate identity and
membership before business operations. Exact-origin checks protect cookie-authenticated writes.
The public sign-in screen replaces the former network gate for console traffic. Direct operator
API routes retain their CIDR gate. See [user sign-in](USER_LOGIN.md); public signup is absent.

The optional source-draft helper creates a typed local-template preview from a tenant-owned
creator and story title. It performs no research or model call. Explicitly using and saving a
draft creates an immutable generated fixture source; migration `0020` prevents that recorded
provenance from being submitted as publishable evidence. The existing workflow and approval
states are unchanged. See [Creator Studio](CREATOR_STUDIO.md) for the real-evidence replacement flow.

Migration 0018 adds immutable tenant-owned `studio_creations` receipts and guarded atomic
influencer/configuration/mission creation. `ENABLE_EXTERNAL_CREATORS=true` enables OPERATOR/ADMIN
creator setup, not public signup, billing or a marketplace. New creators have generic versioned
editorial configuration and text-only identity artwork. Official discovery requires a mission
with a configured editorial policy; assigning a category alone does not authorize ingestion.

Migration 0019 adds `social-editorial-v2` geometry while preserving legacy renders. Reseeding
creates an immutable visual revision; old approvals never transfer. See [Creator Studio](CREATOR_STUDIO.md),
[social design](SOCIAL_DESIGN.md) and [content readiness](CONTENT_READINESS.md). The readiness
checklist is advisory, cannot authorize publication, and does not predict audience engagement.

Migration 0033 adds `social-studio-v3` and appends exact owned visual revisions for existing
creators without rewriting their former configurations, assets or approvals. A larger character
portrait, recurring portrait header, layered surfaces and geometric accents improve the actual
PNG export. Text remains exact and measured in database-validated safe regions; missing portraits
remain explicit. The console offers visual preview before approval and displays complete private
rendered PNGs with slide navigation. Content approval, visual approval and publication remain
separate boundaries. See [social design](SOCIAL_DESIGN.md).

## Reviewed handoff and standalone pilot

Migration 0016 extends manual conversion export with versioned business identity evidence,
exact destination transports, separate human outbound decisions and signed receipt history.
The endpoint and verification key are provisioned with the migration identity; the API cannot
invent destinations or fabricate recipient receipts. Execution is disabled by default. A
committed attempt precedes network work, and consent/destination/identity locks cover final
validation and transmission. Uncertain POSTs are never replayed. See
[conversion delivery](CONVERSION_DELIVERY.md) for the explicit recipient protocol and limits.

Migration 0017 requires media prices checked within 30 days before each paid reservation,
while retaining free checkpoint recovery. Failed attempts keep sanitized provider correlation
IDs. The administrator console can version a voice profile and explicit spending policy;
configuration does not execute a provider call.

The [standalone pilot scaffold](STANDALONE_DEPLOYMENT.md) separates runtime and maintenance
credentials, private persistence and TLS ingress. It does not deploy a host or implement
multi-host orchestration. Local physical erasure of conversion records remains a separate
requirement; expiry blocks use rather than deleting immutable history.

## Connected providers and operations

Migrations 0009–0015 extend the frozen content, evidence and approval foundation. The optional
OpenAI creator selects only configured text and allowed evidence through a strict typed schema;
its attempts, explicit tenant budget reservations and usage are persisted. Mock mode remains the
default. See [real model execution](REAL_MODEL_EXECUTION.md).

Instagram has a separate connected-account boundary with encrypted tokens, a restricted SOCIAL
principal, purpose-bound OAuth state and exact JPEG/caption/account review. A content approval or
dry-run receipt never authorizes a public post. The final bounded publish call holds the existing
content/source/configuration locks; persisted receipts can recover a database interruption without
reposting. Uncertain writes stop in UNKNOWN_OUTCOME. Signed comments can enter the existing
community review flow; a separate decision authorizes the exact reply. Verified platform insight
snapshots and descriptive comparisons retain their own provenance. See
[social integration](SOCIAL_INTEGRATION.md) and [platform learning](PLATFORM_LEARNING.md).

These paths are manually invoked and disabled by default. Local fixture tests do not establish live
provider acceptance. Production scheduling, organizational identity and durable object storage
remain deployment work. [Operations](OPERATIONS.md) describes bounded standalone backup/restore.

## Current media and conversion additions

Migrations 0007/0008 add isolated media and consent/handoff services; see
[speaking video](SPEAKING_VIDEO.md) and [conversion](CONVERSION_TESTING.md). Provider transport
adapters do not own state or approval. Media jobs commit an exact input, attempt and budget
reservation before network work, then checkpoint validated output in a separate transaction.
The local compositor keeps bytes private and reuses verified speech for final audio. Content
approval and perceptual video approval remain separate. Default text generation stays mock;
media execution is disabled unless its independent flag, credentials and budget are configured.

The optional speech audition stops at the existing persisted `SPEECH_READY` checkpoint before
presenter uploads or submission. Migration `0024` adds only a read guard for the exact saved
speech artifact, reusing current tenant/source/content/profile checks under the existing locks.
Listening is not content or media approval. The console requires a separate explicit action
to continue paid presenter generation; existing final media approval stays authoritative.

Conversion is a consent-reviewed manual export, not a call to an existing Growie service.
Its historical content attribution does not confer consent or imply audit completion.

The runtime is a generic typed workflow engine, separate from Codex. The internal Next.js console proxies authenticated requests to FastAPI. SQLAlchemy handles PostgreSQL transactions; Alembic owns schema changes. PostgreSQL is the sole source of truth.

The source is submitted manually. A separate authorized reviewer attests that the exact source/evidence is trustworthy. Labels such as OFFICIAL never confer trust automatically. Fixture sources cannot be attested and QA blocks them.

## Current topology

```text
Internal console → FastAPI → restricted PostgreSQL role
                       ↓
                 synchronous runner
                       ↓
research.extract → research.verify → editor.build_brief → content.carousel → qa.validate
```

All five foundation skills have typed inputs/outputs and persisted attempts. MockAdapter validates strict Pydantic schemas. Real creator execution requires an explicit unexpired tenant policy and configured credentials. Local mock operation has no provider credential dependency.

Persona, voice, visual policy, brand policy, language, editorial settings and safe non-factual templates are versioned configuration. Markdown under characters/sofia remains canonical source material; seed imports it with runtime.json into immutable character and influencer versions. A changed content hash creates a new version. Existing runs retain their original configuration.

## Deliberate boundaries

The synchronous runner uses an advisory execution lock and short checkpoint transactions. Approval and revision use a shared workflow row lock. These boundaries can become Temporal activities later. PostgreSQL supplies the required locking; Redis is not required locally. M3 adds a private local filesystem boundary for rendered binaries; production needs durable S3-compatible storage. Temporal and Redis remain later operational dependencies.

Creator setup is available behind its server feature flag. Public signup, marketplace, automatic publishing/replies and billing remain disabled. Manual video/social paths are described above. Official ingestion is described below. M3 imports a generated character reference pack and renders fixed carousel templates; it does not expose a live image-generation API. Startup rejects unsupported automatic feature flags and real text mode without a credential.

## Production deployment still deferred

Production readiness requires an EU deployment decision, managed PostgreSQL, TLS ingress, an organizational identity/token lifecycle, service-secret distribution and rotation, backup/restore exercises, release/rollback procedures, centralized logs/alerts, resource/concurrency limits, and durable orchestration before unattended execution.

Docker Compose is local development configuration, not a production manifest. It binds ports to localhost. Keep database infrastructure private in production. The privileged migration identity must never be available to API/console workloads.

No connection to Growie production infrastructure is needed or permitted by this setup.

## Milestone 2: source intelligence

A generic SourceConnector interface separates discovery and normalization from tenant-scoped orchestration. SourceDefinition supplies authority, trust, parser version, enabled/access policy, polling limits and normalization preference. Country-specific code stays in connectors and seed data. No generic workflow branches on Sofía, Growie or Spain.

The synchronous IngestionRunner commits its request, HTTP attempts, exact raw response/RAW SourceSnapshot, normalized projection, opportunity/evidence/version and cursor checkpoints independently. It can resume an interrupted page at its saved document offset. A dedicated INGESTOR principal performs official capture; an operator can request execution but cannot mint official attestations.

A live-source workflow binds an immutable Opportunity version and editorial decision to the existing M1 workflow. Its ResearchPack carries typed opportunity context and exact allowed facts. The M1 factual-text policy remains strict: claims must equal their referenced evidence excerpts; free factual paraphrasing is not accepted. Content is a structured excerpt carousel with the configured character voice, disclosure and CTA. This implementation makes no LLM calls and does not claim semantic model reasoning.

Only BDNS and BOE public APIs are enabled. Cámara's parser is available for recorded documents; its live connector fails closed pending source permission. There is no production scheduler. Authenticated creator setup is described above; manual social dispatch has an independent approval boundary.

## M3: deterministic visual production

The renderer accepts only a persisted CarouselDraft and an immutable admin-seeded visual configuration.
It preserves exact text and fact references, with fixed 1080×1350 regions, pinned Inter font bytes,
mandatory disclosure, minimum font sizes and contrast checks. Overflow produces REVISION_REQUIRED;
unsafe/missing glyphs or disclosure produce BLOCKED. Failed visual QA emits no PNGs. Caption text
remains exact publication metadata rather than being silently added to the artwork.

Rendering has its own persisted state and SkillRun; it does not mutate the original content state
machine. Each request pins content/research/QA/configuration and character-reference hashes.
The service writes a temporary private directory, then atomically renames it before committing the
manifest. A process restart can validate those bytes and resume the database checkpoint.

Content approval remains the original M1 transition. Visual approval is an additional immutable
record, covering the exact manifest and underlying content approval. PostgreSQL rechecks source
freshness, current revisions, latest visual configuration and latest render. It validates text
coverage and manifest hashes; the server verifies actual image bytes and dimensions. PostgreSQL
does not inspect raster pixels. Human review remains necessary for appearance and semantic visual quality.

Authenticated endpoints deliver PNG previews and a guarded ZIP export. Public JPEG capabilities exist only for separately authorized social plans, expire quickly and cannot expose arbitrary files.
The console fetches binary previews using bearer headers and revokes temporary browser object URLs.
Export revalidates content and visual approvals under the same locks used for revisions and source
changes. The social service repeats this guard at dispatch; a ZIP download is not publishing.

## Internal delivery preflight (partial M6)

A generic delivery adapter consumes the checked render package behind the existing export guard.
The only implementation is `dry-run-v1`; it constructs no HTTP client and records no external post.
The guard holds the current workflow/source/configuration locks while the service verifies PNG bytes,
constructs an exact typed plan, validates the receipt and commits it. PostgreSQL separately checks
the plan against the pinned manifest and approval records. The receipt records a historical internal
check, not Instagram compatibility or future permission to publish.

Delivery state and attempts are persisted separately. WorkflowRun remains APPROVED; a simulation
cannot advance it to a publishing state. Connected delivery uses a separate reviewed extension
with durable dispatch intent, unknown-outcome reconciliation, account permissions and secret storage.
Never convert a saved dry-run row into a live delivery or blindly retry an uncertain external post.

## Historical metrics foundation (partial M7)

Authenticated operators can associate manual observations or explicitly synthetic fixtures with an
exact historically approved carousel render. MANUAL observations are SELF_REPORTED; an asserted
external reference is not proof of a platform post. FIXTURE observations have no external reference.
This historical manual path never becomes platform-verified. Connected insights use the separate social path; scheduled collection remains absent.

The metrics service preserves immutable input payloads, supplied evidence text and canonical hashes.
PostgreSQL computes a descriptive comparison of two observations of the same subject, with matching
scope and definitions and strictly increasing UTC observation times. Unknown values remain null;
negative deltas remain visible as possible reporting corrections. The typed service independently
checks the SQL result. Comparisons make no causal claim and never modify editorial policy.

Historical content and visual approvals establish the association without rerunning today's export
freshness guard. New revisions or expired evidence do not erase historical measurements. Metrics
cannot approve content, authorize export, infer that a dry run published anything, or change workflow
state. Connected platform collection is separate; automatic policy learning remains absent.

## Internal community review (partial M8)

Manual comment intake is a separate review flow attached to a source-backed WorkflowRun. It does
not change the originating carousel's state. The pinned immutable CharacterConfig may contain a
typed community policy. Deterministic skills classify exact configured phrases, build a reply from
configured creative text and exact selected factual excerpts, then validate it. Unknown input or a
missing policy requires human review. This review engine makes no provider calls. The social bridge
adds signed inbound comments and separately authorized dispatch without weakening its QA.

Each stage persists a SkillRun before execution and commits its checkpoint with successful output,
zero-cost telemetry and audit. SQL independently validates expected output; a caller cannot submit
an arbitrary reply or QA PASS. Approval is separate from parent content approval and ends only at
REVIEWED_DRAFT. Parent revisions, source conflicts/expiry and newer reply revisions invalidate old
approval attempts. Comment text cannot establish factual truth, individual eligibility or consent.

## Agent organization and customer allowances

Migration 0022 adds a generic orchestration layer around the existing intelligence and content
services. A versioned skill registry assigns responsibilities, outcomes, validators and KPI names.
The supervisor persists a bounded research cycle; researcher, editor and independent validator
steps commit attempts and checkpoints. Editorial profiles support multiple categories, audience
segments, geographies and topics. Unsupported source coverage produces a persisted next action.
This is deterministic orchestration around typed skills, not an unconstrained model prompt.

An accepted proposal references exact source, opportunity, score and profile revisions. Draft
creation uses the existing persisted WorkflowRun, SkillRun, QA and human approval boundaries.
Changing preferences or evidence invalidates old recommendations. The CEO cannot grant evidence
verification, waive QA, approve content, grant entitlements or authorize a social post.

Migration 0023 introduces maintenance-enrolled billing accounts, tenant links, influencer slots,
immutable versioned plans, signed Paddle events and serialized usage reservations. Customer
allowances complement existing provider budget controls; owner fee exemption does not remove
provider budgets or content checks. Ordinary tenant administrators cannot grant themselves billing
exemptions or change shared provider prices. Sandbox payment grants cannot fund real generation.

Platform profiles are typed, versioned configuration with official documentation references and
explicit editorial presets. The social service validates decoded bytes at preparation, approval
and dispatch boundaries. Unsupported adapters remain disabled even if media passes a format check.
See [agent organization](AGENT_ORGANIZATION.md), [billing](BILLING.md), and
[platform policies](PLATFORM_MEDIA_POLICIES.md) for contracts and remaining live dependencies.

## Video planning and execution boundaries

Migrations 0025-0027 add exact provider submission recovery, immutable tenant-owned video
plans/steps/claims/approvals and one-shot structured model attempts. Script approval is separate
from parent content and final media approval. Mock mode and guarded tenant/evidence/spending
controls remain intact. See [video planning](VIDEO_PLANNING.md) for contracts, states, API routes and
remaining real-quality acceptance.

## Progressive influencer journey (0031)

Source normalization revision 0032 adds append-only parser recovery to that journey. The same
raw document can produce a new NORMALIZED revision without editing its historical bytes or
evidence. Current observed source plus revision determines opportunity lineage. Repaired
evidence requires fresh topic selection, ResearchPack and QA; protected binding and approval
checks still enforce exact revisions. Deterministic normalization conflicts stop without retry.

Creation pins explicit country, language and optional character appearance direction in the
immutable receipt. Country is an audience target, not an ethnicity inference. Typed localized
template suggestions feed the saved direction; mock previews generate no images. The setup
projection checks actual private reference bytes and exact voice binding but grants no paid
execution or approval permission. Topic lookup can adopt a compatible reviewed default without
creating a workflow or reserving a content unit. Selecting an exact verified proposal then uses
the existing workflow, QA and separate content/media/publishing approval guards. Profile changes
and expiry require fresh topic research. Return-visit Insights reads confirmed Instagram posts
and latest linked platform observations, with unavailable counters null and no provider call.
See [identity contracts](CREATOR_IDENTITY_SETUP.md) for current missing capabilities.

## Illustrative video cutaways (0034)

The optional generated-visual service adds explicit typed Gemini image generation and Higgsfield
silent image-to-video skills to the existing speaking-video workflow. An immutable visual bundle
pins the current character, portrait, approved script/shot plan and dated provider profile. Each
attempt is persisted before provider I/O. Human image review precedes animation; separate human
motion review precedes composition. Final media QA and approval remain separate. The exact
approved narration, factual overlays, aligned captions and AI disclosure remain deterministic.
This is illustrative scene generation, not evidence, a new face library or social publishing.
See [generated visuals](GENERATED_VISUALS.md) for activation, boundaries and remaining live checks.

## Voice recommendations and cost planning

The creator's speaking-voice step uses a maintenance-reviewed ElevenLabs catalogue, a
versioned deterministic `voice.recommend` skill and up to three in-app samples. Catalogue
IDs, provider URLs and pricing inputs remain backend data. Selection creates an immutable
media profile for the exact tenant, current character and portrait revision. It neither
calls TTS nor grants spending, content approval or video approval. Existing preview audio
is privately cached by tenant, catalogue and exact preview URL; no discovery auditions are
generated. See [VOICE_SELECTION.md](VOICE_SELECTION.md).

An internal, database-proved platform-operator contribution calculator includes dated rate evidence, retry
assumptions, payment fees and explicit overhead. Monthly operational telemetry combines
the media, generated-visual, text and script reservation ledgers in one database snapshot, and keeps actual totals
unknown when paid attempts have no charge evidence. It does not replace execution budget
guards, authorize spending, change the $49 plan or enforce a combined monthly profit cap.
See [UNIT_ECONOMICS.md](UNIT_ECONOMICS.md).

## First character reference

The character service handles identity setup before a story exists. Typed import and
explicit bounded Gemini portrait execution produce a private immutable candidate, not
factual evidence or a fabricated content workflow. Guarded human review binds exact bytes
to a new current visual revision. Voice, renderer and speaking-video consumers retain their
current ownership and revision checks. The job ledger joins operational cost projections.
See [character references](CHARACTER_REFERENCES.md) for persistence, recovery and limitations.

## Customer commercial boundary (0038)

Customer prices and content allowances are separate from provider costs and execution
reservations. Product APIs allowlist customer-facing status, content, file integrity
and approval lineage, including nested scene receipts. Original immutable artifacts
and approval hashes remain in storage; projecting a response never reissues approval.
Mock previews use a typed execution mode instead of exposing their zero-cost ledger.

Policy/economics access requires the authenticated stable owner of a maintenance-enrolled
exempt billing account plus tenant ADMIN. Ordinary customer ADMIN is not this authority.
Character consent pins an opaque included offer; SQL derives and freezes its private
reservation atomically. Customer portrait pricing is not yet configured and fails closed.
The approved USD 49 plan remains unchanged. The private pricing planner targets 70%
contribution under explicit complete assumptions, without authorizing a charge or claiming
that current unmeasured workloads satisfy that margin. See [billing](BILLING.md).

## Persisted creator mode (0039)

An influencer's immutable editorial profile can carry `creation_mode` (`AUTO` or `CEO`)
and `preferred_output_format` (`VIDEO` or `CAROUSEL`). Auto selects a qualified topic;
CEO uses the customer's entered topic or exact selected proposal. Category and reviewed
country coverage still control which sources are usable. A relevance score does not
promise virality.

New explicit requests pin the mode, format and expected profile version into the existing
tenant-idempotent research cycle. The independent `execution_mode=DETERMINISTIC` policy
retains free text execution and exact proposal binding. Mode selection grants no spending,
approval, scheduling or publishing permission. Matching replays retain their original
intent after profile edits; new requests require current preferences. Historical profiles
and requests without these fields retain their original payloads, hashes and unknown intent.

The shared `ProductionIntent` response links mode/format to the exact profile ID and version.
Workflow detail, list and studio overview resolve it through the bound proposal's cycle and
immutable profile, never the influencer's latest preference. `VIDEO` describes requested
output; it does not prove a finished video exists. The console progresses through story
review, final content, posting and measured results. Content, script, final-media and
publishing approvals remain separate. Continuously producing finished videos automatically
is not implemented by this change; provider activation and live verification remain separate.
## Private video outline allowance (0040)

New explicit VIDEO organization requests bind an immutable VIDEO_OUTLINE purpose
in the same transaction as workflow creation. Only the actual binding transaction
holds the profile lock; a separate proposal execution lock serializes orchestration
without blocking its own database connection. Purpose is tenant-owned and forced-RLS.

The outline uses the existing typed upstream artifacts and QA without consuming a
carousel unit. The existing render-lineage function keeps its identity and checks,
and also rejects outlines as carousel deliverables. Final media keeps its original
VIDEO reservation and guarded reviews. Historical bindings and usage are unchanged.
See [journey report](AUTO_CEO_JOURNEY_REPORT.md) for verification and remaining limits.
