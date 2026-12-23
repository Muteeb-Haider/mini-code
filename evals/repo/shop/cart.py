"""Shopping cart."""


class Cart:
    def __init__(self) -> None:
        self.lines: dict[str, dict] = {}

    def add(self, sku: str, price_cents: int, quantity: int = 1) -> None:
        """Add an item. Adding the same sku again increases its quantity."""
        if quantity < 1:
            raise ValueError("quantity must be at least 1")
        if sku in self.lines:
            self.lines[sku]["quantity"] += quantity
        else:
            self.lines[sku] = {"price_cents": price_cents, "quantity": quantity}

    def remove(self, sku: str) -> None:
        self.lines.pop(sku, None)

    def total_cents(self) -> int:
        return sum(line["price_cents"] * line["quantity"] for line in self.lines.values())
