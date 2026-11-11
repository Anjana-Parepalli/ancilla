from unittest.mock import Mock

import pytest

from backend.app.providers.paypal import (
    PayPalSandboxClient,
    extract_sandbox_approval_url,
    validate_approved_order,
    validate_capture_result,
)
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


def test_accepts_sandbox_approval_url():
    url = (
        "https://www.sandbox.paypal.com/"
        "checkoutnow?token=ORDER-123"
    )

    assert extract_sandbox_approval_url(
        {"links": [{"rel": "approve", "href": url}]}
    ) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://www.sandbox.paypal.com/checkoutnow",
        "https://www.sandbox.paypal.com.evil.test/checkoutnow",
        "https://evil.test/checkoutnow",
        "https://user@www.sandbox.paypal.com/checkoutnow",
        "https://www.sandbox.paypal.com:8443/checkoutnow",
    ],
)
def test_rejects_untrusted_approval_url(url):
    with pytest.raises(ValueError, match="Untrusted"):
        extract_sandbox_approval_url(
            {"links": [{"rel": "approve", "href": url}]}
        )


def test_validates_approved_paypal_order():
    manifest = make_manifest()

    order = {
        "id": "ORDER-123",
        "status": "APPROVED",
        "purchase_units": [
            {
                "reference_id": str(manifest.manifest_id),
                "amount": {
                    "currency_code": "USD",
                    "value": "49.99",
                },
            }
        ],
    }

    validate_approved_order(
        order,
        manifest,
        "ORDER-123",
    )


@pytest.mark.parametrize(
    "change",
    [
        {"status": "CREATED"},
        {"id": "WRONG-ORDER"},
        {"purchase_units": []},
    ],
)
def test_rejects_invalid_paypal_order(change):
    manifest = make_manifest()

    order = {
        "id": "ORDER-123",
        "status": "APPROVED",
        "purchase_units": [
            {
                "reference_id": str(manifest.manifest_id),
                "amount": {
                    "currency_code": "USD",
                    "value": "49.99",
                },
            }
        ],
    }

    order.update(change)

    with pytest.raises(ValueError):
        validate_approved_order(
            order,
            manifest,
            "ORDER-123",
        )


def test_rejects_changed_paypal_amount():
    manifest = make_manifest()

    order = {
        "id": "ORDER-123",
        "status": "APPROVED",
        "purchase_units": [
            {
                "reference_id": str(manifest.manifest_id),
                "amount": {
                    "currency_code": "USD",
                    "value": "1.00",
                },
            }
        ],
    }

    with pytest.raises(ValueError, match="amount mismatch"):
        validate_approved_order(
            order,
            manifest,
            "ORDER-123",
        )


def test_capture_order_uses_stable_idempotency_key(monkeypatch):
    manifest = make_manifest()

    client, session = make_client(
        monkeypatch,
        {
            "id": "ORDER-123",
            "status": "COMPLETED",
        },
    )

    result = client.capture_order(
        "ORDER-123",
        manifest,
    )

    assert result["id"] == "ORDER-123"

    capture_call = session.post.call_args_list[1]

    assert capture_call.args[0] == (
        "https://api-m.sandbox.paypal.com/"
        "v2/checkout/orders/ORDER-123/capture"
    )

    assert capture_call.kwargs["headers"]["PayPal-Request-Id"] == (
        f"capture-{manifest.manifest_id}"
    )


def make_capture_result(manifest):
    return {
        "id": "ORDER-123",
        "status": "COMPLETED",
        "purchase_units": [
            {
                "reference_id": str(manifest.manifest_id),
                "payments": {
                    "captures": [
                        {
                            "id": "CAPTURE-123",
                            "status": "COMPLETED",
                            "amount": {
                                "currency_code": "USD",
                                "value": "49.99",
                            },
                        }
                    ]
                },
            }
        ],
    }


def test_validates_completed_capture():
    manifest = make_manifest()

    capture_id = validate_capture_result(
        make_capture_result(manifest),
        manifest,
        "ORDER-123",
    )

    assert capture_id == "CAPTURE-123"


def test_rejects_incorrect_capture_amount():
    manifest = make_manifest()
    result = make_capture_result(manifest)

    result["purchase_units"][0]["payments"]["captures"][0][
        "amount"
    ]["value"] = "1.00"

    with pytest.raises(ValueError, match="amount mismatch"):
        validate_capture_result(
            result,
            manifest,
            "ORDER-123",
        )


def test_rejects_incomplete_capture():
    manifest = make_manifest()
    result = make_capture_result(manifest)

    result["purchase_units"][0]["payments"]["captures"][0][
        "status"
    ] = "PENDING"

    with pytest.raises(ValueError, match="not completed"):
        validate_capture_result(
            result,
            manifest,
            "ORDER-123",
        )

def test_create_order_accepts_payer_action_required(monkeypatch):
    client, _ = make_client(
        monkeypatch,
        {
            "id": "ORDER-123",
            "status": "PAYER_ACTION_REQUIRED",
        },
    )

    result = client.create_order(make_manifest())

    assert result["status"] == "PAYER_ACTION_REQUIRED"