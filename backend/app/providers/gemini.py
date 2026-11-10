import os

from google import genai
from google.genai import types

from backend.app.domain.requirements import ShoppingRequirements


class GeminiClient:
    def __init__(self):
        api_key = os.getenv("MODEL_API_KEY")

        if not api_key:
            raise ValueError("MODEL_API_KEY is missing")

        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=20000,
                retry_options=types.HttpRetryOptions(
                    attempts=1,
                ),
            ),
        )

        self.model = os.getenv(
            "MODEL_NAME",
            "gemini-3.5-flash-lite",
        )

    def interpret(
        self, request: str
    ) -> ShoppingRequirements:

        response = self.client.models.generate_content(
            model=self.model,
            contents=request,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You interpret shopping requests for Ancilla, "
                    "an AI shopping assistant. Extract the user's "
                    "requirements faithfully. Distinguish mandatory "
                    "constraints from preferences. Never invent "
                    "requirements or assume a budget. Preserve "
                    "the user's intended currency. Generate a "
                    "concise search query suitable for product "
                    "discovery. Ask for clarification only when "
                    "necessary to proceed."
                ),
                response_mime_type="application/json",
                response_schema=ShoppingRequirements,
                temperature=0,
            ),
        )

        if not response.text:
            raise RuntimeError(
                "Gemini returned no structured response"
            )

        return ShoppingRequirements.model_validate_json(
            response.text
        )