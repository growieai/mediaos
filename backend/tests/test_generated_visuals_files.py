"""Private visual fixtures verify hashes, SSRF policy and actual silent composition."""

import io
import json
import shutil
import socket
import subprocess
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from PIL import Image
from test_media_files import aligned, fact_script

from app.generated_visuals import files
from app.media import files as media_files
from app.media_providers.schemas import SpeechResult


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


@pytest.fixture
def directory(tmp_path):
    return media_files.media_directory(tmp_path / "private", uuid4(), uuid4())


def raster(fmt="PNG", size=(768, 1376)):
    stream = io.BytesIO()
    Image.new("RGB", size, (30, 90, 150)).save(stream, fmt)
    return stream.getvalue()


@pytest.mark.parametrize(
    "policy",
    [
        "https://cdn.example",
        "cdn.example:443",
        "cdn.example/path",
        "*.cdn.example",
        "cdn.example,CDN.EXAMPLE",
        "cdn.local",
        "cdn.internal",
        "cdn.localhost",
        "127.0.0.1",
        ",".join(f"cdn{i}.example" for i in range(9)),
    ],
)
def test_exact_output_host_policy_rejects_urls_wildcards_local_names_and_duplicates(policy):
    with pytest.raises(media_files.MediaFileError, match="INVALID_STORAGE_HOST_POLICY"):
        files.hosts(policy)


def test_host_policy_normalizes_names_but_preserves_exact_boundaries():
    assert files.hosts(" CDN.Example , media.example ") == ("cdn.example", "media.example")
    requested = []
    transport = httpx.MockTransport(
        lambda request: requested.append(request) or httpx.Response(200, content=b"clip")
    )
    assert (
        media_files._download(
            "https://cdn.example/private.mp4?signature=fixture",
            transport,
            allowed_hosts=files.hosts("cdn.example"),
        )
        == b"clip"
    )
    assert requested[0].headers.get("authorization") is None
    assert requested[0].headers["accept-encoding"] == "identity"
    for url in ("https://sub.cdn.example/clip", "https://cdn.example.attacker.test/clip"):
        with pytest.raises(media_files.MediaFileError, match="MEDIA_DOWNLOAD_FAILED"):
            media_files._download(url, transport, allowed_hosts=("cdn.example",))
    assert len(requested) == 1


@pytest.mark.parametrize("private", ["10.1.2.3", "127.0.0.1", "169.254.169.254", "::1", "fc00::1"])
def test_approved_output_host_with_any_private_dns_answer_is_blocked_before_http(
    monkeypatch, private
):
    answers = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (private, 443)),
    ]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: answers)

    def must_not_create_client(*args, **kwargs):
        raise AssertionError("Private DNS answers must be rejected before HTTP")

    monkeypatch.setattr(media_files.httpx, "Client", must_not_create_client)
    with pytest.raises(media_files.MediaFileError, match="MEDIA_DOWNLOAD_FAILED"):
        media_files._download(
            "https://cdn.example/clip?signature=fixture",
            None,
            allowed_hosts=("cdn.example",),
        )


@pytest.mark.parametrize("redirect", [301, 302, 307, 308])
def test_clip_download_never_follows_storage_redirects(redirect):
    requested = []
    transport = httpx.MockTransport(
        lambda request: requested.append(request)
        or httpx.Response(
            redirect,
            headers={"location": "https://different.example/clip"},
        )
    )
    with pytest.raises(media_files.MediaFileError):
        media_files._download("https://cdn.example/clip", transport, allowed_hosts=("cdn.example",))
    assert len(requested) == 1


def test_clip_download_has_a_stream_bound_without_trusting_content_length(monkeypatch):
    class Chunked(httpx.SyncByteStream):
        def __iter__(self):
            yield b"a" * 7
            yield b"b" * 7

    monkeypatch.setattr(media_files, "LIMIT", 10)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            headers={"content-length": "1"},
            stream=Chunked(),
        )
    )
    with pytest.raises(media_files.MediaFileError, match="MEDIA_DOWNLOAD_FAILED"):
        media_files._download("https://cdn.example/clip", transport, allowed_hosts=("cdn.example",))


