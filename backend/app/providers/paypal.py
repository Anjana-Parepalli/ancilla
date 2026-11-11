import os

import requests

from backend.app.domain.checkout import PurchaseManifest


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

        if status != "CREATED":
            raise ValueError(
                f"Unexpected PayPal order status: {status}"
            )

        return data