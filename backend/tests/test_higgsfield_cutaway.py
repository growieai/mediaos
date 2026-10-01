"""Silent cutaway provider contracts, exercised without credentials or network."""

import hashlib
import json
import socket
from copy import deepcopy
from decimal import Decimal

import httpx
import pytest
from pydantic import SecretStr

from app.media_providers import HeyGen, Higgsfield, ProviderError
from app.media_providers import higgsfield_upload as uploads
from app.media_providers.higgsfield import KLING


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


SECRET = "fixture-private-secret"
FULL_KEY = f"fixture-key-id:{SECRET}"
UPLOAD_HOST = "storage.example.com"
PUBLIC_HOST = "cdn.example.com"
TOKEN = "signed-query-token"
PARAMETERS = {
    "image_url": f"https://{PUBLIC_HOST}/still.png",
    "prompt": "Gentle movement of leaves; preserve the still composition.",
    "duration": 5,
    "sound": "off",
    "cfg_scale": 0.5,
    "multi_shots": False,
}


def descriptor():
    return {
        "upload_url": f"https://{UPLOAD_HOST}/reference.png?signature={TOKEN}",
        "public_url": f"https://{PUBLIC_HOST}/reference.png",
        "content_type": "image/png",
        "upload_headers": {"Content-Type": "image/png", "x-amz-tagging": "retention=temporary"},
    }


def receipt(**changes):
    return {
        "request_id": "job-1",
        "status": "queued",
        "status_url": "https://api.higgsfield.ai/requests/job-1/status",
        "cancel_url": "https://api.higgsfield.ai/requests/job-1/cancel",
        **changes,
    }


def adapter(handler, storage_handler=None, **configuration):
    requests, storage_requests = [], []

    def api(request):
        requests.append(request)
        return handler(request)

    def storage(request):
        storage_requests.append(request)
        return (storage_handler or (lambda _: httpx.Response(200, content=b"")))(request)

    client = Higgsfield(
        api_key=SecretStr(FULL_KEY),
        transport=httpx.MockTransport(api),
        upload_transport=httpx.MockTransport(storage),
        **{"upload_hosts": (UPLOAD_HOST,), "public_hosts": (PUBLIC_HOST,), **configuration},
    )
    return client, requests, storage_requests


def test_upload_contract_forwards_returned_headers_without_api_credentials():
    client, requests, storage_requests = adapter(
        lambda _: httpx.Response(200, json=descriptor(), headers={"x-correlation-id": "upload-1"})
    )
    signed = client.create_reference_upload("image/png")
    assert TOKEN not in repr(signed) + str(signed)
    result = client.put_reference(signed, b"fixture-image-bytes")
    assert len(requests) == len(storage_requests) == 1
    assert requests[0].url == "https://api.higgsfield.ai/files/generate-upload-url"
    assert requests[0].headers["Authorization"] == f"Key {FULL_KEY}"
    assert json.loads(requests[0].content) == {"content_type": "image/png"}
    storage = storage_requests[0]
    assert storage.method == "PUT"
    assert str(storage.url) == descriptor()["upload_url"]
    assert storage.content == b"fixture-image-bytes"
    assert storage.headers["Content-Type"] == "image/png"
    assert storage.headers["x-amz-tagging"] == "retention=temporary"
    assert storage.headers["Accept-Encoding"] == "identity"
    assert "Authorization" not in storage.headers
    assert "Idempotency-Key" not in storage.headers
    assert FULL_KEY not in str(storage.headers)
    assert result.public_url == descriptor()["public_url"]
    assert result.size_bytes == len(storage.content)
    assert result.sha256 == hashlib.sha256(storage.content).hexdigest()
    assert result.request_id == "upload-1"
    assert PUBLIC_HOST not in repr(result) + str(result)


@pytest.mark.parametrize("configuration", [{"upload_hosts": ()}, {"public_hosts": ()}])
def test_upload_missing_host_configuration_fails_before_api_request(configuration):
    client, requests, storage_requests = adapter(
        lambda _: httpx.Response(200, json=descriptor()), **configuration
    )
    with pytest.raises(ProviderError, match="REFERENCE_HOST_NOT_CONFIGURED"):
        client.upload_reference(b"image", "image/png")
    assert not requests and not storage_requests


