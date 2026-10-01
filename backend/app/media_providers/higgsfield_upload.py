"""Bounded signed-reference upload; no Higgsfield credential reaches storage."""

import hashlib
import ipaddress
import re
import socket
import time
from queue import Empty, Queue
from threading import BoundedSemaphore, Thread
from typing import Literal
from urllib.parse import unquote, urlsplit

import httpx
from pydantic import Field, field_validator

from app.conversion.deadline import DeadlineHTTPTransport

from .http import ProviderError, _safe_request_id, parse
from .schemas import Identifier, StrictModel, WireModel, https_url

ImageType = Literal["image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"]
IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"}
UPLOAD_LIMIT = 32_000_000
RESPONSE_LIMIT = 16_384
UPLOAD_SECONDS = 120
_DNS_SLOTS = BoundedSemaphore(4)


class SignedReferenceUpload(WireModel):
    public_url: str = Field(repr=False)
    upload_url: str = Field(repr=False)
    content_type: ImageType
    upload_headers: dict[str, str] = Field(repr=False)
    request_id: Identifier | None = None

    _urls = field_validator("public_url", "upload_url")(https_url)


class ReferenceUpload(StrictModel):
    public_url: str = Field(repr=False)
    content_type: ImageType
    size_bytes: int = Field(gt=0, le=UPLOAD_LIMIT)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_id: Identifier | None = None

    _url = field_validator("public_url")(https_url)


def exact_hosts(hosts: tuple[str, ...]) -> frozenset[str]:
    """Operator configuration names exact public DNS hosts, never wildcard suffixes."""
    if not isinstance(hosts, tuple) or len(hosts) > 20:
        raise ProviderError("INVALID_REQUEST")
    try:
        for host in hosts:
            if (
                not isinstance(host, str)
                or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?", host)
                or ".." in host
                or urlsplit(https_url(f"https://{host}/")).hostname != host
            ):
                raise ValueError()
            try:
                ipaddress.ip_address(host)
            except ValueError:
                continue
            raise ValueError()
    except (ValueError, TypeError):
        raise ProviderError("INVALID_REQUEST") from None
    return frozenset(hosts)


