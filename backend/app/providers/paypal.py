import os
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import requests

from backend.app.domain.checkout import PurchaseManifest


def extract_sandbox_approval_url(order: dict) -> str:
    """Return a validated PayPal Sandbox buyer approval URL."""

    links = order.get("links", [])

    if not isinstance(links, list):
        raise ValueError("Invalid PayPal order links")

    for link in links:
        if not isinstance(link, dict):
            continue

        if link.get("rel") not in {"approve", "payer-action"}:
            continue

        url = link.get("href")

        if not isinstance(url, str):
            continue

        parsed = urlsplit(url)

        if (
            parsed.scheme != "https"
            or parsed.hostname != "www.sandbox.paypal.com"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
        ):
            raise ValueError("Untrusted PayPal approval URL")

        return url

    raise ValueError("PayPal returned no buyer approval URL")

def validate_approved_order(
    order: dict,
    manifest: PurchaseManifest,
    expected_order_id: str,
) -> None:
    """Verify PayPal approval against trusted purchase terms."""

    if order.get("id") != expected_order_id:
        raise ValueError("PayPal order identity mismatch")

    if order.get("status") != "APPROVED":
        raise ValueError("PayPal order has not been approved")

    units = order.get("purchase_units")

    if not isinstance(units, list) or len(units) != 1:
        raise ValueError("Unexpected PayPal purchase units")

    unit = units[0]

    if not isinstance(unit, dict):
        raise ValueError("Invalid PayPal purchase unit")

    if unit.get("reference_id") != str(manifest.manifest_id):
        raise ValueError("PayPal purchase reference mismatch")

    amount = unit.get("amount")

    if not isinstance(amount, dict):
        raise ValueError("Missing PayPal order amount")

    if amount.get("currency_code") != manifest.currency:
        raise ValueError("PayPal currency mismatch")

    try:
        actual_amount = Decimal(str(amount["value"]))
    except (KeyError, TypeError, ValueError, InvalidOperation) as error:
        raise ValueError("Invalid PayPal order amount") from error

    if actual_amount != manifest.total:
        raise ValueError("PayPal order amount mismatch")

def validate_capture_result(
    result: dict,
    manifest: PurchaseManifest,
    expected_order_id: str,
) -> str:
    """Validate a completed Sandbox capture and return its capture ID."""

    if result.get("id") != expected_order_id:
        raise ValueError("PayPal capture order identity mismatch")

    if result.get("status") != "COMPLETED":
        raise ValueError("PayPal order capture is not completed")

    units = result.get("purchase_units")

    if not isinstance(units, list) or len(units) != 1:
        raise ValueError("Unexpected capture purchase units")

    unit = units[0]

    if not isinstance(unit, dict):
        raise ValueError("Invalid capture purchase unit")

    if unit.get("reference_id") != str(manifest.manifest_id):
        raise ValueError("Capture purchase reference mismatch")

    payments = unit.get("payments")

    if not isinstance(payments, dict):
        raise ValueError("Missing PayPal capture payments")

    captures = payments.get("captures")

    if not isinstance(captures, list) or len(captures) != 1:
        raise ValueError("Expected exactly one PayPal capture")

    capture = captures[0]

    if not isinstance(capture, dict):
        raise ValueError("Invalid PayPal capture record")

    if capture.get("status") != "COMPLETED":
        raise ValueError("PayPal capture is not completed")

    capture_id = capture.get("id")

    if not isinstance(capture_id, str) or not capture_id:
        raise ValueError("Missing PayPal capture ID")

    amount = capture.get("amount")

    if not isinstance(amount, dict):
        raise ValueError("Missing PayPal capture amount")

    if amount.get("currency_code") != manifest.currency:
        raise ValueError("PayPal capture currency mismatch")

    try:
        captured_amount = Decimal(str(amount["value"]))
    except (KeyError, TypeError, ValueError, InvalidOperation) as error:
        raise ValueError("Invalid PayPal capture amount") from error

    if captured_amount != manifest.total:
        raise ValueError("PayPal captured amount mismatch")

    return capture_id

