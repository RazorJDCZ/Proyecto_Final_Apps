"""La red se divide en mayoria y minoria, y despues sana."""
import time

from support import leader_and_followers, new_client, reset_and_seed, settle_and_finish, submit
import chaos


c = new_client("particion", "Mesero-2")
reset_and_seed(c)
leader, followers = leader_and_followers()
majority_peer, isolated = followers
chaos.main(["partition", leader, majority_peer, "/", isolated])
submit(c, "PARTICION-1", 16, "Mesero-2")
local = c.call("availability", node=isolated)
print("Lectura local de la minoria:", local.get("result"))
chaos.main(["heal"])
time.sleep(2.0)
settle_and_finish(c)
