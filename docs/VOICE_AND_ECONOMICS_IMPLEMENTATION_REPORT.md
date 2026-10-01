# In-platform voice recommendations and unit economics

Implemented and deployed 2026-10-01 at application commit `b4fa499`. This report separates local verification from hosted deployment and
paid media quality. No voice, image, presenter or cutaway was generated for this change.

## Customer outcome

An influencer receives up to three maintenance-reviewed speaking voices based on its persisted
language, target region and speaking style. Primary language/region labels rank ahead of
multilingual-only support. Users hear existing samples inside Media OS, accept the recommended
default or choose another option, then use **Save voice & continue**. The saved selection is
confirmed before navigation. An already-current selection continues without another write;
missing prerequisites offer an explicit **Explore topics only** path.

Provider IDs, API keys, source preview URLs and pricing inputs are not customer tasks. A
catalogue recommendation is metadata matching, not proof of natural pronunciation or finished
video quality. Exact narration, animation and final-video review remain required.

## Persistence and enforcement

Migration `0035_voice_choices`, following `0034`, adds three immutable tenant-owned tables:
`voice_catalog_versions`, `voice_catalog_entries`, and `voice_selection_events`. Media profiles
gain exact catalogue-entry and character-version lineage. FORCE RLS, composite ownership
constraints and a guarded `select_curated_voice` transition enforce the selection boundary.

Customers, including customer administrators, cannot import catalogue data, set arbitrary
provider IDs or author prices. Maintenance binds each enabled voice to a typed reviewed profile.
Selection and new-media preparation require current catalogue, character and portrait revisions,
unexpired metadata and fresh price evidence. Identical concurrent selections reuse a profile.
Existing media retains its historical pinned profile; a new choice does not rewrite it.

`voice.recommend` is a deterministic zero-cost skill (`voice-metadata-shortlist-v1`) with typed
input/output and recorded immutable selections. No large model prompt is needed to rank voice
metadata. Existing workflow, factual evidence, human approval and paid spending guards remain.

Preview playback authenticates tenant scope and exact revisions. Only the official existing
preview bucket is allowed; redirects, credential forwarding and private DNS destinations are
rejected. Samples have bounded bytes/duration and are fully decoded before a hash-checked private
cache is committed. Concurrent cold requests are serialized. Corrupt cache data is refetched.

## Economics

The authenticated administrator calculator itemizes published references, configured assumptions,
unknown rates, retries, payment fees and allocated operating costs. It preserves the confirmed
$49 additional-influencer plan and ten-video/ten-carousel allowance. The default scenario cannot
declare profit because account-specific cutaway charges and operating allocations are unknown.

With the explicit illustrative assumptions in [Unit economics](UNIT_ECONOMICS.md), ten 30-second
presenter videos and ten current carousels model a 56.39% contribution margin. One fresh cutaway
on every video lowers it to 33.82%; two lower it to 11.25%. Ten 20-second videos with one cutaway
on two selected videos model 61.30%. These are scenario outputs, not measured invoices or a plan
change. Premium treatment, shorter scripts and model changes require visible quality decisions.

Tenant-scoped operational observations report known costs separately from unknown/unaccounted
paid attempts and reservations. Missing charge evidence never becomes zero actual cost.
Optimization already implemented includes free catalogue auditions, sample caching, deterministic
matching, exact idempotent operations and persisted checkpoint reuse. Broader cross-parent output
reuse and provider prompt-cache discounts remain proposals; this change enables neither.

## Local evidence

- Authorized read-only provider inspection returned 63 Spanish/English/Sara search records,
  representing 62 unique voices. All normalized into typed metadata without paid generation.
- A private local-development catalogue was imported after applying migration `0035`.
- Authenticated local recommendations for Sofía returned Carolina, Carolina Ruiz and Raquel,
  with peninsular Spanish metadata. This is an observed shortlist, not an audition verdict.
