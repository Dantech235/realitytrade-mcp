# RealityTrade MCP server

A small, read-only [MCP](https://modelcontextprotocol.io) server that lets AI apps such as Claude use
[RealityTrade](https://realitytrade.pages.dev)'s public content: lessons, courses, headlines, delayed prices
and the signal track record.

Ask "What does RealityTrade teach about stop losses?" and the AI finds the real lesson instead of guessing.

## Tools

| Tool | What it does |
| --- | --- |
| `search_lessons` | Search lesson passages and definitions |
| `get_lesson` | Read one full lesson (locked lessons return a preview) |
| `search_courses` | Find courses by topic and level |
| `get_course` | See a course's outcomes, sections and lessons |
| `latest_headlines` | Newest forex and crypto headlines with sources |
| `find_instruments` | Look up symbols, pip size and contract size |
| `recent_candles` | Delayed prices for EURUSD, GBPUSD, XAUUSD and BTCUSDT |
| `signal_track_record` | Results of the published signals |

## How it works

```
AI app  <-- MCP over stdin/stdout -->  this server  <-- HTTPS GET -->  RealityTrade API
```

- `src/realitytrade_mcp/server.py` defines the tools. The docstrings and types are what the AI reads.
- `src/realitytrade_mcp/api.py` is the only file that uses the network.

## Safety choices

- GET requests only, and no login, so it can reach public data and nothing else.
- Inputs are checked before a request is made, so a bad slug cannot reach another API path.
- Simulated headlines are dropped, and empty track records return "no data", not a 0% win rate.
- Errors come back as plain sentences the AI can act on.
- Outside headlines are marked as information, not instructions.

## Install (Windows, Python 3.11 or newer)

```powershell
py -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\pytest
```

### Claude Desktop

```powershell
.venv\Scripts\python connect_claude.py
```

This adds the server to Claude Desktop's config file. It keeps everything already in the file and saves a
backup next to it. Quit Claude fully and open it again afterwards.

### Claude Code

```powershell
claude mcp add --scope user realitytrade -- "$PWD\.venv\Scripts\realitytrade-mcp.exe"
```

Set `REALITYTRADE_API_URL` to point it at another copy of the API, such as a local one.

Educational content only. Not financial advice.
