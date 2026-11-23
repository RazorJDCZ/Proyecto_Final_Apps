"""Shared helpers for the five required OsteriaFlow scenarios."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import cluster  # noqa: E402
from client import Client  # noqa: E402


def new_client(scenario, name="manager", timeout=10.0):
    history = ROOT / "run" / f"{scenario}.jsonl"
    history.unlink(missing_ok=True)
    return Client(name, history, timeout=timeout)


def reset_and_seed(client, barolo=2):
    client.call("reset_demo")
    client.call(
        "configure_daily_stock",
        service="Cena",
        stocks={
            "carpaccio": 8,
            "polpo": 6,
            "ravioli_aragosta": 7,
            "risotto_funghi": 9,
            "osso_buco": 5,
            "branzino": 4,
            "bistecca": 3,
            "tiramisu": 6,
            "barolo": barolo,
            "brunello": 2,
            "prosecco": 5,
        },
    )


def submit(client, order_id, table, waiter, items=None):
    return client.call(
        "submit_order",
        order_id=order_id,
        table=str(table),
        waiter=waiter,
        notes="Escenario automatizado",
        items=items or [
            {"menu_id": "burrata", "qty": 1},
            {"menu_id": "osso_buco", "qty": 1},
            {"menu_id": "tiramisu", "qty": 1},
            {"menu_id": "limonata", "qty": 2},
        ],
    )


def leader_and_followers():
    statuses = cluster.status(cluster.load())
    leader = next(name for name, status in statuses.items() if status and status.get("role") == "leader")
    return leader, [name for name in statuses if name != leader]


def settle_and_finish(client, seconds=1.5, timeout=18.0):
    """Wait until every replica reports the same applied revision, then record finals.

    A fixed sleep made recovery scenarios flaky on slower hosts: a restarted node
    could be healthy but still installing the last committed entries.  Status
    polling is not added to the history, so the only recorded final reads are the
    three snapshots that are actually checked for convergence.
    """
    time.sleep(seconds)
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = cluster.status(cluster.load())
        healthy = [status for status in last.values() if status and status.get("ready")]
        revisions = {status.get("revision") for status in healthy}
        commits = {status.get("commit_index") for status in healthy}
        if len(healthy) == len(last) and len(revisions) == 1 and len(commits) == 1:
            break
        time.sleep(0.25)
    else:
        raise RuntimeError(f"Las réplicas no convergieron antes del timeout: {last}")
    final = client.final("dashboard")
    revisions = {node: response.get("result", {}).get("revision") for node, response in final.items()}
    print("Revisiones finales:", revisions)
    return final
