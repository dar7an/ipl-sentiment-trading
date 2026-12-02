"""Provider/model provenance helpers for decision experiments.

The metadata is deliberately non-secret: endpoints and model names are useful
for reproducibility, while API keys are never part of this contract.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, Field

from ipl_sentiment_trading.jev.types import DecideResult


class ProviderMetadata(BaseModel):
    """Non-secret provider metadata attached to a frozen decision record."""

    provider: str
    endpoint: str = ""
    requested_model: str = ""
    response_model: str = ""
    client: str = "injected"
    extra: dict[str, str] = Field(default_factory=dict)


def sanitize_endpoint(endpoint: str) -> str:
    """Remove userinfo, query strings, and fragments before endpoint logging."""
    if not endpoint:
        return ""
    try:
        parts = urlsplit(endpoint)
        if not parts.scheme or not parts.hostname:
            return _strip_unparseable_endpoint(endpoint)
        host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        netloc = host + (f":{parts.port}" if parts.port is not None else "")
        return urlunsplit((parts.scheme, netloc, parts.path, "", ""))
    except ValueError:
        return _strip_unparseable_endpoint(endpoint)


def _strip_unparseable_endpoint(endpoint: str) -> str:
    safe = endpoint.split("?", 1)[0].split("#", 1)[0]
    safe = re.sub(r"^([A-Za-z][A-Za-z0-9+.-]*://)[^/@\s]+@", r"\1", safe)
    return re.sub(r"^[^/@\s]+@", "", safe)


def _secret_field_name(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    if normalized in {"api_key", "apikey", "secret", "token", "authorization", "password"}:
        return True
    return normalized.endswith(("_api_key", "_secret", "_token", "_password"))


def redact_secret_fields(value: Any) -> Any:
    """Recursively redact secret-looking fields while preserving raw JSON shape."""
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            if isinstance(key, str) and _secret_field_name(key):
                redacted[key] = "<redacted>"
            else:
                redacted[key] = redact_secret_fields(item)
        return redacted
    if isinstance(value, list):
        return [redact_secret_fields(item) for item in value]
    if isinstance(value, tuple):
        return [redact_secret_fields(item) for item in value]
    return value


def infer_provider(endpoint: str) -> str:
    if endpoint == "https://api.typesafe.ai/v1/systemone":
        return "typesafe-systemone"
    if endpoint == "https://jevtypesafeai.com/api/v1/decide":
        return "jev-metered-proxy"
    if endpoint:
        return "custom-endpoint"
    return "unknown"


def metadata_from_client(client: Any) -> ProviderMetadata:
    """Extract non-secret metadata from a DecideClient-like object."""
    endpoint = sanitize_endpoint(str(getattr(client, "base_url", "") or ""))
    return ProviderMetadata(
        provider=infer_provider(endpoint),
        endpoint=endpoint,
        requested_model=str(getattr(client, "model", "") or ""),
        client=type(client).__name__,
    )


def metadata_from_decide(decide: Any, *, fallback_provider: str = "injected") -> ProviderMetadata:
    """Best-effort metadata for either a client method or an injected callable.

    Real clients expose `base_url` and `model`; fakes used in tests usually do
    not, so callers can still record explicit provenance rather than dropping it.
    """
    owner = getattr(decide, "__self__", decide)
    if hasattr(owner, "base_url") or hasattr(owner, "model"):
        return metadata_from_client(owner)
    name = type(owner).__name__ if owner is not None else "unknown"
    return ProviderMetadata(provider=fallback_provider, client=name)


def with_response_model(metadata: ProviderMetadata, result: DecideResult) -> ProviderMetadata:
    return metadata.model_copy(update={"response_model": result.model})
