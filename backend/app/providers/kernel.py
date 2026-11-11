import ipaddress
import os
import socket
from datetime import UTC, datetime
from urllib.parse import urlsplit

from kernel import AsyncKernel
from playwright.async_api import async_playwright
from pydantic import BaseModel, Field


class RetrievedPage(BaseModel):
    url: str
    title: str
    text: str
    retrieved_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC)
    )


class SearchResult(BaseModel):
    """A potential external source discovered through web search."""

    title: str
    url: str
    snippet: str | None = None


class KernelBrowserProvider:
    """Retrieve external webpage content using a KERNEL cloud browser."""

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("KERNEL_API_KEY")

        if not self.api_key:
            raise ValueError("KERNEL_API_KEY is missing")

        self.client = AsyncKernel(api_key=self.api_key)

    async def retrieve(self, url: str) -> RetrievedPage:
        parsed = urlsplit(url)

        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("Only public HTTPS URLs are allowed")

        if parsed.username or parsed.password:
            raise ValueError("URLs containing credentials are not allowed")

        if parsed.port not in (None, 443):
            raise ValueError("Nonstandard HTTPS ports are not allowed")

        addresses = socket.getaddrinfo(
            parsed.hostname, 443, type=socket.SOCK_STREAM
        )

        if not addresses or any(
            not ipaddress.ip_address(address[4][0]).is_global
            for address in addresses
        ):
            raise ValueError("URL must resolve to public IP addresses")

        session = None

        try:
            session = await self.client.browsers.create(
                timeout_seconds=120,
                network={
                    "allowed_hosts": [parsed.hostname],
                    "private_hosts": [],
                },
            )

            async with async_playwright() as playwright:
                browser = await playwright.chromium.connect_over_cdp(
                    session.cdp_ws_url,
                    timeout=30000,
                )

                try:
                    context = browser.contexts[0]
                    page = (
                        context.pages[0]
                        if context.pages
                        else await context.new_page()
                    )

                    response = await page.goto(
                        url,
                        wait_until="domcontentloaded",
                        timeout=30000,
                    )

                    if response is None:
                        raise RuntimeError(
                            f"Navigation returned no HTTP response. Final URL: {page.url}"
                        )

                    if not response.ok:
                        raise RuntimeError(
                            f"Webpage returned HTTP {response.status}. "
                            f"Final URL: {page.url}"
                        )

                    requested = urlsplit(url)
                    actual = urlsplit(page.url)

                    if (
                        requested.scheme != actual.scheme
                        or requested.hostname != actual.hostname
                        or requested.port != actual.port
                        or requested.path.rstrip("/") != actual.path.rstrip("/")
                        or requested.query != actual.query
                    ):
                        raise ValueError(
                            f"Unexpected navigation destination: {page.url}"
                        )

                    title = await page.title()
                    main_content = page.locator("main")

                    if await main_content.count() > 0:
                        content = await main_content.first.inner_text(
                            timeout=10000
                        )
                    else:
                        content = await page.locator("body").inner_text(
                            timeout=10000
                        )

                    if not content.strip():
                        raise ValueError("Webpage content is empty")

                    return RetrievedPage(
                        url=page.url,
                        title=title,
                        text=content[:20000],
                    )

                finally:
                    await browser.close()

        finally:
            if session is not None:
                await self.client.browsers.delete_by_id(
                    session.session_id
                )