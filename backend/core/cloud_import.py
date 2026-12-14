"""SSRF-safe Google Drive and Dropbox public share link importer."""

from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from typing import Sequence
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import httpx

from core.storage import generate_uuid_path
from core.validate import (
    CHUNK_SIZE,
    ValidatedFile,
    ValidationError,
    _FORMAT_SPECS,
    _canonical_accepts,
    _detect_ooxml_subtype,
    _resolve_initial_type,
    detect_magic_type,
    get_max_file_size_bytes,
)

_ALLOWED_HOSTS = {
    "drive.google.com",
    "drive.usercontent.google.com",
    "docs.google.com",
    "www.dropbox.com",
    "dl.dropboxusercontent.com",
}

_GDRIVE_FILE_RE = re.compile(r"/file/d/([A-Za-z0-9_-]+)")


def normalize_cloud_url(raw_url: str) -> str:
    """Normalize Google Drive / Dropbox share links into direct HTTPS download URLs."""
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValidationError(
            "Only HTTPS Google Drive or Dropbox share links are supported.",
            status_code=422,
            code="invalid_cloud_url",
        )

    host = parsed.hostname.lower()
    if host not in _ALLOWED_HOSTS:
        raise ValidationError(
            "Unsupported host. Only Google Drive and Dropbox links are allowed.",
            status_code=422,
            code="unsupported_cloud_host",
        )

    if host == "drive.google.com":
        match = _GDRIVE_FILE_RE.search(parsed.path)
        if match:
            file_id = match.group(1)
            return f"https://drive.google.com/uc?export=download&id={file_id}"
        query = parse_qs(parsed.query)
        if parsed.path == "/open" and "id" in query:
            return f"https://drive.google.com/uc?export=download&id={query['id'][0]}"

    if host == "www.dropbox.com":
        query = parse_qs(parsed.query, keep_blank_values=True)
        query["dl"] = ["1"]
        new_query = urlencode(query, doseq=True)
        return urlunparse(parsed._replace(query=new_query))

    return cleaned


def _verify_public_host(url: str) -> None:
    """Ensure hostname is allowlisted and resolves solely to public global IP addresses."""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValidationError("Invalid redirect target URL.", status_code=422, code="invalid_cloud_url")
    host = parsed.hostname.lower()
    if host not in _ALLOWED_HOSTS:
        raise ValidationError("Redirect to disallowed host blocked.", status_code=422, code="disallowed_redirect")

    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValidationError("Could not resolve cloud provider hostname.", status_code=502, code="cloud_dns_error") from exc

    for _, _, _, _, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0])
        if not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValidationError("Resolved non-public IP blocked.", status_code=422, code="ssrf_blocked")


def import_cloud_file(
    raw_url: str,
    input_dir: Path,
    accepts: Sequence[str],
) -> ValidatedFile:
    """Download a file from Google Drive or Dropbox safely with streaming size & magic checks."""
    current_url = normalize_cloud_url(raw_url)
    allowed_types = _canonical_accepts(accepts)
    max_bytes = get_max_file_size_bytes()

    with httpx.Client(timeout=30.0, follow_redirects=False) as client:
        for _ in range(5):
            _verify_public_host(current_url)
            with client.stream("GET", current_url) as resp:
                if resp.status_code in {301, 302, 303, 307, 308}:
                    location = resp.headers.get("location")
                    if not location:
                        raise ValidationError("Cloud provider returned empty redirect.", status_code=502, code="cloud_bad_redirect")
                    current_url = location
                    continue

                if resp.status_code >= 400:
                    raise ValidationError(
                        f"Cloud download failed with HTTP {resp.status_code}.",
                        status_code=502,
                        code="cloud_download_failed",
                    )

                declared_mime = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                if declared_mime == "text/html" and "html" not in allowed_types:
                    raise ValidationError(
                        "Cloud link returned an HTML page instead of a downloadable file (ensure sharing is public).",
                        status_code=422,
                        code="cloud_link_not_public",
                    )

                chunks = resp.iter_bytes(CHUNK_SIZE)
                first_chunk = next(chunks, b"")
                if not first_chunk:
                    raise ValidationError("Downloaded cloud file is empty.", status_code=400, code="empty_file")

                raw_magic = detect_magic_type(first_chunk[:4096])
                if declared_mime == "application/octet-stream" and raw_magic in allowed_types:
                    declared_mime = next(iter(_FORMAT_SPECS[raw_magic]["mimes"]))

                detected_type = _resolve_initial_type(raw_magic, declared_mime, allowed_types, "cloud_file")
                dest_path = generate_uuid_path(input_dir, _FORMAT_SPECS[detected_type]["ext"])
                total_bytes = 0

                try:
                    with dest_path.open("wb") as handle:
                        total_bytes += len(first_chunk)
                        if total_bytes > max_bytes:
                            raise ValidationError("Cloud file exceeds 25 MB limit.", status_code=413, code="file_too_large")
                        handle.write(first_chunk)
                        for chunk in chunks:
                            total_bytes += len(chunk)
                            if total_bytes > max_bytes:
                                raise ValidationError("Cloud file exceeds 25 MB limit.", status_code=413, code="file_too_large")
                            handle.write(chunk)

                    if raw_magic == "ooxml_zip":
                        ooxml_type = _detect_ooxml_subtype(dest_path)
                        if not ooxml_type or ooxml_type not in allowed_types:
                            raise ValidationError("Cloud file content does not match accepted formats.", status_code=415, code="invalid_file_signature")
                        detected_type = ooxml_type
                except Exception:
                    dest_path.unlink(missing_ok=True)
                    raise

                return ValidatedFile(
                    path=dest_path,
                    original_name=f"cloud_import.{_FORMAT_SPECS[detected_type]['ext']}",
                    detected_type=detected_type,
                    mime_type=declared_mime,
                    size_bytes=total_bytes,
                )

    raise ValidationError("Too many redirects from cloud provider.", status_code=502, code="cloud_too_many_redirects")
