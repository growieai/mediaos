# Generated story cutaways

Migration `0034` adds an optional generated cutaway child to an existing, reviewed speaking-video request. It uses Gemini for illustrative keyframes and Higgsfield Kling for silent animation. The approved narration, factual source lineage, deterministic fact cards, captions and AI disclosure remain part of the existing speaking-video compositor. This document describes the implemented contracts and operating prerequisites; it is not a paid-provider quality demonstration or production-readiness claim.

## Scope and review flow

A current speaking-video request must already pin an approved video plan, its exact script, character configuration, media profile and owned portrait. A generated child selects one or two distinct `PRESENTER` or `FACT_CARD` blocks from that script. Each selection requests a five-second illustration and supplies a trimmed direction of 1–400 characters. Directions describe fictional visual treatment; they do not add factual claims, rewrite narration or replace source evidence. The backend constructs the provider prompt from that direction and the pinned script, shot and character configuration, including persona, voice and visual policy.

1. An administrator creates a current generated-visual profile with reviewed model prices and the exact visual configuration revision. An operator creates the child before any final composition attempt.
2. Explicit execution reserves and generates each keyframe with `gemini-3.1-flash-image`: one image, a `9:16` request, `1K` image size and `maxOutputTokens=4096`. Accepted saved images are fully decoded, single-frame PNG, JPEG or WEBP. All selected images form one immutable `IMAGE_REVIEW` bundle.
3. An `APPROVER` reviews the exact image-manifest hash and confirms identity, illustrative/non-factual treatment, absence of text or logos, and story fit. Only this decision moves the child to `IMAGE_APPROVED`. Images can be previewed and reviewed before Higgsfield is configured or funded.
4. Explicit execution uploads the approved bytes through a validated signed upload, obtains an authenticated estimate and submits the pinned `kling-video/v3.0/pro/image-to-video` request. Its duration is five seconds, sound is off, `cfg_scale` is `0.5`, and `multi_shots` is false. Polling uses the exact saved provider request ID.
5. A completed clip is downloaded privately and technically validated. The child reaches `AWAITING_APPROVAL` only when all selected clips pass. A second `APPROVER` decision pins the exact video-manifest hash and repeats the image checks plus motion and continuity checks.
6. The existing compositor accepts only that current, approved child. It places the illustrative underlay in the selected narration block and preserves the existing speech, fact overlays, captions and disclosure. The complete speaking video still requires its own existing final human approval.

The image and video decisions are separate from content approval, video-plan approval and final speaking-video approval. A failed, blocked, rejected, uncertain or stale child cannot authorize parent composition or further parent generation. A changed direction or rejected bundle requires a new reviewed speaking-video request; this slice does not replace the immutable child in place. Automatic publication remains disabled by this flow.

## Disabled by default and provider prerequisites

`GENERATED_VISUAL_LIVE_ENABLED=false` is the default. The separate speaking-video gate, `MEDIA_LIVE_ENABLED`, also defaults to false. Funding an account or saving credentials does not enable either gate. `AI_MOCK_MODE` controls the existing text workflow and does not turn provider fixtures into publishable generated media.

Configure credentials only on the server or through its secret manager:

| Dependency | Purpose and requirement |
| --- | --- |
| `GEMINI_API_KEY` | Access to the stable image model. Before paid image reservation, the backend checks its authenticated model metadata and verifies the supported generation method and token capacities fit the conservative reservation bounds. That GET does not prove image quota, billing balance or image quality. |
| `HF_API_KEY` | The complete copied Higgsfield credential. The legacy `HF_API_KEY_ID` plus `HF_API_KEY_SECRET` pair is supported instead; conflicting, partial or malformed formats fail closed. Actual animation requires provider model access and sufficient funding. |
| `HIGGSFIELD_UPLOAD_HOSTS` | Comma-separated, verified exact DNS names for signed upload destinations. No wildcard suffix policy or arbitrary caller URL is accepted. |
| `HIGGSFIELD_PUBLIC_HOSTS` | Verified exact DNS names for the uploaded reference URLs returned by Higgsfield. These URLs remain in private persisted checkpoints. |
| `HIGGSFIELD_OUTPUT_HOSTS` | Verified exact DNS names for the completed video download destinations. |
| `ELEVENLABS_API_KEY`, `HEYGEN_API_KEY` | The existing speech and presenter dependencies for finishing the parent speaking video. HeyGen needs positive available API generation quota; an authenticated account response with zero quota does not establish readiness. |
| FFmpeg and FFprobe | Private clip validation, normalization and final speaking-video composition. |

