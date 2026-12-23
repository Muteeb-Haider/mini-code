"""Basic checks that hold before and after every eval task."""
from datetime import date

from shop.auth import LoginThrottle, password_problems
from shop.cache import LRUCache
from shop.cart import Cart
from shop.dates import add_business_days
from shop.events import EventBus
from shop.inventory import Inventory
from shop.pricing import domestic_invoice, export_invoice, shipping_cents
from shop.reports import median, sales_by_region, to_csv
from shop.text import slugify, truncate
from shop.users import find_user, list_users


def test_basics():
    assert list_users()["total"] == 25 and find_user(3)["name"] == "user3"
    cart = Cart()
    cart.add("tea", 300)
    assert cart.total_cents() == 300
    assert shipping_cents(100) == 499
    assert domestic_invoice([("Tea", 1000)]) == "Tea: 10.00\nTax: 2.00\nTotal: 12.00"
    assert export_invoice([("Tea", 1000)]) == "Tea: 10.00\nTax: 0.00\nTotal: 10.00"
    inventory = Inventory({"tea": 5})
    inventory.reserve("tea", 2)
    assert inventory.stock["tea"] == 3
    assert add_business_days(date(2026, 1, 5), 1) == date(2026, 1, 6)
    assert slugify("Green Tea") == "green-tea" and truncate("tea", 10) == "tea"
    cache = LRUCache(2)
    cache.put("a", 1)
    assert cache.get("a") == 1
    assert to_csv([{"a": 1}]) == "a\n1\n"
    assert sales_by_region([{"region": "EU", "amount": 5}]) == {"EU": 5}
    assert median([3, 1, 2]) == 2
    assert password_problems("Passw0rdX") == [] and not LoginThrottle().is_locked("ann")
    seen = []
    bus = EventBus()
    bus.subscribe("sold", seen.append)
    assert bus.publish("sold", 1) == 1 and seen == [1]
