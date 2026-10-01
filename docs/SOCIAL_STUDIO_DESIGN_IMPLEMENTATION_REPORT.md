# Influencer-led carousel design

Status: implementation, full backend/frontend verification and populated database upgrade
rehearsal passed. Hosted activation and saved-image acceptance are pending.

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
- Hosted activation and saved-image acceptance: pending at this commit.

## Limits

This is the existing 1080×1350 Instagram carousel export, not every platform's image variant.
Content from the exact-excerpt template writer can still require editorial revision; the renderer
does not rewrite a script or silently add new factual summaries. Some long older content may not
fit the new composition and must receive a new content revision. Render QA validates measurable
layout safety, not guaranteed audience engagement, virality or flawless human appearance.

Self-service character/angle generation and funded live script/voice/video quality remain separate
implementation and acceptance work. A creator without an owned portrait does not gain one from
this design migration. No content/media approval or publication is implicit in viewing a PNG.
