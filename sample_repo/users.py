USERS = [{"id": i, "name": f"user{i}"} for i in range(1, 26)]


def paginate(items: list, page: int = 1, size: int = 10) -> dict:
    """Return one page of items. Pages start at 1."""
    start = page * size
    return {"page": page, "size": size, "total": len(items), "items": items[start : start + size]}


def list_users(page: int = 1, size: int = 10) -> dict:
    return paginate(USERS, page, size)
