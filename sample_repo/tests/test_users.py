from users import list_users


def test_first_page_starts_at_user1():
    assert [u["id"] for u in list_users(1, 10)["items"]] == list(range(1, 11))


def test_last_page_is_partial():
    assert [u["id"] for u in list_users(3, 10)["items"]] == list(range(21, 26))
