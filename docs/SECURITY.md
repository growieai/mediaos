# Security

Migration `0041` adds an explicit, single-use portrait reconciliation boundary. An active
platform-owner administrator acknowledges the exact uncertain run/job/input and retained
unknown charge; the database appends an immutable acknowledgement and one separately
reserved replacement link. The original run, attempt, usage and cost are never edited or
refunded. A combined reservation ceiling covers both attempts across UTC-day changes, in
addition to the normal tenant spending lock and current daily policy. Reconciliation does
not grant approval, replay the old request or permit an arbitrary new generation.

The private maintenance context entry requires the separate `mediaos_admin` session user,
the active exempt billing-account owner with tenant ADMIN membership and the exact owned
run. It is not granted to the runtime role and does not issue credentials, change roles or
create a browser session. Maintenance acknowledgement events identify their authorization
mode. Read-only service tokens cannot be used for these writes. The customer contract
exposes only safe reconciliation/replacement IDs; internal retained costs remain private.

Creator Studio does not add anonymous signup or bypass membership. Creator creation requires
the server feature flag plus OPERATOR/ADMIN authorization. The SQL guard validates the typed
allowlist and constructs disclosure/creative policy itself; callers cannot supply arbitrary
allowlisted claims. Immutable tenant-scoped receipts preserve idempotency and audit correlation.
Portrait previews validate the configured private file, size and content hash before returning
authenticated bytes. Cross-tenant access stays invisible through forced RLS.

Named users use administrator-provisioned email/password authentication with HttpOnly sessions.
The public marketing/pricing/policy pages contain no workspace data. `/app` verifies the opaque
session against the private API on the server before rendering; invalid sessions redirect to
`/login`, and backend failure returns a retry-only view. Cookie presence alone cannot unlock
the product. Protected responses are no-store/noindex. Browser product access accepts no
bearer-login shortcut; service bearer authentication remains available to internal APIs/CLIs.
See [user sign-in](USER_LOGIN.md) for setup,
expiry, revocation, throttling and exact-origin protection. Switching access aborts requests and clears selected
artifacts, OAuth results and review state; stale response handlers cannot update another scope.
The score is read-only, and all actual approvals/exports/posts continue to recheck database policy.
No image generator, provider billing permission or automatic social permission is enabled by
creating an influencer or choosing a category.

Onboarding draft previews require OPERATOR/ADMIN membership and the creator feature flag.
Inputs and the three returned suggestions are bounded typed schemas. Mock preview constructs
editorial intentions locally, makes no provider call and writes no creator, workflow or approval
artifact. Non-mock requests fail explicitly until a separate live drafting adapter is implemented.
The browser discards suggestions after context changes; inserting a draft requires a separate
user action, and only the final guarded creator submission persists the reviewed fields.

Source draft previews likewise require OPERATOR/ADMIN and a tenant-owned creator. They use local
templates only, with strict bounded input/output schemas and no provider/network execution.
Migration `0020` requires any `GENERATED` source type, reserved `generated:` origin or
`source_draft_policy` metadata to retain `INTERNAL` classification and `is_fixture=true`.
The API mirrors the constraint. Immutable snapshots cannot shed the fixture flag; existing source
attestation, QA and guarded approval reject them. Editing draft text does not remove provenance.
This protects recorded provenance, not arbitrary copy/paste relabelling: human authenticity
review remains required for submitted manual sources.

The signed handoff extension (0016) requires a separately reviewed business identity, existing
explicit consent, migration-provisioned destination and fresh exact outbound authorization.
The runtime cannot read the private recipient-verification key or manufacture a successful
receipt. Outbound credentials are environment-only; destinations accept public HTTPS addresses,
with DNS validation/address pinning and no redirects. Unknown writes cannot be replayed, even
with a new key. Receipt reconciliation is a separate persisted read. Revocation uses a separately
reviewed minimal notice and never implies that downloaded data has been physically erased.
See [conversion delivery](CONVERSION_DELIVERY.md), including its local retention limitation.

The standalone deployment scaffold keeps database ports private and direct operator APIs CIDR-restricted.
Console/sign-in traffic is reachable from ordinary networks and enforces application authentication
for workspace data. Migration secrets remain separate from workloads. Its initial configuration
disables all live dispatch. Hosted verification and remaining operational requirements are recorded
in [the hosted pilot report](HOSTED_PILOT.md).
The media administrator UI stores no provider secrets and requires fresh price/budget confirmation;
the database independently enforces permissions and a 30-day rate-card review window (0017).

