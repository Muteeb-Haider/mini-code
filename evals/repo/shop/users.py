"""User accounts and listing."""

USERS = [{"id": i, "name": f"user{i}", "active": i % 5 != 0} for i in range(1, 26)]


def paginate(items: list, page: int = 1, size: int = 10) -> dict:
    """Return one page of items. Pages start at 1."""
    start = (page - 1) * size
    return {"page": page, "size": size, "total": len(items), "items": items[start : start + size]}


def list_users(page: int = 1, size: int = 10) -> dict:
    return paginate(USERS, page, size)


def find_user(user_id: int) -> dict | None:
    return next((u for u in USERS if u["id"] == user_id), None)
