"""Small, intentionally conservative grammar that exposes unsupported language."""

import re
from decimal import Decimal

from pydantic import BaseModel, Field, ValidationError, model_validator

from .models import ShoppingRequest


class ShoppingRequirements(BaseModel):
    """Structured requirements extracted from a shopping request."""

    search_query: str = Field(
        description="Concise product search query for Channel3"
    )

    budget: float | None = Field(
        description="Maximum budget, if specified"
    )

    currency: str | None = Field(
        description="Currency explicitly specified or clearly implied"
    )

    hard_constraints: list[str] = Field(
        description="Requirements that must be satisfied"
    )

    preferences: list[str] = Field(
        description="Desirable qualities, ordered by importance"
    )

    clarification_needed: list[str] = Field(
        description="Questions that genuinely block product selection"
    )

    @model_validator(mode="after")
    def normalize_budget_constraints(self):
        if self.budget is None or self.currency is None:
            return self

        budget = self.budget
        currency = self.currency.upper()

        currency_symbols = {
            "USD": "$",
            "EUR": "€",
            "GBP": "£",
            "INR": "₹",
        }

        symbol = currency_symbols.get(currency)

        def is_duplicate_budget(constraint: str) -> bool:
            text = constraint.strip().lower()

            budget_pattern = re.escape(f"{budget:g}")

            amount_patterns = [
                budget_pattern,
                budget_pattern.replace(r"\.", r"(?:\.0+)?"),
            ]

            amount = "(?:" + "|".join(amount_patterns) + ")"

            currency_tokens = [re.escape(currency.lower())]

            if symbol:
                currency_tokens.append(re.escape(symbol))

            currency_pattern = "(?:" + "|".join(currency_tokens) + ")"

            price_words = (
                r"(?:under|below|less than|up to|"
                r"maximum|max|at most|within)"
            )

            patterns = [
                rf"^{price_words}\s*{currency_pattern}?\s*{amount}$",
                rf"^{price_words}\s*{amount}\s*{currency_pattern}$",
            ]

            return any(
                re.fullmatch(pattern, text)
                for pattern in patterns
            )

        self.hard_constraints = [
            constraint
            for constraint in self.hard_constraints
            if not is_duplicate_budget(constraint)
        ]

        return self

BUDGET = re.compile(
    r"\b(under|below|less than|up to|at most|no more than|budget(?: of)?)"
    r"\s*(?:usd\s*|\$\s*)?(\d+(?:\.\d{1,2})?)\s*(?:usd|dollars)?\b"
)


def parse_request(text: str) -> ShoppingRequest:
    request = ShoppingRequest(text=text)
    remainder = text.lower().strip()
    budgets = list(BUDGET.finditer(remainder))
    if len(budgets) == 1:
        match = budgets[0]
        try:
            request = ShoppingRequest(
                text=text,
                budget=Decimal(match[2]),
                budget_inclusive=match[1] not in {"under", "below", "less than"},
            )
        except ValidationError:
            request.missing_information.append("Use a positive USD budget below $10,000,000.")
        remainder = BUDGET.sub(" ", remainder)
    else:
        request.missing_information.append("Give one USD budget, for example ‘under $150’.")

    if not re.search(r"\bkeyboards?\b", remainder):
        request.missing_information.append("This first demo supports keyboards only.")

    mac = bool(re.search(r"\b(macos|mac|macbook)\b", remainder))
    windows = bool(re.search(r"\bwindows\b", remainder))
    if mac != windows:
        request.operating_system = "macos" if mac else "windows"
    else:
        request.missing_information.append("Choose one operating system: macOS or Windows.")

    wireless = bool(re.search(r"\b(wireless|bluetooth)\b", remainder))
    wired = bool(re.search(r"\bwired\b", remainder))
    if wireless and wired:
        request.missing_information.append("Specify either wireless or wired for this demo.")
    elif wired:
        request.missing_information.append(
            "Wired connectivity is not modeled yet; this demo only verifies wireless requests."
        )
    elif wireless:
        request.wireless = True
    if re.search(r"\bmechanical\b", remainder):
        request.mechanical = True

    quality = bool(re.search(r"\b(typing|quality)\b", remainder))
    value = bool(re.search(r"\b(value|cheapest|affordability|price)\b", remainder))
    if quality != value:
        request.preference = "typing_quality" if quality else "value"

    # Only grammatical glue and supported concepts are removed. Any remaining words
    # are shown to the user; a fluent-looking request must not conceal a dropped constraint.
    known = (
        r"\b(find|me|a|an|the|i|want|need|please|show|recommend|buy|for|with|and|"
        r"that|is|are|compatible|compatibility|supports|support|on|to|of|my|"
        r"prioritizing|prioritising|prioritize|prefer|preference|priority|priorities|"
        r"balanced|balance|typing|quality|value|cheapest|affordability|price|"
        r"keyboards?|macos|mac|macbook|windows|wireless|bluetooth|wired|mechanical)\b"
    )
    remainder = re.sub(known, " ", remainder)
    remainder = re.sub(r"[\s,.;:!?]+", " ", remainder).strip()
    if remainder:
        request.missing_information.append(
            f"Unrecognized or ambiguous requirement: ‘{remainder}’. "
            "Rephrase using the supported fields before comparing."
        )
    return request
