"""Discounts and shipping. All amounts are whole cents."""


def apply_discount(total_cents: int, percent: int) -> int:
    """Take a percentage off a total."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")
    return total_cents - total_cents * percent // 100


def shipping_cents(total_cents: int) -> int:
    """Flat rate, free for orders of 50.00 or more."""
    return 0 if total_cents >= 5000 else 499


def domestic_invoice(items: list[tuple[str, int]]) -> str:
    subtotal = sum(price for _, price in items)
    tax = subtotal * 20 // 100
    lines = [f"{name}: {price / 100:.2f}" for name, price in items]
    lines.append(f"Tax: {tax / 100:.2f}")
    lines.append(f"Total: {(subtotal + tax) / 100:.2f}")
    return "\n".join(lines)


def export_invoice(items: list[tuple[str, int]]) -> str:
    subtotal = sum(price for _, price in items)
    tax = subtotal * 0 // 100
    lines = [f"{name}: {price / 100:.2f}" for name, price in items]
    lines.append(f"Tax: {tax / 100:.2f}")
    lines.append(f"Total: {(subtotal + tax) / 100:.2f}")
    return "\n".join(lines)
