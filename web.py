"""Zero-dependency web terminal and scenario console for OsteriaFlow."""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from node import parse_nodes
from osteria_domain import menu_payload


HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
RUN = Path(os.environ.get("RUN_DIR", HERE / "run"))
ROLE = os.environ.get("ROLE", "manager")
STATION = os.environ.get("STATION_ID", ROLE)
PORT = int(os.environ.get("WEB_PORT", "9000"))
DEFAULT_NODES = "n1=http://127.0.0.1:8001,n2=http://127.0.0.1:8002,n3=http://127.0.0.1:8003"
NODES = parse_nodes(os.environ.get("NODES", DEFAULT_NODES))
HISTORY_LOCK = threading.Lock()
FAULT_LOCK = threading.Lock()
SCENARIO_LOCK = threading.Lock()
SCENARIO_RUNS_LOCK = threading.Lock()
SCENARIO_RUNS = {}


class ReplicaClient:
    def __init__(self, name, history=None, timeout=10.0, observer=None):
        self.name = name
        self.history = Path(history) if history else None
        self.timeout = timeout
        self.observer = observer

    @staticmethod
    def _post(url, data, wait):
        request = urllib.request.Request(
            url + "/client",
            json.dumps(data).encode(),
            {"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=wait) as response:
            return json.loads(response.read())

    def _record(self, entry):
        if not self.history:
            return
        self.history.parent.mkdir(parents=True, exist_ok=True)
        with HISTORY_LOCK, open(self.history, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def call(self, op, args=None, node=None, timeout=None, record=True, final=False):
        args = dict(args or {})
        request_id = f"{self.name}-{uuid.uuid4().hex[:10]}"
        started = time.time()
        deadline = started + (timeout or self.timeout)
        target = node or random.choice(list(NODES))
        response, served = {"ok": False, "error": "sin respuesta"}, None
        if self.observer:
            self.observer(
                "invoke",
                f"{self.name} invoca {op}",
                f"Solicitud {request_id} enviada inicialmente a {target}.",
                {"op": op, "client": self.name, "node": target, "request_id": request_id},
            )
        while time.time() < deadline:
            try:
                response = self._post(
                    NODES[target],
                    {"id": request_id, "op": op, "args": args, "client": self.name},
                    max(0.5, min(6.0, deadline - time.time())),
                )
            except Exception as exc:
                response = {"ok": False, "error": type(exc).__name__}
            served = target
            if response.get("redirect") in NODES:
                if self.observer:
                    self.observer(
                        "redirect",
                        f"{target} redirige al líder",
                        f"La operación {op} continuará en {response['redirect']} sin cambiar el request_id.",
                        {"op": op, "client": self.name, "node": target, "redirect": response["redirect"]},
                    )
                target = response["redirect"]
                continue
            if response.get("ok") or node:
                break
            target = random.choice([name for name in NODES if name != target] or [target])
            time.sleep(0.15)
        if record:
            self._record({
                "id": request_id if not final else f"final-{served}",
                "client": self.name,
                "op": op,
                "args": {k: v for k, v in args.items() if k != "local"},
                "invoke": started,
                "complete": time.time() if response.get("ok") else None,
                "ok": bool(response.get("ok")),
                "result": response.get("result"),
                "error": response.get("error"),
                "node": served,
                **({"final": True} if final else {}),
            })
        if self.observer:
            elapsed_ms = round((time.time() - started) * 1000)
            result = response.get("result") or {}
            accepted = result.get("accepted")
            if response.get("ok"):
                detail = f"{op} respondió desde {served} en {elapsed_ms} ms."
                if accepted is False:
                    detail += f" La máquina de estados rechazó el cambio: {result.get('message', result.get('code', 'condición no satisfecha'))}."
            else:
                detail = f"{op} no obtuvo una respuesta confirmada antes del timeout de {elapsed_ms} ms."
            self.observer(
                "complete" if response.get("ok") else "timeout",
                f"{op}: {'respuesta recibida' if response.get('ok') else 'resultado desconocido'}",
                detail,
                {
                    "op": op,
                    "client": self.name,
                    "node": served,
                    "latency_ms": elapsed_ms,
                    "ok": bool(response.get("ok")),
                    "accepted": accepted,
                    "code": result.get("code"),
                    "revision": result.get("revision"),
                    "order_id": result.get("order_id"),
                },
            )
        return response

    def final_dashboard(self):
        out = {}
        for node in NODES:
            out[node] = self.call("dashboard", {"local": True}, node=node, timeout=7, final=True)
        return out


def node_statuses():
    statuses = {}
    for name, url in NODES.items():
        try:
            with urllib.request.urlopen(url + "/status", timeout=0.8) as response:
                statuses[name] = json.loads(response.read())
        except Exception:
            statuses[name] = None
    return statuses


def current_leader():
    leaders = [
        (name, status.get("term") or 0)
        for name, status in node_statuses().items()
        if status and status.get("role") == "leader"
    ]
    return max(leaders, key=lambda item: item[1])[0] if leaders else None


def wait_for_convergence(timeout=15.0):
    """Wait for every replica to apply the same committed revision."""
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = node_statuses()
        healthy = [status for status in last.values() if status and status.get("ready")]
        revisions = {status.get("revision") for status in healthy}
        commits = {status.get("commit_index") for status in healthy}
        if len(healthy) == len(NODES) and len(revisions) == 1 and len(commits) == 1:
            return last
        time.sleep(0.25)
    raise RuntimeError(f"El cluster no convergio antes del timeout: {last}")


def read_faults():
    try:
        return json.loads((RUN / "faults.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_faults(faults):
    RUN.mkdir(parents=True, exist_ok=True)
    path = RUN / "faults.json"
    temporary = RUN / "faults.web.tmp"
    with FAULT_LOCK:
        temporary.write_text(json.dumps(faults), encoding="utf-8")
        os.replace(temporary, path)
    time.sleep(0.35)


class ScenarioReporter:
    """Thread-safe event stream consumed by the spectator terminal."""

    def __init__(self, job_id):
        self.job_id = job_id

    def __call__(self, kind, title, detail, meta=None, snapshot=False):
        needs_snapshot = snapshot or kind in {"complete", "timeout", "fault", "recovery", "verification"}
        cluster_snapshot = node_statuses() if needs_snapshot else None
        fault_snapshot = read_faults() if needs_snapshot else None
        with SCENARIO_RUNS_LOCK:
            job = SCENARIO_RUNS.get(self.job_id)
            if not job:
                return
            event = {
                "seq": len(job["events"]) + 1,
                "at_ms": round((time.monotonic() - job["started_monotonic"]) * 1000),
                "kind": kind,
                "title": title,
                "detail": detail,
                "meta": meta or {},
            }
            if needs_snapshot:
                event["cluster"] = cluster_snapshot
                event["faults"] = fault_snapshot
            job["events"].append(event)
        if kind in {"complete", "timeout", "fault", "recovery", "verification"}:
            time.sleep(0.16)

    def pause(self, title, happened, meaning, next_step, speaker_note):
        """Stop a guided demo until the presenter explicitly continues it."""
        with SCENARIO_RUNS_LOCK:
            job = SCENARIO_RUNS.get(self.job_id)
            if not job or not job.get("guided"):
                return
            pause_number = job["pause_count"] + 1
        self(
            "pause",
            title,
            happened,
            {"checkpoint": pause_number},
            snapshot=True,
        )
        pause_id = f"{self.job_id}-p{pause_number}"
        with SCENARIO_RUNS_LOCK:
            job = SCENARIO_RUNS.get(self.job_id)
            if not job:
                return
            gate = job["_continue_event"]
            gate.clear()
            job["pause_count"] = pause_number
            job["pause"] = {
                "id": pause_id,
                "number": pause_number,
                "title": title,
                "happened": happened,
                "meaning": meaning,
                "next_step": next_step,
                "speaker_note": speaker_note,
            }
            job["status"] = "paused"
        gate.wait()
        with SCENARIO_RUNS_LOCK:
            job = SCENARIO_RUNS.get(self.job_id)
            if not job:
                return
            job["pause"] = None
            job["status"] = "running"
        self(
            "resume",
            "La demostración continúa",
            next_step,
            {"checkpoint": pause_number},
            snapshot=True,
        )


def parse_checker_output(output):
    header = re.search(r"Historial:\s+(\d+) operaciones \((\d+) con respuesta ok\),\s+(\d+) lecturas finales", output)
    costs = []
    in_costs = False
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if line == "Costo":
            in_costs = True
            continue
        if in_costs and line.startswith("Resultado:"):
            in_costs = False
        if in_costs and ":" in line:
            operation, detail = line.split(":", 1)
            latency = re.search(r"latencia p50 (\d+) ms", detail)
            no_response = re.search(r"(\d+) sin respuesta", detail)
            costs.append({
                "operation": operation.strip(),
                "detail": detail.strip(),
                "p50_ms": int(latency.group(1)) if latency else None,
                "no_response": int(no_response.group(1)) if no_response else 0,
            })
    def section_passes(start, end, verdict):
        pattern = rf"{start}(?:(?!{end}).)*{verdict}"
        return bool(re.search(pattern, output, re.DOTALL | re.IGNORECASE))

    return {
        "operations": int(header.group(1)) if header else 0,
        "responses": int(header.group(2)) if header else 0,
        "final_reads": int(header.group(3)) if header else 0,
        "linearizable": section_passes("Linearizability", "Convergencia", r"\bcumple\b"),
        "converged": section_passes("Convergencia", "Líderes", r"\bconverge\b"),
        "single_leader": section_passes("Líderes", "Costo", r"\bcumple\b"),
        "passed": "Resultado: sin violaciones" in output,
        "costs": costs,
    }


def summarize_final_state(finals):
    states = [response.get("result") for response in finals.values() if response.get("ok") and response.get("result")]
    state = states[0] if states else {}
    orders = list((state.get("orders") or {}).values())
    statuses = {}
    for order in orders:
        statuses[order.get("status", "unknown")] = statuses.get(order.get("status", "unknown"), 0) + 1
    return {
        "revision": state.get("revision"),
        "orders": len(orders),
        "order_statuses": statuses,
        "events": len(state.get("events") or []),
        "remaining_barolo": (state.get("stock") or {}).get("barolo"),
        "remaining_osso_buco": (state.get("stock") or {}).get("osso_buco"),
    }


def scenario_job_payload(job_id):
    with SCENARIO_RUNS_LOCK:
        job = SCENARIO_RUNS.get(job_id)
        if not job:
            return None
        payload = {
            key: value
            for key, value in job.items()
            if key != "started_monotonic" and not key.startswith("_")
        }
        payload["elapsed_ms"] = round((time.monotonic() - job["started_monotonic"]) * 1000)
        return json.loads(json.dumps(payload, ensure_ascii=False))


def continue_scenario_job(job_id, pause_id):
    with SCENARIO_RUNS_LOCK:
        job = SCENARIO_RUNS.get(job_id)
        if not job:
            raise ValueError("Demostración no encontrada")
        pause = job.get("pause")
        if job.get("status") != "paused" or not pause:
            raise RuntimeError("La demostración no está esperando una explicación.")
        if pause.get("id") != pause_id:
            raise RuntimeError("Esta pausa ya fue superada; actualiza la vista.")
        job["_continue_event"].set()
    return {"ok": True, "run_id": job_id, "pause_id": pause_id}


def start_scenario_job(name, guided=True):
    if name not in {"normal", "replica", "leader", "particion", "limite"}:
        raise ValueError("Escenario desconocido")
    with SCENARIO_RUNS_LOCK:
        if any(job["status"] in {"running", "paused"} for job in SCENARIO_RUNS.values()):
            raise RuntimeError("Ya hay una demostración en curso.")
        for old_id in list(SCENARIO_RUNS)[:-9]:
            SCENARIO_RUNS.pop(old_id, None)
        job_id = uuid.uuid4().hex[:12]
        SCENARIO_RUNS[job_id] = {
            "id": job_id,
            "name": name,
            "status": "running",
            "started_at": time.time(),
            "started_monotonic": time.monotonic(),
            "guided": bool(guided),
            "events": [],
            "pause": None,
            "pause_count": 0,
            "result": None,
            "error": None,
            "_continue_event": threading.Event(),
        }

    def worker():
        reporter = ScenarioReporter(job_id)
        reporter("phase", "Preparando el laboratorio", "Se limpian fallas anteriores y se reserva un historial nuevo para esta ejecución.", snapshot=True)
        try:
            result = run_scenario(name, reporter=reporter)
            reporter(
                "verification",
                "Demostración terminada",
                "check.py no encontró violaciones y la evidencia quedó lista para explicar." if result.get("ok") else "check.py detectó una condición que debe revisarse.",
                {"passed": result.get("ok")},
                snapshot=True,
            )
            with SCENARIO_RUNS_LOCK:
                job = SCENARIO_RUNS[job_id]
                job["result"] = result
                job["status"] = "complete" if result.get("ok") else "failed"
        except Exception as exc:
            with SCENARIO_RUNS_LOCK:
                job = SCENARIO_RUNS[job_id]
                job["status"] = "failed"
                job["error"] = f"{type(exc).__name__}: {exc}"
            reporter("error", "La demostración se detuvo", f"{type(exc).__name__}: {exc}", snapshot=True)

    threading.Thread(target=worker, name=f"scenario-{name}-{job_id}", daemon=True).start()
    return scenario_job_payload(job_id)


def pause_nodes(*names):
    faults = read_faults()
    faults["paused"] = sorted(set(faults.get("paused", [])) | set(names))
    write_faults(faults)


def resume_nodes(*names):
    faults = read_faults()
    faults["paused"] = [name for name in faults.get("paused", []) if name not in names]
    if not faults["paused"]:
        faults.pop("paused", None)
    write_faults(faults)


def seed(client):
    client.call("reset_demo")
    client.call("configure_daily_stock", {"service": "Cena", "stocks": {
        "carpaccio": 8,
        "polpo": 6,
        "ravioli_aragosta": 7,
        "risotto_funghi": 9,
        "osso_buco": 5,
        "branzino": 4,
        "bistecca": 3,
        "tiramisu": 6,
        "barolo": 2,
        "brunello": 2,
        "prosecco": 5,
    }})


def submit_demo(client, suffix="A", barolo=0):
    items = [
        {"menu_id": "burrata", "qty": 1},
        {"menu_id": "osso_buco", "qty": 1},
        {"menu_id": "tiramisu", "qty": 1},
        {"menu_id": "limonata", "qty": 2},
    ]
    if barolo:
        items.append({"menu_id": "barolo", "qty": barolo})
    return client.call("submit_order", {
        "order_id": f"DEMO-{suffix}-{int(time.time() * 1000) % 100000}",
        "table": suffix,
        "waiter": f"W-{suffix}",
        "items": items,
        "notes": "Escenario automatizado",
    })


def run_scenario(name, reporter=None):
    with SCENARIO_LOCK:
        announce = reporter or (lambda *args, **kwargs: None)
        write_faults({})
        stamp = time.strftime("%Y%m%d-%H%M%S")
        history = RUN / f"ui-{name}-{stamp}.jsonl"
        client = ReplicaClient(f"ui-{name}", history, timeout=9, observer=reporter)
        timeline = []

        def explain(title, happened, meaning, next_step, speaker_note):
            if reporter and hasattr(reporter, "pause"):
                reporter.pause(title, happened, meaning, next_step, speaker_note)

        try:
            if name == "normal":
                announce("phase", "Comienza la operación normal", "Se recorrerán las once operaciones declaradas por OsteriaFlow, desde la publicación de stock hasta una cancelación.", snapshot=True)
                seed(client)
                client.call("set_stock", {"item_id": "barolo", "quantity": 3})
                explain(
                    "El turno ya tiene un estado compartido",
                    "El manager reinició la jornada, publicó en una sola operación las cantidades limitadas y ajustó Barolo a tres unidades.",
                    "Las tres réplicas parten del mismo inventario. Desde aquí, cada venta se ordenará en el log antes de descontar stock.",
                    "Ahora un mesero consultará el estado, creará una comanda completa y cocina procesará cada tiempo.",
                    "Explica que publicar todo el plan en una sola entrada evita que los meseros vean un turno configurado a medias.",
                )
                client.call("availability")
                client.call("dashboard")
                submitted = submit_demo(client, "12", 1)
                order_id = submitted.get("result", {}).get("order_id")
                if order_id:
                    order_response = client.call("get_order", {"order_id": order_id})
                    order = order_response.get("result", {}).get("order") or {}
                    client.call("kitchen_queue")
                    for course in ("beverage", "appetizer", "main", "dessert"):
                        if course not in order.get("released_courses", []):
                            announce("checkpoint", f"Sala libera {course}", "El mesero indica que la mesa está lista para el siguiente tiempo.", {"course": course}, snapshot=True)
                            client.call("fire_course", {"order_id": order_id, "course": course})
                        for line in [item for item in order.get("items", []) if item.get("course") == course]:
                            for status in ("preparing", "ready", "served"):
                                client.call("mark_item", {"order_id": order_id, "line_id": line["line_id"], "status": status})
                explain(
                    "La comanda completó todos sus tiempos",
                    "Bebidas y entrada salieron primero; el mesero liberó después el plato fuerte y el postre. Cocina avanzó cada ticket hasta entregado.",
                    "El orden de servicio está guardado en el mismo estado replicado que el inventario, por eso otra terminal observa la misma secuencia.",
                    "Se creará una segunda comanda y luego se cancelará para comprobar que el inventario se devuelve exactamente una vez.",
                    "Relaciona la secuencia con el restaurante: entrada, aviso del mesero, fuerte, segundo aviso y postre.",
                )
                cancelled = submit_demo(client, "14")
                cancelled_id = cancelled.get("result", {}).get("order_id")
                if cancelled_id:
                    client.call("cancel_order", {"order_id": cancelled_id})
                client.call("availability")
                timeline = ["Las 11 operaciones fueron ejercitadas", "La comanda principal terminó completa", "Una segunda comanda devolvió el stock una sola vez"]

            elif name == "replica":
                announce("phase", "Se prepara la caída de una réplica", "Primero se publica un estado base para poder medir qué entradas pierde temporalmente el seguidor.", snapshot=True)
                seed(client)
                leader = current_leader()
                target = next(node for node in NODES if node != leader)
                pause_nodes(target)
                announce("fault", f"{target.upper()} deja de responder", "El seguidor queda fuera de la comunicación. La mayoría de dos réplicas sigue disponible.", {"node": target}, snapshot=True)
                explain(
                    f"{target.upper()} quedó fuera del clúster",
                    "Una réplica seguidora dejó de responder, pero el líder y el otro seguidor siguen comunicados.",
                    "Con tres réplicas, dos forman mayoría. El sistema puede confirmar escrituras sin esperar al nodo caído.",
                    "Al continuar, un mesero enviará una comanda y liberará un tiempo mientras la réplica permanece desconectada.",
                    "Señala los dos nodos verdes: ellos bastan para alcanzar quórum 2 de 3.",
                )
                timeline.append(f"{target} quedo sin responder")
                submit_demo(client, "18")
                explain(
                    "La mayoría confirmó trabajo nuevo",
                    "La comanda fue aceptada y el siguiente tiempo se liberó sin participación de la réplica caída.",
                    "La garantía no se debilitó: la operación sigue siendo linearizable porque una mayoría almacenó el mismo orden.",
                    f"Ahora {target.upper()} regresará sin estado y deberá recuperar el log antes de considerarse lista.",
                    "Aclara que tolerar una caída no significa ignorarla para siempre; al volver debe ponerse al día.",
                )
                resume_nodes(target)
                announce("recovery", f"{target.upper()} vuelve al clúster", "El líder detecta que su match_index está atrasado y reenvía las entradas que faltan.", {"node": target}, snapshot=True)
                time.sleep(1.4)
                timeline += ["Comanda confirmada con dos replicas", f"{target} regreso y recibio el log pendiente"]

            elif name == "leader":
                announce("phase", "Se prepara el failover del líder", "El inventario de Barolo se fija en una sola botella y dos clientes competirán por ella.", snapshot=True)
                seed(client)
                client.call("set_stock", {"item_id": "barolo", "quantity": 1})
                old_leader = current_leader()
                explain(
                    "Dos clientes competirán por una sola botella",
                    f"El inventario de Barolo quedó en una unidad y {old_leader.upper()} es el líder que ordena las escrituras.",
                    "Aunque ambos clientes escriban al mismo tiempo, el log debe decidir un único orden y evitar una doble venta.",
                    "Al continuar, dos meseros enviarán sus comandas simultáneamente y se retrasarán los mensajes del líder.",
                    "Antes de continuar, identifica al líder dorado y recuerda que los clientes conservarán su request_id al reintentar.",
                )
                results = []
                start_gate = threading.Barrier(3)

                def compete(label):
                    worker = ReplicaClient(f"ui-leader-{label}", history, timeout=18, observer=reporter)
                    start_gate.wait()
                    results.append(submit_demo(worker, label, 1))

                threads = [threading.Thread(target=compete, args=(label,)) for label in ("21", "22")]
                write_faults({"delay_ms": {old_leader: 450}})
                announce("fault", f"Mensajes de {old_leader.upper()} retrasados", "Se agregan 450 ms de demora para asegurar que ambas escrituras estén en vuelo.", {"node": old_leader, "delay_ms": 450}, snapshot=True)
                for thread in threads:
                    thread.start()
                start_gate.wait()
                announce("concurrency", "Dos clientes escriben al mismo tiempo", "Mesero 21 y Mesero 22 intentan reservar la misma última botella con request_id diferentes.", {"clients": ["21", "22"]})
                time.sleep(0.08)
                in_flight = all(thread.is_alive() for thread in threads)
                pause_nodes(old_leader)
                announce("fault", f"Cae el líder {old_leader.upper()}", "Ambas solicitudes siguen activas. Los seguidores dejan de recibir heartbeats y comienzan una elección.", {"node": old_leader, "in_flight": in_flight}, snapshot=True)
                time.sleep(1.5)
                new_leader = current_leader()
                explain(
                    "El clúster eligió un nuevo líder",
                    f"{old_leader.upper()} sigue aislado y {new_leader.upper() if new_leader else 'otro seguidor'} ganó un periodo más alto.",
                    "Los periodos evitan que el líder anterior pueda seguir confirmando operaciones como si todavía tuviera autoridad.",
                    "Al continuar, sanará la red, el líder anterior volverá como seguidor y los clientes terminarán sus reintentos.",
                    "Compara el número de periodo antes y después: el nuevo término es la frontera que invalida mensajes viejos.",
                )
                write_faults({})
                announce("recovery", "La red vuelve a estar disponible", "El nuevo líder continúa con el log más actualizado y el líder anterior se reincorpora como seguidor.", snapshot=True)
                for thread in threads:
                    thread.join()
                accepted = sum(bool(result.get("result", {}).get("accepted")) for result in results)
                if accepted != 1:
                    raise RuntimeError(f"Se esperaba una comanda aceptada para la ultima botella; se obtuvieron {accepted}.")
                announce("checkpoint", "La última botella tiene un solo dueño", f"De las dos comandas concurrentes, {accepted} fue aceptada y la otra quedó rechazada por stock insuficiente.", {"accepted": accepted}, snapshot=True)
                explain(
                    "La última botella se vendió una sola vez",
                    "Una comanda fue aceptada y la otra recibió un rechazo válido por stock insuficiente.",
                    "La elección cambió al líder, pero no rompió el orden global ni duplicó los efectos de los reintentos.",
                    "El clúster verificará ahora que las tres réplicas convergieron y que nunca hubo dos líderes en el mismo periodo.",
                    "Esta es la conclusión central del escenario: failover sin sobreventa y sin perder una confirmación.",
                )
                timeline = ["Dos meseros iniciaron escrituras concurrentes", f"Lider {old_leader} cayo con ambas en curso: {'si' if in_flight else 'no'}", "Se eligio un nuevo lider", f"Una botella: {accepted} comanda aceptada", f"{old_leader} se reincorporo"]

            elif name == "particion":
                announce("phase", "Se prepara la partición", "La topología se dividirá en una mayoría de dos nodos y una minoría aislada.", snapshot=True)
                seed(client)
                leader = current_leader()
                others = [node for node in NODES if node != leader]
                faults = read_faults()
                faults["partition"] = [[leader, others[0]], [others[1]]]
                write_faults(faults)
                announce("fault", "La red se divide en dos lados", f"Mayoría: {leader.upper()} + {others[0].upper()}. Minoría: {others[1].upper()}.", {"majority": [leader, others[0]], "minority": [others[1]]}, snapshot=True)
                explain(
                    "La red quedó partida en mayoría y minoría",
                    f"{leader.upper()} y {others[0].upper()} pueden comunicarse; {others[1].upper()} quedó aislado.",
                    "La mayoría conserva capacidad de escritura. La minoría no puede confirmar cambios, aunque sí puede ofrecer lecturas locales atrasadas.",
                    "Al continuar, un cliente enviará una comanda al lado mayoritario.",
                    "Usa la topología para explicar CAP: se prioriza consistencia de inventario sobre disponibilidad de escritura en la minoría.",
                )
                submit_demo(client, "31")
                announce("checkpoint", "La mayoría confirma la comanda", "Dos réplicas alcanzan quórum y reservan el inventario sin esperar al nodo aislado.", snapshot=True)
                explain(
                    "La mayoría reservó el inventario",
                    "Dos réplicas confirmaron la comanda y descontaron los productos limitados sin esperar al nodo aislado.",
                    "No hay sobreventa: solo el lado que reúne quórum puede aceptar la escritura linearizable.",
                    f"Al continuar, consultaremos directamente a {others[1].upper()} para observar qué puede leer la minoría.",
                    "Distingue escritura fuerte de lectura eventual: esta diferencia es intencional y aparece en la tabla de operaciones.",
                )
                client.call("availability", {}, node=others[1])
                announce("checkpoint", "La minoría conserva lectura local", "La réplica aislada responde availability, pero puede mostrar una revisión anterior.", {"node": others[1]}, snapshot=True)
                explain(
                    "La minoría respondió con una lectura anterior",
                    f"{others[1].upper()} siguió disponible para consultar, pero todavía no conoce la comanda confirmada por la mayoría.",
                    "La lectura eventual favorece rapidez y disponibilidad; acepta temporalmente una revisión atrasada sin modificar el estado real.",
                    "Al continuar, la partición sanará y AppendEntries llevará al nodo aislado hasta el mismo estado.",
                    "Aclara que una lectura atrasada no es una venta: la minoría nunca pudo reservar inventario.",
                )
                write_faults({})
                announce("recovery", "La partición sana", "AppendEntries lleva a la réplica aislada hasta el mismo commit_index de la mayoría.", snapshot=True)
                time.sleep(1.5)
                timeline = [f"Particion: {leader}+{others[0]} / {others[1]}", "La mayoria confirmo una comanda", "La replica aislada solo ofrecio lectura local", "La red sano y el estado convergio"]

            elif name == "limite":
                announce("phase", "Se lleva el diseño a su límite", "Se conservará únicamente el líder: una réplica no puede formar mayoría por sí sola.", snapshot=True)
                seed(client)
                leader = current_leader()
                blocked = [node for node in NODES if node != leader]
                explain(
                    "Vamos a romper el supuesto de mayoría",
                    f"El clúster está sano y {leader.upper()} es líder, pero se desconectarán simultáneamente los otros dos nodos.",
                    "El modelo tolera una caída, no dos. Este escenario demuestra el límite de disponibilidad sin sacrificar seguridad.",
                    "Al continuar, el líder quedará solo y perderá la capacidad de confirmar escrituras.",
                    "Presenta este caso como un límite esperado del diseño, no como un error de implementación.",
                )
                pause_nodes(*blocked)
                announce("fault", "El clúster pierde el quórum", f"{', '.join(node.upper() for node in blocked)} dejan de responder. {leader.upper()} queda sin mayoría.", {"blocked": blocked}, snapshot=True)
                explain(
                    "El líder está solo y no tiene quórum",
                    f"{leader.upper()} continúa ejecutándose, pero una sola réplica no constituye mayoría de tres.",
                    "Aceptar una venta ahora podría crear dos historias distintas si los otros nodos formaran otro lado de la red.",
                    "Al continuar, un mesero intentará crear una comanda y esperará hasta agotar su timeout.",
                    "La falta de respuesta protege el inventario: disponibilidad y seguridad no pueden conservarse simultáneamente sin mayoría.",
                )
                attempt = submit_demo(client, "40")
                announce("timeout", "El cliente no puede conocer el resultado", "La ausencia de respuesta no prueba que la entrada haya sido descartada; podría confirmarse después de recuperar el quórum.", {"ok": attempt.get("ok")}, snapshot=True)
                explain(
                    "Timeout no significa fracaso",
                    "El cliente no recibió una confirmación, pero tampoco puede demostrar que la operación fue descartada.",
                    "El resultado es desconocido: al volver la mayoría, la entrada podría confirmarse o desaparecer. Un reintento usa el mismo request_id para no duplicar el efecto.",
                    "Al continuar, regresarán las dos réplicas y el clúster resolverá de forma segura el estado pendiente.",
                    "Esta frase suele ser pregunta de defensa: sin respuesta, el cliente debe consultar o reintentar idempotentemente.",
                )
                write_faults({})
                announce("recovery", "Se recupera la mayoría", "Las réplicas vuelven y el clúster decide de forma segura el destino de la entrada pendiente.", snapshot=True)
                time.sleep(1.5)
                timeline = [f"Se aislaron {', '.join(blocked)}", "El lider quedo sin mayoria", f"La escritura respondio: {'si' if attempt.get('ok') else 'no'}", "Al sanar, el cluster recupero disponibilidad"]
            else:
                raise ValueError("Escenario desconocido")

            announce("verification", "Esperando convergencia", "Las tres réplicas deben terminar con la misma revisión y el mismo commit_index antes de ejecutar el checker.", snapshot=True)
            wait_for_convergence()
            announce("verification", "Las réplicas convergieron", "El estado final ya es comparable; se registran tres lecturas finales, una por nodo.", snapshot=True)
            explain(
                "Las tres réplicas volvieron a coincidir",
                "Todos los nodos alcanzaron la misma revisión y el mismo índice confirmado después del escenario.",
                "Convergencia significa que la falla ya no dejó copias permanentemente distintas; ahora la evidencia puede compararse con la especificación.",
                "Al continuar, se tomarán tres lecturas finales y check.py verificará linearizability, convergencia, liderazgo y costos.",
                "Cierra tu explicación antes del resultado automático; el checker funciona como evidencia independiente de lo observado.",
            )
            finals = client.final_dashboard()
            announce("verification", "check.py analiza el historial", "Se verifican linearizability, convergencia, liderazgo por periodo, latencias y tiempos sin respuesta.", snapshot=True)
            check = subprocess.run(
                [sys.executable, str(HERE / "check.py"), str(history), "--run", str(RUN)],
                cwd=HERE,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                timeout=35,
            )
            checker = parse_checker_output(check.stdout)
            return {
                "ok": check.returncode == 0,
                "name": name,
                "timeline": timeline,
                "history": history.name,
                "check": check.stdout,
                "checker": checker,
                "final_state": summarize_final_state(finals),
                "final_cluster": node_statuses(),
                "final_revisions": {node: response.get("result", {}).get("revision") for node, response in finals.items()},
            }
        finally:
            write_faults({})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length) or b"{}")

    def _static(self, filename):
        path = (STATIC / filename).resolve()
        if STATIC.resolve() not in path.parents or not path.is_file():
            return self._json(404, {"error": "no encontrado"})
        body = path.read_bytes()
        content_type = "text/css" if path.suffix == ".css" else "application/javascript" if path.suffix == ".js" else "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/config":
            return self._json(200, {
                "role": ROLE,
                "station": STATION,
                "menu": menu_payload(),
                "terminals": {"manager": 9000, "waiter_1": 9001, "waiter_2": 9002, "waiter_3": 9003, "kitchen": 9004, "spectator": 9005},
            })
        if parsed.path == "/api/state":
            client = ReplicaClient(f"{STATION}-screen", timeout=3)
            state = client.call("dashboard", record=False)
            return self._json(200, {"response": state, "cluster": node_statuses(), "faults": read_faults()})
        if parsed.path == "/api/scenario/status":
            if ROLE != "spectator":
                return self._json(403, {"ok": False, "error": "solo el espectador consulta demostraciones"})
            query = urllib.parse.parse_qs(parsed.query)
            payload = scenario_job_payload((query.get("run_id") or [""])[0])
            if payload is None:
                return self._json(404, {"ok": False, "error": "demostracion no encontrada"})
            return self._json(200, payload)
        if parsed.path in ("/", "/index.html"):
            return self._static("index.html")
        if parsed.path in ("/styles.css", "/app.js"):
            return self._static(parsed.path[1:])
        return self._json(404, {"error": "no encontrado"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            data = self._body()
            if parsed.path == "/api/command":
                allowed = {
                    "manager": {"configure_daily_stock", "set_stock", "cancel_order", "reset_demo"},
                    "waiter": {"submit_order", "fire_course", "cancel_order"},
                    "kitchen": {"mark_item"},
                }.get(ROLE, set())
                if data.get("op") not in allowed:
                    return self._json(403, {"ok": False, "error": "operacion no permitida para esta terminal"})
                client = ReplicaClient(STATION, RUN / "manual.jsonl")
                return self._json(200, client.call(data["op"], data.get("args", {})))
            if parsed.path == "/api/scenario/start":
                if ROLE != "spectator":
                    return self._json(403, {"ok": False, "error": "solo el espectador ejecuta demostraciones"})
                return self._json(202, start_scenario_job(data.get("name"), data.get("guided", True)))
            if parsed.path == "/api/scenario/continue":
                if ROLE != "spectator":
                    return self._json(403, {"ok": False, "error": "solo el espectador controla demostraciones"})
                return self._json(200, continue_scenario_job(data.get("run_id"), data.get("pause_id")))
        except RuntimeError as exc:
            return self._json(409, {"ok": False, "error": str(exc)})
        except ValueError as exc:
            return self._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            return self._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return self._json(404, {"error": "no encontrado"})


if __name__ == "__main__":
    RUN.mkdir(parents=True, exist_ok=True)
    if not (RUN / "faults.json").exists():
        write_faults({})
    print(f"OsteriaFlow {ROLE}/{STATION} en http://0.0.0.0:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