class PayPalSandboxClient:
    """Low-level PayPal Sandbox API client. No payment authorization."""

    BASE_URL = "https://api-m.sandbox.paypal.com"

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        session: requests.Session | None = None,
    ):
        if os.getenv("PAYPAL_ENV", "sandbox") != "sandbox":
            raise ValueError("Only PayPal Sandbox is supported")

        self.client_id = client_id or os.getenv("PAYPAL_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("PAYPAL_CLIENT_SECRET")

        if not self.client_id or not self.client_secret:
            raise ValueError("PayPal Sandbox credentials are missing")

        self.session = session or requests.Session()

    def get_access_token(self) -> str:
        """Authenticate using PayPal OAuth 2.0 client credentials."""

        response = self.session.post(
            f"{self.BASE_URL}/v1/oauth2/token",
            auth=(self.client_id, self.client_secret),
            data={"grant_type": "client_credentials"},
            headers={"Accept": "application/json"},
            timeout=15,
        )
        response.raise_for_status()

        data = response.json()
        token = data.get("access_token")

        if not isinstance(token, str) or not token:
            raise ValueError("PayPal returned no valid access token")

        return token


    def create_order(
        self,
        manifest: PurchaseManifest,
    ) -> dict:
        """Create a Sandbox order from trusted purchase terms.

        The caller must validate the persisted manifest and
        checkout authorization before invoking this method.
        """

        token = self.get_access_token()

        response = self.session.post(
            f"{self.BASE_URL}/v2/checkout/orders",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "PayPal-Request-Id": str(manifest.manifest_id),
            },
            json={
                "intent": "CAPTURE",
                "purchase_units": [
                    {
                        "reference_id": str(manifest.manifest_id),
                        "description": manifest.product_title[:127],
                        "amount": {
                            "currency_code": manifest.currency,
                            "value": f"{manifest.total:.2f}",
                        },
                    }
                ],
                "payment_source": {
                    "paypal": {
                        "experience_context": {
                            "return_url": "http://127.0.0.1:8000/?paypal_return=1",
                            "cancel_url": "http://127.0.0.1:8000/?paypal_cancel=1",
                            "user_action": "PAY_NOW",
                        }
                    }
                },
            },
            timeout=20,
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            raise ValueError("Invalid PayPal order response")

        order_id = data.get("id")
        status = data.get("status")

        if not isinstance(order_id, str) or not order_id:
            raise ValueError("PayPal returned no order ID")

        if status not in {"CREATED", "PAYER_ACTION_REQUIRED"}:
            raise ValueError(
                f"Unexpected PayPal order status: {status}"
            )

        return data


    def get_order(self, order_id: str) -> dict:
        """Retrieve a PayPal Sandbox order without capturing payment."""

        if not order_id or not order_id.isascii() or not all(
            character.isalnum() or character in "-_"
            for character in order_id
        ):
            raise ValueError("Invalid PayPal order ID")

        token = self.get_access_token()

        response = self.session.get(
            f"{self.BASE_URL}/v2/checkout/orders/{order_id}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            timeout=20,
        )

        response.raise_for_status()
        data = response.json()

        if not isinstance(data, dict):
            raise ValueError("Invalid PayPal order response")

        if data.get("id") != order_id:
            raise ValueError("PayPal order identity mismatch")

        return data


    def capture_order(
        self,
        order_id: str,
        manifest: PurchaseManifest,
    ) -> dict:
        """Capture an approved Sandbox order.

        The caller must verify the order against the persisted
        manifest before invoking this method.
        """

        if not order_id or not order_id.isascii() or not all(
            character.isalnum() or character in "-_"
            for character in order_id
        ):
            raise ValueError("Invalid PayPal order ID")

        token = self.get_access_token()

        response = self.session.post(
            f"{self.BASE_URL}/v2/checkout/orders/{order_id}/capture",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "PayPal-Request-Id": (
                    f"capture-{manifest.manifest_id}"
                ),
            },
            json={},
            timeout=20,
        )

        response.raise_for_status()
        data = response.json()

        if not isinstance(data, dict):
            raise ValueError("Invalid PayPal capture response")

        if data.get("id") != order_id:
            raise ValueError("PayPal capture order identity mismatch")

        return data