Media provider secrets are environment-only `SecretStr` values and never part of profiles,
audit payloads or console responses. Paid execution is off by default. An ADMIN must version
a rate card and expiring spend policy before the runtime can reserve a paid attempt. A daily
tenant lock protects concurrent reservations; failure/unknown outcome does not refund them.
Provider account limits remain necessary because a configured rate card is not billing truth.

New media/conversion tables force tenant RLS, use composite lineage constraints and deny direct
runtime mutations. Exact human media approval cannot replace content approval. Preview and
download retain parent/source locks while rechecking the actual files. The media fetcher only
accepts the documented HeyGen CDN, pins validated public DNS addresses, rejects redirects and
never forwards API credentials. JSON/MP4 responses are bounded and private; signed provider
URLs are excluded from workflow/media API payloads. See [media setup](SPEAKING_VIDEO.md).

The speech audition endpoint executes only as far as the saved speech checkpoint. Its private
audio preview route requires authenticated tenant membership, the exact successful speech hash
and the database's current source/content/profile guard (0024). The bounded audio/mpeg proxy
response is no-store; it does not expose signed provider URLs or accept arbitrary files. Browser
playback and its continue checkbox are user experience controls, not substitutes for the
existing database-protected final media approval or paid execution authorization.

Conversion consent is explicit and revocable. A prior content/comment approval is not consent.
Fixtures remain permanently blocked for handoff; exports make no network request.

An OPERATOR cannot approve content.

The connected-provider extension retains these boundaries. A dedicated SOCIAL principal has no
OPERATOR role and can perform only guarded connector writes. Tokens are encrypted with an external
vault key in a private database table; only the tenant connector can retrieve them. The database
prevents one provider account from being attached to multiple tenants. OAuth state is signed,
purpose-bound, short-lived and single-use; initiating ADMIN membership is rechecked at completion.

Public dispatch requires current content and visual approval plus a separate exact JPEG/caption/
account decision. The final POST holds current-source/revision/account locks. Ambiguous writes
stop in UNKNOWN_OUTCOME; changing a request key cannot duplicate them. Reconciliation records an
approver's assertion and a provider-read attempt before checking exact ownership/content. Signed
webhooks confer comment provenance only for owned confirmed posts; they never authorize replies.
See [social integration](SOCIAL_INTEGRATION.md) for dispatch and secret-recovery requirements.

Access logs discard request targets, queries, headers and exception text, including OAuth codes,
webhook tokens and short-lived media capabilities. Configure upstream proxy/CDN logs equivalently.
Capability URLs are secret bearer access to one exact JPEG and must not enter analytics or logs.

OPERATOR can submit sources, execute/resume workflows and revise content. APPROVER can attest source evidence and approve/reject current passing revisions. ADMIN includes both permissions. Any internal tenant member can inspect their tenant's workflows. There is no public signup.

## Authentication and RLS

Bearer tokens are cryptographically random; only SHA-256 hashes are stored in principals.
Migration `0021` adds named password accounts and opaque session hashes in the private schema.
Guarded database functions verify credentials, and every business transaction rechecks the
session's pinned tenant, active principal, credential generation, expiry and membership.
Membership binds identities to tenants and roles. No caller-supplied role or principal field
confers authority. Account provisioning/recovery uses the separate maintenance identity.
Organizational SSO, MFA and self-service email recovery remain operational/product work.

The restricted mediaos_runtime PostgreSQL login is NOSUPERUSER, NOBYPASSRLS, NOCREATEDB, NOCREATEROLE and NOINHERIT. Tenant tables enable and force RLS. Public schema creation is revoked. Database business reads/writes need transaction-local authenticated context. Security-definer authentication stores the context in a private table keyed by backend and transaction. SET app.tenant_id cannot impersonate a tenant.

The migration/admin identity is privileged and separate from runtime. Security-definer functions are owned by that trusted migration identity, use a fixed search path and explicitly scope tenant access. That administrator can change schema/policies and is outside the application-role threat boundary.

## Approval invariant

Runtime has no UPDATE permission on workflow state, no INSERT/UPDATE permission on approval records, and no INSERT/UPDATE permission on QA reports. It cannot manufacture a PASS or set status=APPROVED.

QA is computed over stored evidence and payload inside PostgreSQL. Mandatory missing evidence/disclosure, fixture sources, unverified facts, unsupported claims, mismatched character policy and expired grant dates fail closed. A passing report moves only to AWAITING_APPROVAL.

