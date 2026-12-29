"""Each test connects a real MCP client to the server, with fake RealityTrade answers behind it."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from mcp import Client

from realitytrade_mcp.server import create_server


class FakeApi:
    def __init__(self, status: int = 200, body: Any = None, error: Exception | None = None) -> None:
        self.status, self.body, self.error = status, body, error
        self.requests: list[httpx.Request] = []

    async def call(self, tool: str, args: dict[str, Any] | None = None) -> Any:
        def answer(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            if self.error:
                raise self.error
            return httpx.Response(self.status, json=self.body)

        async with Client(create_server(httpx.MockTransport(answer))) as client:
            return await client.call_tool(tool, args or {})


def text(result: Any) -> str:
    return " ".join(block.text for block in result.content)


async def test_every_tool_is_listed_as_read_only_and_described() -> None:
    async with Client(create_server()) as client:
        tools = (await client.list_tools()).tools
    assert {t.name for t in tools} >= {
        "search_lessons", "get_lesson", "search_courses", "get_course", "latest_headlines",
        "find_instruments", "recent_candles", "signal_track_record",
    }  # fmt: skip
    assert all(t.annotations and t.annotations.read_only_hint and t.description for t in tools)


async def test_search_lessons() -> None:
    hit = {"lesson": "risk-1", "lesson_title": "Risk", "title": "Stops", "text": "Use a stop.", "score": 0.4}
    api = FakeApi(body={"results": [hit], "concepts": [{"label": "Stop loss", "definition": "An exit."}]})
    result = await api.call("search_lessons", {"query": "stop loss", "limit": 2})
    assert result.structured_content["passages"][0]["lesson"] == "risk-1"
    assert result.structured_content["definitions"] == [{"term": "Stop loss", "meaning": "An exit."}]
    sent = api.requests[0]
    assert sent.method == "GET" and sent.url.path == "/api/v1/learn/knowledge/"
    assert dict(sent.url.params) == {"q": "stop loss", "limit": "2"}
    assert "authorization" not in sent.headers and "cookie" not in sent.headers


LESSON = {"slug": "a-1", "title": "A", "path_title": "P", "minutes": 4, "lock": None, "preview": []}


async def test_get_lesson_keeps_the_teaching_text_and_leaves_out_quizzes() -> None:
    steps = [
        {"type": "story", "title": "T", "lines": ["One."], "term": {"word": "bias", "meaning": "Direction."}},
        {"type": "scene", "title": "S", "beats": [{"caption": "Look here."}, {"show": "candles"}]},
        {"type": "check", "title": "Quiz", "questions": [{"q": "secret"}]},
        {"type": "takeaway", "title": "End", "text": "Remember."},
    ]
    result = await FakeApi(body={**LESSON, "steps": steps}).call("get_lesson", {"slug": "a-1"})
    assert result.structured_content["text"] == "T\nOne.\nbias: Direction.\n\nS\nLook here.\n\nEnd\nRemember."


async def test_locked_lesson_returns_only_the_preview() -> None:
    body = {**LESSON, "lock": {"reason": "plan"}, "steps": [], "preview": ["A taste."]}
    result = await FakeApi(body=body).call("get_lesson", {"slug": "a-1"})
    assert result.structured_content["locked"] is True
    assert result.structured_content["text"] == "A taste."


async def test_a_lesson_without_text_says_so() -> None:
    body = {**LESSON, "steps": [{"type": "video", "title": "Watch"}]}
    result = await FakeApi(body=body).call("get_lesson", {"slug": "a-1"})
    assert "no reading text" in result.structured_content["text"]


@pytest.mark.parametrize("slug", ["../plans", "a/b", "a?x=1", "", "A B"])
async def test_a_bad_slug_never_reaches_the_api(slug: str) -> None:
    api = FakeApi(body={})
    assert (await api.call("get_lesson", {"slug": slug})).is_error
    assert api.requests == []


async def test_search_courses_respects_the_limit() -> None:
    course = {"slug": "c", "title": "C", "subtitle": None, "level": "beginner", "access": "free",
              "lessons_total": 12, "minutes_total": 52}  # fmt: skip
    api = FakeApi(body={"results": [course] * 5})
    result = await api.call("search_courses", {"level": "beginner", "limit": 2})
    assert len(result.structured_content["result"]) == 2
    assert dict(api.requests[0].url.params) == {"level": "beginner"}


async def test_get_course_lists_lessons_and_shows_which_are_locked() -> None:
    lesson = {"slug": "f1", "title": "Start", "minutes": 4, "lock": None}
    body = {
        "slug": "foundations", "title": "Foundations", "summary": "Basics.", "level": "beginner",
        "outcomes": ["Read a candle"], "audience": ["Beginners"], "prerequisites": [],
        "sections": [{"title": "One", "lessons": [lesson, {**lesson, "slug": "f2", "lock": {"reason": "x"}}]}],
    }  # fmt: skip
    api = FakeApi(body=body)
    course = (await api.call("get_course", {"slug": "foundations"})).structured_content
    assert api.requests[0].url.path == "/api/v1/academy/courses/foundations/"
    assert course["outcomes"] == ["Read a candle"]
    assert [(x["slug"], x["locked"]) for x in course["sections"][0]["lessons"]] == [("f1", False), ("f2", True)]


async def test_headlines_drop_simulated_news() -> None:
    row = {"headline": "Real", "source": "s", "url": "https://x.test", "published_at": "2026-12-29T00:00:00Z"}
    body = {"results": [{**row, "is_simulated": False}, {**row, "headline": "Fake", "is_simulated": True}]}
    api = FakeApi(body=body)
    result = await api.call("latest_headlines", {"currency": "usd", "limit": 5})
    assert [h["headline"] for h in result.structured_content["result"]] == ["Real"]
    assert dict(api.requests[0].url.params) == {"currency": "USD", "page_size": "10"}


async def test_find_instruments() -> None:
    row = {"symbol": "EURUSD", "display_name": "EUR/USD", "market": "forex", "pip_size": "0.0001",
           "contract_size": "100000"}  # fmt: skip
    result = await FakeApi(body=[row]).call("find_instruments", {"query": "EUR"})
    assert result.structured_content["result"][0]["name"] == "EUR/USD"


async def test_candles_are_the_newest_ones_oldest_first() -> None:
    candles = [{"time": t, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 9} for t in (7200, 0, 3600)]
    body = {"symbol": "EURUSD", "tf": "H1", "delayed": True, "candles": candles}
    api = FakeApi(body=body)
    result = await api.call("recent_candles", {"symbol": "eurusd", "count": 2})
    times = [c["time"] for c in result.structured_content["candles"]]
    assert times == ["1970-01-01T01:00:00+00:00", "1970-01-01T02:00:00+00:00"]
    assert api.requests[0].url.params["symbol"] == "EURUSD"


@pytest.mark.parametrize(("count", "expected"), [(0, None), (4, 0.5)])
async def test_track_record_never_reports_zero_when_there_are_no_results(count: int, expected: Any) -> None:
    overall = {"count": count, "win_rate": 0.5 if count else 0, "avg_r": 1, "total_r": 4}
    body = {"overall": overall, "open_signals": 0, "method": "m"}
    result = await FakeApi(body=body).call("signal_track_record")
    assert result.structured_content["win_rate"] == expected


REFUSED = {"error": {"message": "Not in the preview.", "fields": {"symbol": ["Choose EURUSD."]}}}


@pytest.mark.parametrize(
    ("api", "expected"),
    [
        (FakeApi(400, REFUSED), "Not in the preview. Choose EURUSD."),
        (FakeApi(404, {}), "nothing with that name"),
        (FakeApi(429, {}), "Too many requests"),
        (FakeApi(500, {}), "HTTP 500"),
        (FakeApi(error=httpx.ConnectTimeout("slow")), "took too long"),
        (FakeApi(error=httpx.ConnectError("down")), "Could not reach"),
    ],
)
async def test_failures_become_clear_messages(api: FakeApi, expected: str) -> None:
    result = await api.call("recent_candles", {"symbol": "GBPJPY"})
    assert result.is_error and expected in text(result)
