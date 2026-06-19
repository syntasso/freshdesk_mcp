"""Characterisation tests — lock the CURRENT behaviour of the real server
functions before the connector refactor (see issues #11, and the invariant
for #2: per-request credentials must keep producing this exact request shape).

These exercise the real `freshdesk_mcp.server` tools with httpx intercepted by
respx, asserting the request each tool sends to Freshdesk: host, path, method,
and the `Authorization: Basic base64(apikey:X)` header.

No behaviour change is introduced here — this is a regression net.
"""

import base64
import os
import sys

import httpx
import pytest
import respx

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.freshdesk_mcp import server  # noqa: E402

TEST_DOMAIN = "test.freshdesk.com"
TEST_API_KEY = "testkey"
EXPECTED_AUTH = "Basic " + base64.b64encode(b"testkey:X").decode()


@pytest.fixture(autouse=True)
def _set_credentials(monkeypatch):
    """The server reads these module globals when building each request."""
    monkeypatch.setattr(server, "FRESHDESK_DOMAIN", TEST_DOMAIN, raising=False)
    monkeypatch.setattr(server, "FRESHDESK_API_KEY", TEST_API_KEY, raising=False)


def _base_url() -> str:
    return f"https://{TEST_DOMAIN}/api/v2"


async def test_get_tickets_request_shape():
    async with respx.mock(assert_all_called=True) as mock:
        route = mock.get(f"{_base_url()}/tickets").mock(
            return_value=httpx.Response(200, json=[], headers={"link": ""})
        )
        await server.get_tickets()

    req = route.calls.last.request
    assert req.method == "GET"
    assert req.url.host == TEST_DOMAIN
    assert req.url.path == "/api/v2/tickets"
    assert req.headers["authorization"] == EXPECTED_AUTH


async def test_get_ticket_request_shape():
    async with respx.mock(assert_all_called=True) as mock:
        route = mock.get(f"{_base_url()}/tickets/123").mock(
            return_value=httpx.Response(200, json={"id": 123})
        )
        await server.get_ticket(123)

    req = route.calls.last.request
    assert req.method == "GET"
    assert req.url.path == "/api/v2/tickets/123"
    assert req.headers["authorization"] == EXPECTED_AUTH


async def test_search_tickets_request_shape():
    async with respx.mock(assert_all_called=True) as mock:
        route = mock.get(url__startswith=f"{_base_url()}/search/tickets").mock(
            return_value=httpx.Response(200, json={"results": [], "total": 0})
        )
        await server.search_tickets("status:2")

    req = route.calls.last.request
    assert req.method == "GET"
    assert req.url.path == "/api/v2/search/tickets"
    assert req.headers["authorization"] == EXPECTED_AUTH


async def test_get_ticket_conversation_request_shape():
    async with respx.mock(assert_all_called=True) as mock:
        route = mock.get(f"{_base_url()}/tickets/55/conversations").mock(
            return_value=httpx.Response(200, json=[])
        )
        await server.get_ticket_conversation(55)

    req = route.calls.last.request
    assert req.url.path == "/api/v2/tickets/55/conversations"
    assert req.headers["authorization"] == EXPECTED_AUTH


async def test_auth_header_is_basic_base64_apikey_colon_x():
    """The invariant the #2 refactor must preserve: the Authorization header is
    `Basic base64("<api-key>:X")`, derived from the caller's key. Today the key
    is a module global; after #2 it will be resolved per request — but THIS
    header format must not change.
    """
    async with respx.mock(assert_all_called=True) as mock:
        route = mock.get(f"{_base_url()}/tickets").mock(
            return_value=httpx.Response(200, json=[], headers={"link": ""})
        )
        await server.get_tickets()

    sent = route.calls.last.request.headers["authorization"]
    assert sent.startswith("Basic ")
    decoded = base64.b64decode(sent.removeprefix("Basic ")).decode()
    assert decoded == f"{TEST_API_KEY}:X"
