"""Fuera del modelo: se pierde la mayoria durante una escritura."""
import time

from support import leader_and_followers, new_client, reset_and_seed, settle_and_finish, submit
import chaos


c = new_client("limite", "Mesero-3", timeout=3.0)
reset_and_seed(c)
_, followers = leader_and_followers()
for node in followers:
    chaos.main(["kill", node])
attempt = submit(c, "LIMITE-1", 20, "Mesero-3")
print("Respuesta sin mayoria:", attempt)
assert not attempt.get("ok")
for node in followers:
    chaos.main(["start", node])
time.sleep(2.5)
finals = settle_and_finish(c)
states = [response.get("result", {}) for response in finals.values()]
committed_after_recovery = all("LIMITE-1" in state.get("orders", {}) for state in states)
print("La escritura sin respuesta se confirmo despues de recuperar la mayoria:", committed_after_recovery)
assert all(("LIMITE-1" in state.get("orders", {})) == committed_after_recovery for state in states)
