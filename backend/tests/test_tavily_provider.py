import httpx
import pytest

from backend.app.providers.tavily import TavilySearchProvider


@pytest.mark.asyncio
async def test_search_returns_structured_results(monkeypatch):
    """Tavily results are converted into SearchResult objects."""

    requests = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Cubitt Power Headphones",
                        "url": (
                            "https://cubittofficial.com/"
                            "products/power-headphones"
                        ),
                        "content": "Hybrid ANC and wireless connectivity.",
                    },
                    {
                        "title": "Cubitt Power Headphones Lite",
                        "url": (
                            "https://cubittofficial.com/"
                            "products/headphones-lite"
                        ),
                        "content": "Different headphone model.",
                    },
                ]
            },
        )

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        return original_client(
            transport=httpx.MockTransport(mock_handler),
            **kwargs,
        )

    monkeypatch.setattr(
        "backend.app.providers.tavily.httpx.AsyncClient",
        mock_client,
    )

    provider = TavilySearchProvider(api_key="test-key")

    results = await provider.search(
        "Cubitt Power headphones specifications",
        max_results=2,
    )

    assert len(results) == 2
    assert results[0].title == "Cubitt Power Headphones"
    assert results[0].url.endswith("/products/power-headphones")
    assert results[0].snippet == "Hybrid ANC and wireless connectivity."

    assert len(requests) == 1
    assert requests[0].headers["Authorization"] == "Bearer test-key"


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    with pytest.raises(ValueError, match="TAVILY_API_KEY"):
        TavilySearchProvider()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query,max_results",
    [
        ("", 5),
        ("   ", 5),
        ("headphones", 0),
        ("headphones", 6),
    ],
)
async def test_invalid_search_arguments(query, max_results):
    provider = TavilySearchProvider(api_key="test-key")

    with pytest.raises(ValueError):
        await provider.search(
            query,
            max_results=max_results,
        )


@pytest.mark.asyncio
async def test_search_propagates_api_failure(monkeypatch):
    """API failures must not be mistaken for empty search results."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"detail": "Rate limit exceeded"},
        )

    original_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        return original_client(
            transport=httpx.MockTransport(mock_handler),
            **kwargs,
        )

    monkeypatch.setattr(
        "backend.app.providers.tavily.httpx.AsyncClient",
        mock_client,
    )

    provider = TavilySearchProvider(api_key="test-key")

    with pytest.raises(httpx.HTTPStatusError) as exc:
        await provider.search("Cubitt Power headphones")

    assert exc.value.response.status_code == 429