def _resolve_public(host: str) -> str:
    slots = _DNS_SLOTS
    if not slots.acquire(blocking=False):
        raise ProviderError("REFERENCE_UPLOAD_FAILED")
    result: Queue = Queue(maxsize=1)

    def resolve():
        try:
            result.put(socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
        except OSError:
            result.put(None)
        finally:
            slots.release()

    Thread(target=resolve, daemon=True, name="mediaos-higgsfield-upload-dns").start()
    try:
        addresses = result.get(timeout=5)
    except Empty:
        raise ProviderError("REFERENCE_UPLOAD_FAILED") from None
    if not addresses:
        raise ProviderError("REFERENCE_UPLOAD_FAILED")
    for address in addresses:
        ip = ipaddress.ip_address(str(address[4][0]))
        if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise ProviderError("INVALID_OUTPUT")
    return str(addresses[0][4][0])


class ReferenceUploader:
    def __init__(
        self,
        upload_hosts: tuple[str, ...],
        public_hosts: tuple[str, ...],
        *,
        protected_values: tuple[str, ...],
        transport: httpx.BaseTransport | None = None,
    ):
        self.upload_hosts, self.public_hosts = exact_hosts(upload_hosts), exact_hosts(public_hosts)
        self.protected_values, self.transport = protected_values, transport

    def configured(self) -> None:
        if not self.upload_hosts or not self.public_hosts:
            raise ProviderError("REFERENCE_HOST_NOT_CONFIGURED")

    def _contains_credential(self, value: str) -> bool:
        decoded = unquote(value)
        return any(
            secret and (secret in value or secret in decoded) for secret in self.protected_values
        )

    def checked(
        self, value: dict, content_type: str, request_id: str | None
    ) -> SignedReferenceUpload:
        self.configured()
        if (
            request_id is not None
            and _safe_request_id(
                request_id,
                {
                    f"protected-{index}": secret
                    for index, secret in enumerate(self.protected_values)
                },
            )
            != request_id
        ):
            raise ProviderError("INVALID_OUTPUT")
        result = parse(SignedReferenceUpload, {**value, "request_id": request_id}, request_id)
        if (
            result.content_type != content_type
            or urlsplit(result.upload_url).hostname not in self.upload_hosts
            or urlsplit(result.public_url).hostname not in self.public_hosts
            or self._contains_credential(result.upload_url)
            or self._contains_credential(result.public_url)
            or not 1 <= len(result.upload_headers) <= 32
        ):
            raise ProviderError("INVALID_OUTPUT", request_id=request_id)
        names: set[str] = set()
        total = 0
        for name, header in result.upload_headers.items():
            normalized = name.lower()
            if (
                normalized in names
                or not re.fullmatch(r"content-type|x-amz-[a-z0-9-]+", normalized)
                or not header.isascii()
                or not all(32 <= ord(character) <= 126 for character in header)
                or self._contains_credential(header)
            ):
                raise ProviderError("INVALID_OUTPUT", request_id=request_id)
            names.add(normalized)
            total += len(name) + len(header)
        if (
            total > 16_384
            or httpx.Headers(result.upload_headers).get("Content-Type") != content_type
        ):
            raise ProviderError("INVALID_OUTPUT", request_id=request_id)
        return result

    @staticmethod
    def valid_input(data: bytes, content_type: str) -> None:
        if (
            not isinstance(data, bytes)
            or not 0 < len(data) <= UPLOAD_LIMIT
            or not isinstance(content_type, str)
            or content_type not in IMAGE_TYPES
        ):
            raise ProviderError("INVALID_REQUEST")

    def put(self, upload: SignedReferenceUpload, data: bytes) -> ReferenceUpload:
        if not isinstance(upload, SignedReferenceUpload):
            raise ProviderError("INVALID_REQUEST")
        self.valid_input(data, upload.content_type)
        upload = self.checked(upload.model_dump(), upload.content_type, upload.request_id)
        request_id = upload.request_id
        try:
            parsed = urlsplit(upload.upload_url)
            host = parsed.hostname or ""
            request_url = httpx.URL(upload.upload_url)
            headers = {**upload.upload_headers, "Accept-Encoding": "identity"}
            extensions = {}
            if not isinstance(self.transport, httpx.MockTransport):
                request_url = request_url.copy_with(host=_resolve_public(host))
                headers["Host"] = host
                extensions = {"sni_hostname": host}
            started = time.monotonic()
            with httpx.Client(
                transport=self.transport or DeadlineHTTPTransport(seconds=UPLOAD_SECONDS),
                trust_env=False,
                follow_redirects=False,
                timeout=httpx.Timeout(30, connect=10, write=30, pool=5),
            ) as client:
                with client.stream(
                    "PUT", request_url, headers=headers, content=data, extensions=extensions
                ) as response:
                    raw_id = response.headers.get("request-id") or response.headers.get(
                        "x-correlation-id"
                    )
                    screened = _safe_request_id(
                        raw_id,
                        {
                            f"protected-{index}": secret
                            for index, secret in enumerate(self.protected_values)
                        },
                    )
                    request_id = screened or request_id
                    if (
                        not 200 <= response.status_code < 300
                        or response.headers.get("content-encoding", "identity").lower()
                        != "identity"
                    ):
                        raise ProviderError("REFERENCE_UPLOAD_FAILED", request_id=request_id)
                    size = 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > RESPONSE_LIMIT or time.monotonic() - started > UPLOAD_SECONDS:
                            raise ProviderError("REFERENCE_UPLOAD_FAILED", request_id=request_id)
        except ProviderError as error:
            if error.request_id is None and request_id is not None:
                raise ProviderError(error.category, error.retryable, request_id) from None
            raise
        except (httpx.HTTPError, ValueError, OSError):
            raise ProviderError("REFERENCE_UPLOAD_FAILED", request_id=request_id) from None
        return ReferenceUpload(
            public_url=upload.public_url,
            content_type=upload.content_type,
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            request_id=request_id,
        )