@pytest.mark.parametrize(
    "host",
    [
        "*.example.com",
        "https://storage.example.com",
        "127.0.0.1",
        "STORAGE.example.com",
        "storage.example.com.",
        "storage..example.com",
        "localhost",
    ],
)
def test_upload_host_configuration_requires_exact_public_dns_names(host):
    with pytest.raises(ProviderError, match="INVALID_REQUEST"):
        Higgsfield(api_key=SecretStr(FULL_KEY), upload_hosts=(host,))


@pytest.mark.parametrize(
    "data,mime",
    [(b"", "image/png"), (b"image", "audio/wav"), ("image", "image/png"), (b"image", None)],
)
def test_invalid_upload_input_fails_before_any_request(data, mime):
    client, requests, storage_requests = adapter(lambda _: httpx.Response(200, json=descriptor()))
    with pytest.raises(ProviderError, match="INVALID_REQUEST"):
        client.upload_reference(data, mime)
    assert not requests and not storage_requests


def test_upload_byte_limit_is_checked_before_any_request(monkeypatch):
    monkeypatch.setattr(uploads, "UPLOAD_LIMIT", 3)
    client, requests, storage_requests = adapter(lambda _: httpx.Response(200, json=descriptor()))
    with pytest.raises(ProviderError, match="INVALID_REQUEST"):
        client.upload_reference(b"four", "image/png")
    assert not requests and not storage_requests


@pytest.mark.parametrize(
    "mutation",
    [
        lambda value: value.update(upload_url="https://evil.example.com/upload"),
        lambda value: value.update(public_url="https://evil.example.com/image"),
        lambda value: value.update(upload_url=f"https://{UPLOAD_HOST}.evil.example.com/upload"),
        lambda value: value.update(upload_url=f"https://user:password@{UPLOAD_HOST}/upload"),
        lambda value: value.update(upload_url=f"https://{UPLOAD_HOST}:444/upload"),
        lambda value: value.update(public_url="https://127.0.0.1/image"),
        lambda value: value.update(content_type="image/jpeg"),
        lambda value: value.pop("upload_headers"),
        lambda value: value.update(upload_headers={"Content-Type": "image/jpeg"}),
        lambda value: value["upload_headers"].update(Authorization=f"Key {FULL_KEY}"),
        lambda value: value["upload_headers"].update(Cookie="session=private"),
        lambda value: value["upload_headers"].update(Host="evil.example.com"),
        lambda value: value["upload_headers"].update({"content-type": "image/png"}),
        lambda value: value["upload_headers"].update({"x-amz-tagging": "value\r\nInjected: bad"}),
        lambda value: value["upload_headers"].update({"x-amz-tagging": SECRET}),
        lambda value: value["upload_headers"].update({"x-amz-tagging": "x" * 16_385}),
        lambda value: value.update(public_url=f"https://{PUBLIC_HOST}/image?credential={SECRET}"),
        lambda value: value.update(
            upload_url=f"https://{UPLOAD_HOST}/image?credential=fixture-key-id%3A{SECRET}"
        ),
    ],
)
def test_unsafe_signed_descriptor_never_reaches_storage(mutation):
    value = descriptor()
    mutation(value)
    client, requests, storage_requests = adapter(
        lambda _: httpx.Response(200, json=value, headers={"x-correlation-id": "corr-1"})
    )
    with pytest.raises(ProviderError, match="INVALID_OUTPUT") as error:
        client.upload_reference(b"image", "image/png")
    assert len(requests) == 1 and not storage_requests
    assert error.value.request_id == "corr-1"
    assert FULL_KEY not in str(error.value) + repr(error.value)
    assert TOKEN not in str(error.value) + repr(error.value)


