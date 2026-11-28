#!/usr/bin/env python3
"""Trinquete de cobertura por script: ningun scripts/*.py puede bajar de su linea base.

Uso:
  python3 scripts/check_coverage.py [coverage.json] [baseline.json]      comprueba
  python3 scripts/check_coverage.py [coverage.json] [baseline.json] --update   reescribe la baseline

coverage.json lo genera `pytest --cov=scripts --cov-report=json:coverage.json`.
Todo script nuevo debe aparecer en la baseline (es decir, tener tests); una bajada de mas de
TOLERANCE puntos falla. La baseline solo se sube a mano con --update.
"""
import glob
import json
import math
import os
import sys

TOLERANCE = 1.0


def load_coverage(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    return {os.path.normpath(name): info["summary"]["percent_covered"] for name, info in data["files"].items()}


def check(current, baseline, scripts):
    """Lista de problemas; vacia si todo cumple."""
    problems = []
    for script in scripts:
        if script not in baseline:
            problems.append(f"{script}: no tiene linea base de cobertura (un script nuevo necesita tests; "
                            "ejecuta con --update tras escribirlos)")
            continue
        got = current.get(script, 0.0)
        if got < baseline[script] - TOLERANCE:
            problems.append(f"{script}: cobertura {got:.1f}% por debajo de la linea base {baseline[script]}%")
    return problems


def main(argv=None):
    args = [a for a in (argv if argv is not None else sys.argv[1:]) if not a.startswith("--")]
    update = "--update" in (argv if argv is not None else sys.argv[1:])
    coverage_path = args[0] if args else "coverage.json"
    baseline_path = args[1] if len(args) > 1 else "scripts/coverage_baseline.json"
    current = load_coverage(coverage_path)
    scripts = sorted(os.path.normpath(p) for p in glob.glob("scripts/*.py"))

    if update:
        baseline = {s: math.floor(current.get(s, 0.0)) for s in scripts}
        with open(baseline_path, "w", encoding="utf-8") as handle:
            json.dump(baseline, handle, indent=2, sort_keys=True)
            handle.write("\n")
        print(f"Baseline de cobertura actualizada en {baseline_path}")
        return 0

    try:
        with open(baseline_path, encoding="utf-8") as handle:
            baseline = {os.path.normpath(k): v for k, v in json.load(handle).items()}
    except (OSError, ValueError):
        print(f"❌ No se pudo leer {baseline_path}")
        return 1
    problems = check(current, baseline, scripts)
    for script in scripts:
        print(f"  {current.get(script, 0.0):5.1f}%  (base {baseline.get(script, '—')}%)  {script}")
    for problem in problems:
        print(f"❌ {problem}")
    print("✅ Cobertura por script sin bajadas" if not problems else "❌ Cobertura por debajo de la linea base")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
