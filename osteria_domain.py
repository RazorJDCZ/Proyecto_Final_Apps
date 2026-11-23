"""Pure, deterministic domain model for OsteriaFlow."""
from __future__ import annotations

from copy import deepcopy


FOOD_COURSES = ("appetizer", "main", "dessert")
COURSES = ("beverage", *FOOD_COURSES)
SERVICES = ("Almuerzo", "Cena", "Brunch")


def _item(name, description, category, course, station, price, *, limited=False, glyph="OF", tags=()):
    return {
        "name": name,
        "description": description,
        "category": category,
        "course": course,
        "station": station,
        "price": price,
        "limited": limited,
        "glyph": glyph,
        "tags": list(tags),
    }


MENU = {
    # Antipasti
    "burrata": _item("Burrata al pomodoro", "Tomates marinados, albahaca y aceite de oliva.", "antipasti", "appetizer", "cold", 16, glyph="BU", tags=("Vegetariano",)),
    "calamari": _item("Calamari fritti", "Calamar crujiente, limón y salsa arrabbiata.", "antipasti", "appetizer", "hot", 18, glyph="CF"),
    "arancini": _item("Arancini al tartufo", "Croquetas de risotto, fontina y crema de trufa.", "antipasti", "appetizer", "hot", 17, glyph="AR", tags=("Vegetariano",)),
    "carpaccio": _item("Carpaccio di manzo", "Res curada, alcaparras, rúcula y Parmigiano Reggiano.", "antipasti", "appetizer", "cold", 22, limited=True, glyph="CM", tags=("Especial",)),
    "polpo": _item("Polpo alla griglia", "Pulpo a la parrilla, papa confitada y salsa verde.", "antipasti", "appetizer", "hot", 24, limited=True, glyph="PG", tags=("Especial",)),
    # Pasta e risotto
    "tagliatelle": _item("Tagliatelle al ragù", "Pasta fresca y ragù cocido durante ocho horas.", "pasta", "main", "hot", 31, glyph="TR"),
    "ravioli_aragosta": _item("Ravioli d'aragosta", "Pasta rellena de langosta, bisque y estragón.", "pasta", "main", "hot", 39, limited=True, glyph="RA", tags=("Especial",)),
    "risotto_funghi": _item("Risotto ai funghi porcini", "Arroz carnaroli, porcini y mantequilla de parmesano.", "pasta", "main", "hot", 34, limited=True, glyph="RF", tags=("Vegetariano", "Temporada")),
    "gnocchi": _item("Gnocchi alla sorrentina", "Gnocchi de papa, tomate San Marzano y mozzarella.", "pasta", "main", "hot", 28, glyph="GS", tags=("Vegetariano",)),
    # Secondi
    "osso_buco": _item("Osso buco alla milanese", "Cocción lenta, gremolata y risotto al azafrán.", "secondi", "main", "hot", 42, limited=True, glyph="OB", tags=("Firma",)),
    "branzino": _item("Branzino arrosto", "Lubina asada, hinojo y salsa de limón.", "secondi", "main", "hot", 38, limited=True, glyph="BA", tags=("Especial",)),
    "bistecca": _item("Bistecca alla Fiorentina", "Porterhouse, romero, ajo y papas al horno.", "secondi", "main", "hot", 68, limited=True, glyph="BF", tags=("Para compartir",)),
    "pollo_marsala": _item("Pollo al Marsala", "Pollo rostizado, hongos y reducción de Marsala.", "secondi", "main", "hot", 33, glyph="PM"),
    "melanzane": _item("Melanzane alla parmigiana", "Berenjena, tomate, mozzarella y albahaca.", "secondi", "main", "hot", 29, glyph="MP", tags=("Vegetariano",)),
    # Dolci
    "tiramisu": _item("Tiramisù della casa", "Mascarpone, espresso y cacao oscuro.", "dolci", "dessert", "pastry", 14, limited=True, glyph="TI", tags=("Firma",)),
    "panna_cotta": _item("Panna cotta alla vaniglia", "Vainilla, naranja y pistacho tostado.", "dolci", "dessert", "pastry", 13, glyph="PC"),
    "cannoli": _item("Cannoli siciliani", "Ricotta dulce, naranja confitada y chocolate.", "dolci", "dessert", "pastry", 13, glyph="CS"),
    "affogato": _item("Affogato al caffè", "Gelato de vainilla y espresso doble.", "dolci", "dessert", "pastry", 11, glyph="AF", tags=("Rápido",)),
    # Vini
    "barolo": _item("Barolo Riserva", "Botella de producción limitada, Piemonte.", "vini", "beverage", "bar", 145, limited=True, glyph="BR", tags=("Reserva",)),
    "brunello": _item("Brunello di Montalcino", "Sangiovese de Toscana, elegante y estructurado.", "vini", "beverage", "bar", 128, limited=True, glyph="BM", tags=("Reserva",)),
    "prosecco": _item("Prosecco Superiore", "Espumante DOCG, pera y flores blancas.", "vini", "beverage", "bar", 52, limited=True, glyph="PS"),
    "pinot_grigio": _item("Pinot Grigio", "Copa fresca con notas cítricas y minerales.", "vini", "beverage", "bar", 14, glyph="PG"),
    # Aperitivi e cocktail
    "aperol": _item("Aperol Spritz", "Aperol, prosecco, soda y naranja.", "cocktails", "beverage", "bar", 16, glyph="AS", tags=("Aperitivo",)),
    "negroni": _item("Negroni classico", "Gin, Campari y vermut rosso.", "cocktails", "beverage", "bar", 17, glyph="NE"),
    "bellini": _item("Bellini alla pesca", "Puré de durazno blanco y prosecco.", "cocktails", "beverage", "bar", 16, glyph="BE"),
    # Analcolici e caffè
    "limonata": _item("Limonata della casa", "Limón, romero y agua con gas.", "analcolici", "beverage", "bar", 7, glyph="LI", tags=("Sin alcohol",)),
    "acqua": _item("Acqua frizzante", "Agua mineral italiana con gas, 750 ml.", "analcolici", "beverage", "bar", 6, glyph="AQ", tags=("Sin alcohol",)),
    "espresso": _item("Espresso doppio", "Mezcla italiana de tueste oscuro.", "analcolici", "beverage", "bar", 5, glyph="ED", tags=("Café",)),
}


