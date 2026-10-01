"""Pure rendering tests; no database or external provider is needed."""

import hashlib
import json
import sys
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image, ImageChops
from pydantic import ValidationError

from app.models.schemas import CarouselDraft, CarouselSlide, TextBlock
from app.rendering.renderer import render_carousel
from app.rendering.schemas import VisualConfig, VisualPalette
from app.rendering.seed import default_visual_config
from app.rendering.social_template import social_regions
from app.rendering.studio_template import studio_portrait_bounds, studio_regions


@pytest.fixture(params=["editorial-v1", "social-editorial-v2", "social-studio-v3"])
def visual(request):
    root = Path(__file__).resolve().parents[1]
    fonts = root / "assets" / "fonts"
    regular, bold = fonts / "Inter-Regular.ttf", fonts / "Inter-Bold.ttf"
    assert regular.exists() and bold.exists(), "Install the repository's pinned font bundle"
    return VisualConfig(
        template_version=request.param,
        display_name="Creadora de prueba",
        required_disclosure="Contenido creado por una identidad virtual con IA.",
        regular_font_path=str(regular),
        bold_font_path=str(bold),
        headline_font_size=58 if request.param == "editorial-v1" else 72,
        body_font_size=38 if request.param == "editorial-v1" else 48,
    )


@pytest.fixture
def draft(visual):
    return CarouselDraft(
        influencer_version_id=UUID("00000000-0000-0000-0000-000000000123"),
        language="es-ES",
        brand_association_level=0,
        slides=[
            CarouselSlide(
                index=1,
                headline=TextBlock(kind="CREATIVE", text="Información para revisar"),
                body=TextBlock(
                    kind="FACT",
                    text="La solicitud estará abierta del 1 al 20 de diciembre.\nÁvila, Málaga y Cádiz.",
                    fact_ids=[UUID("00000000-0000-0000-0000-000000000456")],
                ),
            )
        ],
        caption=TextBlock(
            kind="CREATIVE", text="Consulta los requisitos íntegros en la fuente oficial."
        ),
        cta=TextBlock(kind="CREATIVE", text="Consulta la fuente oficial."),
        disclosure=visual.required_disclosure,
    )


def test_render_dimensions_hashes_and_exact_span_coverage(tmp_path, draft, visual):
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "PASS", manifest.findings
    assert len(manifest.slides) == 1
    slide = manifest.slides[0]
    assert slide.filename == "slide-01.png"
    with Image.open(tmp_path / slide.filename) as image:
        assert image.size == (1080, 1350)
        assert image.mode == "RGB"
    assert slide.sha256 == hashlib.sha256((tmp_path / slide.filename).read_bytes()).hexdigest()
    assert manifest.caption.text == draft.caption.text
    assert manifest.caption_coverage.placement == "CAPTION"
    for coverage in slide.text_coverage:
        assert coverage.exact_coverage
        restored = "".join(line.text + ("\n" if line.hard_break else "") for line in coverage.lines)
        assert restored == coverage.text
        for line in coverage.lines:
            assert coverage.text[line.start : line.end] == line.text + (
                "\n" if line.hard_break else ""
            )
    body = next(c for c in slide.text_coverage if c.field_path.endswith(".body"))
    assert body.text == draft.slides[0].body.text
    assert body.fact_ids == [str(draft.slides[0].body.fact_ids[0])]
    assert "Ávila, Málaga y Cádiz." in body.text
    saved = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert saved["slides"][0]["sha256"] == slide.sha256


def test_render_is_deterministic_and_filenames_are_content_independent(tmp_path, draft, visual):
    first = render_carousel(draft, visual, tmp_path / "first")
    second = render_carousel(draft, visual, tmp_path / "second")
    assert first.model_dump() == second.model_dump()
    assert (tmp_path / "first" / "slide-01.png").read_bytes() == (
        tmp_path / "second" / "slide-01.png"
    ).read_bytes()
    draft.slides[0].headline.text = "../../escape.png"
    changed = render_carousel(draft, visual, tmp_path / "third")
    assert changed.slides[0].filename == "slide-01.png"
    assert not (tmp_path / "escape.png").exists()


