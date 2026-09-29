# Destination media policies

The `platform.validate` skill inspects actual media bytes against a versioned
destination profile. It returns `PASS`, `REVISION_REQUIRED`, or `BLOCKED` with
specific findings and decoded file hashes. A pass is a technical assessment:
`publication_authorized` is always false. Existing content QA, visual/video QA,
tenant permissions, exact human publication approval, account access and
server-side feature flags remain separate mandatory gates.

## Profile catalog

Reviewed 2026-09-29; policy version `2026-09-29.1`. New assessments and dispatches
fail closed from 2026-12-28 until the source references are reviewed and the
version is updated. Do not extend that date without reviewing the sources.

| Profile | Media OS editorial canvas | Current delivery capability |
| --- | --- | --- |
| Instagram feed image/carousel | 1080 × 1350 | Existing controlled JPEG publisher; live Meta acceptance pending |
| Instagram Reels | 1080 × 1920 | Video inspection only; no Reels publisher |
| TikTok video | 1080 × 1920 | Video inspection only; no connector |
| YouTube Shorts | 1080 × 1920 | Video inspection only; no connector |
| LinkedIn image | 1080 × 1080 | One still-image inspection only; no connector/document carousel |
| X images | 1200 × 675 | Still-image inspection only; no connector |

These pixel dimensions are application design choices, not a claim that each
platform mandates one resolution. Video safe insets are 72/180/180/360 pixels
(left/top/right/bottom); still-image insets are 48/48/48/46 pixels, retaining the
versioned carousel template's reviewed disclosure region ending at y=1304. These are conservative
editorial preview guides, not universal platform UI boundaries. Device interfaces,
feed crops, account features and placement changes require destination review.
Nothing in the validator predicts virality, engagement or distribution.

## Source evidence and limits

Each typed profile includes source URL, checked date, readability status and
the specific rule supported. Hard API constraints remain separate from editorial
recommendations and the current application's narrower supported formats.

- **Instagram image/carousel:** retain the existing application contract of RGB
  JPEG, 8,000,000 bytes, 1–10 images, equal dimensions, 4:5–1.91:1 and at most
  2,200 caption characters. The existing reviewed delivery path is exactly
  1080 × 1350. One image uses the existing single-image path. These values are
  explicitly labeled `EXISTING_APPLICATION_CONTRACT`, not newly verified API
  facts: the [Meta media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media/)
  returned HTTP 429 during this review. Reverify the current pinned API and
  complete live acceptance before enabling production posting.
