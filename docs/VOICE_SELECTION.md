# In-platform voice selection

The console provides up to three speaking voices for the current influencer, with a
recommended default, readable match reasons, existing audio samples and a saved selection.
Users listen and choose inside the application. They do not need a provider account, an
external voice-library visit, a provider voice ID or an API key.

Application commit `b4fa499`, migration `0035`, the console changes and the Growie workspace's
reviewed catalogue were deployed on 2026-10-01. Hosted API/cache checks and the signed-in
save-and-continue journey passed. This does not establish paid synthesis or final-video quality.

## Choosing and saving

Open the influencer's identity setup and inspect the speaking-voice choices. The shortlist
prefers the provider's primary language and region labels, then uses verified locale metadata and saved speaking-style
words. It keeps a stable recommended default and explains the metadata behind the ranking.
Country can improve a language/region match; it does not supply ethnicity, gender, personality
or permission. The current setup does not infer a gender preference from a name or persona.

The explicit saved fictional `character_presentation` is a hard compatibility gate before
language, region and style ranking. Masculine profiles require provider metadata labelled
`male`, feminine profiles require `female`, and neutral profiles require `neutral`. Unknown
or conflicting metadata cannot fill an explicitly matched shortlist. An empty compatible
collection explains that the platform must prepare more voices; it never substitutes an
incompatible voice for a better accent match. Legacy profiles without a declared presentation
retain language/style suggestions with a visible warning that an identity match is unconfirmed.
The deterministic recommendation skill is versioned as `voice-metadata-shortlist-v2`.
Migration `0036` repeats the compatibility check inside the guarded database selection and
new-media validation, so an operator cannot bypass it by submitting another catalogue key.
An identity edit creates new exact character/visual revisions and invalidates the old voice
selection; existing media retains its historical profile.

Listen to the existing samples in the application, accept the recommended default or choose
another voice, then click **Save voice & continue**. The application saves and rechecks the
exact selection before moving to topics. A current saved selection continues without another
write. The standalone media setup keeps its **Save voice** action. A missing collection,
portrait or edit permission offers a clearly labeled **Explore topics only** path.
Saving requires operator permission and the current character configuration, portrait
reference and catalog version. A changed character, portrait or catalog requires refreshing
the choices. Repeating an identical current selection reuses its saved profile rather than
creating another version. Fewer than three genuine matches remain a smaller shortlist; an
empty or expired collection explains that platform maintenance is needed.

The current recorded collection covers English/Spanish primary voices and verified exact-model
multilingual fallbacks. Invited users and new influencers in that workspace use the same
tenant-owned collection. A separately provisioned tenant requires its own maintenance import;
there is no global fallback, public signup or automatic refresh. New influencers need a current
owned portrait before saving the video-bound profile; character generation and a complete angle
library are still unavailable. An older general setup badge can omit catalogue freshness;
the chooser and new-media database guards authoritatively reject stale profiles.

The saved selection creates a versioned media profile using the exact maintenance-reviewed
voice, speech model and USD rate card. It records an immutable, zero-cost selection event under
`voice-metadata-shortlist-v2` for new selections. Historical v1 selections remain unchanged.
Choosing a voice does not synthesize speech, reserve a paid
generation, approve an audition or approve a finished video. Old media retains its pinned
voice/profile; changing the selection does not rewrite it.

## Existing samples and quality limits

Preview playback uses provider audio that already exists. No text-to-speech or voice-design
request creates a sample. The authenticated private preview route binds the exact influencer,
character, portrait and catalog; provider URLs and credentials are not returned as playback
authority. The server accepts only the official public-preview bucket, rejects redirects and
private DNS addresses, bounds the download to 4 MB and the decoded audio to 120 seconds, and
fully decodes the sample before caching it. The cache is bound to the tenant, catalog, chosen
voice and exact preview URL hash; repeated playback reuses those validated bytes.

Language/accent/style labels describe reported metadata. A verified language/model entry does
not establish that new narration will sound natural, fit the character or pronounce a specific
script correctly. A general fallback sample retains an explicit unknown-language note. Final
generation access, provider balance, quota and actual billed cost are not established by
catalog access or sample playback.

The first application-generated narration still needs exact audio playback and human review
before presenter generation. Finished video QA and human approval remain separate. All paid
generation remains off pending the agreed real-media quality session; the user's $10 sample
budget is a ceiling for that separately controlled session, not activation by funding or voice
selection. See [speaking-video setup](SPEAKING_VIDEO.md) and
[generated-visual controls](GENERATED_VISUALS.md).

## Catalog and price maintenance

