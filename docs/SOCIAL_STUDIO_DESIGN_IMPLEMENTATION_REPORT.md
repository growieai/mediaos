# Influencer-led carousel design

Status: implementation, full backend/frontend verification, populated database upgrade and
hosted saved-image acceptance passed on 2026-10-01. Deployed code: `63ab5e4`.

## Change

The text-only story review was easy to mistake for final social artwork, and the existing
export put a small portrait on only the cover. `social-studio-v3` now has a larger owned cover
portrait, a recurring portrait header, layered colour, shadows, geometric icons, alternating
interior compositions and a distinct closing CTA. It uses the exact saved character checksum,
not a borrowed person or a current profile image superimposed on an old render.

**Preview carousel design** is available before content approval. The design workspace selects
the newest visual configuration and exposes **Generate carousel** without mandatory technical
inputs. A full authenticated PNG viewer supports previous/next and direct slide selection.
Historical render selection remains visibly historical. All slides must load before visual
acknowledgement can enable approval.

## Persistence and safety

Migration `0033_studio_visuals` adds the exact five v3 text regions to the database manifest
guard. It appends one immutable visual revision for each latest v1/v2 identity, changing only
the template identifier. Fonts, palettes, disclosure, references, checksums and metadata remain
unchanged. Old configurations, render files, content, evidence and approval records remain intact.
New creator setup uses v3; Spanish voice/disclosure/CTA strings remain exact.

The renderer preserves every text character, fact ID and caption. It does not truncate, shrink
type or fabricate facts to improve layout. Contrast, glyph, disclosure and overflow QA fail closed.
Missing portraits produce intentional abstract artwork and an explicit prerequisite notice.
Content approval, visual approval and publishing authorization remain separate guarded decisions.
No provider key, paid model call, social dispatch or payment is needed by this renderer.

## Validation

- Frontend: **610 tests passed**, TypeScript check and production build passed.
- Pure Windows renderer: **88 tests passed**. New coverage checks owned imagery on each slide,
  reference changes, missing portraits, fixed geometry and exact overflow behavior.
- Independent reviews checked SQL guards, UTF-8 preservation, tenancy, immutable upgrades,
  authenticated previews, stale scopes and approval controls.
- Legacy Windows and Linux PNG baselines were checked using the previous renderer/image;
  old templates retain their original behavior. Encoded PNG hashes differ between the platform
  FreeType/zlib builds, so regression baselines are platform-specific.
- Isolated PostgreSQL: **2,231 full-suite tests passed**, plus **222 focused tests passed**.
  Migrations from an empty database reached `0033`. Ruff lint/format checks passed for 257
  files and mypy passed for 146 source files. One existing Starlette/AnyIO deprecation warning
  remains. Test and PostgreSQL containers exited successfully without OOM and were removed.
- Populated `0032`→`0033` rehearsal passed against the previous production API image. Across
  105 public tables, historical rows remained exact and a new visual configuration was appended
  with its existing portrait checksum and metadata. Forced RLS and restricted runtime privileges
  passed; the disposable database and containers were removed.
- Hosted activation passed with exact committed-source API/console images and schema `0033`.
  A quiesced database/assets backup was verified before migration. Existing PostgreSQL, ingress
  and three Growie staging containers retained their IDs, image IDs and start times. Runtime
  configuration remained exact; paid providers, video and social connection/publishing stayed off.
- Hosted database checks verified all five existing influencers have a latest v3 configuration.
  Each previous configuration, portrait path/checksum, reference metadata and font hashes remained
  exact. Sofía's latest v3 configuration retains her owned canonical portrait.
- Authenticated platform, creator identity and AI-first contract checks passed. Saved-artwork
  acceptance passed **46/46 checks**: all ten Luna PNGs are 1080×1350 with exact manifest hashes,
  text, evidence IDs and guarded geometry. Anonymous/cross-tenant access was denied and export
  returned 409 before approval. No approval, payment or publishing was performed.
- Browser checks covered the real PNG viewer, direct slide navigation and a 390×844 mobile
  viewport. The displayed image retains its full aspect ratio; thumbnails scroll within their own
  strip rather than widening the page. The temporary viewport override was reset.

## Hosted acceptance

Open **Content studio**, select **Luna (journey test)**'s saved Cádiz opportunity story, then select
**Preview carousel design**. **Design 1** is the saved v3, ten-slide carousel generated against
its existing evidence and content revision. It remains awaiting both content and visual approval.

- Workflow: `1753753c-7e8c-4321-b027-1a2d512051e8`
- Render: `30daa091-3d82-42e8-97e5-ef1e5d58d641`
- Visual configuration: `9a9c04e9-afbf-4b04-ae8f-6371d81fbf32`
- API image: `sha256:3e21cffce0ec77ab8dae15a9342c58882f7962da6c26a96b5a788a1aefa75b06`
- Console image: `sha256:666c787db1fc60ffeecf4582ce9eb2c53308beba174b640257c6f61a558c7401`

Luna has no owned portrait, so this hosted example intentionally uses abstract graphic artwork.
A separate local Sofía render proves her saved portrait appears on the cover and every identity
header. That local example quotes internal policy material and is a design demonstration, not a
live sourced opportunity or an approved social post. Sofía's new live topic cycle produced WATCH
or incomplete-evidence results; selection gates were preserved rather than forcing a draft.

## Limits

This is the existing 1080×1350 Instagram carousel export, not every platform's image variant.
Content from the exact-excerpt template writer can still require editorial revision; the renderer
does not rewrite a script or silently add new factual summaries. Some long older content may not
fit the new composition and must receive a new content revision. Render QA validates measurable
layout safety, not guaranteed audience engagement, virality or flawless human appearance.

Self-service character/angle generation and funded live script/voice/video quality remain separate
implementation and acceptance work. A creator without an owned portrait does not gain one from
this design migration. No content/media approval or publication is implicit in viewing a PNG.

Existing voice/presenter profiles remain bound to their previous visual revision and can become
stale for new media execution or guarded access. Their saved voice IDs and media history remain.
An authorized fresh profile must bind the newest visual configuration before a new media request;
unchanged current scripts can retain script approval. Paid jobs are never replayed automatically,
and new media still needs explicit spending authorization and its own final human approval.
