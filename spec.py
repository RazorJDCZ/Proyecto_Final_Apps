"""Executable sequential specification for OsteriaFlow histories."""
from osteria_domain import apply_operation, initial_state


GUARANTEE = {
    "reset_demo": "linearizable",
    "configure_daily_stock": "linearizable",
    "set_stock": "linearizable",
    "submit_order": "linearizable",
    "fire_course": "linearizable",
    "mark_item": "linearizable",
    "cancel_order": "linearizable",
    "dashboard": "eventual",
    "availability": "eventual",
    "get_order": "eventual",
    "kitchen_queue": "eventual",
}
READS = {"dashboard", "availability", "get_order", "kitchen_queue"}
INITIAL = initial_state()


def key(op, args):
    # A confirmed order atomically touches stock and its order record.
    return "osteriaflow"


def apply(state, op, args):
    return apply_operation(state, op, args)