@pytest.mark.parametrize("status", [302, 307, 400, 403, 500])
def test_upload_does_not_follow_redirect_or_retry_storage(status):
    client, requests, storage_requests = adapter(
        lambda _: httpx.Response(200, json=descriptor()),
        lambda _: httpx.Response(status, headers={"Location": "https://evil.example.com/upload"}),
    )
    with pytest.raises(ProviderError, match="REFERENCE_UPLOAD_FAILED"):
        client.upload_reference(b"image", "image/png")
    assert len(requests) == len(storage_requests) == 1


@pytest.mark.parametrize(
    "headers,body", [({"Content-Encoding": "gzip"}, b"anything"), ({}, b"x" * 16_385)]
)
def test_upload_response_is_bounded(headers, body):
    client, _, storage_requests = adapter(
        lambda _: httpx.Response(200, json=descriptor()),
        lambda _: httpx.Response(200, headers=headers, content=body),
    )
    with pytest.raises(ProviderError, match="REFERENCE_UPLOAD_FAILED"):
        client.upload_reference(b"image", "image/png")
    assert len(storage_requests) == 1


def test_upload_network_failure_does_not_retry():
    def failed(request):
        raise httpx.ReadTimeout(SECRET, request=request)

    client, _, storage_requests = adapter(lambda _: httpx.Response(200, json=descriptor()), failed)
    with pytest.raises(ProviderError, match="REFERENCE_UPLOAD_FAILED") as error:
        client.upload_reference(b"image", "image/png")
    assert not error.value.retryable
    assert SECRET not in repr(error.value)
    assert len(storage_requests) == 1


def test_upload_request_id_metadata_never_exposes_credential():
    client, _, _ = adapter(
        lambda _: httpx.Response(200, json=descriptor(), headers={"x-correlation-id": SECRET}),
        lambda _: httpx.Response(200, headers={"request-id": SECRET}),
    )
    assert client.upload_reference(b"image", "image/png").request_id is None


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "224.0.0.1"]
)
def test_storage_dns_rejects_nonpublic_addresses(monkeypatch, address):
    monkeypatch.setattr(
        uploads.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))],
    )
    with pytest.raises(ProviderError, match="INVALID_OUTPUT"):
        uploads._resolve_public(UPLOAD_HOST)


def test_storage_dns_rejects_mixed_public_private_results(monkeypatch):
    monkeypatch.setattr(
        uploads.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ["8.8.8.8", "10.0.0.1"]
        ],
    )
    with pytest.raises(ProviderError, match="INVALID_OUTPUT"):
        uploads._resolve_public(UPLOAD_HOST)


def test_dns_resolution_wait_and_concurrency_are_bounded(monkeypatch):
    waits = []

    class TimeoutQueue:
        def __init__(self, **_kwargs):
            pass

        def put(self, _result):
            pass

        def get(self, *, timeout):
            waits.append(timeout)
            raise uploads.Empty

    monkeypatch.setattr(uploads, "Queue", TimeoutQueue)
    monkeypatch.setattr(uploads.socket, "getaddrinfo", lambda *_args, **_kwargs: [])
    with pytest.raises(ProviderError, match="REFERENCE_UPLOAD_FAILED"):
        uploads._resolve_public(UPLOAD_HOST)
    assert waits == [5]
    monkeypatch.setattr(uploads, "_DNS_SLOTS", uploads.BoundedSemaphore(0))
    with pytest.raises(ProviderError, match="REFERENCE_UPLOAD_FAILED"):
        uploads._resolve_public(UPLOAD_HOST)
    assert waits == [5]


def test_mutated_descriptor_cannot_leak_a_credential_in_request_metadata():
    client, _, storage_requests = adapter(lambda _: httpx.Response(200, json=descriptor()))
    signed = client.create_reference_upload("image/png")
    signed.request_id = SECRET
    with pytest.raises(ProviderError, match="INVALID_OUTPUT") as error:
        client.put_reference(signed, b"image")
    assert error.value.request_id is None
    assert not storage_requests


