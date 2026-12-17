"""Destination client: retries, backoff, no retry on 4xx."""

import httpx
import pytest

from garment_hs.destination import CustomsClient
from garment_hs.errors import ErrorCode
from garment_hs.models import ClassificationRequest
from tests.test_mock_api import body


def request():
    return ClassificationRequest.model_validate(body())


def scripted(responses, sleeps):
    """Client whose transport replays a list of status codes or exceptions."""
    calls = []

    def handler(req: httpx.Request):
        calls.append(req)
        nxt = responses[len(calls) - 1]
        if isinstance(nxt, Exception):
            raise nxt
        payload = {"classification_id": "cls_1"} if nxt in (201, 409) else {"detail": "x"}
        return httpx.Response(nxt, json=payload)

    client = CustomsClient(
        "http://dest", "k", transport=httpx.MockTransport(handler), sleep=sleeps.append
    )
    return client, calls


def test_201_first_try(sleeps):
    client, calls = scripted([201], sleeps)
    r = client.send(request())
    assert (r.outcome, r.attempts, r.classification_id) == ("sent", 1, "cls_1")
    assert calls[0].headers["Authorization"] == "Bearer k"
    assert sleeps == []


def test_503_twice_then_201(sleeps):
    client, _ = scripted([503, 503, 201], sleeps)
    r = client.send(request())
    assert (r.outcome, r.attempts) == ("sent", 3)
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0] - 0.25  # exponential backoff with jitter
    assert 0.5 <= sleeps[0] <= 0.75 and 1.0 <= sleeps[1] <= 1.25


def test_timeout_and_connection_error_are_retried(sleeps):
    req = httpx.Request("POST", "http://dest")
    client, _ = scripted(
        [httpx.ReadTimeout("t", request=req), httpx.ConnectError("c", request=req), 429, 201],
        sleeps,
    )
    assert client.send(request()).outcome == "sent"


def test_gives_up_after_three_retries(sleeps):
    client, calls = scripted([503] * 10, sleeps)
    r = client.send(request())
    assert (r.outcome, r.error_code, r.attempts) == (
        "rejected",
        ErrorCode.DESTINATION_UNAVAILABLE,
        4,
    )
    assert len(calls) == 4 and len(sleeps) == 3


@pytest.mark.parametrize(
    "status,code",
    [
        (422, ErrorCode.DESTINATION_REJECTED),
        (400, ErrorCode.DESTINATION_REJECTED),
        (401, ErrorCode.DESTINATION_AUTH),
        (403, ErrorCode.DESTINATION_AUTH),
    ],
)
def test_no_retry_on_4xx(sleeps, status, code):
    client, calls = scripted([status, 201], sleeps)
    r = client.send(request())
    assert (r.outcome, r.error_code, len(calls)) == ("rejected", code, 1)


def test_409_is_duplicate_not_retried(sleeps):
    client, calls = scripted([409, 201], sleeps)
    r = client.send(request())
    assert (r.outcome, r.error_code, len(calls)) == ("duplicate", ErrorCode.DUPLICATE_ITEM, 1)


def test_against_mock_api_with_injected_503s(api, client, sleeps):
    api.post("/_faults", json={"fail_next": 2, "status": 503})
    r = client.send(request())
    assert (r.outcome, r.attempts) == ("sent", 3)


def test_client_sends_item_id_as_idempotency_key(sleeps):
    client, calls = scripted([503, 201], sleeps)
    assert client.send(request()).outcome == "sent"
    keys = [c.headers.get("Idempotency-Key") for c in calls]
    assert keys == [request().item_id] * 2  # same key on the retry
