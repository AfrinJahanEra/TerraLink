"""How an amount of taka is written in messages the server builds (activity history, errors)."""

from decimal import Decimal


def taka(value) -> str:
    """12345.5 -> "12,345.50", 12000 -> "12,000". Never scientific notation (the `:g` format turns 1234567 into
    "1.23457e+06" and 100000.50 into "100000")."""
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    text = f"{amount:,.2f}"
    return text[:-3] if text.endswith(".00") else text