def test_generated_paths_bind_canonical_tenant_run_and_safe_block(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "get_settings", lambda: SimpleNamespace(media_storage_path=tmp_path))
    tenant, other_tenant, run_id = uuid4(), uuid4(), uuid4()
    first = files.directory(tenant, run_id, "hook")
    second = files.directory(other_tenant, run_id, "hook")
    assert first != second
    assert first.relative_to(tmp_path).parts == ("generated", str(tenant), str(run_id), "hook")
    for block in ("../hook", "C:\\secret", "hook/other", "Hook", "a" * 51):
        with pytest.raises(media_files.MediaFileError, match="UNSAFE_MEDIA_PATH"):
            files.directory(tenant, run_id, block)


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_native_keyframe_is_validated_and_immutable(directory, fmt):
    data = raster(fmt)
    digest = media_files._hash(data)
    mime, width, height = files.store_image(directory, data, digest)
    assert (mime, width, height) == (
        {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}[fmt],
        768,
        1376,
    )
    assert files.image(directory, digest)[0] == data
    assert files.store_image(directory, data, digest) == (mime, width, height)
    different = raster(fmt, (720, 1280))
    with pytest.raises(media_files.MediaFileError, match="MEDIA_INTEGRITY_FAILED"):
        files.store_image(directory, different, media_files._hash(different))
    assert (directory / "keyframe.bin").read_bytes() == data
    (directory / "keyframe.bin").write_bytes(b"changed")
    with pytest.raises(media_files.MediaFileError, match="MEDIA_INTEGRITY_FAILED"):
        files.image(directory, digest)


@pytest.mark.parametrize(
    "data",
    [
        b"not an image",
        raster(size=(64, 64)),
        raster(size=(1376, 768)),
        raster(size=(720, 2000)),
        raster(size=(4097, 4097)),
    ],
    ids=["invalid-format", "low-resolution", "landscape", "narrow", "oversized"],
)
def test_invalid_native_output_does_not_poison_immutable_keyframe(directory, data):
    with pytest.raises(media_files.MediaFileError, match="INVALID_GENERATED_IMAGE"):
        files.store_image(directory, data, media_files._hash(data))
    assert not (directory / "keyframe.bin").exists()
    valid = raster()
    files.store_image(directory, valid, media_files._hash(valid))
    assert (directory / "keyframe.bin").read_bytes() == valid


def test_keyframe_must_fully_decode_even_when_jpeg_header_verifies(directory):
    data = raster("JPEG")[:-2]
    # JPEG header verification alone accepts this missing end-of-image payload.
    with Image.open(io.BytesIO(data)) as image:
        image.verify()
    with pytest.raises(media_files.MediaFileError, match="INVALID_GENERATED_IMAGE"):
        files.store_image(directory, data, media_files._hash(data))
    assert not (directory / "keyframe.bin").exists()


def test_animated_reference_is_not_a_single_reviewable_keyframe(directory):
    stream = io.BytesIO()
    Image.new("RGB", (768, 1376), "blue").save(
        stream,
        "WEBP",
        save_all=True,
        append_images=[Image.new("RGB", (768, 1376), "red")],
        duration=100,
    )
    data = stream.getvalue()
    with pytest.raises(media_files.MediaFileError, match="INVALID_GENERATED_IMAGE"):
        files.store_image(directory, data, media_files._hash(data))
    assert not (directory / "keyframe.bin").exists()


def test_keyframe_hash_and_size_bounds_are_checked_before_decode(directory, monkeypatch):
    def must_not_decode(data):
        raise AssertionError("Bounds and the exact output digest must pass first")

    monkeypatch.setattr(files, "_image", must_not_decode)
    monkeypatch.setattr(files, "IMAGE_LIMIT", 10)
    for data, digest in (
        (b"", "a" * 64),
        (b"x" * 11, media_files._hash(b"x" * 11)),
        (b"x", "a" * 64),
    ):
        with pytest.raises(media_files.MediaFileError, match="INVALID_GENERATED_IMAGE"):
            files.store_image(directory, data, digest)
    assert not (directory / "keyframe.bin").exists()