Migration `0035_voice_choices` adds immutable, tenant-scoped catalog versions, catalog entries
and selection events, plus exact catalog/character bindings on media profiles. Runtime users,
including customer administrators, can read permitted choices and invoke guarded selection;
they cannot publish catalog data, author provider prices or supply an arbitrary provider ID.
The database rechecks ownership, current revisions, language, catalog freshness and the exact
reviewed profile at selection and when preparing new media.

A maintenance identity captures and reviews provider metadata, binds an explicit generation
USD rate card to each enabled voice, and publishes it with `app.voices.admin`. Catalog
observations and expiry are UTC; expiry is at most seven days after observation. Current
generation rate cards must have been checked within 30 days. A newer catalog supersedes the
old one for new selection and requests. Catalog refresh does not edit existing media artifacts
or authorize generation. Ordinary option, selection and preview requests use persisted data;
they do not refresh the provider catalog automatically.

The adapter performs only bounded metadata GETs:

| Purpose | ElevenLabs endpoint | Bounds and policy |
| --- | --- | --- |
| Account catalog | `GET /v2/voices` | Up to ten cursor pages; page size 100; documented default-voice extras on page zero are bounded. |
| Shared-voice search | `GET /v1/shared-voices` | Up to ten numeric pages; page size 100; explicit language and optional search filters. |
| Exact metadata check | `GET /v1/voices/{voice_id}` | One bounded metadata response; never a generation or voice-add call. |

List requests exclude custom-rate and live-moderated voices. Returned names, labels, verified
language/model previews, notice periods and availability metadata are typed and bounded;
unavailable voices are excluded. Missing rate, access or notice data remains unknown. A numeric
provider reward `rate` is retained as reported metadata, not converted into a USD price or a
plan-independent credit multiplier. Maintenance must review the actual generation rate card
before enabling an entry. Incomplete catalog pages remain explicitly incomplete.

These contracts follow the official [shared-voice API](https://elevenlabs.io/docs/api-reference/voices/voice-library/get-shared),
[account voice API](https://elevenlabs.io/docs/api-reference/voices/search) and
[exact voice API](https://elevenlabs.io/docs/api-reference/voices/get). The provider explains that
[custom-rate multipliers depend on the account plan](https://elevenlabs.io/docs/help-center/product/voices/voice-library/what-are-custom-rates-and-credit-multipliers).

## Application routes

| Route | Behavior |
| --- | --- |
| `GET /v1/influencers/{id}/voice-options` | Read the current persisted shortlist and exact saved selection. |
| `GET /v1/influencers/{id}/voice-options/{voice_key}/preview` | Read an existing private sample, pinned by catalog, character and optional portrait-version query parameters. |
| `POST /v1/influencers/{id}/voice-selection` | Save an allowed option for the current catalog, character and portrait; no synthesis. |

Browser selection uses an opaque application option key. Authentication, tenant boundaries
and stale-revision checks apply to all three routes. Provider IDs, preview storage URLs and
prices are maintenance-owned internal data; credential headers are never forwarded to public
sample storage.

## Recorded checks and remaining acceptance

On 2026-10-01 an authorized hosting-server metadata check captured 30 Spanish entries, 30
English entries and three Sara Martin search results. All 63 entries normalized successfully,
representing 62 unique voice IDs. This was a read-only provider check with no paid speech or
other media generation. A small authentic test fixture keeps three public metadata records
and removes owner IDs, social handles and popularity counters; synthetic HTTP fixtures remain
labeled as synthetic. These checks establish parsing and observed listings, not synthesis
quality, account funds or generation readiness.

Sofía's earlier Sara Martin choice remains a historical character record in
[her voice-selection notes](../characters/sofia/voice_selection.md). Its exact account lookup
returned `voice_not_found`; a similarly named listing is not silently substituted. A fresh
explicit in-application choice must bind the desired current option.

Provider-cost observations remain separate from recommendations. They report persisted known
charges and unknown or missing cost evidence; spending reservations are not actual bills, and
missing provider charges are not reported as zero. Neither that projection nor a configured
provider flag establishes a current wallet balance. Real, budgeted narration/presenter/cutaway
samples and their human quality review are still required before paid activation.

The hosted browser acceptance saved **Carolina - Natural, Neutral and Clear** for Sofía and
continued to topics, then confirmed the saved choice on return. Existing sample playback decoded
without error. The restricted runtime verified current lineage and the immutable zero-cost
selection event. The catalogue expires on 2026-10-08 at 12:57:39 UTC and requires a genuine
metadata refresh; changing the deployment date cannot extend it. See the
[implementation report](VOICE_AND_ECONOMICS_IMPLEMENTATION_REPORT.md) for final test/deployment evidence.
