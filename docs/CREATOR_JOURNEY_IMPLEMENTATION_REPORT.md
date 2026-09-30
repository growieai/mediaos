# Faster creator journey

Requested: act as a signed-in user, remove confusing navigation and shorten time to a useful
draft. This is a console-only change; backend contracts, database schema 0027, tenant RLS,
immutable evidence, exact approvals, costs, provider policy and publication guards are unchanged.

## Observed live journey

The signed-in Growie workspace had two influencers and no saved stories. Its primary **Create
new** action opened another influencer wizard. Creating a story required opening Content Studio
first. The story team displayed five blocked official-source proposals with technical validation
messages and no clear recovery action. Manual submission asked users to paste the original text
and separately copy each evidence excerpt. Story review exposed multiple equal format tabs before
explaining the next required action.

## Changes

- Existing influencers lead directly to **Create content** from the homepage/header. Empty
  workspaces retain **Create new**; **New influencer** remains available separately.
- Category-card onboarding skips the category the user just chose. Back preserves identity edits.
- Research starts from saved influencer preferences and an optional topic. Missing mission,
  audience or source coverage leads to **Paste a source to start**. Readiness uses the backend's
  exact geography matching. Adopting a reviewed policy remains an explicit administrator action.
- Qualified recommendations appear first. When none qualifies, **Add a trusted source** appears
  above collapsed evidence explanations. Blocked/expired recommendations cannot start a draft.
- Manual entry starts with the original text. Complete paragraphs become selectable evidence
  with exact Unicode code-point spans, including internal line breaks and qualifications.
  Paragraphs over 2,000 characters are not shortened; explicit manual excerpts remain available.
  Required source origin, publisher, relationship, claim classification and human declarations
  remain explicit. A first-line title suggestion is optional; practice fixtures are secondary.
- Story detail shows **Source → Draft → Review → Ready** and one primary next action from current
  saved state, checks and permissions. Source verification and content approval still require
  explicit human attestation. Design, video, publishing and activity remain secondary tools.
- Captured callbacks, double-clicks, in-flight edits and workspace changes cannot open obsolete
  work or turn a pending source save into a stuck form.

For an existing influencer and a qualified source, the route from Overview is **Create content →
Find stories for me → Create sourced draft**: three actions, compared with four when Content
Studio navigation was required. This measures the ready-source path only. No claim is made about
elapsed generation time, guaranteed qualified research, or one-click final paid video.

## Validation

- Full console suite: **450 passed**, including 49 added cases across navigation/onboarding,
  research recovery, source selection/save lifecycle and guided content review.
- TypeScript: passed.
- Relevant unchanged backend source-draft/readiness tests: **78 passed**.
- Independent review: readiness mismatch and in-flight manual-section save deadlock fixed;
  no outstanding material code findings. Independent exact-span checks covered 2,000 randomized
  Unicode/newline cases.
- Local production Next.js build: passed after the final reviewed source-save fix.
- Linux immutable console image: production build passed; all **450 tests passed**.
- Hosted HTTPS checks: **94 passed** (54 public/auth and 40 authenticated platform checks).

The Windows backend check emitted existing dependency/cache warnings; no assertion failed.
The first sandboxed Next build compiled but could not spawn its TypeScript worker (EPERM);
the authorized process rerun passed. Full database/backend tests from the prior release are
not represented as rerun for this frontend-only slice.

## Hosted verification

Activated at **21:57 IST on 30 September 2026** at https://mediaos.growie.ai/app.

- Console source: `51c61dc08c15911f5bd9c32024e80117466ee7ac`.
- Console image: `sha256:e6e588aab0d509ca7f8ca5a86a1c0e6763726b42fe7bb4c39b0af09b8043ca6f`.
- Archive SHA256: `b81e4f201751dffbdd3837251238e7287e820d2eea551257c79cd894e24bd9cd`.
- Backend stays at `121d56a65445161b22fea6b9e184aac894515f85`; schema stays **0027**.
- Private activation receipt: `/srv/mediaos/artifacts/release-51c61dc.json`.

Only the console container was replaced. Exact backend/infrastructure file sets and bytes matched
the prior release. API, standalone database/ingress and three existing Growie service container
identities, image IDs and start times stayed unchanged. Runtime configuration content matched its
preflight hash; no migration ran. The reviewed activation helper preserves a private configuration
backup and rolls back only the console on failure, holding it stopped if recovery cannot verify.

The signed-in browser walk-through verified direct content entry, Sofía's five blocked results
with actionable recovery and collapsed diagnostics, Varie's source fallback, paste-once paragraph
selection and optional title suggestion, and a category-card shortcut opening onboarding at step
2. Practice text was entered only in the unsaved form, explicitly marked test evidence, and
discarded. Counts stayed at two influencers and zero saved workflows; no source, approval or
content record was created. The browser was left at the story-team starting point. A local
verification screenshot is `.local/journey-live-51c61dc.jpg` (ignored, not published).

The qualified-story-to-draft and guided approval paths are covered by offline component tests.
They were not demonstrated against a live qualified result because the recorded opportunities
were blocked. No real paid video, research-policy adoption, paid call, social post or new public
GitHub push was performed or claimed. A subsequent documentation-only commit does not change
the deployed image.

## Remaining product limits

Discovery covers configured official sources, not every category. A blocked opportunity still
needs stronger evidence or a different source. Manual funding/time-sensitive claims require the
existing structured verification path. Wrapped multiline facts remain exact evidence; the current
video spoken-block contract can require a complete single-line excerpt. Live model/media calls,
connected publishing and customer billing retain their separately controlled dependencies.

Tests: `cd apps/console; npm test; npm run typecheck; npm run build`. See
[Creator Studio](CREATOR_STUDIO.md) for the updated user path and source requirements.