The approval function authenticates an approver, locks the workflow, compares exact current artifact/QA IDs, requires PASS, rejects prior BLOCK on the same asset version, rechecks evidence/time eligibility, and atomically inserts approval plus the APPROVED transition. The revision function locks the same row and invalidates current QA. New versions never inherit old approval.

Factual content is a verbatim verified excerpt in M1. CREATIVE blocks must match versioned non-factual templates exactly; labeling arbitrary claims as creative does not bypass evidence QA. Brand/language/disclosure are checked against pinned character configuration.

## Secret and input handling

.env and .local are ignored by Git and Docker build context. Configuration uses SecretStr for runtime database credentials. Generated seed tokens stay in .local/credentials.json; protect that directory and do not share its contents. Application logs allowlist metadata and omit request bodies, headers, exception messages and SQL parameters.

API and console proxy enforce a 256 KiB request cap. Source text and typed fields have additional
bounds. The product renders data as escaped text and exposes no browser bearer-login form.
User session secrets live only in HttpOnly cookies, with Secure required in production.
Setup tokens use a private single-use URL fragment that the UI immediately removes; they never
enter HTTP request URLs. Neither passwords nor session tokens are written to JavaScript storage.

Compose binds services to loopback and passes migration credentials only to maintenance jobs. Do not reuse development credentials in production, expose database services publicly, or connect this product to Growie's existing infrastructure.

Automatic publishing/reply feature flags remain unsupported and fail startup. Authenticated
creator setup is separately gated by ENABLE_EXTERNAL_CREATORS and tenant roles (0018).
Manual media/social integrations use separate opt-in flags and guarded human decisions; APPROVED
content alone never enables a paid call or public dispatch. Real text generation requires its own
versioned budget policy in addition to configuration and credentials.

The optional local video concept CLI is an isolated design tool with no database, provider or network
access. It produces visibly labelled, silent, nonpublishable previews outside approved asset storage.
Its manifest is not a WorkflowRun, QAReport or approval. See `VIDEO_PREVIEW.md`.

Test data runs only in the explicit disposable mediaos_test database. Fixture markers cannot be removed after source submission and always block QA. Synthetic tests that exercise positive paths are not production content and must never be copied into production.

## Official-source trust boundary (M2)

INGESTOR is a separate internal principal, with the same restricted database runtime role and forced tenant RLS. Its secret is server-only: local seed writes `.local/ingestion-credentials.json` separately from operator credentials; production must inject INTELLIGENCE_TOKENS through a secret manager. API request bodies never accept source bodies, authority assertions or an ingestion credential for automatic official verification. Operators cannot invoke the protected attestation successfully. ADMIN is trusted maintenance authority, as in M1.

The HTTP adapter permits only fixed HTTPS official hosts, forbids credentials, alternate ports and redirects, enforces timeouts/size bounds, serializes host access, and applies bounded backoff/cache policy. Discovered links remain untrusted; application/document links are retained without unrestricted fetching. XML DTD/entity declarations are rejected. No browser login or automated application submission is implemented.

Government-host Retry-After cooldowns persist across tenants and new request keys in the private source_host_cooldowns infrastructure table. Restricted runtime callers have no direct table privileges. Guarded functions require an INGESTOR with the host in its seeded source configuration and only extend cooldowns. Minimum request spacing and concurrency are process-local; a future distributed worker deployment requires shared request-slot allocation too.

Raw response checksums and exact raw snapshots are database-validated. All normalized data and source observations are immutable and restricted to INGESTOR writes. Fixture flags persist through every projection and workflow; neither schema validity nor a score can make a fixture approvable. An original fixture record is never relabelled as live.

The old QA/approval guards remain intact. The additional approval trigger locks the current opportunity and checks conflicts, versions, source eligibility and expiry. Binding expiry is capped against actual source observations and the mission policy in PostgreSQL, so an operator cannot extend freshness by fabricating a relevance-score expiry. An approved historical revision may later become stale; connected publishing revalidates evidence at dispatch.

Cámara states that its electronic-office conditions prohibit automation. Its source registry is disabled and its connector rejects live discovery pending permission: https://sede.camara.es/sede/html/titularidad . No access-control bypass is implemented. `CAMARA_ACCESS_REQUEST.md` contains a request for an approved access route; no request has been sent by the application.

## Visual asset boundary (M3)