def clip_metadata():
    return {
        "streams": [
            {
                "codec_type": "video",
                "codec_name": "h264",
                "pix_fmt": "yuv420p",
                "width": 1080,
                "height": 1920,
                "avg_frame_rate": "24/1",
            }
        ],
        "format": {"duration": "5.000000"},
    }


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m["streams"].append({"codec_type": "audio"}),
        lambda m: m["streams"].append(deepcopy(m["streams"][0])),
        lambda m: m["streams"][0].update(codec_type="audio"),
        lambda m: m["streams"][0].update(width=640),
        lambda m: m["streams"][0].update(width=1920, height=1080),
        lambda m: m["streams"][0].update(side_data_list=[{"rotation": 90}]),
        lambda m: m["streams"][0].update(tags={"rotate": "180"}),
        lambda m: m["format"].update(duration="nan"),
        lambda m: m["format"].update(duration="inf"),
        lambda m: m["format"].update(duration="16"),
        lambda m: m["format"].update(duration="0"),
    ],
)
def test_clip_probe_rejects_audio_rotation_unbounded_duration_and_wrong_dimensions(
    directory, monkeypatch, mutate
):
    metadata = clip_metadata()
    mutate(metadata)
    monkeypatch.setattr(media_files, "_tool", lambda _: "ffprobe-fixture")
    monkeypatch.setattr(
        files.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=json.dumps(metadata).encode(),
        ),
    )
    with pytest.raises(media_files.MediaFileError, match="INVALID_GENERATED_CLIP"):
        files._probe(directory / "source.mp4")


@pytest.mark.parametrize(
    "changes",
    [
        {"width": 768, "height": 1376},
        {"codec_name": "hevc"},
        {"pix_fmt": "yuv444p"},
        {"avg_frame_rate": "30/1"},
    ],
)
def test_normalized_receipt_requires_native_vertical_h264_24fps(directory, monkeypatch, changes):
    metadata = clip_metadata()
    metadata["streams"][0].update(changes)
    monkeypatch.setattr(media_files, "_tool", lambda _: "ffprobe-fixture")
    monkeypatch.setattr(
        files.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            stdout=json.dumps(metadata).encode(),
        ),
    )
    with pytest.raises(media_files.MediaFileError, match="INVALID_GENERATED_CLIP"):
        files._probe(directory / "video.mp4", normalized=True)