The model API hosts are fixed to `generativelanguage.googleapis.com` and `api.higgsfield.ai`. Storage allowlists must come from verified provider configuration, not guessed CDN names. Upload and download requests require HTTPS, reject credentials in URLs and redirects, validate public resolved IP addresses, and pin the validated network address while retaining the TLS hostname. Signed upload headers are restricted, and provider API credentials are not forwarded to storage. The browser receives authenticated local previews, never provider storage URLs.

The presence of configuration is reported separately from successful provider execution. This slice contains no paid live proof of generated keyframe quality, character continuity, Kling animation quality or completed composite quality. Synthetic adapter and SQL receipts exercise contracts; they do not establish those outcomes.

### Account checks on 2026-10-01

Non-generative authenticated checks from the authorized Media OS host returned HTTP 200 for
the updated HeyGen key, Gemini model metadata, Higgsfield preset metadata and ElevenLabs
subscription metadata. HeyGen's separate quota response reported positive quota; ElevenLabs
reported a paid tier. These observations do not prove that a particular paid render will succeed
or fit a rate card. Higgsfield funding is owner-reported; its public documentation does not expose
a balance endpoint verified by this implementation.

An authenticated signed-upload contract returned the exact input upload host
`fnf-api-input-prod-20250414194641741400000002.s3.amazonaws.com` and public reference host
`d3snorpfx4xhv8.cloudfront.net`. No reference bytes were uploaded or generated. These are observed
input-storage hosts, not proof of the completed-video output hostname. Vet and configure the
actual output host separately; never broaden an allowlist to a wildcard.

The previously user-selected Sara Martin ID `ODO4sbmD3pTjhgRVVRP6` returned
`voice_not_found` from this funded account and was absent from its exact voice lookup. The
shared library lists Sara Martin variants under different IDs. No voice has been substituted or
added automatically; a fresh account-visible selection is pending. The workstation's ElevenLabs
requests were blocked by `ip_not_allowed`; the server subscription check succeeded without
weakening that restriction. Credentials were transmitted for these server checks in encrypted
stdin, used only in memory, and were not installed on the server by the checks.

## Shared reservations and actual cost evidence

An administrator-approved, enabled and unexpired media spending policy is required before paid work. Generated attempts and existing speech/presenter attempts share the same tenant lock, per-speaking-request ceiling and UTC-day ceiling. Failed attempts and explicit retries retain their original spending reservations. The generated profile's price review must be no older than 30 days before each paid reservation; saving an older image for review does not require a new paid reservation.

| Stage | Provider reservation |
| --- | --- |
| `IMAGE_GENERATE` | The profile's `image_usd_per_image` ceiling, at least **USD 4.20 per image attempt**. This field is a conservative upper bound, not an average image price or a reported charge. |
| `VIDEO_SUBMIT` | Five seconds multiplied by the reviewed `video_usd_per_second` ceiling. The authenticated Higgsfield estimate must fit that saved reservation before submission. |
| `IMAGE_UPLOAD`, `VIDEO_POLL`, `VIDEO_VALIDATE` | Zero generation reservation for these continuation stages. They do not create another content unit. |

The USD 4.20 minimum covers the implementation's conservative input, model-output and possible separate thought bounds: 131,072 input tokens, 65,536 output tokens and 65,536 thought tokens, using the reviewed reservation rates. `maxOutputTokens=4096` alone is not treated as proof that all billed output or thought usage is bounded by 4,096. Actual typical usage can be much smaller. Recheck provider rates and capacity limits and raise the configured ceiling when required; a reservation is not a fixed-price promise.

Provider `actual_cost` and matching cost events remain **NULL** when no authoritative charged amount is available. Missing usage counters also remain unknown. Bounded returned token counters, modality details and safe completion/block reasons are preserved separately; the system does not manufacture a zero charge or calculate an authoritative bill from a reservation. Deterministic local validation retains its existing zero-cost convention.

For enrolled customers, the first keyframe reserves the same `VIDEO` operation as speech for that parent request. Retrying it or later animating it does not consume another video unit. Sandbox billing accounts cannot make real provider calls. An owner exemption does not waive the provider spending policy, currentness, QA or human review. Definite execution failures use the existing parent failure and allowance-release guard; uncertain paid work in either ledger keeps the allowance held for maintenance reconciliation. Human rejection retains its separate existing review policy.

## Durable attempts, currentness and private media

