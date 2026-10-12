# Agent organization

Media OS coordinates versioned skills around each influencer's saved editorial
direction. The supervisor prepares bounded research work and reports the next
useful action. It cannot promote a source to verified, approve content, override
a blocked validator, increase operating budgets, or authorize a post.

The current autonomy level is `BOUNDED_HUMAN_APPROVAL`. Research and validation
can run from persisted checkpoints; content, visual/video and exact publication
approvals retain their existing human and database guards. This implementation
does not install a continuously running autonomous scheduler.

## User journey

1. Create or select an influencer. Its mission, persona and voice remain versioned
   tenant data. Save one or more categories, audience segments, geography and
   optional topics in the influencer's editorial profile.
2. Request stories. A persisted research cycle pins that profile revision and
   records the request and tenant-scoped idempotency key. The user does not need
   to transcribe source titles, publishers, source text or evidence spans for
   supported automatic research.
3. The supervisor checks coverage, audience policy and the trusted ingestion
   identity. The researcher captures official sources through existing bounded
   connectors. The editor evaluates opportunities for the configured audience.
4. A separate deterministic validator verifies exact source, opportunity and
   fact lineage. The resulting proposal includes source links, selection reasons
   and an action: create a draft, review evidence, wait, skip or add a trusted
   source. A relevance score is an editorial ranking, not an engagement forecast.
5. Choosing a verified proposal creates or resumes its existing generic workflow:
   ResearchPack, ContentBrief, CarouselDraft, evidence/content QA and human approval.
   Expired proposals, changed preferences and changed opportunity versions require
   fresh research rather than silently transferring an old decision.
6. Approved content uses the existing rendering/media path. Select a destination
   profile, inspect its dimensions and findings, and review the exact visual/video
   artifact. The publication path separately requires an authorized account,
   enabled provider capability, current preflight and exact human authorization.
7. Measure actual saved observations after verified publication. Missing provider
   observations remain unknown; a generated draft is not a published post.

Unsupported categories present an explicit next action. Manually supplying a
trusted source remains available. Generating creative source text does not make
that text authoritative factual evidence.

### Auto and CEO choices

The simple customer journey is influencer/category setup, then **Auto** or **CEO**, then
**Review story → Final content → Post → Results**. Auto chooses a qualified topic from
supported source coverage; CEO uses an entered topic or the exact proposal the user chooses.
The optional preference form holds advanced categories, audience and research configuration.
Neither mode promises that a topic will go viral.

Migration 0039 saves `creation_mode` and `preferred_output_format` together in an immutable
editorial profile. An explicit generation request includes the expected profile version;
the persisted cycle pins its exact request and original profile. Its `ProductionIntent`
contains mode, output preference, profile ID and profile version. Workflow detail/list and
studio overview use that original binding when a user returns. Existing omitted payloads
and hashes remain unchanged, and old profiles without a mode retain unknown intent.

`AUTO`/`CEO` describes who chooses the topic. It is distinct from the independent
`execution_mode=DETERMINISTIC` policy on the coordinated request. That policy retains
the free writer and exact proposal selection safeguards. Mode selection cannot grant
paid execution, allowances, QA exceptions, approvals, scheduling or posting permission.
VIDEO is a requested output, not a finished-video receipt. The existing source-backed
story, script, media QA and human review gates remain intact; continuously creating
finished videos automatically is not implemented in this slice.

## Skill responsibilities and accountable outcomes

The authenticated registry is stored in `organization_skills`. Its metadata is
versioned and immutable. These roles describe operational responsibilities, not
eight independent models with unrestricted tool access.