def test_existing_template_png_bytes_remain_pinned(tmp_path, draft, visual):
    # Recorded with the pinned font bundle and Pillow 12.3.0 before adding v3.
    # Windows and Linux FreeType/zlib builds produce different encoded PNGs;
    # Linux baselines were independently rendered with the previous API image.
    # Old template versions must keep their reviewed artwork, not adopt a new
    # surface merely because the renderer executable was upgraded.
    expected = {
        "editorial-v1": "95b0b74f07d09d5c662ad3a92536a75b59c247228f4903e92d05f855a8a5231a",
        "social-editorial-v2": "8dbc28b654faadeaa349be5d566d64ef01513dbd3babfb26880de7ec8702b624",
    }
    if sys.platform != "win32":
        expected = {
            "editorial-v1": "e5ba8dbdd254b8a2ba7615298c74bc81e0e2aa1c5582f6aaae646930bb54d63c",
            "social-editorial-v2": "f2d8effaf7261c19e05d141127c8859a340d676f340003d590dd6e9a9a66e92e",
        }
    if visual.template_version in expected:
        result = render_carousel(draft, visual, tmp_path)
        assert result.slides[0].sha256 == expected[visual.template_version]


def test_overflow_requires_revision_without_output_or_smaller_font(tmp_path, draft, visual):
    draft.slides[0].body.text = "Una condición importante. " * 180
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "REVISION_REQUIRED"
    assert any(
        f.code == "TEXT_OVERFLOW" and f.field_path.endswith(".body") for f in manifest.findings
    )
    assert manifest.slides[0].overflow
    assert not list(tmp_path.glob("*.png"))
    body = next(c for c in manifest.slides[0].text_coverage if c.field_path.endswith(".body"))
    assert body.text == draft.slides[0].body.text
    assert body.font_size == visual.body_font_size


@pytest.mark.parametrize("disclosure", ["", "Una creadora."])
def test_missing_or_changed_disclosure_blocks_all_images(tmp_path, draft, visual, disclosure):
    draft.disclosure = disclosure
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "BLOCKED"
    assert any(f.code == "DISCLOSURE_MISMATCH" for f in manifest.findings)
    assert not list(tmp_path.glob("*.png"))


def test_required_disclosure_and_cta_are_on_every_slide(tmp_path, draft, visual):
    draft.slides.append(draft.slides[0].model_copy(update={"index": 2}, deep=True))
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "PASS"
    for slide in manifest.slides:
        fields = {coverage.field_path: coverage for coverage in slide.text_coverage}
        assert fields["disclosure"].text == visual.required_disclosure
        assert fields["disclosure"].font_size >= 26
        assert fields["cta"].text == draft.cta.text


def test_low_contrast_and_unsafe_control_text_fail_closed(tmp_path, draft, visual):
    visual.palette = VisualPalette(background="#FFFFFF", text="#EEEEEE", accent="#EEEEEE")
    draft.slides[0].body.text = "Una condición\u202efalsa"
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "BLOCKED"
    assert {f.code for f in manifest.findings} >= {"LOW_CONTRAST", "UNSAFE_TEXT"}
    assert not list(tmp_path.glob("*.png"))


def test_invalid_reference_fails_closed_and_valid_reference_is_hashed(tmp_path, draft, visual):
    invalid = tmp_path / "invalid.dat"
    invalid.write_bytes(b"not an image")
    failed = render_carousel(draft, visual, tmp_path / "failed", invalid)
    assert failed.status == "BLOCKED"
    assert failed.reference_sha256 == hashlib.sha256(invalid.read_bytes()).hexdigest()
    assert any(f.code == "INVALID_REFERENCE" for f in failed.findings)
    reference = tmp_path / "portrait.png"
    Image.new("RGB", (50, 100), "#FF0000").save(reference)
    success = render_carousel(draft, visual, tmp_path / "success", reference)
    assert success.status == "PASS"
    assert success.reference_sha256 == hashlib.sha256(reference.read_bytes()).hexdigest()