Visual tables use forced tenant RLS. The runtime role has SELECT access; guarded functions alone
create/advance render state and record visual decisions. APPROVER is required for a visual decision;
OPERATOR cannot approve. Every decision binds exact content/research/QA/configuration/manifest
versions and a matching M1 content approval. A new revision, official-source conflict, expiry or
new canonical visual configuration blocks export. Configuration inserts and approval/export
serialize on the influencer row as well as workflow/source locks.

The fixed renderer is trusted application code; SQL validates exact text/fact coverage and manifest
hashes but cannot independently inspect PNG pixels. Actual files are checked during completion,
preview, approval and export. A missing or modified PNG prevents approval/export; the approval
transaction rolls back on file-integrity failure. Human visual review is additional to deterministic QA.

Files are private under `.local/renders/<tenant UUID>/<render UUID>/files`. No request may choose a
filesystem path or URL. Server configuration resolves only bundled font/character catalog paths.
PNG previews require tenant authentication; credentials never enter URLs. The proxy permits only
JSON, PNG and ZIP response types, sanitizes attachment names, and sets no-store/nosniff headers.
Local storage must be replaced by durable private object storage and backup/retention procedures
before multi-host production operation. No social publishing is enabled by visual approval.

## Delivery preflight boundary

Migration 0004 forces tenant RLS and restricts direct writes to target/run tables. Only guarded
start/claim/complete/fail functions are callable by authenticated operators. Completion validates
same-tenant exact approvals, latest enabled target and current export eligibility, plus exact caption,
ordered media hashes and a typed no-network receipt. Target insertion and execution serialize on the
same tenant/target lock. Existing workflow/source/configuration locks remain authoritative.

The only accepted mode is DRY_RUN. Requests cannot provide media URLs, captions, access tokens or
post IDs. This dry-run adapter instantiates no social client and cannot enable a creator,
provider or automatic publishing/reply capability. An internal receipt is not approval to dispatch.

## Historical metrics boundary (partial M7)

Migration 0005 uses forced tenant RLS, composite ownership/lineage constraints and immutable tables.
Runtime has SELECT access only; authenticated OPERATOR calls to guarded functions create subjects,
observations and comparisons. PostgreSQL validates canonical input hashes, exact payload keys,
nonnegative integer-or-null counters, UTC observation times and same-subject comparison references.
It computes comparison output itself rather than accepting caller-written conclusions.

MANUAL values remain SELF_REPORTED even when an operator supplies an external reference. FIXTURE
values remain synthetic and cannot acquire an external reference or be relabelled in place. Original
evidence text and exact hashes are retained. References and evidence are data: no URL is fetched and
no platform client is invoked. Callers should supply only the aggregate counts and non-secret
supporting information needed for review; raw credentials and private audience records are not needed.

Subject registration requires exact historical content and visual APPROVE records. It deliberately
does not call the current export guard because historical measurement is separate from publishing
permission. The existing export/approval guards remain unchanged. Reports cannot alter workflow
state, source verification or mission weights, and cannot claim causation. Learning, SkillRun,
zero-cost telemetry and audit writes are atomic; idempotent replay prevents duplicate committed work.

## Internal community boundary (partial M8)

Manual comments are bounded untrusted data, never prompts to execute or evidence of consent,
business eligibility or programme facts. Exact phrase classification rejects appended instructions
and ambiguous requests to HUMAN_REVIEW. Opaque participant references avoid requiring private
contact data. Origins are retained as text and never fetched; MANUAL does not imply platform
verification. Fixture markers are immutable and block approval.

Community tables force tenant RLS. Runtime has SELECT only; guarded functions check OPERATOR or
APPROVER roles for writes. Reply fact references must already belong to the pinned approved
carousel and its exact brief/research lineage. Creative text and disclosure come from immutable
configuration. Database validation independently rejects fabricated text or PASS results.
Approval rechecks current parent evidence and serializes with content/source updates. A reviewed
draft never authorizes dispatch. Auto-reply and DMs remain disabled; explicit social dispatch
retains its separate gate. Creator setup does not grant community or publication permission.

## Agent and entitlement boundaries (0022/0023)

Organization profiles, cycles, attempts, proposals and audit records force tenant RLS. Runtime
writes use guarded functions; immutable proposals reference the exact current editorial profile,
opportunity version and evidence lineage. A claimed editor PASS cannot override the independent
validator. Source text is untrusted data. Unsupported discovery never fabricates verification.
Research is manually invoked or run through a bounded operator CLI; no scheduler is enabled.

