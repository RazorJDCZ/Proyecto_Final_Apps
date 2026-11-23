"""OsteriaFlow replicated state machine with a compact Raft implementation."""
from __future__ import annotations

import random

from node import Node
from osteria_domain import apply_operation, initial_state


HEARTBEAT_INTERVAL = 0.12
ELECTION_MIN = 0.45
ELECTION_MAX = 0.85
LOCAL_READS = {"dashboard", "availability", "get_order", "kitchen_queue"}


class App(Node):
    def start(self):
        raft = self.disk.setdefault("raft", {})
        raft.setdefault("term", 0)
        raft.setdefault("voted_for", None)
        raft.setdefault("log", [])
        raft.setdefault("commit_index", -1)
        raft.setdefault("last_applied", -1)
        self.disk.setdefault("state", initial_state())
        self.disk.setdefault("dedup", {})

        self.role = "follower"
        self.leader_id = None
        self.votes = set()
        self.next_index = {}
        self.match_index = {}
        self.pending = {}
        self.ready = False
        self.last_heartbeat = 0.0
        self._reset_election_deadline()
        self._apply_committed()
        self.save()

    @property
    def term(self):
        return self.disk["raft"]["term"]

    @property
    def log_entries(self):
        return self.disk["raft"]["log"]

    @property
    def commit_index(self):
        return self.disk["raft"]["commit_index"]

    @commit_index.setter
    def commit_index(self, value):
        self.disk["raft"]["commit_index"] = value

    def _reset_election_deadline(self):
        self.election_deadline = self.now() + random.uniform(ELECTION_MIN, ELECTION_MAX)

    def _majority(self):
        return (len(self.peers) + 1) // 2 + 1

    def _last_log_term(self):
        return self.log_entries[-1]["term"] if self.log_entries else 0

    def _become_follower(self, term, leader=None):
        changed = term > self.term
        if changed:
            self.disk["raft"]["term"] = term
            self.disk["raft"]["voted_for"] = None
        self.role = "follower"
        self.leader_id = leader
        self.votes = set()
        self._reset_election_deadline()
        if changed:
            self.save()

    def _start_election(self):
        self.role = "candidate"
        self.leader_id = None
        self.disk["raft"]["term"] += 1
        self.disk["raft"]["voted_for"] = self.id
        self.votes = {self.id}
        self._reset_election_deadline()
        self.save()
        self.broadcast({
            "type": "request_vote",
            "term": self.term,
            "candidate": self.id,
            "last_log_index": len(self.log_entries) - 1,
            "last_log_term": self._last_log_term(),
        })
        if len(self.votes) >= self._majority():
            self._become_leader()

    def _become_leader(self):
        self.role = "leader"
        self.leader_id = self.id
        # Raft solo permite confirmar por conteo directo entradas del periodo
        # actual. Un no-op nuevo arrastra de forma segura cualquier entrada
        # heredada y no confirmada del lider anterior.
        previous_end = len(self.log_entries)
        noop_id = f"__raft_noop__-{self.id}-{self.term}"
        self.log_entries.append({
            "term": self.term,
            "command": {
                "request_id": noop_id,
                "client": "raft",
                "op": "__raft_noop__",
                "args": {},
            },
        })
        end = len(self.log_entries)
        self.next_index = {peer: previous_end for peer in self.peers}
        self.match_index = {peer: -1 for peer in self.peers}
        self.match_index[self.id] = end - 1
        self.ready = True
        self.last_heartbeat = 0.0
        self.save()
        self._replicate_all()

    def _send_append(self, peer):
        next_i = max(0, self.next_index.get(peer, len(self.log_entries)))
        prev_i = next_i - 1
        prev_term = self.log_entries[prev_i]["term"] if prev_i >= 0 else 0
        self.send(peer, {
            "type": "append",
            "term": self.term,
            "leader": self.id,
            "prev_index": prev_i,
            "prev_term": prev_term,
            "entries": self.log_entries[next_i:],
            "leader_commit": self.commit_index,
        })

    def _replicate_all(self):
        for peer in self.peers:
            self._send_append(peer)
        self.last_heartbeat = self.now()

    def _advance_commit(self):
        for index in range(len(self.log_entries) - 1, self.commit_index, -1):
            if self.log_entries[index]["term"] != self.term:
                continue
            replicated = 1 + sum(self.match_index.get(peer, -1) >= index for peer in self.peers)
            if replicated >= self._majority():
                self.commit_index = index
                self.save()
                self._apply_committed()
                self._replicate_all()
                return

    def _apply_committed(self):
        raft = self.disk["raft"]
        changed = False
        while raft["last_applied"] < raft["commit_index"]:
            raft["last_applied"] += 1
            command = raft["log"][raft["last_applied"]]["command"]
            request_id = command["request_id"]
            if request_id in self.disk["dedup"]:
                result = self.disk["dedup"][request_id]
            else:
                if command["op"] == "__raft_noop__":
                    result = {"accepted": True, "code": "raft_noop", "message": "Periodo confirmado."}
                else:
                    new_state, result = apply_operation(self.disk["state"], command["op"], command.get("args", {}))
                    self.disk["state"] = new_state
                self.disk["dedup"][request_id] = result
            changed = True
            if self.role == "leader" and request_id in self.pending:
                for waiting_id in self.pending.pop(request_id):
                    self.reply(waiting_id, {"ok": True, "result": result})
        if changed:
            self.save()

    def _handle_request_vote(self, src, msg):
        if msg["term"] < self.term:
            self.send(src, {"type": "vote", "term": self.term, "granted": False})
            return
        if msg["term"] > self.term:
            self._become_follower(msg["term"])
        candidate_log = (msg["last_log_term"], msg["last_log_index"])
        local_log = (self._last_log_term(), len(self.log_entries) - 1)
        can_vote = self.disk["raft"]["voted_for"] in (None, msg["candidate"])
        granted = can_vote and candidate_log >= local_log
        if granted:
            self.disk["raft"]["voted_for"] = msg["candidate"]
            self._reset_election_deadline()
            self.save()
        self.send(src, {"type": "vote", "term": self.term, "granted": granted})

    def _handle_vote(self, src, msg):
        if msg["term"] > self.term:
            self._become_follower(msg["term"])
            return
        if self.role != "candidate" or msg["term"] != self.term or not msg.get("granted"):
            return
        self.votes.add(src)
        if len(self.votes) >= self._majority():
            self._become_leader()

    def _handle_append(self, src, msg):
        if msg["term"] < self.term:
            self.send(src, {"type": "append_response", "term": self.term, "success": False, "match_index": len(self.log_entries) - 1})
            return
        self._become_follower(msg["term"], msg["leader"])
        prev_i = msg["prev_index"]
        if prev_i >= len(self.log_entries) or (prev_i >= 0 and self.log_entries[prev_i]["term"] != msg["prev_term"]):
            self.send(src, {"type": "append_response", "term": self.term, "success": False, "match_index": min(prev_i - 1, len(self.log_entries) - 1)})
            return
        insert_at, incoming, offset = prev_i + 1, msg.get("entries", []), 0
        while offset < len(incoming) and insert_at + offset < len(self.log_entries):
            if self.log_entries[insert_at + offset]["term"] != incoming[offset]["term"]:
                del self.log_entries[insert_at + offset:]
                break
            offset += 1
        if offset < len(incoming):
            self.log_entries.extend(incoming[offset:])
        if msg["leader_commit"] > self.commit_index:
            self.commit_index = min(msg["leader_commit"], len(self.log_entries) - 1)
        self.ready = True
        self.save()
        self._apply_committed()
        self.send(src, {"type": "append_response", "term": self.term, "success": True, "match_index": len(self.log_entries) - 1})

    def _handle_append_response(self, src, msg):
        if msg["term"] > self.term:
            self._become_follower(msg["term"])
            return
        if self.role != "leader" or msg["term"] != self.term:
            return
        if msg.get("success"):
            self.match_index[src] = msg["match_index"]
            self.next_index[src] = msg["match_index"] + 1
            self._advance_commit()
        else:
            self.next_index[src] = max(0, min(self.next_index.get(src, len(self.log_entries)) - 1, msg.get("match_index", -1) + 1))
            self._send_append(src)

    def on_message(self, src, msg):
        msg_type = msg.get("type")
        if msg.get("term", 0) > self.term and msg_type not in {"append", "request_vote"}:
            self._become_follower(msg["term"])
        if msg_type == "request_vote":
            self._handle_request_vote(src, msg)
        elif msg_type == "vote":
            self._handle_vote(src, msg)
        elif msg_type == "append":
            self._handle_append(src, msg)
        elif msg_type == "append_response":
            self._handle_append_response(src, msg)

    def on_request(self, req):
        if req.op in LOCAL_READS:
            if not self.ready:
                return {"ok": False, "error": "replica sincronizando"}
            _, result = apply_operation(self.disk["state"], req.op, req.args)
            return {"ok": True, "result": result}
        if self.role != "leader":
            return {"redirect": self.leader_id} if self.leader_id else {"ok": False, "error": "sin lider"}
        if req.id in self.disk["dedup"]:
            return {"ok": True, "result": self.disk["dedup"][req.id]}
        existing = next((i for i, entry in enumerate(self.log_entries) if entry["command"]["request_id"] == req.id), None)
        self.pending.setdefault(req.id, set()).add(req.id)
        if existing is None:
            self.log_entries.append({"term": self.term, "command": {"request_id": req.id, "client": req.client, "op": req.op, "args": req.args}})
            self.match_index[self.id] = len(self.log_entries) - 1
            self.save()
        self._replicate_all()
        self._advance_commit()
        return None

    def on_tick(self):
        if self.role == "leader":
            if self.now() - self.last_heartbeat >= HEARTBEAT_INTERVAL:
                self._replicate_all()
        elif self.now() >= self.election_deadline:
            self._start_election()

    def status(self):
        return {
            "role": self.role,
            "term": self.term,
            "leader": self.leader_id,
            "ready": self.ready,
            "commit_index": self.commit_index,
            "last_log_index": len(self.log_entries) - 1,
            "revision": self.disk.get("state", {}).get("revision", 0),
        }