LIMITED_IDS = tuple(item_id for item_id, item in MENU.items() if item["limited"])


def initial_state():
    return {
        "stock": {item_id: 0 for item_id in LIMITED_IDS},
        "stock_initial": {item_id: 0 for item_id in LIMITED_IDS},
        "daily_plan": {"published": False, "service": "Cena", "published_revision": None},
        "orders": {},
        "events": [],
        "revision": 0,
    }


def menu_payload():
    return [{"id": item_id, **deepcopy(item)} for item_id, item in MENU.items()]


def _event(state, kind, message, **data):
    state["revision"] += 1
    state["events"].append({"revision": state["revision"], "kind": kind, "message": message, **data})
    state["events"] = state["events"][-100:]


def _result(accepted, code, message, **data):
    return {"accepted": accepted, "code": code, "message": message, **data}


def _valid_quantity(quantity):
    return isinstance(quantity, int) and not isinstance(quantity, bool) and 0 <= quantity <= 999


def _normalise_items(items):
    if not isinstance(items, list) or not items:
        return None, "La comanda debe contener al menos un producto."
    quantities = {}
    for raw in items:
        if not isinstance(raw, dict):
            return None, "Cada producto debe ser un objeto."
        item_id, qty = raw.get("menu_id"), raw.get("qty", 1)
        if item_id not in MENU:
            return None, f"Producto desconocido: {item_id}."
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > 20:
            return None, f"Cantidad inválida para {MENU[item_id]['name']}."
        quantities[item_id] = quantities.get(item_id, 0) + qty
    return quantities, None


def _stock_summary(state):
    return {
        item_id: {
            "initial": state["stock_initial"][item_id],
            "available": state["stock"][item_id],
            "sold": max(0, state["stock_initial"][item_id] - state["stock"][item_id]),
        }
        for item_id in LIMITED_IDS
    }


