"""Una replica cae y vuelve sin estado; debe recuperar el log completo."""
import time

from support import leader_and_followers, new_client, reset_and_seed, settle_and_finish, submit
import chaos


c = new_client("replica", "Mesero-1")
reset_and_seed(c)
_, followers = leader_and_followers()
target = followers[-1]
chaos.main(["kill", target])
submit(c, "REPLICA-1", 8, "Mesero-1")
c.call("fire_course", order_id="REPLICA-1", course="main")
chaos.main(["start", target, "--empty"])
time.sleep(2.2)
settle_and_finish(c)
