# Customer platform review — 2026-09-29

Implementation follow-up: see [the agentic platform report](AGENTIC_PLATFORM_IMPLEMENTATION_REPORT.md)
for the delivered slice and its verification status. The original audit below is retained as
planning context; external provider acceptance and broader source/platform coverage remain separate.

Status: repository audit and proposed implementation sequence, not a delivered feature list.
The existing hosted login/review platform remains operational. This review does not enable paid
models, public signup, subscriptions or social dispatch. The owner explicitly authorized assigning
their named hosted account the existing workspace ADMIN role; that maintenance change was applied
and recorded privately, with existing sessions revoked and the password preserved.

## Product outcome

Customers define an influencer's interests and audience, then receive researched stories and
finished drafts to review. They should not need to operate the research pipeline themselves.

**Create influencer → recommended stories → review/edit content → approve exact post → results.**

One workspace can own multiple influencers. Each influencer can cover several content categories
and has its own voice, audience, language, channels, story queue, usage and results. Customers can
edit suggestions, supply a topic/link, or add their own material; none of these should be mandatory
for supported categories. Keep modal-based navigation and show the next useful action.

Source URL, publisher, captured text, claim classification and evidence remain necessary for
verification and corrections. The research service should collect them from actual sources and
show them under expandable **Sources and fact checks**. A model must never invent these fields.

## Current implementation and gaps

| Capability | What exists | Work required |
| --- | --- | --- |
| Multiple influencers | Tenant-owned, persisted creation with idempotency and initial configuration | Editable, versioned multiple category/content-pillar bindings; one category is currently stored per creator |
| Onboarding assistance | Local mock suggestions for identity and mission | Typed, budgeted model suggestions, sensible defaults and source coverage provisioned with the mission |
| Story creation | Manual source form and exact factual excerpts | Make **Find stories for me** the default; keep **Add my own source** as an optional advanced path |
| Source draft helper | Mock planning text permanently marked as generated fixture | Reposition as an idea preview; it cannot substitute for factual research or become publishable evidence |
| Discovery | Live BDNS/BOE adapters and evidence-backed opportunity workflow; manual invocation | Generic category research policies, safe link import and a single persisted orchestration job; new creators currently lack an editorial discovery policy |
| Writing | Typed briefs, carousel assets, QA and approval; optional model selects allowed facts/templates | Real grounded topic/angle/script/copy skills; current model adapter does not write arbitrary factual copy |
| Editing | Immutable revision APIs, replacement story UI | Inline editable draft experience with fresh QA and exact approval on every changed revision |
| Design/video | Deterministic carousel renders; voice/avatar adapters and media review pipeline | Real provider acceptance, improved category-specific output and a usable video preview journey |
| Posting | Guarded Instagram carousel OAuth/publish implementation | Meta configuration and a real account/post demonstration; video/Reels dispatch is separate missing work |
| Results | Per-post platform observations and comparisons | Influencer/category/date dashboard, bounded collection jobs, refresh timestamps and honest missing-data states |
| Commercial plans | Provider operating-cost reservations and logs | Customer billing accounts, influencer slots, subscriptions, monthly usage ledger and checkout |
| Ownership | Tenant membership and ADMIN permissions | Separate platform authority/billing exemption from ordinary customer workspace administration |

Evidence in the code: `apps/console/app/studio/SourceComposer.tsx`, `Discovery.tsx`,
`CreatorStudio.tsx`, `ContentDetail.tsx`; `backend/app/studio/schemas.py`, `source_drafts.py`,
`service.py`; `backend/app/intelligence/editorial.py`; `backend/app/ai/structured.py`;
`backend/app/social/service.py`, `learning.py`; migrations `0009`, `0018`, `0020` and `0021`.
Current live boundaries are recorded in [the hosted pilot report](HOSTED_PILOT.md).

## Proposed customer experience

1. **Create an influencer.** Choose categories and language; optionally describe an audience or
   goal. The assistant proposes a name, personality, editorial mission and content mix. Review
   the proposed identity and confirm. Do not expose provider configuration or source taxonomy.
2. **Receive story recommendations.** Offer an initial bounded research batch after creation and
   **Find stories for me** thereafter. Optional instructions include a topic, geography or URL.
   Show research progress, coverage and any genuine blocker.
3. **Decide from story cards.** Each card contains a suggested hook, why it fits this audience,
   freshness, source summary and recommended format. Actions are **Create draft**, **Change
   angle**, **Skip** or one specific missing-information question. Never return an empty technical
   form when a source or audience decision is missing.
