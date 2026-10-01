# Social carousel design

`social-studio-v3` is the default for newly seeded visual configurations and
new creators. It is a 1080 × 1350 (4:5) carousel template for the existing
Instagram image delivery path. It does not claim compatibility with every
social network or create vertical video.

The cover pairs a large headline with a larger owned character portrait and a
contrasting evidence panel. A checksum-pinned portrait also appears in the identity
header on every slide. Interior slides vary paper/dark surfaces, layered gradients,
subtle panel shadows and geometric topic-neutral icons; the closing layout emphasizes
the existing call to action. Sequence markers, sparkles and lime/coral accents are
decoration, not metrics or verification badges. A creator without an owned portrait
gets abstract graphic artwork and an explicit notice in the design screen. No person
is invented or borrowed to fill a missing reference.

New configurations use 72 px headlines, 48 px body text, 32 px CTAs and 26 px AI
disclosures. The body block is vertically centered within its measured region.
Every source character, evidence ID, caption and disclosure remains exact. The
renderer never shrinks type, rewrites claims or truncates text to make it fit.
Long content requires a new content revision. Failed visual QA produces no PNGs.

Migration 0033 retains the old `editorial-v1` and `social-editorial-v2` geometry and
adds exact fixed regions for v3. It appends an immutable visual revision for each
existing latest v1/v2 configuration, preserving fonts, palettes, references, checksums
and metadata. Old configurations, files and approvals are never rewritten.
The database rejects changed, off-canvas or incorrect-template
text bounds and preserves the existing content/visual approval checks. The
renderer engine identifier remains `pillow-editorial-v1`; the immutable visual
configuration's explicit template version and hash identify the design.

Run migration and seed, then create a **new render** using the newest visual
configuration. Previous render files, configurations and approvals remain
immutable. The old visual approval does not authorize the new artwork; review
and approve the exact new PNGs before export or separate social dispatch.

Design quality and a prepublication readiness assessment cannot predict
virality. Actual reach, shares and saves must come from attributed observations
or verified connected-account metrics. No decorative score is proof of future
performance.

The content screen provides **Preview carousel design** before content approval.
This opens the design workspace without granting approval or starting paid work.
**Generate carousel** persists a free deterministic render request with its exact
input revisions. The main viewer shows complete authenticated PNG bytes, supports
previous/next and direct slide selection, and distinguishes historical renders.
It does not simulate a final export by overlaying the latest profile portrait.
Every slide must load before visual acknowledgement can enable approval.

The renderer does not rewrite the approved script or generate new photography.
An exact-excerpt template writer can still need editorial revision for narrative
quality. Face generation, audience-specific scene photography, live creative writing
and final-video quality require their separately configured and tested providers.
