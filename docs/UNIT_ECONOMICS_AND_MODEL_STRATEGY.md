# Unit economics and model strategy

Research date: **2026-09-29**. Currency: **USD, before customer taxes** unless stated otherwise. This is a decision document, not an approved pricing change. No provider generation, GPU rental, model download, purchase, or production configuration change was performed for this research.

## Recommendation

Do not promise ten premium 30-second presenter videos plus ten carousels for $49 while targeting a 70–75% contribution margin. At the currently published HeyGen photo-avatar rate, the presenter generation alone consumes almost the entire 70% cost allowance. Retries, voice, research, design, support, and free accounts still need funding.

Keep the $49 price as a candidate for a lighter editorial/carousel product with a separately metered premium-video allowance. If the promise remains ten full presenter videos and ten carousels, **$119–$149 per paid influencer/month is a price hypothesis to validate**, not a commitment: it covers the base assumptions below at roughly 70–75%, but does not cover the high-cost scenario at those margins. Actual accepted-output cost and willingness to pay must determine the final price. Existing entitlements are unchanged by this document.

Use the existing ElevenLabs + HeyGen path as the initial presenter benchmark. Evaluate Wan2.2 Turbo I2V for short cutaways first. Evaluate Wan2.2 S2V separately for a possible presenter alternative; cheap image-to-video pricing does not buy synchronized speech. Start with managed APIs for evaluation and variable traffic. Rent dedicated GPUs only after measuring the exact checkpoint, quality yield, latency, and sustained utilization.

## What Media OS currently implements

The inspected runtime takes approved carousel facts through ElevenLabs narration/alignment, HeyGen photo-avatar animation, local captions and fact-card cutaways, media QA, and human approval. `backend/app/media_providers/heygen.py` selects `avatar_iv`, `1080p`, and `9:16`. ElevenLabs permits the typed `eleven_multilingual_v2` and `eleven_v3` models. The Higgsfield adapter supports typed Kling 3.0 Pro and Wan 2.7 I2V requests and cost estimates, but the speaking-video runtime does not dispatch generative Higgsfield cutaways. There is no Wan2.2 managed-provider or self-hosted adapter in this path. See [speaking-video design](SPEAKING_VIDEO.md) and [billing implementation](BILLING.md).

The proposed commercial allowance in the billing foundation is one free influencer with three carousels/month and a one-time 15-second video trial; each additional influencer is $49/month with ten carousels and ten videos of at most 30 seconds. The owner exemption removes the customer's charge, not provider cost. Usage reservations, provider spending reservations, approvals, and tenant boundaries must remain separate. Mock output and unknown provider cost cannot be reported as measured zero-cost production output.

These economics do not establish that paid sample quality, live billing, social account review, or publishing dependencies have passed. They do not authorize enabling a provider or changing an existing subscription.

## Verified supplier price inputs

Public pages can change and some search snippets conflict with the opened pages. Use the exact product, endpoint, resolution, account terms, and price effective date in an approved rate card before spending. Consumer subscriptions cannot be substituted for API prices.

