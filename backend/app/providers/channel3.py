import os

import requests

from backend.app.domain.products import Product


class Channel3Client:
    BASE_URL = "https://api.trychannel3.com/v1"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.getenv("CHANNEL3_API_KEY")

        if not self.api_key:
            raise ValueError("CHANNEL3_API_KEY is missing")

        self.session = requests.Session()
        self.session.headers.update({
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
        })

    def search(
        self,
        query: str,
        limit: int = 10,
        max_price: float | None = None,
    ) -> list[Product]:

        payload = {
            "query": query,
            "limit": limit,
        }

        if max_price is not None:
            payload["filters"] = {
                "price": {"max_price": max_price}
            }

        response = self.session.post(
            f"{self.BASE_URL}/search",
            json=payload,
            timeout=30,
        )

        response.raise_for_status()
        data = response.json()

        return [
            Product.model_validate(item)
            for item in data.get("products", [])
        ]