Every stage commits an attempt, immutable typed input, input hash, skill telemetry and reservation before provider I/O. Higgsfield submission also pins the exact request body, its hash and a stable child/block idempotency key. The service does not automatically retry paid POSTs. Only an explicitly rejected rate limit can permit another manually requested, bounded paid attempt; that new attempt needs another reservation and obeys its cooldown. Ambiguous submission, interrupted paid work and uncertain response handling stop in `UNKNOWN_OUTCOME`. A stable key does not authorize blind replay in this slice.

Polling and local validation resume from saved checkpoints and cooldowns. A durable local receipt can complete an interrupted database write after the underlying private bytes are revalidated. Missing or altered files cannot be converted into approved media through a receipt alone.

The database owns state transitions and derives provider, model, submitted body and cost ceilings from pinned profiles and checkpoints. Runtime tables are tenant-scoped under forced row-level security with SELECT-only grants; guarded functions provide mutations. Reviews recheck current source/content/plan/configuration lineage and exact manifest hashes. A newer profile or portrait revision makes prior generated children stale rather than transferring approval.

Private keyframes and clips live below `MEDIA_STORAGE_PATH/generated/<tenant>/<child>/<block>`. Original Higgsfield bytes, their checksum and native dimensions are pinned alongside the normalized clip. A bounded portrait source clip of up to 15.5 seconds is trimmed to the requested first five seconds and center-cropped to 1080×1920, 24 fps, H.264, with no audio. The saved normalized duration must be within 4.95–5.05 seconds. Normalizing a 720p source to that canvas is not a claim that the provider produced native 1080p or that visual quality passed human review.

An immutable composition binding records the exact child manifest and video approval for each parent `COMPOSE` attempt. The captions sidecar checksum pins the selected generated clips, placement and lineage while preserving the existing final manifest schema. Preview, review, composition and final access verify the saved private bytes. Back up database records and private files together; this synchronous local execution slice does not supply a multi-host durable worker or a public asset store.

## Operator API

All routes require the existing authenticated tenant context and corresponding roles. Profile creation requires `ADMIN`; creation/execution requires `OPERATOR`; decisions require `APPROVER`.

| Route | Purpose |
| --- | --- |
| `GET /v1/media-runs/{media_id}/generated-visuals` | Current profiles, child state and configuration prerequisites. |
| `POST /v1/influencers/{influencer_id}/generated-visual-profiles` | Create an immutable profile for the exact current visual revision. |
| `POST /v1/media-runs/{media_id}/generated-visuals` | Create or replay one identical child request with an idempotency key. |
| `GET /v1/generated-visual-runs/{run_id}` | Saved state, bounded telemetry, approvals and next checkpoint. |
| `POST /v1/generated-visual-runs/{run_id}/execute` | Explicitly progress eligible stages, including paid generation when enabled. |
| `POST /v1/generated-visual-runs/{run_id}/resume-free` | Continue saved upload/poll/validation work; never submit image or video generation. |
| `POST /v1/generated-visual-runs/{run_id}/review` | Decide the exact `IMAGE` or `VIDEO` manifest with all required checks. |
| `GET /v1/generated-visual-runs/{run_id}/preview/{phase}/{block_id}/{digest}` | Serve an exact current private image or video with `Cache-Control: no-store`. |

For example, a creation request selects an existing script block rather than adding a new shot or narration:

```json
{
  "profile_id": "<current-generated-profile-uuid>",
  "idempotency_key": "<unique-request-key>",
  "request": {
    "schema_version": 1,
    "shots": [{
      "block_id": "hook",
      "direction": "Illustrative desk scene in the reviewed character style, without readable text or logos.",
      "duration_seconds": 5
    }]
  }
}
```

Use the actual block ID and profile UUID returned for that owned request. See [speaking video](SPEAKING_VIDEO.md), [reviewed video planning](VIDEO_PLANNING.md) and [billing](BILLING.md) for the parent contracts and separate publication boundaries.

## Local commands

From the prepared standalone checkout, use the existing development commands:

```bash
python scripts/dev.py migrate
python scripts/dev.py seed
python scripts/dev.py test
python scripts/dev.py check
python scripts/dev.py dev
```

`test` rebuilds only the disposable `mediaos_test` schema. `dev` needs Docker Compose; the
prepared native Windows PostgreSQL alternative uses its separate localhost port documented in
[local development](LOCAL_DEVELOPMENT.md). Do not change URLs to an existing Growie database.
Keep paid gates off for this verification. The console workflow lives at `/app`, behind the
existing invited-user login; generating a scene is a separate explicitly paid operation.