def apply_operation(current, op, args):
    """Apply one command or local read and return ``(new_state, result)``."""
    state = deepcopy(current)
    args = args or {}

    if op == "reset_demo":
        state = initial_state()
        _event(state, "system_reset", "La jornada de demostración fue reiniciada.")
        return state, _result(True, "reset", "Jornada reiniciada.", revision=state["revision"])

    if op == "configure_daily_stock":
        stocks = args.get("stocks")
        service = str(args.get("service", "Cena")).strip().title()
        if service not in SERVICES:
            return state, _result(False, "invalid_service", "El servicio debe ser Almuerzo, Cena o Brunch.")
        if not isinstance(stocks, dict) or not stocks:
            return state, _result(False, "invalid_stock_plan", "Debes incluir al menos un producto limitado.")
        unknown = [item_id for item_id in stocks if item_id not in LIMITED_IDS]
        invalid = [item_id for item_id, quantity in stocks.items() if not _valid_quantity(quantity)]
        if unknown or invalid:
            return state, _result(False, "invalid_stock_plan", "El plan contiene productos o cantidades inválidas.", unknown=unknown, invalid=invalid)
        for item_id, quantity in stocks.items():
            state["stock"][item_id] = quantity
            state["stock_initial"][item_id] = quantity
        state["daily_plan"] = {"published": True, "service": service, "published_revision": state["revision"] + 1}
        _event(state, "daily_stock_published", f"Disponibilidad de {service.lower()} publicada para {len(stocks)} productos.", service=service, products=len(stocks))
        return state, _result(True, "daily_stock_published", f"Disponibilidad de {service.lower()} publicada.", service=service, products=len(stocks), stock_summary=_stock_summary(state), revision=state["revision"])

    if op == "set_stock":
        item_id, quantity = args.get("item_id"), args.get("quantity")
        if item_id not in MENU or not MENU[item_id]["limited"]:
            return state, _result(False, "not_limited", "El producto no administra stock limitado.")
        if not _valid_quantity(quantity):
            return state, _result(False, "invalid_quantity", "La cantidad debe estar entre 0 y 999.")
        state["stock"][item_id] = quantity
        state["stock_initial"][item_id] = quantity
        state["daily_plan"]["published"] = True
        state["daily_plan"]["published_revision"] = state["revision"] + 1
        _event(state, "stock_updated", f"Stock de {MENU[item_id]['name']} actualizado a {quantity}.", item_id=item_id, quantity=quantity)
        return state, _result(True, "stock_updated", "Stock actualizado.", item_id=item_id, quantity=quantity, stock_summary=_stock_summary(state)[item_id], revision=state["revision"])

    if op == "submit_order":
        order_id = str(args.get("order_id", "")).strip()
        table = str(args.get("table", "")).strip()
        waiter = str(args.get("waiter", "")).strip()
        if not order_id or not table or not waiter:
            return state, _result(False, "missing_fields", "Faltan mesa, mesero u order_id.")
        if order_id in state["orders"]:
            return state, _result(False, "order_exists", "La comanda ya existe.", order_id=order_id)
        quantities, error = _normalise_items(args.get("items"))
        if error:
            return state, _result(False, "invalid_items", error)
        shortages = []
        for item_id, qty in quantities.items():
            if MENU[item_id]["limited"] and state["stock"][item_id] < qty:
                shortages.append({"item_id": item_id, "name": MENU[item_id]["name"], "requested": qty, "available": state["stock"][item_id]})
        if shortages:
            _event(state, "order_rejected", f"Comanda {order_id} rechazada por stock insuficiente.", order_id=order_id)
            return state, _result(False, "stock_insufficient", "No hay stock suficiente para confirmar la comanda.", order_id=order_id, shortages=shortages, revision=state["revision"])

        lines = []
        for index, (item_id, qty) in enumerate(quantities.items(), start=1):
            item = MENU[item_id]
            if item["limited"]:
                state["stock"][item_id] -= qty
            lines.append({
                "line_id": f"{order_id}-L{index}",
                "menu_id": item_id,
                "name": item["name"],
                "category": item["category"],
                "course": item["course"],
                "station": item["station"],
                "qty": qty,
                "status": "held",
            })
        food_courses = [course for course in FOOD_COURSES if any(line["course"] == course for line in lines)]
        released = []
        if any(line["course"] == "beverage" for line in lines):
            released.append("beverage")
        if food_courses:
            released.append(food_courses[0])
        for line in lines:
            if line["course"] in released:
                line["status"] = "queued"
        first_course = food_courses[0] if food_courses else "beverage"
        order = {
            "order_id": order_id,
            "table": table,
            "waiter": waiter,
            "guest_count": max(1, min(20, int(args.get("guest_count", 2)))) if str(args.get("guest_count", 2)).isdigit() else 2,
            "notes": str(args.get("notes", "")).strip()[:240],
            "status": "open",
            "released_courses": released,
            "items": lines,
            "created_revision": state["revision"] + 1,
        }
        state["orders"][order_id] = order
        _event(state, "order_submitted", f"Mesa {table}: comanda {order_id} enviada; bebidas y primer tiempo liberados.", order_id=order_id, table=table, course=first_course)
        return state, _result(True, "order_submitted", "Comanda confirmada y stock reservado.", order_id=order_id, first_course=first_course, released_courses=deepcopy(released), stock=deepcopy(state["stock"]), revision=state["revision"])

    if op == "fire_course":
        order_id, course = args.get("order_id"), args.get("course")
        order = state["orders"].get(order_id)
        if not order:
            return state, _result(False, "not_found", "Comanda no encontrada.")
        if order["status"] != "open":
            return state, _result(False, "order_closed", "La comanda no está abierta.")
        available = [candidate for candidate in FOOD_COURSES if any(line["course"] == candidate for line in order["items"])]
        released_food = [candidate for candidate in order["released_courses"] if candidate in FOOD_COURSES]
        expected = available[len(released_food)] if len(released_food) < len(available) else None
        if course != expected:
            return state, _result(False, "invalid_course_transition", "El tiempo solicitado no es el siguiente de la comanda.", expected=expected)
        for line in order["items"]:
            if line["course"] == course and line["status"] == "held":
                line["status"] = "queued"
        order["released_courses"].append(course)
        _event(state, "course_fired", f"Mesa {order['table']}: {course} enviado a cocina.", order_id=order_id, table=order["table"], course=course)
        return state, _result(True, "course_fired", "Tiempo enviado a cocina.", order_id=order_id, course=course, revision=state["revision"])

    if op == "mark_item":
        order_id, line_id, target = args.get("order_id"), args.get("line_id"), args.get("status")
        order = state["orders"].get(order_id)
        if not order:
            return state, _result(False, "not_found", "Comanda no encontrada.")
        line = next((item for item in order["items"] if item["line_id"] == line_id), None)
        if not line:
            return state, _result(False, "line_not_found", "Producto no encontrado.")
        transitions = {"queued": "preparing", "preparing": "ready", "ready": "served"}
        if transitions.get(line["status"]) != target:
            return state, _result(False, "invalid_item_transition", "El cambio de estado no es válido.", current=line["status"], expected=transitions.get(line["status"]))
        line["status"] = target
        if all(item["status"] == "served" for item in order["items"]):
            order["status"] = "completed"
        _event(state, "item_status", f"{line['name']} de mesa {order['table']}: {target}.", order_id=order_id, line_id=line_id, status=target, station=line["station"])
        return state, _result(True, "item_status", "Estado de preparación actualizado.", order_id=order_id, line_id=line_id, status=target, order_status=order["status"], revision=state["revision"])

    if op == "cancel_order":
        order_id = args.get("order_id")
        order = state["orders"].get(order_id)
        if not order:
            return state, _result(False, "not_found", "Comanda no encontrada.")
        if order["status"] != "open":
            return state, _result(False, "order_closed", "La comanda ya fue cerrada.")
        if any(item["status"] in {"preparing", "ready", "served"} for item in order["items"]):
            return state, _result(False, "already_in_kitchen", "No se puede cancelar una comanda en preparación.")
        for line in order["items"]:
            if MENU[line["menu_id"]]["limited"]:
                item_id = line["menu_id"]
                state["stock"][item_id] = min(state["stock_initial"][item_id], state["stock"][item_id] + line["qty"])
        order["status"] = "cancelled"
        _event(state, "order_cancelled", f"Comanda {order_id} cancelada; el stock fue restaurado.", order_id=order_id)
        return state, _result(True, "order_cancelled", "Comanda cancelada y stock restaurado.", order_id=order_id, stock=deepcopy(state["stock"]), revision=state["revision"])

    if op == "dashboard":
        return state, deepcopy(state)
    if op == "availability":
        return state, {"stock": deepcopy(state["stock"]), "stock_initial": deepcopy(state["stock_initial"]), "stock_summary": _stock_summary(state), "daily_plan": deepcopy(state["daily_plan"]), "revision": state["revision"]}
    if op == "get_order":
        return state, {"order": deepcopy(state["orders"].get(args.get("order_id"))), "revision": state["revision"]}
    if op == "kitchen_queue":
        tickets = []
        for order in state["orders"].values():
            if order["status"] in {"cancelled", "completed"}:
                continue
            for line in order["items"]:
                if line["status"] not in {"held", "served"}:
                    tickets.append({"order_id": order["order_id"], "table": order["table"], "waiter": order["waiter"], "guest_count": order.get("guest_count", 2), **deepcopy(line)})
        tickets.sort(key=lambda item: (item["station"], item["course"], item["order_id"], item["line_id"]))
        return state, {"tickets": tickets, "revision": state["revision"]}
    raise ValueError(f"operación desconocida: {op}")
