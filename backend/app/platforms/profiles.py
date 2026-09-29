"""Reviewed facts and clearly separate editorial choices, never platform-wide promises."""

from datetime import date
from typing import TypedDict

from app.db.repository import canonical_hash
from app.platforms.schemas import (
    EditorialRecommendation,
    MediaConstraints,
    PlatformProfile,
    PolicySource,
)

REVIEWED = date(2026, 9, 29)
REVIEW_DUE = date(2026, 12, 28)
VERSION = "2026-09-29.1"


class PolicyRevision(TypedDict):
    policy_version: str
    reviewed_on: date
    review_due: date


def _source(title: str, url: str, supports: str, available: bool = True) -> PolicySource:
    return PolicySource(
        title=title,
        url=url,
        checked_on=REVIEWED,
        status="READ" if available else "UNAVAILABLE",
        supports=supports,
    )


def _recommendation(width: int, height: int, *, video: bool = False):
    return EditorialRecommendation(
        width=width,
        height=height,
        # The versioned carousel template's disclosure region ends at y=1304
        # on a 1350px canvas. Preserve that reviewed 46px bottom gutter exactly.
        safe_insets=(72, 180, 180, 360) if video else (48, 48, 48, 46),
        guidance=[
            "Review the destination preview; interface overlays and feed crops vary.",
            "Keep essential claims, captions and AI disclosure inside the editorial safe region.",
            "These dimensions and insets are Media OS design choices, not universal API limits.",
            "Readable text and a clear first frame are design goals, not a guarantee of reach.",
        ],
    )


