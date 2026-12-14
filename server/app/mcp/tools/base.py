"""Small things every tool module uses."""

from mcp.types import ToolAnnotations

M2_PER_HECTARE = 10_000


def read_only(title: str) -> ToolAnnotations:
    """What every tool tells the client: it changes nothing, and asking twice gives the same answer."""
    return ToolAnnotations(
        title=title, read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )


def hectares(m2: float) -> float:
    return round(m2 / M2_PER_HECTARE, 3)


def taka(amount: float) -> str:
    return f"BDT {amount:,.0f}"


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"
