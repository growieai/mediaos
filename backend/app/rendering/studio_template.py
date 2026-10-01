"""Versioned editorial artwork with exact text and owned identity safe zones.

All ornaments are geometric decoration. They do not imply verification, source
authority, predicted engagement or a generated human likeness. These text bounds
are mirrored by the database manifest guard for ``social-studio-v3``.
"""

import math

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from app.rendering.schemas import VisualConfig

Bounds = tuple[int, int, int, int]


def studio_regions(config: VisualConfig, index: int, total: int) -> list[Bounds]:
    margin, right = config.margin, config.width - config.margin
    cover = index == 1
    closing = index == total and not cover
    return [
        (margin + 80, 76, right - 96, 156),
        (margin, 216, 580, 576) if cover else (margin, 218, right - 136, 434),
        (margin + 32, 632, right - 32, 1044)
        if cover
        else (margin + 40, 514 if closing else 518, right - 40, 1004 if closing else 1036),
        (margin + 32, 1072, right - 104, 1180) if closing else (margin, 1092, right - 88, 1182),
        (margin, 1222, right, 1304),
    ]


def studio_portrait_bounds(config: VisualConfig) -> Bounds:
    return (640, 184, config.width - config.margin, 592)


def _rgb(color: str) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def _gradient(image: Image.Image, first: str, second: str) -> None:
    start, end = _rgb(first), _rgb(second)
    row = Image.new("RGB", (1, image.height))
    row.putdata(
        [
            tuple(
                round(a + (b - a) * y / (image.height - 1)) for a, b in zip(start, end, strict=True)
            )
            for y in range(image.height)
        ]
    )
    image.paste(row.resize(image.size))


def _card(image: Image.Image, bounds: Bounds, fill: str, radius: int = 32) -> None:
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    left, top, right, bottom = bounds
    ImageDraw.Draw(shadow).rounded_rectangle(
        (left + 2, top + 7, right + 2, bottom + 7), radius=radius, fill=(0, 0, 0, 32)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    image.paste(shadow, (0, 0), shadow)
    ImageDraw.Draw(image).rounded_rectangle(bounds, radius=radius, fill=fill)


def _owned_portrait(
    image: Image.Image, reference: Image.Image, bounds: Bounds, *, circle: bool = False
) -> None:
    left, top, right, bottom = bounds
    size = (right - left, bottom - top)
    fitted = ImageOps.fit(reference, size, Image.Resampling.LANCZOS, centering=(0.5, 0.3))
    mask = Image.new("L", size)
    draw = ImageDraw.Draw(mask)
    if circle:
        draw.ellipse((0, 0, size[0] - 1, size[1] - 1), fill=255)
    else:
        draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=32, fill=255)
    image.paste(fitted, (left, top), mask)


