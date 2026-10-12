# Portrait preview fix — 12 October 2026

Source commit `ad79a25c60476e7e75833d915ef28934f6fbd088` is deployed to the standalone
Media OS API and console. The schema remains `0040`; this patch has no migration.

## Observed incident

Authenticated read-only checks found one Ananya influencer and its current portrait
attempt in `UNKNOWN_OUTCOME / INVALID_OUTPUT`. There is no saved manifest, result or
provider-usage receipt. Consequently there are no validated image bytes to display.
The old console incorrectly displayed a review-success message after this execute
response. The historical provider response was not retained, so its exact rejection
stage and actual charge cannot be reconstructed from the saved attempt.

## Changes

- Creation and recovery messages reflect the persisted result, including no-image
  uncertain outcomes, failure, policy block and actual review readiness.
- Private previews remain pinned to their tenant, run, revision, byte size and hash.
  Browser decoding and exact dimensions must pass before approval becomes available.
- Fetch and decode deadlines show a visible error. Preview retry repeats only the
  saved PNG read; it cannot generate or approve content.
- A current approved appearance remains visible through its resulting visual revision.
- Gemini response metadata uses separate bounded provider types rather than routing
  identifiers. Image, usage, moderation, completion and spending checks remain intact.
- New failures log only a fixed, validated rejection stage. Provider usage retains its
  existing counters-only schema; no raw prompts, images, credentials or response bodies
  were added to logs.

## Verification

- Frontend: 919 tests passed; TypeScript and production standalone build passed.
- Backend: 204 focused provider, character and access-log tests passed, using only
  recorded/synthetic data and local filesystem operations.
- Full backend Ruff checks and formatting passed for 314 files; MyPy passed for all
  172 application source files.
- Independent source reviews found no remaining material issue. Deployment helpers
  were separately reviewed with exact archive, image and receipt pins.
- Real server Docker builds passed with OCI revision `ad79a25c60476e7e75833d915ef28934f6fbd088`.
- Before activation, a quiesced database and media backup was checksummed, persisted
  and validated. Activation changed only the two application image pins.
- Runtime settings, schema, saved artifact counts/states, uncertain generation rows,
  spending policies, billing usage, stored media and all protected containers matched
  their pre-activation fingerprints.
- Authenticated readiness and workspace contracts passed. HTTPS `/app` redirected
  correctly to sign-in in the separate unsigned automation browser.
- The post-deployment authenticated Ananya check confirmed the same current failed
  attempt with no reviewable manifest. No generation, approval, account change or post
  was performed by these checks.

API image: `sha256:b6d5110031ce203587d8401250d13f964e5a09590b6cc683fdc70866f022ad72`.
Console image: `sha256:7f87105846986f73d92ced0996a269f85a2b6e45000ab6cdc9c41c2aea176a4e`.
Build receipt SHA-256: `56535c9380214f281e18b038e12bcc0bdf5d16b91a7b28dfcdc9cd84f8e2448a`.
Root-private activation receipt: `/etc/mediaos/activation-portrait-ad79a25/activation.json`,
SHA-256 `debfdffb01dc0bf033b95eb9496534989f422f0a812535078c6b59fed17594f6`.
Backup manifest SHA-256: `ee35ee51daa960068b6e82bfbc3e6b157a88d27e6655c2616a8b7369b3e60eaa`.

## Remaining limits

This patch does not recover or regenerate Ananya's missing portrait. The uncertain
attempt and its reservation remain intact; reconciliation is required before a new
paid attempt. The metadata contract correction is not proof of the historical cause.
No new real paid portrait, finished video or publication was demonstrated. The signed-in
customer screen was covered by component tests rather than a shared authenticated browser
session. Hosted CI and public publication of this source commit were not performed.