- Actual existing sample playback returned a validated 108,251-byte MP3; a second authenticated
  request returned matching cached bytes. No text-to-speech request was issued.
- The local recommended selection was saved and re-read through authenticated APIs; its
  immutable selection event records deterministic execution and zero cost.
- Final focused pure backend checks passed: 130 tests, including native-language/region ranking,
  authentic redacted metadata, strict schemas, parsing/pagination/retry and economics scenarios.
- Earlier focused PostgreSQL/service checks passed: 163 tests covering cross-tenant denial,
  stale pins, immutable ownership, concurrent selection, customer pricing protection, API contracts
  and the existing creator setup. Review found and fixed multilingual eligibility, monetary
  precision and snapshot/month-rollover accounting issues. After fixture corrections, all 27
  voice/telemetry integration checks passed on a fresh migration; 228 other protected media,
  workflow and text checks passed during that review run. The final full suite on frozen source
  passed: **2,881 passed, three skipped, two deprecation warnings**, exit zero, in 27 minutes
  50 seconds. Its fixture migrated an empty standalone test database through `0035`.
- Console: 687 tests passed; TypeScript and the production build passed.
- Backend: Ruff passed, formatting passed, and mypy passed across 165 application files.

## Hosted acceptance

Both pinned Docker images built successfully on the authorized Ubuntu server. Activation
required the successful full-suite receipt and exact archive/image hashes, verified a quiesced
database/assets backup, then migrated the isolated Media OS database from `0033` through `0035`.
Authenticated readiness and application contracts passed. Only API and console were replaced;
protected Growie services, Media OS PostgreSQL and ingress kept their container identities,
images and start times. Runtime configuration remained unchanged. Paid/provider/social flags
remain off and runtime provider credentials remain absent.

The production Growie workspace received 62 reviewed public voice metadata records. Publishing
the same catalogue twice returned the same version. Its original observation/price dates were
preserved, with metadata expiry **2026-10-08 12:57:39 UTC**; deployment did not reset freshness.

Authenticated hosted checks returned the expected three Sofía choices and a validated
108,251-byte MP3. Cache replay matched its SHA-256. Unauthenticated and cross-tenant requests
were denied. Both economics endpoints returned their typed contracts.

The actual signed-in browser journey then played the recommended preview (6.766 seconds,
decoded with no player error), saved Carolina using **Save voice & continue**, and reached
topics. Returning to speaking voice showed the authoritative saved selection. A restricted
runtime read confirmed exact current catalogue/character/portrait revisions and an immutable
`voice.recommend` selection record with provider `deterministic` and cost USD 0. No paid speech
or video request occurred. Screenshots and verification receipts are private local/server
artifacts, not public repository attachments.

## Remaining work and limits

Hosted CI was not run for this commit; local checks and the actual hosted Docker build/activation
are separate evidence. No new public Git push occurred. This is not an all-milestones or full
production/beta readiness declaration.

Invited users and newly created influencers within the configured workspace share its reviewed
catalogue. Separately provisioned tenants need their own maintenance import; there is no global
fallback or public signup. This recorded collection covers English/Spanish primary voices,
with exact-model multilingual fallbacks where verified. Catalogue refresh is manual. A current
owned portrait is required to save a video-bound voice profile; new character generation and a
complete reference-angle library remain unavailable. The older general setup badge does not
reflect catalogue freshness; the authoritative chooser and new-media database guards do.

The economics calculator is an authenticated tenant-ADMIN API, not a new customer pricing UI
or monthly aggregate spending policy. The illustration with one generated hero image per
carousel remains a hypothetical cost scenario, not an implemented generated-carousel redesign.

The first separately authorized real-media sample still has a $10 total ceiling. Catalogue access
and account funding establish neither actual billed cost nor voice/video quality. Maintenance
refresh of expiring catalogue/rate evidence, cache cleanup policy, measured rejection/retry costs,
support/storage allocation and account-specific invoice reconciliation remain operational needs.
