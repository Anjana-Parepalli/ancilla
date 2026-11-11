import os

import httpx

from backend.app.providers.kernel import SearchResult


class TavilySearchProvider:
    """Discover candidate external sources using Tavily Search."""

    SEARCH_URL = "https://api.tavily.com/search"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("TAVILY_API_KEY")

        if not self.api_key:
            raise ValueError("TAVILY_API_KEY is missing")

    async def search(
        self,
        query: str,
        *,
        max_results: int = 5,
        include_domains: list[str] | None = None,
    ) -> list[SearchResult]:
        if not query.strip():
            raise ValueError("Search query cannot be empty")

        if not 1 <= max_results <= 5:
            raise ValueError("max_results must be between 1 and 5")

        payload = {
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
        }

        if include_domains:
            payload["include_domains"] = include_domains

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                self.SEARCH_URL,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

            response.raise_for_status()
            data = response.json()

        return [
            SearchResult(
                title=item["title"],
                url=item["url"],
                snippet=item.get("content"),
            )
            for item in data.get("results", [])
        ]