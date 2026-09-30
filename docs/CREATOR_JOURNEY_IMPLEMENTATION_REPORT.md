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
- Hosted immutable image tests and verification are recorded below only after execution.

The Windows backend check emitted existing dependency/cache warnings; no assertion failed.
The first sandboxed Next build compiled but could not spawn its TypeScript worker (EPERM);
the authorized process rerun passed. Full database/backend tests from the prior release are
not represented as rerun for this frontend-only slice.

## Hosted verification

Pending the reviewed immutable console build, console-only activation, read-only HTTPS checks
and repeat signed-in browser walk-through. No paid call, research-policy change, fabricated
production source, approval or social post is required for this deployment.

## Remaining product limits

Discovery covers configured official sources, not every category. A blocked opportunity still
needs stronger evidence or a different source. Manual funding/time-sensitive claims require the
existing structured verification path. Wrapped multiline facts remain exact evidence; the current
video spoken-block contract can require a complete single-line excerpt. Live model/media calls,
connected publishing and customer billing retain their separately controlled dependencies.

Tests: `cd apps/console; npm test; npm run typecheck; npm run build`. See
[Creator Studio](CREATOR_STUDIO.md) for the updated user path and source requirements.
