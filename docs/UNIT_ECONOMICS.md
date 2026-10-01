# Unit economics and cost optimization

Checked 2026-10-01. The confirmed commercial boundary remains USD 49 per additional influencer/month, ten videos of up to 30 seconds and ten carousels. The first influencer/free allowance and all existing entitlements remain governed by [Billing](BILLING.md). This calculator does not change a plan, provider profile, quota, price, consent or live flag.

The full allowance with premium generated cutaways on every video has material margin risk. Expected provider usage can be much lower than the conservative reservation bound, but no paid sample or invoice establishes the current customer's actual unit cost or visual quality. Account funding is not live activation.

## Official reference rates and missing evidence

These are dated public API references, not consumer subscriptions, marketing plan prices, account-specific quotes or observed invoices. Recheck the exact model, output settings, account contract and taxes before saving execution profiles.

| Component | Official public reference checked on this date | Calculator treatment |
| --- | --- | --- |
| ElevenLabs speech | Existing Multilingual v2 and v3: USD 0.08 per 1,000 characters. API usage is character-metered; Flash/Turbo is a different model/rate. [ElevenLabs API pricing](https://elevenlabs.io/pricing/api). | `PUBLISHED_REFERENCE` for the existing v2/v3 choice. No promotional voice-model migration or subscription-credit allocation is assumed. |
| HeyGen presenter | Photo Avatar IV: USD 2.31/minute, charged by generated seconds. Digital Twin/Studio Avatar IV have different rates. The opened page records a September 16 update; older search summaries mention a different rate. [HeyGen API pricing explained](https://help.heygen.com/en/articles/10060327-heygen-api-pricing-explained). | A public Photo Avatar IV reference matching the current image/Avatar IV path, pending exact account/configuration confirmation. It is not a verified charged amount. |
| Gemini image | `gemini-3.1-flash-image` standard: USD 0.50/million input tokens, USD 3/million text/thinking output tokens, USD 60/million image output tokens. Published 1K image output uses 1,120 tokens, approximately USD 0.067, before other usage. [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing). | Three separate rates; input and text/thinking are included. Image token counts in a scenario remain assumptions until returned usage/billing establishes them. |
| Gemini text benchmark | `gemini-2.5-flash` standard: USD 0.30/million text input and USD 2.50/million output including thinking. [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing). | An explicit benchmark, not an automatic application model selection. Replace rates and token assumptions for the actual configured research/script/QA provider. |
| Higgsfield cutaway | The exact Kling 3.0 Pro image-to-video page currently lists USD 0.112–0.168/second. Its displayed configuration description does not establish the five-second sound-off price. [Selected model page](https://open.higgsfield.ai/models/kling-video/v3.0/pro/image-to-video/playground). | Defaults to `UNKNOWN`. Supply a freshly reviewed exact estimate/configuration ceiling; do not use an expired promotional search result. |
| Paddle | Standard public fee: 5% plus USD 0.50 per checkout transaction. [Paddle pricing](https://www.paddle.com/pricing). | Percentage and fixed fee are separate. One USD 49 tax-exclusive transaction models USD 2.95 of fees and USD 46.05 before production costs; merchant terms, tax/FX fee base and losses need confirmation. |
| Storage, egress, infrastructure, support, provider fixed commitments and refunds | No verified production allocation exists for this slice. | All default to `UNKNOWN`. An explicit zero must be a documented assumption; missing rates never become zero. |

Higgsfield documents authenticated `POST /estimate/{model-path}` with the same generation parameters and decimal `credits`/`usd` results; it instructs operators to use the authenticated estimate rather than its illustrative example. Failed/moderated requests and eligible queued cancellations are documented as refunded, but the local ledger retains its reservations until authoritative reconciliation. [Billing and retention](https://docs.higgsfield.ai/docs/concepts/billing-and-retention). The calculator makes no estimate or generation request.

## Implemented calculator

[Schemas](../backend/app/economics/schemas.py) and [service](../backend/app/economics/service.py) provide `EconomicsScenario`, `EconomicsResult`, `default_scenario()` and the pure `calculate_scenario()` function. They do not access a database, credentials or providers. Authentication and tenant-scoped observed telemetry belong to the API boundary; a calculation never grants generation permission.

The authenticated `ADMIN` routes `GET/POST /v1/billing/unit-economics` expose reference/scenario calculations. `GET /v1/billing/unit-economics/observations` reports the current tenant's UTC calendar-month records: known actual cost is a subtotal, and total actual cost remains NULL whenever cost events are unknown or paid attempts are unaccounted for. Reserved amounts combine speaking media plus generated visuals and both text-attempt ledgers, retaining failed/uncertain attempts. This is operating telemetry, not measured provider invoices, a Paddle billing-period allowance or a new monthly aggregate cost guard; existing stage/run/day spending policies still govern dispatch.

One SQL statement gives all observed totals a consistent snapshot. Events linked to current-period
paid attempts remain included when their transaction timestamp precedes month rollover. Exact
recorded monetary precision is retained; execution rate-card rounding is not applied to telemetry.

Inputs use bounded canonical decimal strings and strict integers. Floats, booleans, non-finite values, extra fields and inconsistent reuse counts are rejected. Arithmetic uses a local Decimal context; totals are calculated before display rounding. The result includes:

- Itemized billable quantities, units, rates, evidence dates and provenance (`PUBLISHED_REFERENCE`, `CONFIGURED`, `UNKNOWN`). Supplied provenance is not remotely verified by the calculator.
- Expected production costs including each stage's extra-attempt factor, payment fees, storage/egress and explicit monthly allocations. `1.2` means 20% extra attempts; `3` represents three paid attempts, not three retries plus an original attempt.
- A known-cost subtotal and nullable complete total/contribution/margin. Any unknown active component produces `INCOMPLETE_RATES`; a missing, future or older-than-30-day review produces `REVIEW_REQUIRED` even when arithmetic is possible.
- Separate image-reservation projection and supplied observed provider actual/reservation evidence. Actual provider cost remains NULL when unknown; no reservation becomes an invoice and no actual margin is inferred from incomplete provider telemetry.
- Fresh-work break-even and target-margin sensitivities holding the other requested allowance and allocated overhead fixed. These numbers do not alter the billed ten-video/ten-carousel allowance and do not account for new capacity/support/storage growth at larger volume.

`default_scenario()` supplies the dated official references above, ten 30-second/300-character videos, ten current text/fact-card carousels, one five-second cutaway per video, 20% extra attempts and a 60% contribution-margin target. Higgsfield and unverified operating rates remain unknown, so this default cannot claim profitability. The paid narration cap includes exact facts, newlines and disclosure; shorter scripts still require full evidence and approval. See [speaking video](SPEAKING_VIDEO.md) and [generated cutaways](GENERATED_VISUALS.md).

Current carousels use the existing text/deterministic rendering path. `carousel_images_each=0` reflects that implementation. A hypothetical generated-carousel redesign must explicitly include its generated image count and all research/draft/revision/QA tokens; it is not implemented by this calculator. Text usage fields represent total billed input/output across all relevant calls per delivered item, before the configured extra-attempt factor.

`quality_preset` is an explicit scenario choice: `PRESENTER_ONLY`, `ONE_CUTAWAY` or `TWO_CUTAWAYS`. `cutaway_videos=null` applies the selected cutaway count to every requested video; an explicit smaller count limits the scenario to selected videos. All cutaways remain five seconds. The calculator does not select a cheaper voice, change presenter engines, alter resolution or truncate factual narration.

## Scenario results, not a profit forecast

The following comparison uses all official reference rates above plus **configured illustrative assumptions**: Higgsfield USD 0.168/second; 20% extra voice/presenter/image/cutaway/text attempts; 4,096 image input tokens, 4,096 text/thinking output tokens and 1,120 image output tokens per image; 6,000 text input and 3,000 text output tokens across each item's calls; one GB-month at USD 0.02, one GB egress at USD 0.05, USD 2 allocated infrastructure, USD 1 support, zero additional fixed provider commitment, and a 2% revenue-loss allowance. These operating assumptions are not verified rates or charged amounts.

Payment fees, operating allocation and modeled losses total USD 7 for this single-influencer example. Taxes, negotiated discounts, free-user subsidy, unused subscription credits, onboarding/acquisition, legal/accounting costs and any additional model/tool/search calls require their own allocation. Allocate provider fixed commitments only once, consistently with any included usage; avoid counting a full subscription and the same prepaid usage twice.

| Explicit scenario: ten videos plus ten current carousels | Modeled monthly cost | Modeled contribution / revenue | Separate image reservation at USD 4.20/attempt |
| --- | ---: | ---: | ---: |
| Ten 30-second presenter videos, no generated cutaways | USD 21.371200 | 56.39% | USD 0 |
| Ten 30-second videos, one fresh cutaway on each | USD 32.429632 | 33.82% | USD 50.40 |
| Ten 30-second videos, two fresh cutaways on each | USD 43.488064 | 11.25% | USD 100.80 |
| Ten 20-second presenter videos, no generated cutaways | USD 16.751200 | 65.81% | USD 0 |
| Ten 20-second videos, one fresh cutaway on two selected videos | USD 18.962886 | 61.30% | USD 10.08 |

The last row includes current deterministic carousels. A **hypothetical** extra generated hero
image on each of the ten carousels raises that example to USD 19.941318 and 59.30% contribution,
with USD 60.48 of image reservations. This is below the 60% target. The final visual experience
must be included in pricing validation; do not use plain-carousel costs to promise unlimited
generated imagery. The calculator models this input; a generated-carousel redesign is deferred.

For the all-ten one-cutaway/30-second case, modeled production comprises USD 0.288 voice, USD 13.86 presenter, USD 0.978432 image usage, USD 10.08 animation and USD 0.2232 text, before USD 7 fees/allocated operations/losses. Three attempts on every stage makes this example loss-making. Its USD 50.40 image reservation exceeds the subscription revenue even though modeled expected image usage is under USD 1. This difference is a reason to measure usage and improve provable bounds, not to replace unknown charges with the lower estimate.

At a 60% contribution target, a USD 49 subscription permits USD 19.60 total modeled cost. After the example's USD 7 allocation and ten carousels, the fresh-work sensitivity allows four one-cutaway 30-second videos at that margin, versus sixteen at break-even. These are analysis outputs, not permission to reduce the existing customer's ten videos or advertise additional allowances.

## Optimization decisions and boundaries

Recommend **at least 60% modeled contribution after payment fees and allocated operations**, with a 70% planning target where feasible to absorb uncertain retries, free-first-influencer/trial subsidy and support variation. This is an operating proposal derived from the scenarios, not a verified business margin. Test a three-attempt stress case and require measured charge/usage evidence and accepted output quality before advertising a sustainable margin.

The proposed default creative treatment is a user-visible roughly 20-second presenter video with selective illustrative scenes when they improve the story. Keep ten delivered videos and ten carousels; the current maximum remains 30 seconds. Extra premium cutaways or generated carousel images must be explicitly priced/scoped and confirmed before claiming them included on every item. No plan, entitlement or quality fallback is changed here. A 20-second script must still preserve the complete selected fact, evidence, CTA and AI disclosure; if it cannot, revise it or retain the longer reviewed treatment.

| Optimization | Implemented boundary or proposal |
| --- | --- |
| Listen to provider catalog samples first | The curated voice/catalog workflow uses existing provider previews and cached sample bytes, with an exact visible voice/profile revision and no paid audition required merely to compare available samples. This avoids generating many discovery auditions. A catalog sample does not prove that the account can render the selected voice. |
| Reuse saved checkpoints and identical requests | Existing idempotency, exact hashes/revisions and free continuation prevent duplicate generation of the same saved operation. Failed/uncertain work retains its cost/quota guards. |
| Compile bounded relevant context once | Existing approved source facts, script blocks, portrait/configuration hashes and model input lineage constrain prompts. Keep the selected complete evidence and persona context, deduplicate repeated material, and reuse deterministic context assembly. Further measured prompt-size optimization is a proposal; do not truncate evidence to save tokens. |
| Cache exact approved outputs | The calculator's `reused_*` fields model a possible saving. Broader cross-parent output reuse is a proposal requiring tenant ownership, rights, bytes/digest, exact script/input/config/provider/model revision and current approval compatibility. No cross-parent media cache is enabled by this calculator. |
| Provider prompt caching/batch generation | Not verified or implemented by this slice. Do not assume discounts, minimum cache sizes, TTL behavior or asynchronous batching in execution budgets. |
| Reduce retries through review/preflight | Existing script/currentness/layout/duration/owned-image/capacity checks run before the corresponding paid boundary; exact image approval precedes animation, and technical clip checks precede video review/composition. Improve prompts with rejected-output evidence, preserving explicit new-attempt spend and consent. |
| Choose premium treatment intentionally | The three scenario presets expose scene count. A different engine/model/resolution or shorter treatment needs a visible approved choice and quality evidence; there is no silent downgrade. |

Useful measurements for the next authorized bounded sample are actual billed voice characters, measured presenter seconds, Gemini per-modality input/output/thought counters, exact authenticated Kling estimates and charged results, failed/rejected attempt frequency, private storage/egress and operator/support time. Keep unknown invoices and ambiguous paid outcomes held; do not enable paid calls automatically to populate this report. The prior USD 10 sample cap remains separate from monthly economics and must fit the existing combined stage reservations before dispatch.

## Focused verification

The new calculator has 56 pure unit tests covering complete/incomplete arithmetic, strict Decimal validation, stage retries, all three presets, selective scenes, immutable inputs, voice/duration/allowance bounds, separate observed/reserved/projected values, exact reuse assumptions, stale/future rates, tax fee bases, shared transaction allocation, negative margins, sensitivity limits and totals before rounding. Ruff and mypy for the calculator module passed. No migration or billing-plan change is part of this calculator.

Run only this pure suite without loading the repository's database-reset fixture:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest --noconftest tests/test_unit_economics.py -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m ruff check app/economics tests/test_unit_economics.py
.\.venv\Scripts\python.exe -m mypy app/economics
```
