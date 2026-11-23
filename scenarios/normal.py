"""Todas las operaciones, sin fallas."""
import time

from support import new_client, reset_and_seed, settle_and_finish, submit


c = new_client("normal", "manager")
reset_and_seed(c)
c.call("set_stock", item_id="barolo", quantity=3)
c.call("availability")
c.call("dashboard")
submitted = submit(c, "NORMAL-1", 12, "Mesero-1")
assert submitted["result"]["accepted"]
time.sleep(0.4)
order = c.call("get_order", order_id="NORMAL-1")["result"]["order"]
c.call("kitchen_queue")
for course in ("beverage", "appetizer", "main", "dessert"):
    if course not in order["released_courses"]:
        c.call("fire_course", order_id="NORMAL-1", course=course)
    for line in [item for item in order["items"] if item["course"] == course]:
        for status in ("preparing", "ready", "served"):
            c.call("mark_item", order_id="NORMAL-1", line_id=line["line_id"], status=status)
submit(c, "NORMAL-CANCEL", 14, "Mesero-2", [{"menu_id": "branzino", "qty": 1}])
c.call("cancel_order", order_id="NORMAL-CANCEL")
c.call("availability")
settle_and_finish(c)