def test_upload_disables_environment_proxies_and_redirects(monkeypatch):
    configurations = []
    original = uploads.httpx.Client

    def checked_client(**kwargs):
        configurations.append(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(uploads.httpx, "Client", checked_client)
    client, _, _ = adapter(lambda _: httpx.Response(200, json=descriptor()))
    client.upload_reference(b"image", "image/png")
    assert len(configurations) == 2
    assert all(
        configuration["trust_env"] is False and configuration["follow_redirects"] is False
        for configuration in configurations
    )


def test_storage_connection_pins_dns_and_preserves_tls_identity(monkeypatch):
    resolved, requests = [], []

    def resolve(host):
        resolved.append(host)
        return "8.8.8.8"

    class CaptureTransport(httpx.BaseTransport):
        def handle_request(self, request):
            requests.append(request)
            return httpx.Response(200, content=b"")

    monkeypatch.setattr(uploads, "_resolve_public", resolve)
    client = Higgsfield(
        api_key=SecretStr(FULL_KEY),
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=descriptor())),
        upload_hosts=(UPLOAD_HOST,),
        public_hosts=(PUBLIC_HOST,),
        upload_transport=CaptureTransport(),
    )
    client.upload_reference(b"image", "image/png")
    assert resolved == [UPLOAD_HOST]
    assert requests[0].url.host == "8.8.8.8"
    assert requests[0].headers["Host"] == UPLOAD_HOST
    assert requests[0].extensions["sni_hostname"] == UPLOAD_HOST
    assert requests[0].url.query == f"signature={TOKEN}".encode()
    assert "Authorization" not in requests[0].headers


def test_estimate_and_keyed_submit_use_identical_silent_model_body():
    def response(request):
        return httpx.Response(
            200,
            json={"credits": "1.25", "usd": "0.50"}
            if request.url.path.startswith("/estimate/")
            else receipt(),
        )

    client, requests, _ = adapter(response)
    estimate = client.estimate(KLING, PARAMETERS)
    result = client.submit(KLING, PARAMETERS, idempotency_key="persisted-intent-key")
    assert estimate.usd == Decimal("0.50")
    assert result.request_id == "job-1" and result.status == "QUEUED"
    assert requests[0].url.path == f"/estimate/{KLING}"
    assert requests[1].url.path == f"/{KLING}"
    assert json.loads(requests[0].content) == json.loads(requests[1].content) == PARAMETERS
    assert "Idempotency-Key" not in requests[0].headers
    assert requests[1].headers["Idempotency-Key"] == "persisted-intent-key"
    assert requests[1].headers["Authorization"] == f"Key {FULL_KEY}"


@pytest.mark.parametrize(
    "key", ["", "x" * 256, "white space", "line\nbreak", "tab\tvalue", "\x7f", "é", 7]
)
def test_idempotency_key_rejected_before_request(key):
    client, requests, _ = adapter(lambda _: httpx.Response(200, json=receipt()))
    with pytest.raises(ProviderError, match="INVALID_REQUEST"):
        client.submit(KLING, PARAMETERS, idempotency_key=key)
    assert not requests


def test_visible_ascii_idempotency_key_is_preserved_exactly():
    client, requests, _ = adapter(lambda _: httpx.Response(200, json=receipt()))
    key = "intent/with:visible!punctuation"
    client.submit(KLING, PARAMETERS, idempotency_key=key)
    assert requests[0].headers["Idempotency-Key"] == key


def test_legacy_submit_keeps_no_key_single_attempt_behavior():
    client, requests, _ = adapter(
        lambda _: httpx.Response(200, json={"request_id": "job-1", "status": "queued"})
    )
    assert client.submit(KLING, PARAMETERS).request_id == "job-1"
    assert "Idempotency-Key" not in requests[0].headers


@pytest.mark.parametrize(
    "mutation",
    [
        lambda value: value.pop("status_url"),
        lambda value: value.update(status_url="https://evil.example.com/status"),
        lambda value: value.update(cancel_url="https://api.higgsfield.ai/requests/other/cancel"),
        lambda value: value.update(
            status_url="https://api.higgsfield.ai/requests/job-1/status?secret=anything"
        ),
        lambda value: value.update(
            status_url="https://user:pass@api.higgsfield.ai/requests/job-1/status"
        ),
    ],
)
def test_keyed_submit_rejects_unsafe_lifecycle_receipt(mutation):
    value = receipt()
    mutation(value)
    client, requests, _ = adapter(lambda _: httpx.Response(200, json=value))
    with pytest.raises(ProviderError, match="UNKNOWN_OUTCOME") as error:
        client.submit(KLING, PARAMETERS, idempotency_key="persisted-intent-key")
    assert error.value.request_id == "job-1"
    assert len(requests) == 1


