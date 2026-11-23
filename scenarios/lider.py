"""El lider cae con dos escrituras concurrentes todavia en curso."""
import threading
import time

from support import ROOT, leader_and_followers, new_client, reset_and_seed, settle_and_finish, submit
import chaos
from client import Client


manager = new_client("lider", "manager", timeout=12)
reset_and_seed(manager, barolo=1)
old_leader, _ = leader_and_followers()
history = ROOT / "run" / "lider.jsonl"
results = []
start_gate = threading.Barrier(3)


def compete(label):
    client = Client(f"Mesero-{label}", history, timeout=12)
    start_gate.wait()
    results.append(submit(client, f"LIDER-{label}", label, f"Mesero-{label}", [{"menu_id": "barolo", "qty": 1}]))


threads = [threading.Thread(target=compete, args=(label,)) for label in ("21", "22")]
for thread in threads:
    thread.start()

# El lider demora sus AppendEntries. Los dos clientes empiezan a la vez y el
# proceso cae mientras ambas llamadas siguen pendientes, no antes de ellas.
chaos.main(["delay", old_leader, "450"])
start_gate.wait()
time.sleep(0.08)
assert all(thread.is_alive() for thread in threads), "las escrituras terminaron antes de la caida"
chaos.main(["kill", old_leader])
chaos.main(["heal"])
for thread in threads:
    thread.join()
accepted = sum(bool(result.get("result", {}).get("accepted")) for result in results)
print("Comandas aceptadas para una botella:", accepted)
assert accepted == 1
chaos.main(["start", old_leader])
settle_and_finish(manager)
