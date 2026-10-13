# Owned character appearance

Character setup now has a concrete first portrait boundary. A creator can import an
original or authorized PNG, JPEG or WebP, or explicitly request one fictional adult
portrait from Gemini when the platform has activated that capability. The current
implementation is one portrait, not a generated and reviewed multi-angle library.
Country and language describe targeting. They do not infer ethnicity or appearance.
An explicit saved presentation and optional direction are part of the pinned profile.

## Candidate, review and reference

`POST /v1/studio/influencers/{id}/character-runs` requires an operator, the exact current
character and visual revisions, and a tenant-scoped idempotency key. `UPLOAD` accepts
base64 raster bytes. `GENERATE` accepts the current opaque `offer_id` and no image
bytes. The server derives the private provider reservation; customer input cannot
set or read that amount. Caller paths and remote image URLs are never accepted.

Imports are fully decoded and normalized into a private PNG after ownership checks.
The source must fit 5 MB and have dimensions between 512 and 4096 pixels; animations,
unsupported formats and invalid images are rejected. Normalized bytes fit 10 MB and
are addressed by SHA-256 below `MEDIA_STORAGE_PATH/characters/<tenant>/<influencer>`.
Atomic create preserves existing bytes, and reads reject symlinks, junctions and a
changed checksum. Image metadata is removed. The first candidate is available only
through an authenticated owned portrait endpoint.

The production ingress, authenticated console proxy and API permit at most 7 MiB for
POSTs to the exact UUID-shaped character-create route. This accommodates base64 for a
5 MB import. Other request paths and methods retain their existing 256 KB limit.
Ingress accepts both the same-origin console prefix and the operator-only direct API
prefix; this size exception does not change authentication or direct API access policy.

A candidate reaches `AWAITING_APPROVAL`; this does not configure a usable reference.
`POST /v1/studio/character-runs/{id}/review` requires an approver and the exact manifest
hash. Approval records checks for an original or authorized identity, the intended
identity/presentation, clearly adult appearance and no text or logos. The service
rechecks the private bytes. The guarded database function checks current ownership,
both configuration revisions and newer candidates. Only then does it append a new
immutable `visual_config_versions` revision. Rejection preserves the previous reference.

The narrowly scoped `private-characters/<tenant>/<influencer>/<sha>.png` marker must
repeat the visual row's ownership and hash. Renderer, portrait preview and speaking
video resolve those exact bytes; no global reference is copied onto another influencer.
A new visual revision makes the old voice binding and dependent media non-current.
Content, visual, script, media and social publishing approvals remain separate.
No angle coverage is claimed by this first portrait checkpoint.

## Paid generation and recovery

`CHARACTER_GENERATION_LIVE_ENABLED=false` remains the default. Funding Gemini or
installing an API key does not activate generation. Execution needs a current
platform-maintained character generation price policy, an enabled unexpired media
spending policy and explicit consent to the current customer offer. Enrolled customer administrators
cannot define platform prices; sandbox billing cannot authorize paid provider work.

The standalone deployment permits an explicit `CHARACTER_GENERATION_LIVE_ENABLED`
boolean in its deployment file and only `GEMINI_API_KEY` as an optional image-provider
credential in its separate private runtime file. Preflight rejects malformed keys,
an enabled flag without that credential, and other provider or administrative
credentials in that runtime file. The console never receives the key. Other paid
media and social flags remain disabled. API startup, setup reads and appearance
refresh do not submit or execute a generation.