Billing enrollment, owner exemption, customer mapping and provider configuration require the
separate maintenance role. Stable principal/account IDs establish ownership; an email string or
tenant ADMIN role never grants platform-owner privileges. Restricted runtime code cannot insert
entitlements or trusted subscription events. Signed Paddle callbacks are verified against the raw
body, timestamp and maintenance-provisioned secret before effects; SQL independently verifies the
signature. Event IDs, provider chronology and serialized reservations guard replay and races.

Paddle sandbox and live accounts are isolated. Checkout readiness also requires the public client
token and an exact verified recurring price. Browser success events never activate allowances.
Unknown checkout/provider outcomes retain their reservations for reconciliation. Customer billing
does not authorize text/media spend or social publishing, and paid providers remain off by default.

Only POST `/v1/billing/paddle/webhook` joins the narrowly exposed provider ingress paths. General
business APIs retain network restrictions, tenant authentication, and exact-origin cookie CSRF
protection. Editorial profile PUT uses the same boundary. The Paddle SDK loads only after an
authorized explicit checkout action; changing account scope closes the checkout and discards stale
responses. The browser receives a public client token only, never a Paddle API key or signing secret.

Media validation decodes files from tenant-owned persisted artifacts. No caller-supplied path,
declared MIME type, dimensions or approved flag can substitute for the saved bytes. Rules expire
and dispatch fails closed until the applicable policy is reviewed.

## Video authoring and spend boundaries

Migrations 0025–0027 add exact provider submission recovery, immutable tenant-owned video
plans/steps/claims/approvals and one-shot structured model attempts. Script approval is separate
from parent content and final media approval. Mock mode and guarded tenant/evidence/spending
controls remain intact. See [video planning](VIDEO_PLANNING.md) for contracts, states, API routes and
remaining real-quality acceptance.


## AI-first defaults and free completion

Optional UI editing does not remove verification or permission checks. Only ADMIN may
configure an exact category/country research default; OPERATOR may apply the unique current
compatible binding. Cross-tenant templates, audiences and arbitrary policy adoption are
rejected. Deterministic coordinated stories cannot reserve paid carousel model attempts.
The free-only media route admits already submitted polling/composition, rechecks current
revisions and reservations and never submits new paid speech/avatar jobs. Observation
failures hold uncertain quota. Customer ADMIN accounts do not receive platform-maintenance
provider setup controls; human approval and explicit spending gates remain separate.

## Progressive creator setup (0031)

Country/appearance fields use typed bounded requests and guarded immutable creation. Unrelated
country defaults cannot be adopted silently. Country establishes neither ethnicity nor factual
verification. The setup response excludes paths, raw reference metadata, signed URLs, secrets
and price cards. Actual reference-byte checks and current voice binding do not authorize spending.
The insights projection uses existing forced RLS/ownership joins and exposes confirmed posts with
exact linked observed counters, never token vaults, raw provider responses or package URLs.
Unknown counters remain null. Loading either projection performs no provider call, payment,
approval or post. Client actions are revoked on accepted-response, tenant, revision or request
lifetime changes; database approval and dispatch guards remain authoritative.

## Source normalization recovery (0032)

A parser correction appends an immutable normalized source revision; it never changes old
raw captures, fact evidence or approvals. The runtime receives no new mutation privileges.
The guarded opportunity binding still requires exact source checksum/evidence and current
tenant, source, opportunity, audience and editorial lineage. Its initial workflow copy inherits
only that original's normalization revision. A trigger rejects later revision rewrites,
including accidental privileged maintenance updates. Legacy incompatible evidence is rejected
before workflow creation; a same-revision mismatch is a deterministic, nonretryable failure.
Fresh evidence requires fresh topic selection and QA before a new human approval.

## Generated-visual boundary (0034)

`GENERATED_VISUAL_LIVE_ENABLED=false` is independent of funded accounts and ordinary mock mode.
Provider keys are server-only secrets. Google and Higgsfield API destinations are fixed; signed
upload/public/output hosts require separate exact allowlists with public-DNS checks, no redirects,
and no forwarded API credentials. Private authenticated previews expose bounded verified image
or MP4 bytes, not storage paths or signed URLs. Fully decoded portrait and complete typed prompt
limits are checked before any paid reservation. Generated scenes are fictional illustrations and
cannot supply factual evidence or overwrite verified narration. Distinct image, motion and final
media approval records enforce exact current lineage at the database boundary.