def test_oversized_reference_retains_its_hash_in_blocked_manifest(tmp_path, draft, visual):
    reference = tmp_path / "oversized.png"
    reference.write_bytes(b"x" * 20_000_001)
    failed = render_carousel(draft, visual, tmp_path / "failed", reference)
    assert failed.status == "BLOCKED"
    assert failed.reference_sha256 == hashlib.sha256(reference.read_bytes()).hexdigest()
    assert any(f.code == "REFERENCE_TOO_LARGE" for f in failed.findings)
    assert not list((tmp_path / "failed").glob("*.png"))


def test_render_never_overwrites_existing_artifact(tmp_path, draft, visual):
    render_carousel(draft, visual, tmp_path)
    original = (tmp_path / "slide-01.png").read_bytes()
    draft.slides[0].body.text = "Texto nuevo."
    with pytest.raises(FileExistsError):
        render_carousel(draft, visual, tmp_path)
    assert (tmp_path / "slide-01.png").read_bytes() == original


def test_font_sizes_are_bounded_by_readability_policy(visual):
    data = visual.model_dump()
    data["body_font_size"] = 12
    with pytest.raises(ValidationError):
        VisualConfig.model_validate(data)


def test_slide_indexes_cannot_control_paths(tmp_path, draft, visual):
    draft.slides[0].index = 999999
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "BLOCKED"
    assert any(f.code == "SLIDE_SEQUENCE" for f in manifest.findings)
    assert not list(tmp_path.glob("*.png"))


def test_font_location_does_not_change_config_identity_or_png(tmp_path, draft, visual):
    original = render_carousel(draft, visual, tmp_path / "original")
    copied = visual.model_copy(deep=True)
    for style in ("regular", "bold"):
        path = tmp_path / f"moved-{style}.ttf"
        path.write_bytes(Path(getattr(visual, f"{style}_font_path")).read_bytes())
        setattr(copied, f"{style}_font_path", str(path))
    relocated = render_carousel(draft, copied, tmp_path / "relocated")
    assert original.visual_config_sha256 == relocated.visual_config_sha256
    assert original.slides[0].sha256 == relocated.slides[0].sha256


def test_caption_and_cta_fact_references_remain_exact(tmp_path, draft, visual):
    fact = draft.slides[0].body.fact_ids[0]
    draft.caption = TextBlock(kind="FACT", text="Importe máximo: 100 €.", fact_ids=[fact])
    draft.cta = TextBlock(kind="FACT", text="Fin de solicitud: 20/12.", fact_ids=[fact])
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "PASS"
    assert manifest.caption == draft.caption
    assert manifest.caption_coverage.fact_ids == [str(fact)]
    cta = next(c for c in manifest.slides[0].text_coverage if c.field_path == "cta")
    assert cta.text == draft.cta.text and cta.fact_ids == [str(fact)]


def test_unavailable_glyph_does_not_silently_become_a_box(tmp_path, draft, visual):
    draft.slides[0].body.text = "Texto \U0010ffff"
    manifest = render_carousel(draft, visual, tmp_path)
    assert manifest.status == "BLOCKED"
    assert any(f.code == "MISSING_GLYPH" for f in manifest.findings)
    assert not list(tmp_path.glob("*.png"))


def test_new_seed_template_is_explicit_and_old_configuration_stays_legacy():
    current = default_visual_config("Any creator", "A virtual AI creator.")
    assert current.template_version == "social-studio-v3"
    assert current.headline_font_size == 72
    assert current.body_font_size == 48
    assert current.palette.background == "#F7F5EF"
    assert current.palette.text == "#132A2A"
    legacy = current.model_dump(exclude={"template_version"})
    assert VisualConfig.model_validate(legacy).template_version == "editorial-v1"
    invalid = current.model_dump() | {"template_version": "unreviewed-v3"}
    with pytest.raises(ValidationError):
        VisualConfig.model_validate(invalid)