@pytest.mark.parametrize("status", [409, 500, 503])
def test_keyed_submit_unknown_http_outcome_never_replays(status):
    client, requests, _ = adapter(lambda _: httpx.Response(status, json={"detail": SECRET}))
    with pytest.raises(ProviderError, match="UNKNOWN_OUTCOME") as error:
        client.submit(KLING, PARAMETERS, idempotency_key="persisted-intent-key")
    assert len(requests) == 1 and not error.value.retryable
    assert SECRET not in repr(error.value)


def test_explicit_recovery_reuses_same_body_and_key_without_changing_intent():
    def response(request):
        if len(requests) == 1:
            raise httpx.ReadTimeout(SECRET, request=request)
        return httpx.Response(200, json=receipt())

    client, requests, _ = adapter(response)
    with pytest.raises(ProviderError, match="UNKNOWN_OUTCOME"):
        client.submit(KLING, PARAMETERS, idempotency_key="persisted-intent-key")
    assert len(requests) == 1
    client.submit(KLING, deepcopy(PARAMETERS), idempotency_key="persisted-intent-key")
    assert requests[0].content == requests[1].content
    assert requests[0].headers["Idempotency-Key"] == requests[1].headers["Idempotency-Key"]


@pytest.mark.parametrize(
    "changes",
    [
        {"prompt": ""},
        {"prompt": " "},
        {"prompt": "x" * 2501},
        {"cfg_scale": 0.505},
        {"aspect_ratio": "9:16"},
        {"resolution": "1080p"},
        {"sound": "silent"},
        {"duration": 2},
        {"duration": 16},
        {"multi_shots": True},
    ],
)
def test_cutaway_model_parameters_are_bounded_before_request(changes):
    client, requests, _ = adapter(lambda _: httpx.Response(200, json=receipt()))
    with pytest.raises(ProviderError, match="INVALID_REQUEST"):
        client.submit(KLING, {**PARAMETERS, **changes}, idempotency_key="persisted-intent-key")
    assert not requests


def test_poll_rejects_wrong_lifecycle_url_and_retries_remain_caller_owned():
    client, requests, _ = adapter(
        lambda _: httpx.Response(200, json=receipt(status_url="https://evil.example.com/status"))
    )
    with pytest.raises(ProviderError, match="INVALID_OUTPUT"):
        client.poll("job-1")
    assert len(requests) == 1


def test_canceled_poll_returns_explicit_terminal_failure_category():
    client, requests, storage_requests = adapter(
        lambda _: httpx.Response(200, json=receipt(status="canceled"))
    )

    result = client.poll("job-1")

    assert result.request_id == "job-1"
    assert result.status == "CANCELED"
    assert result.error_category == "GENERATION_CANCELED"
    assert result.output_url is None
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert requests[0].url == "https://api.higgsfield.ai/requests/job-1/status"
    assert not storage_requests


@pytest.mark.parametrize("state", ["canceled", "cancelled"])
def test_shared_failure_category_does_not_expand_heygen_wire_states(state):
    requests = []

    def response(request):
        requests.append(request)
        return httpx.Response(200, json={"data": {"id": "job-1", "status": state}})

    client = HeyGen(SecretStr(SECRET), transport=httpx.MockTransport(response))

    with pytest.raises(ProviderError, match="INVALID_OUTPUT"):
        client.poll("job-1")

    assert len(requests) == 1
    assert requests[0].method == "GET"


def test_body_request_identifier_cannot_echo_secret():
    client, _, _ = adapter(lambda _: httpx.Response(200, json=receipt(request_id=SECRET)))
    with pytest.raises(ProviderError, match="UNKNOWN_OUTCOME") as error:
        client.submit(KLING, PARAMETERS, idempotency_key="persisted-intent-key")
    assert error.value.request_id is None
