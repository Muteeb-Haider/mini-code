"""Sales reports."""
import csv
import io


def to_csv(rows: list[dict]) -> str:
    """Write rows as CSV with a header taken from the first row."""
    if not rows:
        return ""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def sales_by_region(orders: list[dict]) -> dict[str, int]:
    """Sum order amounts for each region."""
    totals: dict[str, int] = {}
    for order in orders:
        totals[order["region"]] = totals.get(order["region"], 0) + order["amount"]
    return totals


def median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2