4. **Review the deliverable.** Show carousel/video preview, editable caption/script, disclosure,
   source drawer, and remaining allowance. Safe preparation runs automatically. A change creates
   a new revision; evidence, content and visual guards still run.
5. **Post deliberately.** Show the exact creator, social account, media and caption. One coherent
   review screen can collect the existing distinct required decisions. It must not skip QA,
   visual review or exact public-dispatch authorization. Scheduling is a later opt-in.
6. **See results.** List actual platform posts with reach/views, engagement and other available
   metrics, filtered by influencer, content category and date. Display last collection time and
   errors. Unavailable metrics are unknown, not zero; readiness scores are not viral predictions.

The agents own topic discovery, source fetching, metadata extraction, deduplication, evidence
mapping, relevance, drafting and preparation. Deterministic code owns permissions, dates,
entitlements, workflow transitions, retries and charges. Customers own direction and final
publication decisions. Unsupported categories should explain their coverage and offer a trusted
link import; selecting a category cannot silently activate Spanish subsidy research for it.

## Commercial rules

Confirmed by the owner: the first influencer is free; each additional influencer costs
**USD 49 per month**, with **10 videos and 10 carousels per month per paid influencer**.
The first influencer should have a smaller free allowance. The designated platform owner is free.

Recommended details below are proposals, not activated or final checkout terms:

| Plan | Influencers | Carousel allowance | Video allowance |
| --- | --- | --- | --- |
| Free | One free slot per customer billing account | 3/month | One 15-second trial video, once per customer |
| Paid | USD 49/month for each additional active influencer | 10/month per paid influencer | 10/month per paid influencer, up to 30 seconds each |
| Platform owner | Explicit private exemption for the internal billing account | No customer charge; configured operating limits remain | No customer charge; configured operating limits remain |

Recommended: let a customer upgrade their first influencer to the paid allowance without creating
a second identity. Default to no rollover. A carousel is one asset, not one unit per slide; propose
a maximum of eight slides for the commercial plan. These limits need product acceptance and real
output/cost measurements before advertising them.

The free slot and trial should belong to a verified customer billing account, not each workspace
or newly invited teammate. Creating/deleting/archiving influencers must not replenish consumed
allowances. Do not promise unlimited research, variations or paid retries through a limited plan.

Use provider-reported subscription period boundaries for paid allowances, stored in UTC, and
show the customer's next reset date. Define first-period upgrades, proration, cancellation/grace,
refund and downgrade behavior before checkout; these are not decided by this review.

### Usage and payment boundary

- Add versioned plan definitions, customer billing accounts, subscriptions, influencer slot
  assignments, entitlement periods and immutable usage reservations/settlements.
- Atomically reserve the influencer slot during creation and the content unit before expensive
  generation. Serialize the free slot/trial at the billing-account scope across all its workspaces;
  content reservations use billing account, influencer and entitlement period plus unique
  operation keys. Tenant-only locks cannot prevent two workspaces claiming the same free benefit.
  Keep artifact tenant ownership and separately authorize billing-account access; membership in
  one workspace must not expose another workspace's content or grant billing administration.
- Count one successfully delivered generation once. Resume, automatic retries, download and
  repost must not charge a second customer unit. Intentional new generation consumes another
  unit after showing that consequence. Text-only edits should not consume a full generation unit;
  a new voice/video render after editing needs an explicit estimate and reservation.
- Failed outputs release customer entitlement once definitively reconciled, while actual
  provider costs remain logged. Unknown paid outcomes remain held until reconciled.
- Only verified, idempotently processed billing-provider events grant paid entitlements.
  Browser checkout success is not proof of payment. Reconcile out-of-order/duplicate events.
- The platform-owner exemption must be provisioned by trusted maintenance against stable
  principal/billing-account IDs, with audit. Never compare an email in UI/service business logic
  or exempt all tenant ADMINs. Exemption cannot waive QA, approval, RLS or provider spending caps.
- Public customers must not set shared provider prices or raise platform cost ceilings through
  existing tenant ADMIN policy endpoints. Separate trusted platform policy/rate-card authority
  from customer account administration before public onboarding.

### Cost check, not a margin guarantee