@pytest.mark.parametrize("margin", [64, 72, 96])
def test_social_regions_have_disjoint_text_and_portrait_safe_zones(visual, margin):
    visual.margin = margin
    for index in (1, 2, 3):
        regions = social_regions(visual, index, 3)
        for position, (left, top, right, bottom) in enumerate(regions):
            assert margin <= left < right <= 1080 - margin
            assert 64 <= top < bottom <= 1304
            for other in regions[position + 1 :]:
                assert (
                    right <= other[0] or left >= other[2] or bottom <= other[1] or top >= other[3]
                )
        if index == 1:
            # Large portrait lives between identity and evidence, to the right
            # of the entire measured headline (no text over a face).
            portrait = (736, 184, 1080 - margin, 524)
            for left, top, right, bottom in regions:
                assert (
                    right <= portrait[0]
                    or left >= portrait[2]
                    or bottom <= portrait[1]
                    or top >= portrait[3]
                )


def test_social_cover_evidence_and_closing_keep_exact_text_and_distinct_layouts(
    tmp_path, draft, visual
):
    visual.template_version = "social-editorial-v2"
    draft.slides = [draft.slides[0].model_copy(update={"index": i}, deep=True) for i in (1, 2, 3)]
    result = render_carousel(draft, visual, tmp_path)
    assert result.status == "PASS", result.findings
    assert len({slide.sha256 for slide in result.slides}) == 3
    for slide in result.slides:
        assert [item.bounds for item in slide.text_coverage] == social_regions(
            visual, slide.index, 3
        )
        assert slide.text_coverage[1].text == draft.slides[slide.index - 1].headline.text
        assert slide.text_coverage[2].text == draft.slides[slide.index - 1].body.text
        assert slide.text_coverage[2].fact_ids == [str(draft.slides[0].body.fact_ids[0])]
        assert slide.text_coverage[3].text == draft.cta.text
        assert slide.text_coverage[4].text == draft.disclosure


def test_social_headline_does_not_shrink_or_truncate_to_fit_a_cover(tmp_path, draft, visual):
    visual.template_version = "social-editorial-v2"
    draft.slides[0].headline.text = "Un titular con demasiado texto. " * 20
    result = render_carousel(draft, visual, tmp_path)
    assert result.status == "REVISION_REQUIRED"
    assert not list(tmp_path.glob("*.png"))
    headline = result.slides[0].text_coverage[1]
    assert headline.font_size == visual.headline_font_size
    assert headline.text == draft.slides[0].headline.text
    assert headline.exact_coverage


def test_social_excerpt_is_centered_with_visible_ink_inside_its_safe_region(
    tmp_path, draft, visual
):
    visual.template_version = "social-editorial-v2"
    result = render_carousel(draft, visual, tmp_path)
    assert result.status == "PASS"
    body = result.slides[0].text_coverage[2]
    with Image.open(tmp_path / "slide-01.png") as image:
        crop = image.crop(body.bounds)
        background = Image.new("RGB", crop.size, visual.palette.background)
        ink_bounds = ImageChops.difference(crop, background).getbbox()
    assert ink_bounds is not None
    assert 50 < ink_bounds[1] < ink_bounds[3] < crop.height - 50


@pytest.mark.parametrize("margin", [64, 72, 96])
def test_studio_text_regions_exclude_owned_avatar_and_cover_portrait(visual, margin):
    visual.template_version = "social-studio-v3"
    visual.margin = margin
    avatar = (margin, 76, margin + 64, 140)
    for index in (1, 2, 3, 4):
        regions = studio_regions(visual, index, 4)
        for position, (left, top, right, bottom) in enumerate(regions):
            assert margin <= left < right <= 1080 - margin
            assert 64 <= top < bottom <= 1304
            forbidden = regions[position + 1 :] + [avatar]
            if index == 1:
                forbidden.append(studio_portrait_bounds(visual))
            for other in forbidden:
                assert (
                    right <= other[0] or left >= other[2] or bottom <= other[1] or top >= other[3]
                )


