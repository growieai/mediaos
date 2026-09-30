# Test an influencer, its content and its finished video

Use [the hosted workspace](https://mediaos.growie.ai/app) and your existing invited account.
The public homepage is a product introduction; its portrait/storyboard is not a generated video.
Choose **Test your first creation** in the workspace for the short guide.

## What can be tested now

The September 29 hosted readiness check found creator creation enabled, mock text mode,
working FFmpeg/FFprobe, and live media/social execution disabled. ElevenLabs, HeyGen and
Higgsfield credentials were absent; Sofía had no saved media profile or spending policy.
These are observed deployment conditions, not permanent product limits. The Video tab reads
current dependency status. Credential presence alone does not verify account access or quality.

| Result | Test path | What success establishes |
| --- | --- | --- |
| Saved influencer | Influencers → Create new | Persisted name, category, audience, language, tone and mission; not a generated face or voice |
| Content draft | Create content → Find stories for me, or I have my own source | Saved evidence, brief, carousel, QA and exact content review |
| Carousel images | Saved story → Design | Exact rendered slides, visual review and approved ZIP download |
| Speaking script | Saved story → Video | Ordered approved excerpts plus disclosure; saving a request makes no paid calls |
| Speech audition | Video → Generate voice preview → Load exact voice preview | The saved provider audio for the exact script, before presenter generation |
| Final MP4 | Explicitly continue to presenter video, then preview and review | A real provider result composed with captions/disclosure, separately reviewed and downloadable after approval |

The last two rows need configured providers and authorized spending. Automated tests use
intercepted provider responses and synthetic encodes; they do not establish natural delivery,
likeness or lip-sync quality.

## 1. Create and verify the influencer

Choose **Influencers → Create new**. Select a category, then edit the name, audience, language,
tone and editorial mission. Save, refresh the page and reopen the influencer to confirm its
configuration persists. Create a second profile to check that each keeps its own direction.

The suggestion helpers currently use clearly labeled local templates. Creating a profile
does not generate a photorealistic face, clone a voice or train a model. New generic creators
start with abstract identity artwork. A talking presenter additionally requires a reviewed,
versioned PNG/JPEG reference and a usable voice profile. The existing proposed Sofía portrait
is a starting point for human review, not automatic visual approval. Runtime portrait generation
and a self-service character-reference editor remain separate implementation work.

## 2. Make one sourced story and review the carousel

Select **Create content** and the intended influencer. **Find stories for me** can use configured
official Spanish business sources when the mission/category/audience policy supports them.
A category selection alone does not enable research for every topic. A blocked or incomplete
opportunity should explain the evidence needed; do not treat a blocked discovery as a draft.

Alternatively select **I have my own source** and submit a real source with short, exact evidence
excerpts. In **Content**, an authorized reviewer checks and verifies the source, then an operator
selects **Generate / resume draft**. Review the saved slides, caption, disclosure and evidence.
QA PASS leads to **AWAITING_APPROVAL**. Select **Approve this content** only after personal review.

Do not use **Generate draft** in the original-source field as factual evidence for this test.
That helper deliberately creates planning/test material, which remains blocked for factual
publication after editing. Use **Create replacement story** to supply real evidence instead.

In **Design**, generate and inspect every carousel slide, give separate exact visual approval,
then download the approved ZIP. A text preview is not the final graphic. Overflow requires a
revision; unsupported facts, expired evidence and missing disclosure must remain blocked.
Changing content requires new QA and approval.

## 3. Audition speech before paying for the presenter

Open the approved story's **Video** tab. An administrator must configure the exact character
reference, a voice/provider profile with verified current prices, and an expiring spend policy.
The current character reference and media profile are required even to save a video request;
the budget and enabled provider execution are additionally required to generate paid media.
Provider keys stay in the server secret environment. See [speaking-video setup](SPEAKING_VIDEO.md).
The chosen Sofía voice is Sara Martin, ID `ODO4sbmD3pTjhgRVVRP6`; it is configuration data,
not a hard-coded generic default. Account access and commercial rights still need verification.

Choose **Draft video plan**. The audience and objective are prefilled from the influencer's
configuration; adjust the angle and duration (20�60 seconds). Review the saved brief, complete
spoken blocks, exact fact references, shot plan and validator findings. Mock mode creates a
clearly labeled rehearsal. With real text execution deliberately enabled, one paid structured
writer call additionally requires consent bound to the displayed policy ID and USD ceiling.
A script draft is not a video or an automatic permission to generate one.

An APPROVER must inspect every creative block and attest that it is non-factual, then confirm
evidence, story, shots and disclosure for the exact script hash. Only a current approved plan
can **Prepare voice/video request**, which makes no paid call. A changed plan, parent content,
source, voice profile or character reference invalidates downstream use. Review the server's
provisional costs before audition. An unusable fact card needs a revised script/shot choice;
complete exact evidence may instead be spoken on a presenter shot. Actual audio timing is
checked again before any presenter upload/submission. Legacy excerpts remain history; creating
a new video plan prevents their reuse for new execution or export.

Generate speech only, then play the exact saved audio. Listen for omitted/repeated words,
incorrect names or figures, unnatural pacing and unsuitable accent. A repeat/resume must reuse
the successful speech checkpoint rather than charge for it again. If the voice or script needs
changing, stop; use a new versioned profile/content/request as appropriate. Never continue a
failed or uncertain paid submission by blindly creating replacement jobs.

For enrolled customer plans, starting speech reserves a video allowance under the existing
billing policy. A new voice/profile/request needs remaining allowance; it does not refund the
old reservation or provider spend. There is currently no self-service audition cancellation or
quota transfer. The owner-exempt administrator is exempt from customer allowances, but still
needs provider spending authorization. A bounded customer audition/replacement policy remains
commercial implementation work before opening paid enrollment.

Only after listening, explicitly continue to presenter generation. This performs a separate
paid step; a voice ID, configured budget or playback is not an automatic instruction to spend.
The final video still requires its existing five human review checks and immutable approval.

## 4. Inspect the exact final video

Use **Load exact video preview** after composition. Watch once with sound and once muted,
including at phone size. Check:

- The approved face remains recognizable; no obvious mouth, eye or hand defects.
- Speech is natural and every factual word, name, amount and date matches the approved script.
- Lip movements match the audio; cuts do not interrupt meaning.
- Captions, factual cards and AI disclosure are legible and remain inside the intended safe region.
- The opening explains relevance quickly, and the story has a useful takeaway and clear action.

The compositor's safe region is a versioned Media OS editorial choice, not a guarantee about
every changing platform overlay. A structural QA pass cannot certify appearance or pronunciation.
Reject the exact video if any human check fails. Approve only the reviewed manifest, then choose
**Download human-approved MP4**. This downloads the video; it does not publish it.

## Quality work and remaining dependencies

The [quality-first strategy](QUALITY_FIRST_MODEL_STRATEGY.md) separates script, identity, voice,
presenter, cutaways and final editing. A model name or passing fixture suite cannot establish
"best" output. The release criterion is a real, accepted sample with measured quality and cost.

Current generated cutaways are deterministic fact cards. The speaking workflow does not yet
dispatch Higgsfield generative B-roll. The new script writer can draft creative narration, but an independent human must classify it
as non-factual. New portrait creation, generated B-roll, advanced motion direction and provider
comparisons remain work.
The supervisor cannot bypass provenance, exact revisions, QA, spending limits or human approval.

For the first real audition, configure ElevenLabs and verify voice access/current rates. For
the presenter step, also configure HeyGen. The current hosted deployment intentionally forces
mock mode and disables paid execution; its secret allowlist also rejects provider keys. Merely
adding a key to an environment file will not activate that deployment. A separately reviewed
deployment configuration change is required before a real hosted audition. Enable paid execution only with an approved bounded
budget and the exact reference/script ready for review. Meta approval is unnecessary to generate
and download a test video; it is a separate publishing dependency. Video publishing itself is
not implemented. Paddle is unnecessary for the owner-exempt administrator's test, but provider
charges and their budget controls still apply.