| Skill / role | Responsibility and outcome | Independent gate | KPI contract |
| --- | --- | --- | --- |
| `supervisor.plan` / CEO | Choose bounded work; persist a cycle or a specific dependency request | Tenant, current profile and configured source policy | Completed cycles, cycle latency, cycles needing input |
| `research.discover` / Researcher | Capture configured official material with immutable provenance | Trusted ingestion identity and source transport rules | Documents fetched, failures, retries |
| `editor.select` / Editor | Rank opportunities for the saved mission and audience; propose exact revisions | Evidence validator and deterministic eligibility | Proposals and verified proposals |
| `validator.evidence` / Validator | Block stale, missing, conflicting, unverified or fixture evidence | Database checks independent of supplied skill output | Blocked proposals and evidence pass rate |
| `content.carousel` / Writer | Produce allowed-evidence content through existing typed workflow skills | Content QA and human approval | Drafts created, drafts awaiting approval |
| `design.render` / Designer | Render approved content using the intended destination's constraints | Visual QA, actual-byte preflight and exact artifact approval | Render pass rate, when measured |
| `publisher.dispatch` / Publisher | Dispatch only an explicitly authorized exact post; preserve uncertain results | Existing approval, account, revision, policy and database dispatch guards | Verified posts and unknown outcomes, when measured |
| `analyst.observe` / Analyst | Attribute actual dated performance observations | Verified publication receipts and metric definitions | Verified observations and engagement rate, when available |

`platform.validate` is the additional deterministic technical-media skill. It
returns a versioned `PASS`, `REVISION_REQUIRED` or `BLOCKED` assessment after
inspecting actual bytes. A pass never grants publication authorization. Its
operational target is zero dispatched artifacts with failed current preflight.
See [PLATFORM_MEDIA_POLICIES.md](PLATFORM_MEDIA_POLICIES.md) for inspected formats,
source references, policy expiry and explicit editorial recommendations.

## Current capability boundaries

The supervisor, discovery coordination, editorial selection and evidence
validation are deterministic. Their persisted attempts record provider
`deterministic`, zero tokens and zero model cost. They do not hide a model call
behind the CEO or claim to have reasoned about unsupported categories.

The writer reuses the existing typed research, brief and carousel workflow.
Mock mode remains functional without AI credentials. Real writing requires
configured credentials, a current enabled tenant policy and remaining reserved
budget. Provider attempts and their actual costs remain in the existing ledgers;
an unknown provider receipt is not converted into zero-cost success.

The automatic source-coverage registry initially maps the `business` category
to BDNS and BOE in Spain. It also requires an enabled tenant source definition
with public API access, a mission editorial policy, appropriate audience
segments, compatible geography and a trusted tenant ingestion identity. Cámara
and additional categories/countries are not automatically enabled by merely
selecting them in a profile. They need reviewed coverage and usable source access.

Current destinations:

- Instagram feed JPEG/carousel has the existing controlled publisher, with live
  Meta acceptance still a separate dependency.
- Instagram Reels, TikTok video and YouTube Shorts have technical-video profiles
  but no enabled publisher in this release.
- LinkedIn still images and X images have inspection profiles, without posting
  connectors. LinkedIn document carousels and X video are not implemented here.
- Technical inspection does not create a new rendered variant for every platform.
  Existing carousels remain 1080 × 1350; another destination may correctly request
  a revision. Existing final video inspection uses the actual H.264/AAC MP4
  composition contract, not arbitrary manifest assertions.

Readiness shown in the dashboard is a preflight hint. Actual execution rechecks
credentials, policy, account, allowance and exact artifact guards. Neither a
connected account nor a paid plan implies publishing approval or source coverage.

## Persistence, isolation and retry semantics

Migration `0022_agent_organization` introduces immutable profile versions,
cycles, attempts, attempt results, ingestion links, proposals, proposal/workflow
links and audit events. Every tenant-owned record uses forced PostgreSQL RLS and
composite ownership foreign keys. The runtime reads those tables and requests
mutations through guarded functions. Catalog changes are maintenance-owned.

Profile updates use an expected version and serialize on influencer ownership.
Cycle creation is idempotent per tenant: matching key and payload replays the
cycle; a changed payload conflicts. A cycle pins its original profile and does
not quietly adopt new preferences during resume.

Cycle states are `QUEUED`, `RUNNING`, `RETRY_WAIT`, `COMPLETED`, `NEEDS_INPUT` and
`FAILED`. A per-cycle database lock prevents concurrent runners. Each skill step
stores an immutable attempt and separate immutable result. Successful validated
outputs are checkpointed; process interruption is recorded before a bounded
retry. There are at most three attempts per step. Retryable failures store
exponential backoff and honor later ingestion retry times. Deterministic failures
terminate instead of repeatedly requesting the same impossible action.

