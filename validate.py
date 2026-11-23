"""Run the complete OsteriaFlow validation suite and preserve its evidence."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import cluster


HERE = Path(__file__).resolve().parent
SCENARIOS = ("normal", "replica", "lider", "particion", "limite")


def execute(command, timeout=90):
    return subprocess.run(
        command,
        cwd=HERE,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        timeout=timeout,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", help="usa procesos locales en vez de Docker")
    args = parser.parse_args()

    unit = execute([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    print(unit.stdout or unit.stderr)
    if unit.returncode:
        raise SystemExit("Fallaron las pruebas unitarias.")

    if cluster.RUN.exists():
        cluster.down(quiet=True, keep=False)
    cluster.up(3, args.local)
    evidence = HERE / "historiales" / "validacion-final"
    if evidence.exists():
        shutil.rmtree(evidence)
    evidence.mkdir(parents=True, exist_ok=False)
    failed = False
    try:
        for name in SCENARIOS:
            scenario = execute([sys.executable, str(HERE / "scenarios" / f"{name}.py")])
            print(f"\n[{name}]\n{scenario.stdout}{scenario.stderr}")
            if scenario.returncode:
                failed = True
                continue
            check = execute([
                sys.executable,
                str(HERE / "check.py"),
                str(cluster.RUN / f"{name}.jsonl"),
                "--run",
                str(cluster.RUN),
            ])
            print(check.stdout)
            shutil.copy2(cluster.RUN / f"{name}.jsonl", evidence / f"{name}.jsonl")
            (evidence / f"{name}-check.txt").write_text(check.stdout, encoding="utf-8")
            failed |= check.returncode != 0
        for roles in cluster.RUN.glob("*/roles.log"):
            destination = evidence / roles.parent.name
            destination.mkdir(exist_ok=True)
            shutil.copy2(roles, destination / "roles.log")
        (evidence / "RESUMEN.txt").write_text(
            "OsteriaFlow - validacion automatizada\n"
            + "Escenarios: " + ", ".join(SCENARIOS) + "\n"
            + ("RESULTADO: CON VIOLACIONES\n" if failed else "RESULTADO: SIN VIOLACIONES\n"),
            encoding="utf-8",
        )
    finally:
        cluster.down(quiet=True, keep=False)
    print("Evidencia guardada en", evidence.relative_to(HERE))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
