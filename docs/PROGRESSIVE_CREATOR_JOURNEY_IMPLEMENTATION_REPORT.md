# Progressive creator journey

Status: creator identity → sourced topic → persisted carousel draft → QA PASS →
AWAITING_APPROVAL is privately deployed and verified on the hosted app. Source-normalization
recovery is deployed at application commit `80b6263`, schema `0032`. This report does not claim
completion of self-service character media, paid video or platform integrations.
The currently deployed console is `48b6c17`; the API remains `80b6263`.

## User journey

1. Choose a content category, target country and content language. English and Spanish are
   supported creation languages. Country selection does not imply source coverage.
2. Review a suggested editorial identity and one of three character style briefs. These are
   explicitly mock templates, not generated faces. Optional appearance or cultural-background
   guidance is supplied by the user; country or language never determines ethnicity.
3. Create the influencer once. Its immutable creation receipt, current configuration and
   initial editorial profile retain the exact country, language and chosen character brief.
4. The next screen opens character and voice setup, rather than a manual source form. It
   reports the actual saved reference, recorded angle metadata and current voice binding.
5. Continue to topics. Supported research offers up to five qualified choices; choosing one
   creates the existing sourced story workflow. Unsupported coverage explains the dependency.
   Manual source submission is optional customization, not influencer onboarding.
6. Review the structured draft, factual QA and exact content revision before approval.
   Rendering, media review and publishing retain their separately guarded prerequisites.
7. Return to Insights for confirmed posts and saved observations. No illustrative metrics,
   fabricated engagement or promised viral scores appear as customer results.

## Persistence and boundaries

Migration `0031_creator_country` extends guarded influencer creation with optional ISO country
and bounded character direction. Existing receipts preserve their canonical retry hashes when
the new fields are omitted. Tenant ownership, RLS, billing enforcement and guarded creation
remain intact. No old migration is changed.

The tenant-scoped setup endpoint is read-only and excludes private paths, prices and provider
credentials. A changed or missing reference fails validation; a voice bound to an old visual
revision is not current. Declared angle metadata does not prove a complete angle asset library.

Topic selection pins the exact current editorial profile and proposal-to-workflow linkage.
Stale responses and navigation callbacks are revoked on tenant, profile or view changes.
Research retry resumes the pinned cycle rather than creating a duplicate after default adoption.
Choosing a new country cannot silently adopt an unrelated reviewed research default.

The read-only post-insights endpoint returns at most 50 confirmed tenant-owned published posts.
It validates the exact post/workflow snapshot, provider response hash and capture time. A metric
without its definition remains unknown; zero remains zero. The screen itself makes no Instagram
request and creates no operational or cost records.

## Review and validation

Independent code reviews found and corrected stale setup/topic/post actions, a Publish tab reset,
missing metric-definition validation, a research retry key issue and strict persisted voice-date
loading. Frontend tests: **589 passed**. The Next production build passed. Isolated backend
verification uses a disposable PostgreSQL database, mock execution and no provider credentials.
First-release focused backend checks: **339 passed**, and the full suite passed **2,144 tests**.
Ruff checked 250 formatted files; mypy passed for 145 source files. A separate old-image seed
and schema `0030 → 0031` upgrade rehearsal passed, including unchanged existing table rows and
runtime role restrictions. Hosted creation correctly saved the country, Spanish language and
selected studio character brief, then opened character/voice setup and sourced topic choices.
Story creation initially uncovered an official title with trailing ASCII spaces; its literal
statement did not satisfy the stricter workflow evidence-span contract. The immutable recovery
described below fixed that failure, and the repeated hosted draft acceptance passed.

## Outcome-preserving source recovery

Migration `0032_normalization_revisions` permits a corrected NORMALIZED source revision for
the same unchanged raw capture. Exact evidence/checksum binding, tenant isolation, old facts,
old opportunity versions and approvals remain intact. Revision 2 retains the entire original
normalized text but excludes boundary ASCII spaces from claim spans and statements. Internal
spaces, tabs, newlines and nonbreaking spaces are not silently rewritten.

Fresh research creates current provenance and a current opportunity version. A stale proposal
must be replaced by fresh selection and QA; it cannot be rebound to newer evidence. Invalid
legacy evidence produces an actionable conflict rather than an opaque internal error. A parser
producing different evidence under an existing normalization revision fails closed. New tests
cover original-history preservation, repeated capture reuse, stable facts, exact copied revision,
fresh reviewable stories, database constraints, privileged rewrite rejection and tenant denial.

Independent recovery review found no material issue in evidence handling, tenant/binding guards
or the protected activation plan. Recovery verification passed **403 focused tests** and the
full **2,166-test backend suite** in disposable PostgreSQL containers. Ruff check and format
passed for 254 files; mypy passed for 145 source files. The only warning was the existing
Starlette/AnyIO deprecated alias. Empty-database migration through `0032` passed. A populated
`0031 → 0032` old-image/recorded-source rehearsal preserved all 105 table fingerprints except
the explicitly new default revision column, verified existing source revisions remain 1,
and retained forced RLS, denied direct source writes and denied runtime role escalation.
All disposable resources were removed. Same-revision normalization conflicts fail without
retrying; temporary source and locking failures retain their existing bounded retries.
Frontend source is unchanged by recovery; its repeated suite passed **589 tests**, and its
production build passed.

## Hosted outcome and acceptance

The source-normalization recovery deployed both private application images from frozen source at
`80b62639c351b1f2df60351098c8d5b3c8fc4dd4`. Activation made a quiesced database/assets backup,
validated the archive and exact image IDs, migrated `0031 → 0032`, and verified authenticated
readiness. PostgreSQL, ingress and the existing Growie service container IDs/images/start times
were unchanged. Runtime credentials and provider/publishing flags were unchanged. No public Git
push or hosted CI run is implied by this private deployment.