| Component | Public price observed | Meaning for this product |
| --- | --- | --- |
| HeyGen API Avatar IV, Photo Avatar | **$2.31/minute**, charged by generated seconds | **$1.155 for 30 seconds**, before retries. The opened help page is dated September 16, 2026. Avatar IV Digital Twin/Studio are $4.83/minute; Avatar V Digital Twin is $7.20/minute. These are different products. API balance is separate from consumer subscriptions. [HeyGen API pricing](https://help.heygen.com/en/articles/10060327-heygen-api-pricing-explained) |
| ElevenLabs API v2 Multilingual / v3 | **$0.08/1,000 characters** on the opened API price page | Assumed 450 characters for a 30-second script costs **$0.036** per narration pass. Duration-to-character conversion is our assumption; bill actual characters. Do not rely on temporary v4 discounts or migrate models without alignment/quality validation. [ElevenAPI pricing](https://elevenlabs.io/pricing/api) |
| fal Wan2.2 A14B I2V, standard | **$0.08/generated second at 720p**, $0.06 at 580p, $0.04 at 480p | Billing seconds use 16 frames/second. A nominal five billed seconds at 720p is $0.40; 30 billed seconds totals $2.40 before multiple shots, voice, or lip-sync. [Standard I2V endpoint](https://fal.ai/models/fal-ai/wan/v2.2-a14b/image-to-video) |
| fal Wan2.2 A14B I2V Turbo | **$0.10/clip at 720p**, $0.075 at 580p, $0.05 at 480p | Attractive for short cutaways. The endpoint's own input schema has no audio or duration field; do not promise a 30-second talking video for $0.10 or assume a fixed usable clip length without testing. [Turbo price](https://fal.ai/models/fal-ai/wan/v2.2-a14b/image-to-video/turbo), [endpoint schema](https://fal.ai/models/fal-ai/wan/v2.2-a14b/image-to-video/turbo/api) |
| fal Wan2.2 S2V-14B | **$0.20/generated second at 720p**, $0.15 at 580p, $0.10 at 480p | The audio-driven model is a different endpoint. Thirty billed seconds at 720p totals **$6**, or $60 for ten videos before voice/retries. Check the endpoint's frame/window limits before assuming a single 30-second request. [Speech-to-video price](https://fal.ai/models/fal-ai/wan/v2.2-14b/speech-to-video) |
| Paddle standard checkout | **5% + $0.50/transaction** | At a $49 single-influencer invoice, model $2.95. Consolidating several influencers on one invoice amortizes the fixed fee; do not charge the fixed fee once per influencer when there is only one transaction. Actual contract and tax/FX treatment govern settlement. [Paddle pricing](https://www.paddle.com/pricing) |
| Cloudflare R2 Standard | **$0.015/GB-month**, Class A $4.50/million, Class B $0.36/million; Internet egress free | A potential future storage cost reference, not a claim that current private-disk storage is already R2. Include operation rounding and other services/worker charges separately. [R2 pricing](https://developers.cloudflare.com/r2/pricing/) |

For ElevenLabs, public help explains that some legacy library voices have custom-rate multipliers. Sara Martin's selected voice ID does not establish its current account rate, availability, or allowed use. Confirm those in the connected account. Commercial output needs applicable commercial rights; current terms distinguish free use from paid subscriptions, and PAYG does not by itself change the underlying subscription tier. Budget any required subscription minimum once at workspace level, allocating its unused portion across paid accounts rather than counting included narration twice. [Voice custom rates](https://help.elevenlabs.io/hc/en-us/articles/26050485079057-What-are-custom-rates-and-credit-multipliers), [commercial-use guidance](https://help.elevenlabs.io/hc/en-us/articles/13313564601361-Can-I-publish-the-content-I-generate-on-the-platform), [PAYG and plan limits](https://elevenlabs.io/docs/overview/administration/pay-as-you-go).

Higgsfield's own API documentation separates prepaid API dollars from website subscriptions/credits and offers a request estimate. Its current catalog contains newer Wan routes, including the Wan 2.7 family already named by our transport. Public headline/model-page rates vary by configuration; this report does not insert an unverified Higgsfield rate into production. Obtain a non-generating estimate for the exact approved request when that integration is evaluated. A newer catalog entry is not evidence of better Sofía identity, Spanish lip-sync, or cheaper accepted output. [Higgsfield API billing](https://higgsfield.ai/creator-hub/help-center/integrations/what-is-the-higgsfield-api), [current Wan catalog](https://console.higgsfield.ai/models/wan%2Fv2.7%2Ftext-to-video/playground).

## Competitor comparison: what a customer can actually buy

These are customer-facing subscriptions, not wholesale generation APIs and not identical services. Credit allowances buy a shared mix of outputs; ten images, ten carousels, and ten 30-second avatar videos are not interchangeable. Do not infer competitors' margins or API resale rights from their retail plans.

| Product and relevant fit | Monthly billing | Annual caveat / allowance | Interpretation |
| --- | --- | --- | --- |
| **Predis.ai Core / Rise**: social content, carousels, connected channels and scheduling | Core **$32/month**, 1,300 credits, one brand/ten channels; Rise **$79/month**, 3,200 credits, up to four brands/twenty channels | Current cards show Core **$288/year** ($24/month equivalent), Rise **$664/year** (displayed rounded $55/month). Core has no auto-posting; Rise includes it. | The page's approximate video counts are not a guarantee of premium talking-avatar output; it explicitly says credit use changes by content/model. Its brand-based bundles are the closer platform comparison. [Predis pricing](https://predis.ai/pricing/) |
| **Creatify Starter / Pro**: AI actors, ad creation, automated creative tools | Starter **$39/month**, 100 credits; Pro starts **$99/month**, 300 credits | Page advertises up to 50% annual savings; the fetched public text does not reliably show the selected annual checkout price, so no exact annual price is asserted here. | Standard Video Ad/Avatar/AI Short costs **5 credits per 15 seconds, rounded up**. Thus 100 credits buys ten 30-second first-pass standard videos, if spent entirely there. Revisions and advanced Agent/Ad Flow have different costs. [Creatify plans](https://creatify.ai/pricing), [official credit meter](https://help.creatify.ai/en/articles/9348041-credit-usage-billing-and-validity) |
| **HeyGen Creator / Pro**: presenter/avatar creation | Creator **$29/month**, 600 credits; Pro starts **$49/month**, 1,000 credits | Creator **$24/month equivalent billed annually**; monthly credit consumption depends on model, duration and complexity. | Creator advertises 1080p export and up to 30 minutes per video; maximum video length is not included monthly minutes. Consumer credits do not fund our API. [HeyGen plans](https://www.heygen.com/pricing), [pricing FAQ](https://www.heygen.com/faq) |

Implication: Media OS should sell the sourced editorial workflow, persistent influencer identity, approvals, platform adaptation and measured operations. Competing solely on raw video count against an integrated generator is risky. Test whether customers value that workflow enough to support the premium-video price; do not describe it as a proven willingness to pay or guaranteed virality.

## Cost model

Use an accepted asset as the denominator, while retaining every paid attempt in the numerator. For a component `j`:

```text
accepted_component_cost_j = quoted_attempt_cost_j × billed_attempts_per_accepted_component_j

video_cost = presenter_seconds/60 × presenter_rate × presenter_attempt_factor
           + actual_narration_characters/1000 × voice_rate × voice_attempt_factor
           + sum(generative_cutaway_attempt_costs)
           + script/research/QA model cost + reference-image allocation
           + composition/transcode + storage/egress

carousel_cost = research/brief/copy/QA tokens at actual model rates
              + image generations/revisions, if enabled
              + layout/render/storage

C = used_video_count × accepted_video_cost
  + used_carousel_count × accepted_carousel_cost
  + incremental or allocated infrastructure/support
  + free-account burden + provider minimum/unused commitments
  + refunds/unknown-outcome/loss allowance

payment_fee = f × collected_invoice_amount + fixed_fee
contribution_margin = (net_revenue_before_customer_tax - payment_fee - C) / net_revenue_before_customer_tax
```

If the counted attempts include all paid quality failures, their reciprocal is billed quality yield. Do not then divide by yield again. HTTP retries, user revisions and quality regenerations need separate counters; a free provider-side failure should not be assigned a paid attempt cost. Unknown outcomes remain reserved until reconciled and are never assumed free. An interrupted job should resume/poll the original job rather than create another paid one.

This is an intentionally conservative **contribution** definition including payment fees, allocated infrastructure, support and free-user burden. Conventional accounting gross margin may exclude some of those. It excludes fixed engineering salaries, sales/marketing acquisition, income taxes and company profit distributions; contribution is not net profit. Recovering fixed costs still requires `paid_accounts × contribution_dollars > fixed_monthly_company_cost`.

For narration plus cutaways, overlaying B-roll on a fully generated 30-second avatar does **not** save avatar seconds. Our current path generates the full narration-length avatar. Reducing presenter generation to separate shorter segments would require a different, tested composition workflow; no such saving is assumed below. Cutaway imagery must not fabricate factual evidence, and final captions should remain deterministic overlays rather than video-model-generated text.

## Full-allowance scenarios at $49

**All values below are planning assumptions, not production measurements.** Every scenario delivers ten accepted 30-second videos and ten accepted carousels in one month. Presenter is HeyGen Photo Avatar IV at $2.31/minute; narration is 450 characters/video at $0.08/1,000. All have full-length presenter generation; the low case uses local fact-card cutaways, and other cases add candidate Turbo clips. Clip counts are requests, not a promise of usable clip duration. Story/carousel/model budgets include their own retries. No premium image generation on every slide is assumed; that would require another budget.

| Input / monthly cost | Low: lean production | Base: moderate revisions | High: quality/revision stress |
| --- | ---: | ---: | ---: |
| Presenter billed attempts per accepted video | 1.10 (~91% yield) | 1.40 (~71% yield) | 2.00 (50% yield) |
| Voice attempt factor | 1.05 | 1.30 | 2.00 |
| Generative cutaways per final video / attempt factor | 0 | 2 / 1.40 | 4 / 2.00 |
| Presenter generation | $12.705 | $16.170 | $23.100 |
| Narration | $0.378 | $0.468 | $0.720 |
| Generative cutaways | $0.000 | $2.800 | $8.000 |
| Ten carousels: research/copy/QA/render model budget | $0.500 | $1.500 | $4.000 |
| Video script/research/QA model budget | $0.300 | $1.000 | $2.000 |
| Portrait/reference preparation allocation | $0.100 | $0.500 | $1.000 |
| Storage, requests and transfer allowance | $0.030 | $0.100 | $0.300 |
| CPU/database/queue/monitoring and subscription-minimum allocation | $0.750 | $2.000 | $5.000 |
| Product support allocation | $0.500 | $2.000 | $6.000 |
| Free-account/trial allocation | $0.500 | $1.500 | $5.000 |
| Reconciled losses/refund/unknown-cost reserve allowance | $0.200 | $0.800 | $1.500 |
| **Nonpayment cost C** | **$15.963** | **$28.838** | **$56.620** |
| Paddle at $49 | $2.950 | $2.950 | $2.950 |
| **Total modeled cost** | **$18.913** | **$31.788** | **$59.570** |
| **Contribution dollars** | **$30.087** | **$17.212** | **−$10.570** |
| **Contribution margin** | **61.4%** | **35.1%** | **−21.6%** |

For example, base presenter cost is `10 × 30/60 × 2.31 × 1.4 = $16.17`. Base cutaway cost is `10 × 2 × 0.10 × 1.4 = $2.80`. These permit reproducible arithmetic; they do not prove that the providers deliver the assumed quality yield. Support at $2 is only four minutes at an assumed loaded $30/hour: even modest manual help can dominate the text-model bill.

Component provider cost per accepted video, before script/QA/storage/overhead, is approximately **$1.308 / $1.944 / $3.182** for low/base/high. Carousel production budget is **$0.05 / $0.15 / $0.40** per accepted carousel. These carousel numbers are budget hypotheses, not measured prices for generated graphics.

The point estimate for HeyGen has material sensitivity. If the exact account/engine instead costs $4/minute, the base presenter line rises by $11.83/month, from $16.17 to $28.00. Check engine-specific rates and actual debits before launching; do not silently apply a cheaper photo-avatar price to a digital-twin or higher engine.

## Margin budgets and price floors

With a 5% proportional payment fee and $0.50 fixed fee on one influencer invoice:

```text
maximum_nonpayment_cost(P, target_margin) = P × (1 - target_margin - 0.05) - 0.50
minimum_price(C, target_margin) = (C + 0.50) / (1 - target_margin - 0.05)
```

| Price | Maximum C for 70% margin | Maximum C for 75% margin |
| --- | ---: | ---: |
| $49 | **$11.75** | **$9.30** |
| $79 | $19.25 | $15.30 |
| $99 | $24.25 | $19.30 |
| $119 | $29.25 | $23.30 |
| $149 | $36.75 | $29.30 |

| Scenario at full usage | Floor for 70% | Floor for 75% |
| --- | ---: | ---: |
| Low | $65.86 | $82.32 |
| Base | $117.36 | $146.69 |
| High | $228.48 | $285.60 |

Do not price against average underuse alone. Separately track purchased allowance, attempted generation, accepted output, and utilization. In the base assumptions, treating $6.90 as fixed allocation and $21.938 as utilization-dependent gives `C = 6.90 + 21.938 × u`. At $49, a 70% target would require `u <= 22.1%`; 75% requires `u <= 10.9%`. These are sensitivity calculations, not a forecast of user behavior. A useful product should not become unprofitable merely because engaged users use their promised allocation.

The equation assumes the invoice value equals revenue before tax. If $49 is tax-inclusive, first remove the customer tax from revenue and use the processor's actual fee basis. For bundled influencer invoices, split the fixed fee across the paid items. Annual prepayment changes fixed-fee allocation and cash flow; an annual discount also lowers earned revenue per service month and must be tested against that month's usage. Currency conversion, refunds and reserve holds require settlement reconciliation.

## Free accounts and the first free influencer

The current smaller proposal—three carousels/month and one lifetime 15-second trial—is substantially safer than ten recurring free videos, but is still a real cost. The recurring allowance should be tied to the existing verified principal/tenant entitlement and bounded platform budget. Recreating/deleting influencers or tenants must not regenerate a lifetime trial; abuse review must not rely solely on a cookie.

Use cohort accounting:

```text
free_burden_per_paying_influencer =
  active_free_influencers / paid_influencers × monthly_cost_per_active_free_influencer
  + newly_redeemed_trials / paid_influencers × cost_per_trial
```

Example assumption: a free user consumes all three $0.15 carousels and $0.05 allocated storage/compute, or **$0.50/month**. Twenty such active free influencers per paying influencer impose **$10/month**, already greater than the entire $9.30 nonpayment budget for a 75% margin at $49. This burden includes free influencers belonging to otherwise paid accounts: an account with only its first influencer has no subscription revenue.

A 15-second trial at base yield costs approximately **$0.882** before ongoing support: `$0.5775 avatar × 1.4 + $0.018 narration × 1.3 + $0.03 script + $0.02 composition/storage`. Ten newly redeemed trials per paid influencer in a cohort add approximately **$8.82** once. That acquisition expense should be tracked separately from recurring free users and amortized only over an evidence-backed retention period. The scenario table's $0.50–$5 free allocation is illustrative and must be replaced if cohort ratios exceed it.

Recommendation: preserve a useful free carousel experience, offer one bounded presenter trial, require verified identity before costly trial rendering, and stop new sponsored generations when the platform's explicit free-acquisition budget is reached. Do not promise unlimited retries. The admin account remains free to the owner but has a separate internal dollar budget and visible cost ledger.

## Wan2.2: capability and license fit

| Model | Suitable role to evaluate | What it does not establish |
| --- | --- | --- |
| **Wan2.2 I2V-A14B** | Animate an approved still into B-roll, ambient motion or a character cutaway | It does not take narration audio in the standard I2V path; it is not by itself an exact-script talking-avatar system. |
| **Wan2.2 T2V-A14B** | Generic illustrative motion where no fixed identity is required | A text prompt does not guarantee persistent Sofía likeness or factually accurate signage/amounts. |
| **Wan2.2 S2V-14B** | Audio plus reference image, optionally pose-driven presenter motion | Spanish lip-sync, facial stability, 30-second continuity and accepted-output yield remain unmeasured for Media OS. |
| **Wan2.2 TI2V-5B** | Smaller-GPU experimentation for T2V/I2V | Its hardware/runtime claims must not be quoted as A14B performance. |

The A14B model uses two experts, approximately 27B parameters total with about 14B active at a step; “A14B” does not mean a 14GB model. The official I2V model card supports 480p/720p. S2V is separately documented for audio-driven generation. Those are capability claims from the authors, not our quality measurements. [Official I2V model card](https://huggingface.co/Wan-AI/Wan2.2-I2V-A14B), [official S2V model card](https://huggingface.co/Wan-AI/Wan2.2-S2V-14B).

The official model cards and repository declare **Apache 2.0**. That license permits commercial use and redistribution subject to its conditions, including license/notice preservation and identification of modifications where applicable. It does not grant trademark rights or rights in third-party portraits, voices, music or source material. Check the exact checkpoint and every additional LoRA, upscaler, lip-sync model and bundled dependency; an optimized community checkpoint can have different upstream obligations. Do not generalize Wan2.2's open-weight license to hosted Wan 2.7/3.x models. [Wan2.2 license](https://github.com/Wan-Video/Wan2.2/blob/main/LICENSE.txt).

For Sofía, the acceptance test is stable identity, natural Peninsular Spanish delivery using the selected licensed voice, synchronized mouth movement, legible captions, accurate source-backed overlays, and a useful hook. A visually impressive silent demo or vendor benchmark is insufficient. Keep captions, currency, dates, disclosures and citations in the deterministic renderer; do not ask the video model to spell them. Use source facts to constrain the story, not generated imagery as evidence of an actual business or programme.

## Hardware, runtime and self-hosting break-even

The reference A14B 720p single-GPU command specifies **at least 80GB VRAM**. The S2V reference command also specifies at least 80GB. The official **TI2V-5B**, a different model, supports a 24GB 4090 configuration and reports a five-second 720p generation in under nine minutes without specific optimization. These are reference configurations; they do not rule out lower-memory quantization/offload, which must be separately benchmarked. The authors publish a warm-run timing/peak-memory comparison; this report does not invent an A14B runtime or read an uninspected chart as a measured local result. [Reference repository](https://github.com/Wan-Video/Wan2.2), [official efficiency chart](https://github.com/Wan-Video/Wan2.2/blob/main/assets/comp_effic.png).

Runpod's current public on-demand page lists A100 PCIe/SXM **80GB at $1.59/hour** and H100 PCIe **80GB at $2.89/hour**. Its serverless displayed A100 rate is **$2.72/hour**; this is a different product from a continuously rented pod. Standard network storage under 1TB is $0.07/GB-month. Region, availability, cold start, storage and actual billing matter. An always-on 730-hour A100 is therefore **$1,160.70/month** for the GPU alone; an H100 PCIe is **$2,109.70**. [Runpod current pricing](https://www.runpod.io/pricing).

For identical accepted quality:

```text
self_host_cost_per_accepted_clip =
  (GPU_hourly_rate × active_GPU_hours_per_attempt / useful_utilization
   + non_GPU_cost_per_attempt) / self_host_quality_yield
  + fixed_GPU_operations_cost / accepted_clips

managed_cost_per_accepted_clip = managed_attempt_price / managed_quality_yield
```

`useful_utilization` is useful model work divided by billable provisioned time, including paid idle/warm time and cold-start overhead as appropriate. It is not merely the GPU's reported busy percentage. Multi-GPU wall time must be multiplied by GPU count; queues, model loading, CPU preprocessing, egress, safety filters, autoscaling failures and engineering/on-call work are additional costs.

The following is **hypothetical sensitivity**, not a Wan benchmark. Suppose an equivalent five-second clip takes 2, 5, or 10 A100 GPU-minutes; price is $1.59/hour; yields are equal and all overhead is temporarily zero:

| Assumed GPU minutes/clip | Direct active GPU cost | Utilization required to beat $0.40 standard managed I2V | Utilization required to beat $0.10 Turbo clip |
| --- | ---: | ---: | ---: |
| 2 | $0.053 | >13.3% | >53.0% |
| 5 | $0.1325 | >33.1% | >132.5%: impossible at this speed |
| 10 | $0.265 | >66.3% | >265%: impossible at this speed |

The Turbo comparison is valid only if its measured usable duration and accepted quality match the test clip. The published endpoint does not establish that equivalence. Faster/distilled and standard models cannot share the same assumed runtime or quality yield without measurement.

At five GPU-minutes/clip, one continuously provisioned GPU can produce at most 8,760 attempts/month before downtime. At $0.40/clip the $1,160.70 GPU cost crosses the managed bill at approximately 2,902 clips/month, excluding all overhead and assuming 100% acceptance. At $0.10/clip, it would require 11,607 clips—more than that assumed capacity. Conversely, managed S2V costs much more than Turbo I2V, so self-hosted **S2V** deserves a separate measured comparison against its own API and the cheaper HeyGen presenter baseline. Do not compare S2V API dollars to I2V GPU runtime.

Do not place the GPU workload on the existing Growie production server. Use a separate isolated inference worker/queue, private artifact storage, tenant-isolated prompt/artifact caches, signed short-lived input URLs, and a bounded provider budget. Shared immutable model weights do not need per-tenant copies. Autoscaling to zero is preferable for sparse early traffic; its cold-start time and model storage can make on-demand pods or managed APIs preferable even when the raw GPU rate looks cheap.

## Smallest next evaluation and commercial gates

1. **Fix the deliverable and meter.** Distinguish presenter seconds, non-presenter motion, carousel count, generated image count, and included user revisions. Display an understandable quota before generation; retain server-side dollar caps and ambiguous-outcome reservations. Do not count a failed or blocked final asset as successful delivery, but keep its paid attempts in COGS.
2. **Collect real cost evidence.** Reconcile provider job IDs/debits with `cost_events`, media attempts, workflow runs, accepted revisions and billing reservations. Record model/checkpoint/hash, resolution, duration, actual character/token counts, invoice rate, paid retries, rejection reasons, GPU seconds, queue/cold-start latency, support minutes and storage bytes. Unknown remains null until reconciled. Measure median and P90 cost per accepted asset, not just the cheapest generation.
3. **Run a bounded quality comparison after credentials and a spend cap are approved.** Use the same approved Spanish scripts, licensed reference portrait and voice across the existing presenter and candidate S2V paths. Include dates, currency, names, accents, close-ups and cutaways. Compare silent I2V only against B-roll alternatives. Score identity, mouth synchronization, audio pronunciation, continuity, source/claim accuracy, captions/crop safety, artifacts, and human acceptance. No claim of “viral index” improvement is established without actual outcomes and a defined measurement period.
4. **Begin with a small fixed evaluation batch.** For example, three scripts × two presenter paths × two attempts × fifteen seconds is 180 generated seconds, plus narration and any separate cutaway tests. This is a proposed future experiment, not an authorization or a performed benchmark. Reserve the quoted maximum before each submission and stop at the cap.
5. **Decide packaging from observed P90 cost and cohort mix.** Compare a $49 editorial tier plus premium-video credits against a $119/$149 ten-video tier. Require explicit informed pricing approval before changing checkout or existing entitlements. Do not offer an annual discount that defeats the tested margin. Show premium-generation charges before a user chooses them.
6. **Release only after dependencies work.** Paid-provider rate cards and commercial rights, Paddle seller/product/webhook verification, each social platform's account/app permissions and actual publication/metrics acceptance, durable storage, spend alerts, refund handling, and restore tests remain separate operational gates. A skill registry or CEO agent may choose a permitted next action; it cannot declare a missing dependency complete, override QA, human approval, entitlement reservations, or spend limits.

No application code, dependencies, existing pricing, provider enablement, or approval invariants were changed by this research.