Key preflight accepts bounded legacy and authorization-key forms; it does not prove
account access, balance or quota. Google documents the authorization-key transition
in its [key guide](https://ai.google.dev/gemini-api/docs/api-key). The production
adapter's GET-only model/capacity check remains separate from a paid image request.

Appearance presents **Generate portrait** before optional direction and identity
controls. It stays visible with a specific disabled reason when workspace activation,
the image connection, price/budget policy or operator permission is missing. Import
remains independent of generation readiness. The button displays the customer offer,
never a provider reservation; only the user's explicit generation action starts an attempt.

The schema-2 product view contains only owned candidates, image dimensions/hashes,
status and approval pins. Provider identifiers, rates, reservation amounts, usage
receipts and actual costs remain internal. The original full manifest hash still
pins approval even though the displayed manifest omits its operational fields.
Migration `0038` derives reservations atomically from the exact offer, prevents
equal-priced policy replacements from changing consent, and preserves the original
reservation on idempotent replay. Execution still rejects stale provider policies.

Portrait retail pricing is not configured for customers yet. A maintenance-enrolled
platform-owner workspace has an explicitly included offer; other customers cannot
generate a paid portrait by supplying a budget or calling the internal SQL function.
No extra fee, portrait credit or paid allowance is invented. Import remains usable.
The included offer does not waive provider limits, QA, identity review or approvals.

The initial portrait uses the existing pinned `gemini-3.1-flash-image`, one image,
9:16/1K request and typed raster/usage response. It has a separate no-reference input
schema; existing reference-conditioned story cutaways retain their required identity
image. The model metadata GET occurs before any paid reservation. See the official
[image-generation guide](https://ai.google.dev/gemini-api/docs/image-generation) and
[generateContent contract](https://ai.google.dev/api/generate-content).

`POST /v1/studio/character-runs/{id}/execute` commits a single immutable attempt and its
reservation before the paid call. The reviewed conservative ceiling is at least USD
4.20, matching the existing bounded model-capacity assumption. This is a retained
upper-bound reservation, not a price promise or an observed bill. Character, speech,
presenter and generated-cutaway attempts share the same tenant lock and UTC-day ceiling.

`POST /v1/studio/character-runs/{id}/resume-free` can recover an already submitted
attempt's local receipt; it cannot start an unsubmitted generation. Paid requests are
never automatically replayed. A missing receipt after interruption or an ambiguous
submission enters `UNKNOWN_OUTCOME`, retains its reservation and blocks replacement
paid work for that influencer until reconciliation. A successful paid response after
an identity change still saves its pinned result and usage, but reaches
`BLOCKED / STALE_IDENTITY` and cannot configure the revised influencer.

## Persistence and operations

Migration `0037` adds `character_generation_policies`, `character_runs`, `character_jobs`,
`character_approvals` and `character_events`. All tenant records have forced RLS and
runtime SELECT-only table grants. Guarded functions own mutations, currentness and
approval; immutable receipts and a monotonic candidate sequence preserve lineage.

Character setup is a distinct operational subject before any story exists. Its job
ledger records the skill identifier/version, schema and prompt versions, provider/model,
attempt, typed input hash, start/end, latency, status, failure, usage, reservation and
actual cost. It does not fabricate a source snapshot or content WorkflowRun to satisfy
the existing story ledger's required ownership. Deterministic upload costs are zero.
Paid actual charges remain unknown unless authoritative charge evidence exists.
The unit-economics observations endpoint includes these reservations and unknown costs;
it cannot report the known subtotal as a complete bill.

Back up the private files and database together. A host-local synchronous worker and
manual reconciliation are operating limitations, not a multi-host durable asset service.
Recorded HTTP/synthetic image tests verify contracts; they do not demonstrate a real
paid portrait, consistent character angles, finished video quality or publication.

## Preview and failed-output behavior

Appearance setup reports the persisted outcome rather than assuming an execute request
produced an image. `UNKNOWN_OUTCOME / INVALID_OUTPUT` means no validated portrait is
available for review; it cannot show success, enable approval or start a replacement
paid call. The original attempt and reserved allowance remain preserved for reconciliation.

For a saved candidate or approved appearance, the console reads the existing private
PNG through the authenticated tenant proxy, verifies its size and content hash, and
waits for browser image decoding and the exact saved dimensions. Only the current
decoded candidate can enable the human review controls. Preview retrieval and decoding
have a bounded deadline with a visible error. **Retry saved portrait preview** repeats
only that read; it never executes generation or approval. Obsolete callbacks from a
different run, identity revision, workspace or permission scope cannot enable review.

On 12 October 2026 a read-only production investigation found Ananya's latest attempt
in `UNKNOWN_OUTCOME / INVALID_OUTPUT`, with no manifest, result or usage receipt. This
was a failed validation outcome, not an image hidden by the UI. The historical response
was not retained, so its exact rejection stage cannot be reconstructed. Fixing the
screen or a provider contract cannot manufacture a missing artifact or justify replaying
that uncertain paid attempt.

Gemini's bounded opaque response metadata is validated separately from internal routing
identifiers. Its response ID may contain encoded-ID characters, and its pinned model
version may include a version suffix; neither value becomes a URL, path, identity or
permission. The [official response contract](https://ai.google.dev/api/generate-content)
defines these as metadata strings. Routing identifiers, the requested model, typed
usage accounting, moderation, completion, image count, raster decoding and byte limits
retain their existing checks. New failures include a fixed rejection-stage category in
the secret-safe structured log. Historical failed requests do not gain a stage retroactively.

## Reconciled replacement and portrait review

An administrator can record one immutable acknowledgement of a portrait attempt whose
result remains uncertain, then bind one exact, separately reserved replacement. This is
an administrative maintenance operation requiring explicit authorization; it is not a
customer retry button. Reconciliation does not rewrite the original `UNKNOWN_OUTCOME`,
invent an actual charge, remove the original reservation or turn missing bytes into a
reviewable image. The replacement has its own run, idempotency key, attempt and result.

The authorized combined test limit continues to include both the original reservation
and its replacement when they fall on different UTC days. The normal tenant UTC-day
spending limit applies independently. A receipt acknowledgement alone starts no paid
work and cannot authorize an unrelated run or another replacement. Generation remains
an explicit separately guarded action; approval remains a separate human decision.

The customer contract exposes only nullable `reconciliation_id` and `replacement_run_id`
for this linkage, without internal costs, provider receipts or maintenance comments.
The console validates that a linked replacement is in the owned history, uses the same
character and visual pins, is a generated portrait, and cannot form a duplicate or cyclic
replacement chain. The original uncertain row remains preserved. Reconciliation without
a bound replacement still blocks portrait creation in the screen.

A saved replacement takes the normal portrait path: its exact private PNG is fetched,
size and SHA-256 are checked, and browser decoding must match its saved dimensions. Only
then can an authorized approver complete the four human identity checks and choose
**Use this appearance & continue**. Neither loading the appearance screen nor fetching
or retrying a saved preview executes a generation or approves the character. An uncertain
replacement stays blocked on its own; the screen cannot replay its original attempt.