Hosted read-only platform, existing API and new creator/insights checks passed **93 checks**.
The live-source recovery acceptance passed **20 additional checks**. Browser acceptance used
the privately created `Luna (journey test)`; it did not alter the user-created Mia or existing
draft payloads. The influencer retains Spain, Spanish and the selected studio character brief.
Fresh topic research retrieved official BDNS programme `ES:BDNS:932451`, returned one qualified
topic and held four others for evidence rather than fabricating a full set of five.

Choosing that exact fresh topic created WorkflowRun `1753753c-7e8c-4321-b027-1a2d512051e8`:

- Persisted verified, nonfixture source copy at normalization revision 2, using the same
  original raw capture, checksum and normalized text as the preserved revision-1 history.
- New opportunity/version lineage, immutable ResearchPack, ContentBrief and 10-slide carousel.
- QA PASS for the exact current ResearchPack/ContentAsset revisions, then AWAITING_APPROVAL.
- Exact evidence spans and fact references for all factual content blocks; complete audit trail.
- Zero provider costs and no ApprovalRecord. All five successful skills recorded provider
  `deterministic`, not `mock`; the template writer is not proof of live AI writing quality.
- Same-proposal replay returns the same WorkflowRun with no duplicate. The old proposal returns
  409 after the opportunity version changes. Cross-tenant retrieval is denied.

The hosted UI opens the saved draft directly after selection and shows the exact human-review
requirement. Its Activity tab shows the persisted transitions. The 390×844 responsive check
showed a 354px client/scroll width for the draft dialog, with no horizontal content overflow;
the viewport was restored afterward. Desktop and mobile proof screenshots are retained privately
under `.local/hosting/progressive-creator-draft-*.jpg`.

Video generation remains blocked on exact content approval, configured reference/voice/profile,
provider access, verified prices and budget. The hosted paid providers are disabled and keys are
absent; FFmpeg/FFprobe are installed. Publish requires separately approved current content and
rendered media plus a configured connected account. No account is connected and dispatch remains
disabled. Plan & usage correctly shows the owner subscription exemption while retaining provider
budgets; checkout is disabled. Insights shows no confirmed posts and no fabricated engagement.

No content/media approval, paid model/speech/video generation, render or social publication was
performed during this acceptance. The final-video quality outcome remains unverified until exact
real media is generated and reviewed; a connected draft flow is not evidence of that outcome.

## Exact writer disclosure

The console identifies the successful `content.carousel` attempt for the exact current workflow
and ContentAsset revision. Deterministic output explicitly states that saved source evidence and
templates produced the draft and that no live AI writer was used. Mock output retains its separate
rehearsal notice. Historical, failed, unrelated or incomplete attempts cannot label the current
draft; approval protections are unchanged.

Independent review found no material issue in the notice or console-only activation helper.
The full frontend suite passed **598 tests** and the Next production build passed. Backend source
is unchanged from the verified `80b6263` recovery. Console-only release
`48b6c171fb89aee98cebd622c7ec4d956380bdcc` is deployed and verified. Its Git archive matched all
412 tested application files, and every backend/deployment/character source file matched the
previous release. The initial preflight stopped on generated Python bytecode before changing any
service; excluding only `.pyc` files inside `__pycache__` corrected the source comparison.

Activation retained the exact API/database/ingress/Growie container identities, images and start
times, schema `0032`, private runtime configuration and disabled provider/publishing flags. The
console-only rollback remained available. Trusted HTTPS, public pages and the protected app
redirect passed. The 93 hosted contract checks and 20 saved-workflow acceptance checks passed
again after activation. Browser acceptance showed the deterministic writer notice on the exact
saved draft, still AWAITING_APPROVAL; no new workflow or approval was created.

## Final-outcome contract

Journey decisions must retain the inputs needed by their final output, rather than merely advance
a screen. Identity and character revisions must remain consistent through reference assets,
voice, topics, scripts and media. Evidence must survive extraction, drafting and final captions;
approval must pin the exact content and media being posted. Platform exports need measured
dimensions, duration, safe areas, readable captions and actual visual/audio review before posting.
Published receipts must remain connected to real observations shown in Insights.

A character style brief is not a validated face or angle library. A voice binding is not proof of
pronunciation, pacing or audio quality. A structured draft and deterministic QA PASS are not proof
of final-video quality. These distinctions remain explicit until the exact generated media passes
acceptance. Missing dependencies must be surfaced upstream without weakening evidence, approval,
quota or spending protections to make a journey appear complete.

## Remaining dependencies

- Self-service character generation, immutable individual angle assets and reference-pack QA.
- Customer voice catalogue, auditions and saved selection controls; existing administrative
  voice profiles are reported accurately.
- Reviewed research coverage for additional countries/categories and creation languages beyond
  English and Spanish. Unsupported coverage is not redirected to Spanish business sources.
- Funded live script, voice and video generation, with exact final-media quality acceptance.
- Configured social accounts and approved platform permissions for actual posting and refreshed
  observations. Video and additional networks require their own supported adapters.
- Live Paddle configuration and payment acceptance. Owner exemption does not waive provider costs.

This release does not enable paid providers, automatic approval, social publishing or billing.
It cannot guarantee virality, pixel-perfect identity or zero revisions. Those outcomes require
the exact generated media and platform-specific validation, rather than a setup-screen label.

## Local verification

Use the commands in `LOCAL_DEVELOPMENT.md` to migrate an isolated database and run backend tests.
Run `npm test` and `npm run build` in `apps/console`. Never point test migration settings at the
existing Growie database or the hosted Media OS production database.