@pytest.fixture(scope="module")
def synthetic_clips(tmp_path_factory):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not shutil.which("ffprobe"):
        pytest.skip("Local FFmpeg tools unavailable")
    root = tmp_path_factory.mktemp("silent-cutaway-fixtures")
    data = {}
    for name, size in (("native", "720x1280"), ("normalized", "1080x1920")):
        path = root / f"{name}.mp4"
        subprocess.run(
            [
                ffmpeg,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                "-f",
                "lavfi",
                "-i",
                f"color=c=blue:s={size}:r=24:d=5",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-threads",
                "2",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(path),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        data[name] = path.read_bytes()
    return data


def test_real_clip_normalization_pins_source_hash_and_rejects_source_tampering(
    directory, synthetic_clips, monkeypatch
):
    monkeypatch.setattr(
        files, "get_settings", lambda: SimpleNamespace(higgsfield_output_hosts="cdn.example")
    )
    requests = []
    transport = httpx.MockTransport(
        lambda request: requests.append(request)
        or httpx.Response(
            200,
            content=synthetic_clips["native"],
        )
    )
    original_download = media_files._download
    monkeypatch.setattr(
        media_files,
        "_download",
        lambda url, ignored, **policy: original_download(url, transport, **policy),
    )
    result = files.normalize(directory, "https://cdn.example/clip?signature=fixture", 5)
    assert len(requests) == 1
    assert result["source_video_sha256"] == media_files._hash(synthetic_clips["native"])
    assert result["source_video_size_bytes"] == len(synthetic_clips["native"])
    assert (result["source_width"], result["source_height"]) == (720, 1280)
    assert result["normalization"] == "vertical-center-crop-v1"
    assert (result["width"], result["height"], result["fps"], result["audio_present"]) == (
        1080,
        1920,
        24,
        False,
    )
    assert abs(result["duration_seconds"] - 5) <= 0.05
    data = files.validate_video(directory, result)
    assert media_files._hash(data) == result["video_sha256"]
    (directory / "source.mp4").write_bytes(b"changed-provider-source")
    with pytest.raises(media_files.MediaFileError, match="MEDIA_INTEGRITY_FAILED"):
        files.validate_video(directory, result)


def test_clip_shorter_than_approved_five_seconds_never_enters_encoder(directory, monkeypatch):
    monkeypatch.setattr(
        files, "get_settings", lambda: SimpleNamespace(higgsfield_output_hosts="cdn.example")
    )
    monkeypatch.setattr(media_files, "_download", lambda *args, **kwargs: b"fixture-source")
    monkeypatch.setattr(files, "_probe", lambda *args: (4.8, 720, 1280))

    def must_not_encode(*args, **kwargs):
        raise AssertionError("An incomplete paid clip must not be padded into approval")

    monkeypatch.setattr(files.subprocess, "run", must_not_encode)
    with pytest.raises(media_files.MediaFileError, match="GENERATED_CLIP_TOO_SHORT"):
        files.normalize(directory, "https://cdn.example/clip", 5)
    assert not (directory / "video.mp4").exists()


def generated_sidecar():
    return {
        "schema_version": 1,
        "run_id": str(uuid4()),
        "manifest_hash": "a" * 64,
        "shots": [
            {
                "block_id": "hook",
                "image_sha256": "b" * 64,
                "video_sha256": "c" * 64,
                "video_size_bytes": 100,
                "duration_seconds": 5.0,
                "start": 0.0,
                "end": 1.0,
                "filename": "cutaway_0.mp4",
            }
        ],
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"block_id": "unapproved"},
        {"filename": "../video.mp4"},
        {"start": 0.2},
        {"end": 5.0},
        {"duration_seconds": 1.0},
        {"video_size_bytes": True},
        {"video_sha256": "A" * 64},
        {"image_sha256": "0" * 63},
    ],
)
def test_generated_sidecar_cannot_change_saved_approved_block_or_window(changes):
    value = generated_sidecar()
    value["shots"][0].update(changes)
    with pytest.raises(media_files.MediaFileError, match="GENERATED_PROVENANCE_MISMATCH"):
        media_files._validate_generated_sidecar(
            value,
            {"shots": [{"block_id": "hook", "start": 0.0, "end": 1.0}]},
        )


def test_cutaway_copy_requires_exact_reviewed_clip_bytes(directory, tmp_path):
    clip = tmp_path / "approved.mp4"
    clip.write_bytes(b"changed")
    generated = generated_sidecar()
    generated["shots"][0]["path"] = clip
    generated["shots"][0]["video_size_bytes"] = len(b"approved")
    generated["shots"][0]["video_sha256"] = media_files._hash(b"approved")
    with pytest.raises(media_files.MediaFileError, match="GENERATED_PROVENANCE_MISMATCH"):
        media_files._generated_timeline(
            directory,
            generated,
            {"shots": [{"block_id": "hook", "start": 0.0, "end": 1.0}]},
        )
    assert not (directory / "cutaway_0.mp4").exists()


