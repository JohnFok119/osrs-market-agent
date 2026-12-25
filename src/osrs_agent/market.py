"""Pure market math for the Grand Exchange. Integers only (roi is a rounded float)."""
from __future__ import annotations

TAX_RATE_PERCENT = 2
TAX_CAP = 5_000_000
TAX_FLOOR_PRICE = 50
# A bond bought on the Exchange cannot be sold on until 10% of its price is paid
# (OSRS Wiki, "Old school bond"), so its gap is never a real flip. The website says so too.
BOND_ID = 13190
BOND_WARNING = ("Not a real flip: a bond bought on the Grand Exchange cannot be sold on "
                "until a 10% fee is paid.")

# Source: OSRS Wiki, Category:Items_exempt_from_Grand_Exchange_tax and Grand Exchange#Convenience fee and item sink (2% tax, floor, 5M cap per item, exemptions added 29 May 2025). Names mapped to /mapping names on 2026-12-01; Energy potion listed by the wiki without a dose: all four doses assumed exempt.
EXEMPT: frozenset[str] = frozenset({
    "Ardougne teleport (tablet)", "Bass", "Bread", "Bronze arrow", "Bronze dart",
    "Cake", "Camelot teleport (tablet)", "Chisel", "Civitas illa fortis teleport",
    "Cooked chicken", "Cooked meat", "Energy potion(1)", "Energy potion(2)",
    "Energy potion(3)", "Energy potion(4)", "Falador teleport (tablet)",
    "Games necklace(8)", "Gardening trowel", "Glassblowing pipe", "Hammer",
    "Herring", "Iron arrow", "Iron dart", "Kourend castle teleport (tablet)",
    "Lobster", "Lumbridge teleport (tablet)", "Mackerel", "Meat pie", "Mind rune",
    "Needle", "Old school bond", "Pestle and mortar", "Pike", "Rake",
    "Ring of dueling(8)", "Salmon", "Saw", "Secateurs", "Seed dibber", "Shears",
    "Shrimps", "Spade", "Steel arrow", "Steel dart", "Teleport to house (tablet)",
    "Tuna", "Varrock teleport (tablet)", "Watering can",
})


def ge_tax(sell: int, item_name: str) -> int:
    """GE tax on one sale: 0 if exempt or sell < 50, else 2% rounded down, max 5M."""
    if item_name in EXEMPT or sell < TAX_FLOOR_PRICE:
        return 0
    return min(sell * TAX_RATE_PERCENT // 100, TAX_CAP)


def flip_margin(buy: int, sell: int, item_name: str) -> dict:
    tax = ge_tax(sell, item_name)
    return {"buy": buy, "sell": sell, "tax": tax, "margin": sell - buy - tax}


def roi(buy: int, sell: int, item_name: str) -> float:
    """Margin as a percent of the buy price, rounded to 1 decimal."""
    return round(flip_margin(buy, sell, item_name)["margin"] / buy * 100, 1)
