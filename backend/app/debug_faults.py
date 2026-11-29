"""Test-only fault injection. Off by default. Lets us watch the real retry path without waiting for Google to misbehave."""
from __future__ import annotations

import httpx


class Fail429Transport(httpx.BaseTransport):
    """Answer the first `count` requests to `host_suffix` with HTTP 429 + Retry-After; pass everything else through."""

    def __init__(self, inner: httpx.BaseTransport, host_suffix: str, count: int, retry_after: int = 2):
        self.inner, self.host_suffix, self.remaining, self.retry_after = inner, host_suffix, count, retry_after

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if self.remaining > 0 and request.url.host.endswith(self.host_suffix):
            self.remaining -= 1
            return httpx.Response(429, headers={"Retry-After": str(self.retry_after)}, request=request,
                                  json={"error": {"code": 429, "message": "injected for testing", "status": "RESOURCE_EXHAUSTED"}})
        return self.inner.handle_request(request)