def test_actual_generated_cutaway_composition_preserves_speech_text_and_disclosure(
    directory,
    synthetic_clips,
    tmp_path,
):
    ffmpeg = shutil.which("ffmpeg")
    fixture_speech, presenter = tmp_path / "fixture.mp3", tmp_path / "presenter.mp4"
    for command in (
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:a",
            "libmp3lame",
            "-ar",
            "44100",
            str(fixture_speech),
        ],
        [
            "-f",
            "lavfi",
            "-i",
            "color=c=white:s=1080x1920:r=24:d=1",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "2",
            "-pix_fmt",
            "yuv420p",
            str(presenter),
        ],
    ):
        subprocess.run(
            [
                ffmpeg,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-n",
                *command,
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
    script = fact_script({"path": "hook", "kind": "CREATIVE", "text": "Hola", "fact_ids": []})
    original_audio = fixture_speech.read_bytes()
    speech = media_files.store_speech(
        directory,
        SpeechResult(audio=original_audio, alignment=aligned(script["text"])),
        script["text"],
    )
    clip = tmp_path / "reviewed-cutaway.mp4"
    clip.write_bytes(synthetic_clips["normalized"])
    generated = {
        "schema_version": 1,
        "run_id": str(uuid4()),
        "manifest_hash": "d" * 64,
        "shots": [
            {
                "block_id": "hook",
                "image_sha256": "b" * 64,
                "video_sha256": media_files._hash(clip.read_bytes()),
                "video_size_bytes": clip.stat().st_size,
                "duration_seconds": 5.0,
                "path": clip,
            }
        ],
    }
    fonts = Path(__file__).parents[1] / "assets/fonts"
    requests = []
    transport = httpx.MockTransport(
        lambda request: requests.append(request)
        or httpx.Response(
            200,
            content=presenter.read_bytes(),
        )
    )
    manifest = media_files.compose(
        directory,
        "https://files.heygen.ai/fixture.mp4",
        script,
        speech,
        "a" * 64,
        fonts / "Inter-Regular.ttf",
        fonts / "Inter-Bold.ttf",
        transport=transport,
        generated=generated,
    )
    assert len(requests) == 1
    assert (directory / "speech.mp3").read_bytes() == original_audio
    assert manifest["speech_sha256"] == media_files._hash(original_audio)
    assert manifest["caption_text"] == script["text"]
    assert manifest["disclosure"] == script["disclosure"]
    assert manifest["audio_present"] is True
    assert manifest["audio_codec"] == "aac"
    sidecar = json.loads((directory / "captions.json").read_bytes())
    assert sidecar["schema_version"] == 4
    assert sidecar["script"] == script
    assert "".join(cue["text"] for cue in sidecar["cues"]) == script["text"]
    assert sidecar["generated_visuals"]["manifest_hash"] == generated["manifest_hash"]
    assert sidecar["generated_visuals"]["shots"][0]["end"] <= 1
    assert (
        media_files._hash(media_files.validate_final(directory, manifest))
        == manifest["video_sha256"]
    )
    frame = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(directory / "video.mp4"),
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=30,
    ).stdout
    with Image.open(io.BytesIO(frame)) as picture:
        # This area excludes overlays: the generated blue clip actually replaced the presenter.
        red, green, blue = picture.convert("RGB").getpixel((1000, 800))
        assert blue > 200 and red < 40 and green < 40
        # Disclosure text and panel remain present over the inserted clip.
        disclosure = picture.convert("RGB").crop(media_files.TEXT_BOXES["disclosure"])
        pixels = list(disclosure.getdata())
        assert any(min(pixel) > 200 for pixel in pixels)
        assert any(max(pixel) < 60 for pixel in pixels)
    cached = media_files.compose(
        directory,
        "https://files.heygen.ai/fixture.mp4",
        script,
        speech,
        "a" * 64,
        fonts / "Inter-Regular.ttf",
        fonts / "Inter-Bold.ttf",
        transport=transport,
        generated=generated,
    )
    assert cached == manifest and len(requests) == 1
    replacement = {**generated, "manifest_hash": "e" * 64}
    with pytest.raises(media_files.MediaFileError, match="GENERATED_PROVENANCE_MISMATCH"):
        media_files.compose(
            directory,
            "https://files.heygen.ai/fixture.mp4",
            script,
            speech,
            "a" * 64,
            fonts / "Inter-Regular.ttf",
            fonts / "Inter-Bold.ttf",
            transport=transport,
            generated=replacement,
        )
    (directory / "cutaway_0.mp4").write_bytes(b"changed")
    with pytest.raises(media_files.MediaFileError, match="MEDIA_INTEGRITY_FAILED"):
        media_files.validate_final(directory, manifest)
