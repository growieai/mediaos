# Progressive creator journey

Status: the first journey release is privately deployed and healthy. Hosted acceptance exposed
a legacy official-source normalization failure at story creation. Its immutable recovery passed
isolated PostgreSQL verification and awaits deployment and the repeated hosted journey. This
report does not claim completion of paid media or platform integrations.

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
Story creation uncovered an official title with trailing ASCII spaces; its literal statement
did not satisfy the stricter workflow evidence-span contract. The hosted closed loop is not
considered verified until recovery and the repeated draft acceptance actually pass.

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
production build passed. Hosted recovery acceptance remains pending until actually executed.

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