def _abstract_identity(image: Image.Image, bounds: Bounds, lime: str, coral: str) -> None:
    """Intentional abstract artwork contains no silhouette or substitute face."""
    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(bounds, radius=32, fill=lime)
    draw.rounded_rectangle(
        (left + width // 5, top + height // 6, right - width // 5, bottom - height // 6),
        radius=width // 4,
        fill=coral,
    )
    for offset in range(4):
        inset = 14 + offset * 16
        draw.arc(
            (left + inset, top + inset, right - inset, bottom - inset),
            25,
            305,
            fill="#132A2A",
            width=4,
        )


def _sparkle(draw: ImageDraw.ImageDraw, x: int, y: int, color: str, radius: int = 23) -> None:
    draw.polygon(
        [
            (x, y - radius),
            (x + 6, y - 6),
            (x + radius, y),
            (x + 6, y + 6),
            (x, y + radius),
            (x - 6, y + 6),
            (x - radius, y),
            (x - 6, y - 6),
        ],
        fill=color,
    )


def _folio(draw: ImageDraw.ImageDraw, x: int, y: int, color: str, index: int, total: int) -> None:
    # Sequence is represented geometrically, without new source or status text.
    for position in range(total):
        draw.ellipse(
            (x + position * 13, y, x + position * 13 + 6, y + 6),
            fill=color if position == index - 1 else None,
            outline=color,
            width=1,
        )


def paint_studio_surface(
    image: Image.Image,
    config: VisualConfig,
    index: int,
    total: int,
    reference: Image.Image | None,
) -> list[str]:
    """Return colors for the five exact, separately measured text fields."""
    margin, right = config.margin, config.width - config.margin
    paper, ink, accent = config.palette.background, config.palette.text, config.palette.accent
    lime, coral = "#DDF49B", "#F3AD90"
    cover, closing = index == 1, index == total and index != 1
    dark = cover or closing or index % 2 == 1
    background, foreground = (ink, paper) if dark else (paper, ink)
    _gradient(image, background, accent if dark else paper)
    canvas = ImageDraw.Draw(image)
    # Solid backing isolates identity and disclosure from gradients. Actual text
    # is painted only within the measured contrast-safe regions returned above.
    canvas.rectangle((0, 0, config.width, 170), fill=background)
    canvas.rectangle((0, 1208, config.width, config.height), fill=background)
    avatar = (margin, 76, margin + 64, 140)
    if reference is not None:
        _owned_portrait(image, reference, avatar, circle=True)
    else:
        canvas.ellipse(avatar, fill=lime)
        canvas.arc((margin + 12, 88, margin + 52, 128), 20, 300, fill=ink, width=4)
    canvas.ellipse((right - 58, 88, right - 14, 132), outline=foreground, width=2)
    _sparkle(canvas, right - 36, 110, foreground, radius=11)
    if cover:
        # A portrait is a pinned owned visual asset; no new face is generated.
        portrait = studio_portrait_bounds(config)
        _card(image, (portrait[0] - 12, portrait[1] - 12, portrait[2] + 12, portrait[3] + 12), lime)
        if reference is not None:
            _owned_portrait(image, reference, portrait)
        else:
            _abstract_identity(image, portrait, lime, coral)
        _sparkle(canvas, portrait[0] + 12, portrait[1] + 20, coral, radius=28)
        canvas.rectangle((margin - 8, 202, 600, 588), fill=ink)
        canvas.rounded_rectangle((margin, 184, margin + 102, 194), radius=5, fill=coral)
        body_card = (margin, 608, right, 1068)
        _card(image, body_card, paper)
        body_color = ink
        canvas = ImageDraw.Draw(image)
        canvas.line((margin + 32, 626, margin + 128, 626), fill=accent, width=4)
        colors = [paper, paper, body_color, paper, paper]
    else:
        # Interior variation keeps the content as the focal point. The geometric
        # motifs sit beside the headline, never beneath its exact source text.
        canvas.rectangle((margin - 8, 202, right - 128, 446), fill=background)
        center_x, center_y = right - 58, 292
        canvas.rounded_rectangle(
            (right - 116, 232, right, 348), radius=30, fill=coral if index % 2 else lime
        )
        if closing:
            _sparkle(canvas, center_x, center_y, ink, radius=29)
        elif index % 2:
            for offset in (-16, 0, 16):
                canvas.line(
                    (center_x - 26, center_y + offset, center_x + 26, center_y + offset),
                    fill=ink,
                    width=4,
                )
        else:
            for angle in range(0, 360, 45):
                radians = math.radians(angle)
                x, y = center_x + 25 * math.cos(radians), center_y + 25 * math.sin(radians)
                canvas.ellipse((x - 3, y - 3, x + 3, y + 3), fill=ink)
            canvas.ellipse(
                (center_x - 12, center_y - 12, center_x + 12, center_y + 12), outline=ink, width=3
            )
        body_fill = paper if dark else ink
        _card(image, (margin, 486 if closing else 490, right, 1032 if closing else 1064), body_fill)
        body_color = ink if dark else paper
        canvas = ImageDraw.Draw(image)
        canvas.rounded_rectangle(
            (margin + 40, 506 if closing else 510, margin + 126, 510 if closing else 514),
            radius=2,
            fill=accent if dark else coral,
        )
        colors = [foreground, foreground, body_color, foreground, foreground]
        if closing:
            _card(image, (margin, 1052, right, 1194), paper, radius=28)
            colors[3] = ink
    canvas = ImageDraw.Draw(image)
    # CTA text has a solid field rather than resting on a decorative gradient.
    if not closing:
        canvas.rectangle((margin - 8, 1084, right - 80, 1190), fill=background)
    arrow_color = ink if closing else foreground
    y = 1126
    canvas.line((right - 62, y, right - 22, y), fill=arrow_color, width=4)
    canvas.line((right - 37, y - 15, right - 22, y, right - 37, y + 15), fill=arrow_color, width=4)
    _folio(canvas, margin, 1320, foreground, index, total)
    canvas.line((right - 112, 1323, right, 1323), fill=coral, width=3)
    return colors
