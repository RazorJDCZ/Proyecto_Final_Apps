import unittest

from web import parse_checker_output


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


if __name__ == "__main__":
    unittest.main()
