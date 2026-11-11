from unittest.mock import Mock

import pytest

from backend.app.providers.paypal import PayPalSandboxClient
from backend.tests.test_checkout import make_manifest


def make_client(monkeypatch, order_response):
    monkeypatch.setenv("PAYPAL_ENV", "sandbox")

    session = Mock()

    token_response = Mock()
    token_response.json.return_value = {
        "access_token": "test-access-token",
    }

    order_result = Mock()
    order_result.json.return_value = order_response

    session.post.side_effect = [
        token_response,
        order_result,
    ]

    client = PayPalSandboxClient(
        client_id="test-client",
        client_secret="test-secret",
        session=session,
    )

    return client, session


def test_create_order_uses_manifest_amount(monkeypatch):
    client, session = make_client(
        monkeypatch,
        {
            "id": "ORDER-123",
            "status": "CREATED",
        },
    )

    manifest = make_manifest()

    result = client.create_order(manifest)

    assert result["id"] == "ORDER-123"

    order_call = session.post.call_args_list[1]

    assert order_call.args[0] == (
        "https://api-m.sandbox.paypal.com/v2/checkout/orders"
    )

    assert order_call.kwargs["json"]["purchase_units"][0]["amount"] == {
        "currency_code": "USD",
        "value": "49.99",
    }

    assert order_call.kwargs["headers"]["PayPal-Request-Id"] == (
        str(manifest.manifest_id)
    )


def test_create_order_rejects_missing_id(monkeypatch):
    client, _ = make_client(
        monkeypatch,
        {"status": "CREATED"},
    )

    with pytest.raises(ValueError, match="no order ID"):
        client.create_order(make_manifest())


def test_create_order_rejects_unexpected_status(monkeypatch):
    client, _ = make_client(
        monkeypatch,
        {
            "id": "ORDER-123",
            "status": "COMPLETED",
        },
    )

    with pytest.raises(ValueError, match="Unexpected"):
        client.create_order(make_manifest())


def test_rejects_live_paypal_environment(monkeypatch):
    monkeypatch.setenv("PAYPAL_ENV", "live")

    with pytest.raises(ValueError, match="Sandbox"):
        PayPalSandboxClient(
            client_id="test-client",
            client_secret="test-secret",
        )