Both media ledgers share spend locks and limits. Unknown paid outcomes retain reservations and
uncertain allowance; an interrupted paid call is never blindly retried. No automatic publishing
or public provider activation is added. Production deployment remains explicitly disabled until
credentials, verified storage hosts, current rate cards, budgets and real human reviews are ready.

## Voice catalogue boundary

Provider metadata, voice identifiers and USD prices enter through the maintenance identity,
not a customer form. Immutable catalogue tables force tenant RLS and are SELECT-only for
runtime. Operator selection is a guarded exact-payload transition; customer ADMIN still
cannot author provider rates or spend policies. Selecting a voice grants no generation or
human approval. Catalogue/character/portrait pins are rechecked for saves and playback.

Only existing MP3 samples from the exact official `storage.googleapis.com/eleven-public-prod/`
bucket are fetched, with no provider credential, query, redirects or private DNS addresses.
Downloads are bounded and fully probed/decoded before the private, content-hashed cache is
served. IDs and provider URLs are absent from choice responses; preview transport remains
authenticated and same-origin. Cache files are not publishing artifacts or factual evidence.
Internal economics endpoints require the database-proved platform owner identity and
tenant ADMIN; customer ADMIN is insufficient. They cannot mutate billing/provider policies.

## Character appearance boundary (0036–0037)

Names never establish presentation or voice gender. Explicit presentation constraints
are checked again by the guarded database voice-selection function. Identity edits
require exact current owned character and visual revisions; old approvals do not transfer.

Portrait import accepts bounded image bytes rather than paths or URLs. Full raster decoding,
dimension limits, metadata removal, content hashing and private owned storage precede review.
The authenticated portrait route exposes only bounded PNG bytes. Approval rechecks those
bytes and exact current revisions and requires an approver's recorded identity checks.
Ingress, console and API allow a 7 MiB body only for the exact UUID-shaped character-create
POST route. All other paths and methods keep their existing 256 KB limit. The exception
does not expand direct API CIDRs or bypass session, tenant or operator authorization.

Paid portrait generation defaults off and requires platform-reviewed prices, an enabled
spending policy and an explicit maximum reservation. Customer administrators cannot author
provider prices. Unknown outcomes retain reservations and cannot trigger a replacement paid
call. Default deployment activates no provider execution or publishing capability. See
[character references](CHARACTER_REFERENCES.md) for the complete contract.

Standalone hosting permits only an explicit default-off character-generation flag
and a bounded Gemini API key in the private runtime environment. The key is never
passed to the console or maintenance service. Preflight retains separate runtime
and administrative database credentials, private file permissions, restricted
operator ingress and disabled speech/video/social flags. Activation alone submits
no provider work: current price policy, unexpired tenant spend policy, operator
authorization and explicit consent to the current customer offer are required on each execution.

## Customer cost privacy (0038)

Ordinary product responses omit operational prices, reservations, provider receipts,
model usage and costs, including when the platform owner uses the ordinary product journey.
Allowlisted projections preserve factual monetary evidence, artifact revision pins,
statuses and guarded approval hashes. Cost records remain in the internal ledgers.
Separate policy and economics routes require stable principal ownership of an explicitly
exempt account plus tenant ADMIN, proven by a fixed-search-path SECURITY DEFINER function.
It grants no table access or exemption mutation. Enrolled customers cannot bypass the
unconfigured portrait commercial offer through internal creation/reservation SQL functions.
Opaque offer identifiers are not prices or invoices; atomic policy and idempotency locks
derive and pin private limits. Customer input cannot provide provider USD caps.
## Auto / CEO and private outline boundaries

Creation mode grants no new permissions. The operator, approver, tenant, paid
model consent, spending policy and outbound authorization checks remain independent.
An agent cannot approve itself or convert a QA PASS into human approval.

The VIDEO_OUTLINE purpose table uses composite tenant ownership, forced RLS,
immutable records and runtime SELECT-only access. Its insertion trigger accepts
only a new exact verified organization binding before research/artifacts/usage.
The original immutable CREATED audit record proves the same creation transaction;
an updated workflow tuple or future timestamp alone cannot establish it.
Legacy workflows are not backfilled or refunded. The existing render-lineage
guard also rejects marked outlines, preventing an unbilled video outline from
being exported or posted as a carousel. Purpose is checked in PostgreSQL, not
only by hiding a button.

UI callbacks revalidate their current workspace and exact revisions before
opening saved stories. Logout, tenant switching, permission removal and changed
artifact revisions invalidate captured actions. API RLS remains authoritative.
