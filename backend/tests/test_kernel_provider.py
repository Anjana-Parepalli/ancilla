import socket
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import backend.app.providers.kernel as kernel_module
from backend.app.providers.kernel import KernelBrowserProvider


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("KERNEL_API_KEY", raising=False)

    with pytest.raises(ValueError, match="KERNEL_API_KEY"):
        KernelBrowserProvider()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "ftp://example.com",
        "https://127.0.0.1",
        "https://localhost",
        "https://192.168.1.1",
        "https://user:password@example.com",
        "https://example.com:8080",
    ],
)
@pytest.mark.asyncio
async def test_rejects_unsafe_urls(url):
    provider = KernelBrowserProvider(api_key="test-key")

    with pytest.raises(ValueError):
        await provider.retrieve(url)


@pytest.mark.asyncio
async def test_navigation_failure_cleans_up_session(monkeypatch):
    """A failed navigation must close Playwright and delete KERNEL session."""

    provider = KernelBrowserProvider(api_key="test-key")

    # Avoid real DNS lookups.
    monkeypatch.setattr(
        kernel_module.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("93.184.215.14", 443),
            )
        ],
    )

    # Mock the KERNEL session lifecycle.
    session = SimpleNamespace(
        session_id="fake-session",
        cdp_ws_url="wss://fake-browser",
    )

    create = AsyncMock(return_value=session)
    delete = AsyncMock()

    monkeypatch.setattr(
        provider,
        "client",
        SimpleNamespace(
            browsers=SimpleNamespace(
                create=create,
                delete_by_id=delete,
            )
        ),
    )

    # Mock Playwright navigation failure.
    page = SimpleNamespace(
        goto=AsyncMock(
            side_effect=RuntimeError("Navigation failed")
        )
    )

    browser = SimpleNamespace(
        contexts=[
            SimpleNamespace(pages=[page])
        ],
        close=AsyncMock(),
    )

    chromium = SimpleNamespace(
        connect_over_cdp=AsyncMock(return_value=browser)
    )

    class FakePlaywright:
        async def __aenter__(self):
            return SimpleNamespace(chromium=chromium)

        async def __aexit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(
        kernel_module,
        "async_playwright",
        lambda: FakePlaywright(),
    )

    # Verify failure and cleanup.
    with pytest.raises(RuntimeError, match="Navigation failed"):
        await provider.retrieve("https://example.com")

    create.assert_awaited_once()

    create.assert_awaited_once_with(
        timeout_seconds=120,
        network={
            "allowed_hosts": ["example.com"],
            "private_hosts": [],
        },
    )

    browser.close.assert_awaited_once()
    delete.assert_awaited_once_with("fake-session")