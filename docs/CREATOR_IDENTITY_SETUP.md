# Creator targeting and identity setup

Influencer creation and story evidence are separate stages. Creation saves the editorial
identity, category, language, audience, mission, target country and optional appearance
direction. It does not submit a source, generate a photorealistic face or purchase media.

## Persisted targeting

Migration `0031` extends the existing guarded `studio_create_influencer` operation. Optional
`target_country` uses the finite ISO 3166-1 alpha-2 vocabulary. Optional `character_direction`
is trimmed plain text of 1–500 characters. Country never implies ethnicity or appearance;
an appearance direction exists only when the creator explicitly supplies one.

Both fields belong to the immutable `studio_creations` receipt and its canonical input hash.
The appearance direction is also stored in the versioned character visual policy. A retry
with a different country or direction conflicts rather than modifying an existing creator.
Omitted or API-null optional fields are excluded before persistence, preserving existing
creation receipts and idempotent retries. Direct database creation rejects JSON-null options.

Migration `0036` adds optional, explicit `character_presentation` (`MASCULINE`,
`FEMININE`, `NEUTRAL`) to the creation receipt and immutable character configuration.
This is a fictional character design choice. It is never inferred from a name, country,
language, appearance or persona. India targeting uses editable name examples such as Arjun,
Ananya and Kiran, each with its separately declared suggested presentation. The user may
change either; those names do not classify a real person or imply ethnicity. An explicit
presentation request keeps the suggested profile and speaking-voice constraints consistent.
Omitted legacy fields retain the previous canonical creation input hash.

`POST /v1/studio/influencers/{id}/identity` corrects the current saved name, presentation
and optional appearance direction using exact `configuration_version_id` and
`visual_config_version_id` preconditions. It requires an owned influencer and operator role.
The database locks the influencer, rejects stale or conflicting edits, and appends new
character, influencer and visual revisions plus an immutable tenant-scoped
`studio_identity_revisions` receipt. Identical retries against the same still-current edit
reuse that receipt. The original creation receipt, missions, old stories and approvals keep
their exact historical revisions. Runtime users cannot write the revision receipts directly.

A presentation or appearance-direction change clears the new revision's portrait binding;
the previous face is not silently reused as a different character. A name-only correction
preserves the owned reference in the new visual revision. Every actual edit requires a new
voice binding because its character and visual revision changed. No-op edits create no
artifact or cost. New character policies require the current human-reviewed owned reference
and consistent identity rather than permanently requiring an abstract placeholder.

The initial editorial profile uses the saved country. Automatic research-default selection
requires the same country as that receipt, in addition to the existing exact category,
owned policy, audience, enabled-source and current-version checks. Selecting India cannot
adopt the reviewed Spain business default. Choosing a country does not grant source coverage.
Explicit later editorial profiles remain versioned under the existing profile contract.
Setup status reports a single current editorial research country separately from the initial
creator target and explains when an intentional profile revision makes them differ.

Creation templates currently support English and Spanish, with India-specific editable name
suggestions. Other country choices remain valid targeting choices; they do not imply automatic
research support or localized names for every country.

## Read-only setup status

`GET /v1/studio/influencers/{id}/setup` is authenticated and tenant-scoped. Its typed result
includes the exact character-configuration revision, country, language, saved persona and
visual policy, optional appearance direction, latest visual-reference hash, current saved
voice binding and source-research prerequisites. It creates no workflow, job, cost or approval.

The response excludes asset paths, raw reference metadata, signed provider URLs, price cards
and credentials. A configured reference must still pass the existing private-file checksum
and image validation. Missing or changed bytes produce `REFERENCE_REQUIRED`. `REFERENCE_READY`
means a usable saved reference exists; it is not final visual or media approval.

Voice configuration reports the latest saved MediaProfile. `CONFIGURED` additionally requires
that its pinned visual revision is the latest usable reference. A newer visual revision makes
that voice binding non-current. This setup status does not authorize generation: current
provider rates, spending policy, account access, exact content/script approvals and runtime
feature flags are checked separately by the media execution guards.

Angle coverage reports only explicitly declared recognized metadata tags. An existing contact
sheet or first approved portrait does not establish a complete validated multi-angle library.
The guarded [character reference](CHARACTER_REFERENCES.md) workflow supports authorized portrait
import and paid generation of an original fictional portrait. Generation remains unavailable
unless the runtime feature flag, provider configuration, current reviewed price policy and
tenant spending policy permit it; each paid request also needs an explicit maximum cost.
Human review binds the immutable owned image to an exact new visual revision. This does not
approve later content or final media, and a self-service multi-angle library remains deferred.

The [voice selection](VOICE_SELECTION.md) workflow lets users choose from the tenant-owned
curated catalogue without visiting provider websites. Recommendations require current
catalogue metadata and honor the saved character presentation before ranking language, accent
or style. Saving a selection still requires the exact usable reference revision. Setup
dependency flags reflect these runtime capabilities; an available endpoint or saved selection
does not establish that paid generation has run successfully.

## Validation

The country/direction and setup tests cover schema boundaries, unchanged legacy retry hashes,
country-specific default selection, immutable receipt data, direct SQL validation, tenant
denial, read-only responses, private-data exclusion and reference/voice revision changes.
No test executes a provider call or production publication.

## Returning to post insights

`GET /v1/studio/post-insights` returns at most 50 recent confirmed `PUBLISHED` posts for the
authenticated tenant. It reads the latest exact linked `social_insight_snapshots` record and
checks its content hash, original-response hash, post ID, pinned API version and capture time.
The response includes the public account username, source story title, influencer and observed
capture time. It excludes provider responses, private URLs, tokens, publish plans and jobs.

Only known observed Instagram counters are displayed. Zero is retained as zero; missing values
or missing metric definitions remain unknown. Unrecognized metrics never become a viral index
or an invented reach prediction. A confirmed post with no saved observation is explicitly
`NOT_OBSERVED`. Opening the view makes no network request to Instagram and creates no operational
record. Fetching fresh observations uses the existing separately guarded connector action and
requires the configured platform connection and permissions. No sample posts or charts are
inserted into a customer's dashboard.

## Outcome checks at every handoff

The journey carries exact influencer/configuration, reference, voice, editorial profile,
source, topic and content revisions forward. A screen being complete does not prove that
its downstream media is usable. Character guidance is a text brief until actual immutable
reference assets are available; a saved voice is not an approved audition or final video.
An eligible topic must become a persisted, evidence-backed draft before it is called ready.
Content QA, human content approval, script approval, final-media QA/approval and publishing
authorization remain separate checks for their exact artifacts.

Changing an upstream artifact invalidates dependent work. Missing capabilities are reported
before a paid or publishing action, preserving the saved influencer and allowing safe resume.
Unknown observations stay unknown. Runtime mock mode stays explicit and cannot be presented
as demonstrated live generation. The result must be reviewed at the exact requested platform
dimensions and against the saved character/voice; neither a style brief nor connected screens
establishes identity consistency, virality or a revision-free finished video.