- **Instagram Reels:** the [Meta-owned Instagram Postman collection](https://www.postman.com/meta/workspace/instagram/documentation/23987686-9386f468-7714-490f-9bfc-9442db5c8f00)
  documents MOV/MP4, AAC 48 kHz, H.264/HEVC, 23–60 fps, 3–900 seconds, maximum
  1 GB and recommends 9:16. The indexed primary collection was readable; direct
  Instagram Login reference verification remains pending. The local inspector
  only accepts the existing final H.264/AAC MP4 composition contract. It does
  not certify every platform bitrate/audio/rendition requirement.
- **TikTok:** the [media transfer guide](https://developers.tiktok.com/docs/en/content-posting-api-media-transfer-guide)
  documents MP4/MOV/WebM, 23–60 fps, each dimension 360–4096 pixels and a 4 GB
  cap. The [content sharing guidelines](https://developers.tiktok.com/docs/en/content-sharing-guidelines)
  require current creator information, including the account's maximum video
  duration, and user control of posting settings. The profile deliberately does
  not guess a global posting-duration entitlement. A future integration must
  satisfy app review, creator-consent, privacy and watermark requirements.
- **YouTube Shorts:** [YouTube's current Shorts help](https://support.google.com/youtube/answer/15424877?hl=en)
  defines qualifying uploads as square or vertical and at most three minutes.
  MP4 is this application's inspected output, not a complete YouTube format
  list. Rights, synthetic-content disclosure, channel eligibility and quotas
  require a future connector's checks.
- **LinkedIn:** the [Images API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/images-api?view=li-lms-2026-02)
  accepts JPEG/GIF/PNG with fewer than 36,152,320 pixels. This profile inspects
  still images; the wider API's animated-GIF support is not implemented here.
- **X:** [official media best practices](https://docs.x.com/x-api/media/quickstart/best-practices)
  document up to four photos, JPEG/PNG/GIF/WebP and a 5 MB still-image limit.
  The same page's portrait video recommendation conflicts with its advanced
  dimension limit, so this release makes no X video compatibility claim.
  Weighted text counting and authenticated account entitlements are deferred.

## Validator responsibilities and outcome

The designer selects the target profile before composition and produces an
artifact variant appropriate for that destination. The validator independently
checks file integrity, decoded MIME/dimensions, size, item count, equal carousel
dimensions, image animation/orientation, caption limits, policy freshness and
the observed video duration/frame rate. The existing ffprobe final-media
inspector verifies the actual MP4, codecs, pixel format, narration/caption hashes
and final media contract; missing or invalid files cannot pass on manifest
claims alone.

Image decoding is bounded to ten files, 20 MB per file and fewer than 36,152,320
pixels before full pixel loading. Destination limits may be smaller. Images
with animation, unexpected EXIF rotation or non-RGB JPEG mode fail closed.
The renderer's persisted text bounds can generate a safe-region revision request;
the inspector does not claim optical text recognition or arbitrary-image visual
understanding. Existing content/evidence and disclosure QA remain authoritative.

The validator's KPI is zero dispatched items with a failed current preflight.
Useful operational measures are pass/revision/block counts, policy-review age,
and time to resolve findings. These are observed counts, not invented performance
scores. A CEO/editor role may request a revision or escalate a blocker; it cannot
change the validator result or grant itself publishing authority.

## API and tenant boundary

- Authenticated `GET /v1/platforms/profiles` returns the typed catalog, current
  policy hashes and honest delivery capabilities.
- Authenticated `POST /v1/platforms/validate` accepts `profile_id`, optionally
  `expected_policy_hash`, and exactly one `render_run_id`, `media_run_id` or
  `social_publish_run_id`. There is no filesystem path, arbitrary URL, supplied
  tenant ID or trusted caller-provided dimension/codec field.
- The service reads the artifact under the authenticated tenant's existing RLS
  transaction. Another tenant's ID returns not found before file access.
- Render checks for Instagram preview the same deterministic JPEG conversion
  used by the plan builder; these are unsaved previews. The actual social-plan
  check reads and verifies the separately saved exact JPEGs.
- A preview against a deferred connector may pass technical media checks but
  never authorizes posting. A dispatch request against that connector is blocked.
- Preview checks are read-only. Orchestrated callers can persist the typed output
  within their existing SkillRun boundary; a read-only check does not invent a
  workflow or approval record.

## Existing Instagram integration

JPEG-plan creation and authorization now apply the validator. Each persisted
dispatch attempt validates all saved images and the current policy before any
provider request, including retries and later carousel stages. The final publish
rechecks under the existing database dispatch guard. Failures become
nonretryable `POLICY_BLOCKED` attempt results without making a provider call.

Current rule hashes participate in the existing persisted attempt input hashes.
Policies are versioned code artifacts; changing a policy cannot silently reuse
a failed attempt fingerprint. Existing completed receipts can still be recovered
without replaying a provider mutation. Old artifacts and approvals remain
immutable and inspectable; all new execution must pass the current policy.
No database migrations or changes to protected plan JSON are required.

## Verification

Offline tests cover corrupted/truncated/spoofed bytes, actual file size,
animation, orientation, RGB conversion requirements, MIME, carousel consistency,
caption limits, editorial revisions, unknown destinations, stale rules,
stale frontend hashes, deferred dispatch, video inspection and API contracts.
PostgreSQL tests additionally cover cross-tenant artifact checks, read-only
preview semantics and rules expiring after exact publication authorization.
Normal tests do not call social platforms or publish content.
