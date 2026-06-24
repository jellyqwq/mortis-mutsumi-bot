"""Tool: search the web via DuckDuckGo."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOOL_NAME = "web_search"

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": """Search the web for information. Use this when you need
current or factual information that you cannot be sure about.
Returns a list of search results with title, URL, and snippet.
Only search for one specific query at a time.""",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to look up.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results to return (default 5, max 10).",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
}


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


def _sync_search(query: str, max_results: int = 5) -> list[SearchResult]:
    """Run search synchronously using duckduckgo-search."""
    from duckduckgo_search import DDGS

    results: list[SearchResult] = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=max_results):
            results.append(SearchResult(
                title=r.get("title", ""),
                url=r.get("href", ""),
                snippet=r.get("body", ""),
            ))
    return results


def make_web_search_executor():
    """Build an executor for the web_search tool."""

    async def execute(query: str, max_results: int = 5, **kwargs: Any) -> str:
        max_results = min(max(1, max_results), 10)

        # Run CPU-bound search in a thread pool so we don't block the event loop
        results = await asyncio.get_event_loop().run_in_executor(
            None, _sync_search, query, max_results
        )

        if not results:
            return f"No results found for: {query}"

        lines = [f"Search results for: {query}", ""]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. {r.title}")
            lines.append(f"   URL: {r.url}")
            if r.snippet:
                lines.append(f"   {r.snippet[:200]}")
            lines.append("")

        return "\n".join(lines)

    return execute