def test_studio_reference_is_large_on_cover_and_present_on_every_slide(tmp_path, draft, visual):
    visual.template_version = "social-studio-v3"
    draft.slides = [
        draft.slides[0].model_copy(update={"index": i}, deep=True) for i in (1, 2, 3, 4)
    ]
    reference = tmp_path / "owned-reference.png"
    Image.new("RGB", (300, 450), "#FA125C").save(reference)
    result = render_carousel(draft, visual, tmp_path / "render", reference)
    assert result.status == "PASS", result.findings
    assert result.reference_sha256 == hashlib.sha256(reference.read_bytes()).hexdigest()
    assert len({slide.sha256 for slide in result.slides}) == 4
    for slide in result.slides:
        with Image.open(tmp_path / "render" / slide.filename) as image:
            assert image.getpixel((visual.margin + 32, 108)) == (250, 18, 92)
            if slide.index == 1:
                left, top, right, bottom = studio_portrait_bounds(visual)
                assert right - left >= 344 and bottom - top >= 400
                assert image.getpixel(((left + right) // 2, (top + bottom) // 2)) == (250, 18, 92)
        assert [item.bounds for item in slide.text_coverage] == studio_regions(
            visual, slide.index, 4
        )
        assert slide.text_coverage[1].text == draft.slides[slide.index - 1].headline.text
        assert slide.text_coverage[2].text == draft.slides[slide.index - 1].body.text
        assert slide.text_coverage[2].fact_ids == [str(draft.slides[0].body.fact_ids[0])]
        assert slide.text_coverage[3].text == draft.cta.text
        assert slide.text_coverage[4].text == draft.disclosure


def test_studio_missing_portrait_uses_abstract_artwork_without_reference_binding(
    tmp_path, draft, visual
):
    visual.template_version = "social-studio-v3"
    result = render_carousel(draft, visual, tmp_path)
    assert result.status == "PASS" and result.reference_sha256 is None
    with Image.open(tmp_path / "slide-01.png") as image:
        crop = image.crop(studio_portrait_bounds(visual))
        assert len(crop.getcolors(crop.width * crop.height)) >= 3


def test_studio_changed_owned_reference_changes_every_slide_and_exact_binding(
    tmp_path, draft, visual
):
    visual.template_version = "social-studio-v3"
    draft.slides.append(draft.slides[0].model_copy(update={"index": 2}, deep=True))
    references = []
    for color, name in (("#FA125C", "first"), ("#00A8EE", "second")):
        path = tmp_path / f"{name}-reference.png"
        Image.new("RGB", (300, 450), color).save(path)
        references.append(path)
    first = render_carousel(draft, visual, tmp_path / "first", references[0])
    second = render_carousel(draft, visual, tmp_path / "second", references[1])
    assert first.status == second.status == "PASS"
    assert first.reference_sha256 != second.reference_sha256
    assert first.draft_sha256 == second.draft_sha256
    assert all(
        one.sha256 != two.sha256 for one, two in zip(first.slides, second.slides, strict=True)
    )


def test_studio_exact_long_content_fails_closed_instead_of_rewriting_or_hiding(
    tmp_path, draft, visual
):
    visual.template_version = "social-studio-v3"
    draft.slides[0].body.text = "Una condición importante con evidencia. " * 120
    result = render_carousel(draft, visual, tmp_path)
    assert result.status == "REVISION_REQUIRED"
    assert not list(tmp_path.glob("*.png"))
    body = result.slides[0].text_coverage[2]
    assert body.text == draft.slides[0].body.text and body.exact_coverage
    assert body.font_size == visual.body_font_size
