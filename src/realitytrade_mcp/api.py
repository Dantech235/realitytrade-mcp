"""The only file that talks to RealityTrade over HTTP.

It sends GET requests and nothing else, with no login, so it can only ever see public data.
Every failure becomes a ToolError with a plain sentence, because the reader of the error is an AI model
that needs to know what to do next.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

DEFAULT_BASE_URL = "https://realitytrade.pages.dev/api/v1"
TIMEOUT_SECONDS = 15.0


class RealityTradeApi:
    def __init__(self, base_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        # `transport` lets the tests swap the real internet for fake answers.
        self._base_url = (base_url or os.environ.get("REALITYTRADE_API_URL") or DEFAULT_BASE_URL).rstrip("/")
        self._transport = transport

    async def get(self, path: str, **params: str | int | None) -> Any:
        query = {key: value for key, value in params.items() if value not in (None, "")}
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=self._transport) as client:
                response = await client.get(f"{self._base_url}{path}", params=query)
        except httpx.TimeoutException as exc:
            raise ToolError("RealityTrade took too long to answer. Try again in a moment.") from exc
        except httpx.HTTPError as exc:
            raise ToolError("Could not reach RealityTrade. Check the internet connection.") from exc

        if response.status_code == 404:
            raise ToolError("RealityTrade has nothing with that name. Search first to get the exact slug.")
        if response.status_code == 429:
            raise ToolError("Too many requests to RealityTrade. Wait a minute before trying again.")
        if response.status_code in (400, 401, 403):
            raise ToolError(_api_message(response))
        if response.status_code != 200:
            raise ToolError(f"RealityTrade returned an error (HTTP {response.status_code}). Try again later.")
        try:
            return response.json()
        except ValueError as exc:
            raise ToolError("RealityTrade sent an answer that could not be read.") from exc


def _api_message(response: httpx.Response) -> str:
    """Pull the message and field hints out of RealityTrade's error shape: {"error": {message, fields}}."""
    fallback = f"RealityTrade refused the request (HTTP {response.status_code})."
    try:
        error = response.json()["error"]
        hints = [hint for field in (error.get("fields") or {}).values() for hint in field]
        return " ".join([error["message"], *hints])
    except (ValueError, KeyError, TypeError, AttributeError):
        return fallback
