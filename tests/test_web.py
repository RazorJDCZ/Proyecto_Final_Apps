import threading
import time
import unittest

from web import (
    SCENARIO_RUNS,
    SCENARIO_RUNS_LOCK,
    continue_scenario_job,
    parse_checker_output,
    scenario_job_payload,
)


class SpectatorCheckerTests(unittest.TestCase):
    def test_checker_output_is_structured_for_the_spectator(self):
        output = """Historial: 5 operaciones (5 con respuesta ok), 3 lecturas finales

Linearizability
  objeto osteriaflow: 5 operaciones - cumple

Convergencia
  objeto osteriaflow: converge

Líderes
  un líder por periodo - cumple

Costo
  submit_order: 1 ok, 0 sin respuesta, latencia p50 28 ms, p95 28 ms
  availability: 0 ok, 1 sin respuesta

Resultado: sin violaciones
"""
        summary = parse_checker_output(output)
        self.assertEqual(summary["operations"], 5)
        self.assertEqual(summary["responses"], 5)
        self.assertEqual(summary["final_reads"], 3)
        self.assertTrue(summary["linearizable"])
        self.assertTrue(summary["converged"])
        self.assertTrue(summary["single_leader"])
        self.assertTrue(summary["passed"])
        self.assertEqual(summary["costs"][0]["p50_ms"], 28)
        self.assertEqual(summary["costs"][1]["no_response"], 1)

    def test_failed_checker_is_not_reported_as_passed(self):
        summary = parse_checker_output("Historial: 1 operaciones (0 con respuesta ok), 0 lecturas finales\nResultado: con violaciones")
        self.assertFalse(summary["passed"])
        self.assertFalse(summary["linearizable"])
        self.assertFalse(summary["converged"])
        self.assertFalse(summary["single_leader"])

    def test_each_verdict_is_scoped_to_its_own_section(self):
        output = """Linearizability
  objeto osteriaflow: violación

Convergencia
  objeto osteriaflow: converge

Líderes
  un líder por periodo - cumple

Costo
Resultado: con violaciones
"""
        summary = parse_checker_output(output)
        self.assertFalse(summary["linearizable"])
        self.assertTrue(summary["converged"])
        self.assertTrue(summary["single_leader"])
        self.assertFalse(summary["passed"])


class SpectatorGuidedControlTests(unittest.TestCase):
    job_id = "guided-test"

    def setUp(self):
        self.gate = threading.Event()
        with SCENARIO_RUNS_LOCK:
            SCENARIO_RUNS[self.job_id] = {
                "id": self.job_id,
                "name": "leader",
                "status": "paused",
                "started_at": time.time(),
                "started_monotonic": time.monotonic(),
                "guided": True,
                "events": [],
                "pause": {"id": "guided-test-p1", "number": 1},
                "pause_count": 1,
                "result": None,
                "error": None,
                "_continue_event": self.gate,
            }

    def tearDown(self):
        with SCENARIO_RUNS_LOCK:
            SCENARIO_RUNS.pop(self.job_id, None)

    def test_status_payload_exposes_pause_but_hides_internal_gate(self):
        payload = scenario_job_payload(self.job_id)
        self.assertEqual(payload["status"], "paused")
        self.assertEqual(payload["pause"]["id"], "guided-test-p1")
        self.assertNotIn("_continue_event", payload)
        self.assertNotIn("started_monotonic", payload)

    def test_continue_releases_exact_pause(self):
        response = continue_scenario_job(self.job_id, "guided-test-p1")
        self.assertTrue(response["ok"])
        self.assertTrue(self.gate.is_set())

    def test_continue_rejects_stale_pause(self):
        with self.assertRaises(RuntimeError):
            continue_scenario_job(self.job_id, "guided-test-p0")


if __name__ == "__main__":
    unittest.main()