On 2026-09-29, HeyGen's official API table lists Avatar IV Photo Avatar at USD 2.31 per generated
minute and Avatar V Digital Twin at USD 7.20/minute. Ten 30-second videos represent five minutes:
USD 11.55 or USD 36 respectively for avatar generation alone. Voice, research/text, imagery,
storage, payment fees and failed attempts are additional. A USD 49 offer cannot safely imply every
premium engine and unlimited length/regeneration. The current media schema allows up to 300
seconds, so a commercial duration limit must be enforced before provider submission.
[HeyGen API pricing](https://help.heygen.com/en/articles/10060327-heygen-api-pricing-explained).

ElevenLabs separately meters voice generation and distinguishes API pricing from the video
provider. Recheck the configured voice/model and account rate card before enabling generation;
do not use temporary promotional prices as a long-term margin assumption.
[ElevenLabs API pricing](https://elevenlabs.io/pricing/api).

No provider was enabled or called by this review. A free customer/admin plan means the platform
absorbs costs; provider usage itself is not free.

## Smallest implementation sequence and completion gates

1. **Influencer preferences and story inbox.** Version multiple content pillars, audience,
   geography, editorial defaults and category source coverage. Add a tenant-scoped research job
   and story proposal with idempotency, persisted attempts, progress, failure and resume states.
   Convert existing supported discovery into one orchestration action. Gate: one supported
   influencer receives verified story cards without filling source metadata.
2. **Grounded research and writing.** Add bounded safe URL import and explicitly supported
   category research adapters. Capture immutable source text and exact evidence spans. Add typed
   topic/angle/copy skills and source/fact verification. Treat fetched text as untrusted input,
   never as tool instructions. Preserve current exact-excerpt QA until any richer factual-copy
   representation has an explicit reviewed verification contract. Gate: real source to a usable
   draft with all factual claims linked and conflicts blocked, plus editable revisions and fresh QA.
3. **Customer entitlements.** Build slots, usage reservations, owner exemption and plan UI before
   expanding paid generation or enabling public onboarding. Gate: concurrent last-unit/slot,
   retry, tenant, period and forged-exemption tests pass. No automatic billing is required yet.
4. **One live carousel post and results loop.** Configure the intended Instagram account and
   approved Meta app. Verify exact content/design approval, a deliberately authorized post,
   persisted platform receipt and genuine insight collection. Add influencer/category rollups.
   Gate: real post plus verified metrics, and no duplicate publication after interruption.
5. **One live video loop.** Configure provider accounts and capped spend; verify the actual voice,
   character, captions and cutaways. Add explicit reviewed video/Reels publishing support; the
   existing carousel publisher cannot dispatch videos. Gate: reviewed real sample, then a
   separately authorized video post and its metrics. Do not advertise live video before this passes.
6. **Checkout and recurring operation.** Integrate a billing provider appropriate for the business,
   signed webhooks and subscription management. Add durable bounded workers, cancellation,
   monitoring, off-site backup/restore and scheduled collection. Gate: sandbox subscription
   lifecycle and account isolation pass; production charging requires actual provider setup.

Steps 1–3 can progress with deterministic fixtures and explicit mock labels. Live acceptance for
research/writing, video and social cannot be established in mock mode. Required external inputs
are provider credentials plus an explicit spending policy, supported research-source access,
Meta app/account authorization, and a merchant/billing-provider account. Keep secrets out of chat.

## Acceptance tests for the revised journey

- Two customers cannot read, research, edit, approve, publish or spend each other's allowances.
- A creator with several categories receives relevant proposals with recorded source lineage;
  an unsupported category produces an actionable coverage message.
- No source form is required for the supported automatic path. Exact source provenance remains
  inspectable, immutable and preserved through retries and edits.
- Fabricated sources/fact IDs, conflicting official evidence, stale facts and generated fixtures
  cannot pass factual QA or publication. User edits trigger new QA and approvals.
- A restarted research/generation job resumes its checkpoint without duplicate assets or spend.
- Concurrent free-slot/last-unit requests, webhook replays, renewal boundaries, cancellation
  during generation and intentional regeneration have deterministic tested outcomes.
- A customer ADMIN cannot grant a free plan, set shared provider rates or waive safety checks;
  the internal owner's exemption does not disable cost caps or audit.
- The user can review an exact draft, explicitly publish it, and see real post metrics under the
  correct influencer/category. Missing metrics and unknown publication outcomes remain explicit.

This is the next customer-product scope. It supersedes the earlier deferral of billing/multiple
category setup as a roadmap decision, while retaining all existing security and approval rules.
