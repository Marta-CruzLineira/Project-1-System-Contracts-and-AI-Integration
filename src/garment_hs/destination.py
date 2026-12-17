"""Destination client: POST /classifications with bounded retries."""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from .errors import ErrorCode
from .models import ClassificationRequest

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


@dataclass
class DestinationResult:
    outcome: str  # sent | duplicate | rejected
    http_status: int | None
    attempts: int
    latency_ms: int
    classification_id: str | None = None
    error_code: ErrorCode | None = None
    error_detail: str | None = None


class CustomsClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        max_retries: int = 3,
        base_delay: float = 0.5,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
        http_client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        # http_client lets tests pass FastAPI's in-process TestClient.
        self._client = http_client or httpx.Client(
            base_url=base_url, timeout=timeout, transport=transport
        )
        self._client.headers["Authorization"] = f"Bearer {api_key}"
        self.max_retries = max_retries
        self.base_delay = base_delay
        self._sleep = sleep

    def backoff(self, attempt: int) -> float:
        return self.base_delay * 2 ** (attempt - 1) + random.uniform(0, 0.25)

    def send(self, body: ClassificationRequest) -> DestinationResult:
        payload = body.model_dump(mode="json")
        start = time.monotonic()
        attempt = 0
        last_detail = ""
        while True:
            attempt += 1
            try:
                # item_id is the duplicate (idempotency) key: same item -> same key on every
                # attempt and every run, so a retry can never create a second record.
                resp = self._client.post(
                    "/classifications",
                    json=payload,
                    headers={"Idempotency-Key": body.item_id},
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                status, last_detail = None, f"{type(exc).__name__}"
            else:
                status = resp.status_code
                elapsed = int((time.monotonic() - start) * 1000)
                if status == 201:
                    return DestinationResult(
                        "sent", 201, attempt, elapsed, resp.json().get("classification_id")
                    )
                if status == 409:
                    return DestinationResult(
                        "duplicate",
                        409,
                        attempt,
                        elapsed,
                        resp.json().get("classification_id"),
                        ErrorCode.DUPLICATE_ITEM,
                        "destination: item_id exists",
                    )
                if status in (401, 403):
                    return DestinationResult(
                        "rejected",
                        status,
                        attempt,
                        elapsed,
                        None,
                        ErrorCode.DESTINATION_AUTH,
                        "credentials refused",
                    )
                if status not in RETRYABLE_STATUS:
                    return DestinationResult(
                        "rejected",
                        status,
                        attempt,
                        elapsed,
                        None,
                        ErrorCode.DESTINATION_REJECTED,
                        resp.text[:500],
                    )
                last_detail = f"HTTP {status}"
            if attempt > self.max_retries:
                return DestinationResult(
                    "rejected",
                    status,
                    attempt,
                    int((time.monotonic() - start) * 1000),
                    None,
                    ErrorCode.DESTINATION_UNAVAILABLE,
                    f"gave up after {attempt} attempts: {last_detail}",
                )
            self._sleep(self.backoff(attempt))

    def close(self) -> None:
        self._client.close()
