import unittest

from osteria_domain import LIMITED_IDS, MENU, apply_operation, initial_state, menu_payload


def apply(state, op, **args):
    return apply_operation(state, op, args)


class DomainTests(unittest.TestCase):
    def setUp(self):
        self.state = initial_state()

    def test_limited_stock_is_reserved_atomically(self):
        self.state, _ = apply(self.state, "set_stock", item_id="barolo", quantity=1)
        self.state, first = apply(
            self.state,
            "submit_order",
            order_id="O-1",
            table="12",
            waiter="W1",
            items=[{"menu_id": "barolo", "qty": 1}],
        )
        self.state, second = apply(
            self.state,
            "submit_order",
            order_id="O-2",
            table="8",
            waiter="W2",
            items=[{"menu_id": "barolo", "qty": 1}],
        )
        self.assertTrue(first["accepted"])
        self.assertFalse(second["accepted"])
        self.assertEqual(second["code"], "stock_insufficient")
        self.assertEqual(self.state["stock"]["barolo"], 0)
        self.assertEqual(self.state["stock_initial"]["barolo"], 1)

    def test_catalog_contract_covers_food_and_beverage_sections(self):
        expected_categories = {
            "antipasti", "pasta", "secondi", "dolci",
            "vini", "cocktails", "analcolici",
        }
        self.assertEqual(len(MENU), 28)
        self.assertEqual({item["category"] for item in MENU.values()}, expected_categories)
        self.assertEqual(len(LIMITED_IDS), 11)
        self.assertEqual(len(menu_payload()), len(MENU))
        self.assertTrue(all(item["station"] in {"cold", "hot", "pastry", "bar"} for item in MENU.values()))
        self.assertTrue(all(item["course"] in {"appetizer", "main", "dessert", "beverage"} for item in MENU.values()))

    def test_daily_plan_is_published_atomically(self):
        self.state, result = apply(
            self.state,
            "configure_daily_stock",
            service="Cena",
            stocks={"barolo": 4, "osso_buco": 7, "tiramisu": 9},
        )
        self.assertTrue(result["accepted"])
        self.assertTrue(self.state["daily_plan"]["published"])
        self.assertEqual(self.state["stock"]["barolo"], 4)
        self.assertEqual(self.state["stock_initial"]["osso_buco"], 7)
        unchanged, rejected = apply(
            self.state,
            "configure_daily_stock",
            service="Cena",
            stocks={"barolo": -1, "not_a_product": 2},
        )
        self.assertFalse(rejected["accepted"])
        self.assertEqual(unchanged, self.state)

    def test_beverages_release_with_first_food_course(self):
        self.state, submitted = apply(
            self.state,
            "submit_order",
            order_id="O-BAR",
            table="11",
            waiter="W2",
            items=[
                {"menu_id": "aperol", "qty": 2},
                {"menu_id": "burrata", "qty": 1},
                {"menu_id": "tagliatelle", "qty": 1},
            ],
        )
        self.assertTrue(submitted["accepted"])
        self.assertEqual(self.state["orders"]["O-BAR"]["released_courses"], ["beverage", "appetizer"])
        statuses = {line["course"]: line["status"] for line in self.state["orders"]["O-BAR"]["items"]}
        self.assertEqual(statuses["beverage"], "queued")
        self.assertEqual(statuses["appetizer"], "queued")
        self.assertEqual(statuses["main"], "held")

    def test_order_releases_courses_in_sequence(self):
        self.state, _ = apply(self.state, "set_stock", item_id="tiramisu", quantity=2)
        self.state, submitted = apply(
            self.state,
            "submit_order",
            order_id="O-3",
            table="4",
            waiter="W1",
            items=[
                {"menu_id": "burrata", "qty": 1},
                {"menu_id": "tagliatelle", "qty": 1},
                {"menu_id": "tiramisu", "qty": 1},
            ],
        )
        self.assertEqual(submitted["first_course"], "appetizer")
        unchanged, rejected = apply(self.state, "fire_course", order_id="O-3", course="dessert")
        self.assertFalse(rejected["accepted"])
        self.assertEqual(unchanged, self.state)
        self.state, main = apply(self.state, "fire_course", order_id="O-3", course="main")
        self.state, dessert = apply(self.state, "fire_course", order_id="O-3", course="dessert")
        self.assertTrue(main["accepted"])
        self.assertTrue(dessert["accepted"])

    def test_cancel_restores_stock_once(self):
        self.state, _ = apply(self.state, "set_stock", item_id="branzino", quantity=3)
        self.state, _ = apply(
            self.state,
            "submit_order",
            order_id="O-4",
            table="3",
            waiter="W3",
            items=[{"menu_id": "branzino", "qty": 2}],
        )
        self.assertEqual(self.state["stock"]["branzino"], 1)
        self.state, cancelled = apply(self.state, "cancel_order", order_id="O-4")
        self.assertTrue(cancelled["accepted"])
        self.assertEqual(self.state["stock"]["branzino"], 3)
        self.state, repeated = apply(self.state, "cancel_order", order_id="O-4")
        self.assertFalse(repeated["accepted"])
        self.assertEqual(self.state["stock"]["branzino"], 3)

    def test_availability_reports_planned_sold_and_remaining(self):
        self.state, _ = apply(self.state, "set_stock", item_id="tiramisu", quantity=5)
        self.state, _ = apply(
            self.state,
            "submit_order",
            order_id="O-SELL",
            table="6",
            waiter="W1",
            items=[{"menu_id": "tiramisu", "qty": 2}],
        )
        _, availability = apply(self.state, "availability")
        self.assertEqual(
            availability["stock_summary"]["tiramisu"],
            {"initial": 5, "available": 3, "sold": 2},
        )

    def test_kitchen_transitions_are_monotonic(self):
        self.state, _ = apply(
            self.state,
            "submit_order",
            order_id="O-5",
            table="1",
            waiter="W2",
            items=[{"menu_id": "calamari", "qty": 1}],
        )
        line_id = self.state["orders"]["O-5"]["items"][0]["line_id"]
        unchanged, rejected = apply(self.state, "mark_item", order_id="O-5", line_id=line_id, status="ready")
        self.assertFalse(rejected["accepted"])
        self.assertEqual(unchanged, self.state)
        for status in ("preparing", "ready", "served"):
            self.state, result = apply(self.state, "mark_item", order_id="O-5", line_id=line_id, status=status)
            self.assertTrue(result["accepted"])
        self.assertEqual(self.state["orders"]["O-5"]["status"], "completed")

    def test_complete_service_closes_food_and_beverage_order(self):
        self.state, _ = apply(
            self.state,
            "submit_order",
            order_id="O-FULL",
            table="9",
            waiter="W1",
            items=[
                {"menu_id": "limonata", "qty": 2},
                {"menu_id": "burrata", "qty": 1},
                {"menu_id": "tagliatelle", "qty": 1},
                {"menu_id": "panna_cotta", "qty": 1},
            ],
        )
        order = self.state["orders"]["O-FULL"]
        for course in ("beverage", "appetizer", "main", "dessert"):
            if course not in order["released_courses"]:
                self.state, fired = apply(self.state, "fire_course", order_id="O-FULL", course=course)
                self.assertTrue(fired["accepted"])
                order = self.state["orders"]["O-FULL"]
            for line in [item for item in order["items"] if item["course"] == course]:
                for status in ("preparing", "ready", "served"):
                    self.state, moved = apply(
                        self.state,
                        "mark_item",
                        order_id="O-FULL",
                        line_id=line["line_id"],
                        status=status,
                    )
                    self.assertTrue(moved["accepted"])
                    order = self.state["orders"]["O-FULL"]
        self.assertEqual(order["status"], "completed")
        self.assertTrue(all(line["status"] == "served" for line in order["items"]))


if __name__ == "__main__":
    unittest.main()