def profiles() -> list[PlatformProfile]:
    """Return fresh models so callers cannot mutate the process-wide rulebook."""
    common: PolicyRevision = dict(
        policy_version=VERSION, reviewed_on=REVIEWED, review_due=REVIEW_DUE
    )
    meta = _source(
        "Meta Instagram media reference",
        "https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media/",
        "Image API constraints require live re-verification; direct documentation returned 429.",
        available=False,
    )
    return [
        PlatformProfile(
            **common,
            profile_id="instagram.carousel",
            platform="INSTAGRAM",
            placement="Feed image / carousel",
            kind="IMAGE",
            capability="CONTROLLED_PUBLISH_PENDING_LIVE_VERIFICATION",
            api_verification="PARTIAL",
            constraints=MediaConstraints(
                basis="EXISTING_APPLICATION_CONTRACT",
                mime_types=["image/jpeg"],
                max_items=10,
                max_bytes=8_000_000,
                min_aspect_ratio=0.8,
                max_aspect_ratio=1.91,
                caption_max_characters=2200,
                same_dimensions=True,
            ),
            recommendation=_recommendation(1080, 1350),
            sources=[meta],
            limitations=[
                "JPEG, 8 MB, 1–10 images and 2200 characters retain the existing conservative app contract.",
                "Current Meta image constraints were not independently re-verified; live account/API acceptance is pending.",
                "One image uses the single-image path; two or more use the carousel path.",
                "Connection, exact approvals, current revisions and server-side publish flag remain mandatory.",
            ],
        ),
        PlatformProfile(
            **common,
            profile_id="instagram.reels",
            platform="INSTAGRAM",
            placement="Reels",
            kind="VIDEO",
            capability="DEFERRED",
            api_verification="PARTIAL",
            constraints=MediaConstraints(
                basis="OFFICIAL_DOCUMENTATION",
                mime_types=["video/mp4", "video/quicktime"],
                max_bytes=1_000_000_000,
                min_duration_seconds=3.0,
                max_duration_seconds=900.0,
                min_fps=23.0,
                max_fps=60.0,
            ),
            recommendation=_recommendation(1080, 1920, video=True),
            sources=[
                _source(
                    "Meta-owned Instagram Postman collection — Reels Publishing",
                    "https://www.postman.com/meta/workspace/instagram/documentation/23987686-9386f468-7714-490f-9bfc-9442db5c8f00",
                    "9:16 recommendation; MOV/MP4; AAC48kHz; H264/HEVC; 23–60fps; 3–900seconds; 1GB.",
                )
            ],
            limitations=[
                "Primary Postman specification is readable through search; pinned Instagram Login API behavior still needs verification.",
                "No Reels upload connector is implemented. Local final video inspection supports H264/AAC MP4 only.",
                "Rights, AI disclosure, bitrate and destination-specific visual review remain required before a future connector.",
            ],
        ),
        PlatformProfile(
            **common,
            profile_id="tiktok.video",
            platform="TIKTOK",
            placement="Video",
            kind="VIDEO",
            capability="DEFERRED",
            api_verification="DOCUMENTED",
            constraints=MediaConstraints(
                basis="OFFICIAL_DOCUMENTATION",
                mime_types=["video/mp4", "video/quicktime", "video/webm"],
                max_bytes=4_000_000_000,
                min_dimension=360,
                max_dimension=4096,
                min_fps=23.0,
                max_fps=60.0,
            ),
            recommendation=_recommendation(1080, 1920, video=True),
            sources=[
                _source(
                    "TikTok media transfer guide",
                    "https://developers.tiktok.com/docs/en/content-posting-api-media-transfer-guide",
                    "Video formats, 23–60fps, dimensions360–4096 and maximum4GB.",
                ),
                _source(
                    "TikTok content sharing guidelines",
                    "https://developers.tiktok.com/docs/en/content-sharing-guidelines",
                    "Latest creator information determines permitted duration/privacy; user control and app audit are required.",
                ),
            ],
            limitations=[
                "No connector. Maximum posting duration must come from current authenticated creator_info, never a guessed global value.",
                "User-selected privacy/interaction settings and creator consent cannot be replaced by a CEO agent.",
                "Do not overlay promotional app branding or watermarks; review TikTok sharing guidelines before implementation.",
            ],
        ),
        PlatformProfile(
            **common,
            profile_id="youtube.shorts",
            platform="YOUTUBE",
            placement="Shorts",
            kind="VIDEO",
            capability="DEFERRED",
            api_verification="DOCUMENTED",
            constraints=MediaConstraints(
                basis="OFFICIAL_DOCUMENTATION",
                mime_types=["video/mp4"],
                max_aspect_ratio=1.0,
                max_duration_seconds=180.0,
            ),
            recommendation=_recommendation(1080, 1920, video=True),
            sources=[
                _source(
                    "YouTube three-minute Shorts",
                    "https://support.google.com/youtube/answer/15424877?hl=en",
                    "Square or vertical videos up to three minutes qualify as Shorts for eligible uploads.",
                )
            ],
            limitations=[
                "No connector. MP4 is this application's inspected delivery format, not YouTube's complete format list.",
                "Music rights, channel eligibility, synthetic-content disclosure and current upload quotas need separate checks.",
            ],
        ),
        PlatformProfile(
            **common,
            profile_id="linkedin.image",
            platform="LINKEDIN",
            placement="Image post",
            kind="IMAGE",
            capability="DEFERRED",
            api_verification="DOCUMENTED",
            constraints=MediaConstraints(
                basis="OFFICIAL_DOCUMENTATION",
                mime_types=["image/jpeg", "image/png", "image/gif"],
                max_pixels_exclusive=36_152_320,
            ),
            recommendation=_recommendation(1080, 1080),
            sources=[
                _source(
                    "LinkedIn Images API",
                    "https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/images-api?view=li-lms-2026-02",
                    "JPG/GIF/PNG and fewer than36,152,320pixels; API version header required.",
                )
            ],
            limitations=[
                "No connector; this profile covers one still image, not a document carousel or multi-image API.",
                "Animated GIFs are excluded by the current still-image inspector although the API supports bounded animation.",
            ],
        ),
        PlatformProfile(
            **common,
            profile_id="x.images",
            platform="X",
            placement="Image post",
            kind="IMAGE",
            capability="DEFERRED",
            api_verification="DOCUMENTED",
            constraints=MediaConstraints(
                basis="OFFICIAL_DOCUMENTATION",
                mime_types=["image/jpeg", "image/png", "image/gif", "image/webp"],
                max_items=4,
                max_bytes=5_000_000,
            ),
            recommendation=_recommendation(1200, 675),
            sources=[
                _source(
                    "X media upload best practices",
                    "https://docs.x.com/x-api/media/quickstart/best-practices",
                    "Up to4photos, JPEG/PNG/GIF/WebP and5MB still-image limit.",
                )
            ],
            limitations=[
                "No connector. Native weighted text length, account entitlements and post-creation permissions remain unchecked.",
                "Video dimensions are inconsistent within current primary documentation; no X video policy is claimed.",
            ],
        ),
    ]


def get_profile(profile_id: str) -> PlatformProfile | None:
    return next((item for item in profiles() if item.profile_id == profile_id), None)


def policy_hash(profile: PlatformProfile) -> str:
    return canonical_hash(profile.model_dump(mode="json"))