Each cycle contacts at most two configured sources, requests one page of five
records from each, and evaluates a bounded candidate set. The request supports a
1–31 day lookback and 1–10 proposed stories. Normal tests use recorded official
fixtures and never contact social platforms or publish.

The evidence validator independently checks the current opportunity revision,
current mission policy, score freshness, dates, absence of source conflicts,
verified non-fixture source hashes and exact fact spans. An operator-supplied
`PASS` in diagnostic output cannot promote fixture evidence or change approval
state. Existing ResearchPack, QA and guarded approval checks still apply after
a proposal is selected.

## API and optional queue invocation

All organization endpoints authenticate tenant membership. Mutations require
`OPERATOR`; being an `APPROVER` alone does not grant research/profile permissions.

| Method and path | Purpose |
| --- | --- |
| `GET /v1/organization/registry` | Versioned skills, allowed actions and KPI contracts |
| `GET /v1/organization/dashboard` | Saved operational counts and dependency hints |
| `GET /v1/organization/influencers/{id}/profile` | Current profile, audiences and real coverage |
| `PUT /v1/organization/influencers/{id}/profile` | Save a new profile with `expected_version` |
| `POST /v1/organization/research-cycles` | Persist a bounded idempotent research request |
| `POST /v1/organization/story-generations` | Prepare/resume one story with pinned mode/format intent |
| `GET /v1/organization/research-cycles/{id}` | Cycle, proposals, attempts, ingestions and audit |
| `POST /v1/organization/research-cycles/{id}/execute` | Execute or resume checkpoints |
| `POST /v1/organization/proposals/{id}/workflow` | Create/resume the proposal's guarded draft workflow |

An optional manually invoked worker drains existing due cycles; it does not
create schedules or authorize provider spend:

```bash
cd backend
python -m app.organization.cli --tenant <tenant-uuid> --limit 5
```

Configure the server-only `ORGANIZATION_TOKENS` JSON mapping of tenant UUID to an
authorized operator token in the ignored environment. Do not place the token in
the command line or browser. The command bounds a batch to 1–10 cycles. Source
ingestion still uses its separate trusted identity and transport policies.

## Operational measures and dependencies

The dashboard derives cycle latency, documents fetched, retries, skill failures,
proposal counts and linked draft states from persisted records. Evidence pass
rate uses assessed proposals, excluding `NEEDS_INPUT`. It aggregates linked
workflow model-cost records; missing token or cost receipts propagate as unknown.
Render pass rate, verified-post count, unknown publishing outcomes and social
engagement remain null in this dashboard until the corresponding collection and
aggregation are wired. Registry KPI contracts are not fabricated measurements.

Dependencies must be configured and verified individually:

- **Research:** enabled source definitions, reviewed category/country coverage,
  audience/mission policy and trusted tenant ingestion identity.
- **Real generation:** provider credentials, enabled server flags, allowed
  character/voice/assets, explicit operating budget and relevant tenant policies.
  No new paid model, voice or video call is enabled by this organization feature.
- **Social delivery:** provider app approval, appropriate account authorization,
  callback/domain configuration, current platform review and live connector
  acceptance. Unimplemented destinations remain unavailable for posting.
- **Commercial access:** independently configured and verified Paddle checkout,
  signed subscription receipts and maintenance-enrolled billing account. Payment
  entitlements do not weaken evidence or approval rules; owner exemptions are
  separate maintenance-controlled records rather than an email supplied by a user.
- **Continuous operation:** a production worker/scheduler, monitored queue
  execution and operational ownership. The bounded CLI is currently manual.

## Regression coverage

`backend/tests/test_organization.py` covers versioned profiles, strict schemas,
tenant boundaries, permission separation, idempotency including concurrency,
unsupported-category action requests, fixture provenance and blocked proposals,
forged validation/editorial results, invalid state writes, interruption/resume,
bounded retries/backoff, execution locks, changed preferences and honest KPIs.

`backend/tests/test_platform_policies.py` covers actual media decoding, corrupt
files, destination constraints, safe regions, freshness, unknown/deferred
destinations and typed responses. `test_platform_integration.py` covers ownership,
stale policy after authorization and preview isolation. Existing workflow,
approval, rendering, media, social and billing suites remain required. A passing
fixture suite does not substitute for live source, provider or publishing
acceptance; deployment reports must state which live checks actually ran.
