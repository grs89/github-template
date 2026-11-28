#!/usr/bin/env python3
"""Validación estructural de los workflows de GitHub Actions de este repositorio.

Capa 1 (siempre, sin red):
  - Detecta claves YAML duplicadas en .github/workflows/*.yml
  - Comprueba que no haya `curl | bash` / `wget | sh` sin hash verificado
  - Detecta descargas de scripts desde raw.githubusercontent.com sin verificación

Capa 2:
  - ${VAR:-default} en bloques 'env:' (GitHub Actions no expande bash-defaults en env:)

Capa 3:
  - Ratchet de '|| true' sin justificar (or_true_baseline.json)

Uso:  python3 scripts/validate_templates.py
      python3 scripts/validate_templates.py --update-baseline
Salida: 0 si todo pasa, 1 si algo falla.
"""
import json
import os
import re
import sys
from collections import Counter

import yaml

WORKFLOWS_DIR = ".github/workflows"
OR_TRUE_BASELINE = "scripts/or_true_baseline.json"

SECURITY_CRITICAL_WORKFLOWS = {
    ".github/workflows/security-sbom.yml",
    ".github/workflows/security-image-signing.yml",
    ".github/workflows/security-slsa-provenance.yml",
    ".github/workflows/security-dast-zap.yml",
    ".github/workflows/security-dast-scan.yml",
    ".github/workflows/security-ai-remediation.yml",
    ".github/workflows/policies-policy-as-code.yml",
    ".github/workflows/sast-checkov.yml",
    ".github/workflows/sast-sonarcube-scan_generic.yml",
    ".github/workflows/sast-trivy-iac.yml",
}

OR_TRUE_RE = re.compile(r"\|\|\s*true\b")
BEST_EFFORT_RE = re.compile(r"best-effort", re.I)
PIPE_TO_SHELL_RE = re.compile(r"\b(curl|wget)\b[^|#]*\|\s*(sudo\s+)?(ba|z)?sh\b")
BASH_DEFAULT_RE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*:[-=+?]")
SCRIPT_DOWNLOAD_RE = re.compile(r"raw\.githubusercontent\.com[^\s\"']*(?:scripts/|\.sh\b|\.py\b)")


class DupDetectingLoader(yaml.SafeLoader):
    """SafeLoader que registra claves de mapa duplicadas en lugar de ignorarlas."""


def _make_mapping_constructor(sink):
    def construct_mapping(loader, node, deep=False):
        keys = []
        for key_node, _ in node.value:
            try:
                keys.append(str(loader.construct_object(key_node, deep=True)))
            except Exception:
                pass
        for key, count in Counter(keys).items():
            if count > 1:
                sink.append((key, count, node.start_mark.line + 1))
        return yaml.SafeLoader.construct_mapping(loader, node, deep)
    return construct_mapping


def check_duplicate_keys(path):
    """Devuelve lista de (clave, veces, línea) duplicadas en el fichero."""
    found = []
    loader = type("L", (DupDetectingLoader,), {})
    loader.construct_mapping = _make_mapping_constructor(found)
    with open(path, encoding="utf-8") as handle:
        try:
            list(yaml.load_all(handle, loader))
        except yaml.YAMLError as exc:
            print(f"  ⚠️  {path}: no se pudo parsear ({exc.__class__.__name__})")
    return found


def iter_workflow_files():
    if not os.path.isdir(WORKFLOWS_DIR):
        return
    for name in sorted(os.listdir(WORKFLOWS_DIR)):
        if name.endswith((".yml", ".yaml")):
            yield os.path.join(WORKFLOWS_DIR, name)


def silent_or_true(path):
    """Números de línea con `|| true` sin comentario best-effort en la misma línea ni en la anterior."""
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return []
    silent = []
    for index, line in enumerate(lines):
        if line.lstrip().startswith("#"):
            continue
        if not OR_TRUE_RE.search(line):
            continue
        previous = lines[index - 1] if index else ""
        if BEST_EFFORT_RE.search(line) or (previous.lstrip().startswith("#") and BEST_EFFORT_RE.search(previous)):
            continue
        silent.append(index + 1)
    return silent


def or_true_counts():
    return {path: len(lines) for path in iter_workflow_files()
            if path not in SECURITY_CRITICAL_WORKFLOWS and (lines := silent_or_true(path))}


def check_silent_failures():
    """Workflows de seguridad: ningún `|| true` sin justificar. Resto: el contador no puede subir."""
    try:
        with open(OR_TRUE_BASELINE, encoding="utf-8") as handle:
            baseline = json.load(handle)
    except (OSError, ValueError):
        baseline = {}
    problems = []
    for path in iter_workflow_files():
        silent = silent_or_true(path)
        if path in SECURITY_CRITICAL_WORKFLOWS:
            for number in silent:
                problems.append(f"{path}:{number}: '|| true' sin '# best-effort: <motivo>' en un workflow de seguridad")
        elif len(silent) > baseline.get(path, 0):
            problems.append(f"{path}: {len(silent)} '|| true' sin justificar (máximo permitido {baseline.get(path, 0)}); "
                           "usa '# best-effort: <motivo>' o gestiona el código de salida")
    return problems


def check_no_script_downloads():
    """Ningún workflow descarga scripts de URLs sin hash ni ejecuta `curl | bash`."""
    problems = []
    for path in iter_workflow_files():
        try:
            with open(path, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
        except OSError:
            continue
        for number, line in enumerate(lines, 1):
            if line.lstrip().startswith("#"):
                continue
            if SCRIPT_DOWNLOAD_RE.search(line):
                problems.append(f"{path}:{number}: descarga un script desde raw.githubusercontent.com sin verificación de hash")
            if PIPE_TO_SHELL_RE.search(line):
                problems.append(f"{path}:{number}: ejecuta un instalador remoto (curl | bash); fija versión y hash o instálalo en la imagen")
    return problems


def scan_bash_default_vars():
    """Busca ${A:-B} en bloques 'env:' de los workflows.

    GitHub Actions no expande bash-defaults en env:; el valor queda como literal.
    """
    loader = type("Plain", (yaml.SafeLoader,), {})

    found = []

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "env" and isinstance(value, dict):
                    for name, raw in value.items():
                        if isinstance(raw, str) and BASH_DEFAULT_RE.search(raw):
                            found.append((path, str(name)))
                walk(value, path)
        elif isinstance(node, list):
            for value in node:
                walk(value, path)

    for path in iter_workflow_files():
        try:
            with open(path, encoding="utf-8") as handle:
                for document in yaml.load_all(handle, loader):
                    if document:
                        walk(document, path)
        except Exception:
            continue

    return sorted(set(found))


def main():
    if "--update-baseline" in sys.argv:
        with open(OR_TRUE_BASELINE, "w", encoding="utf-8") as handle:
            json.dump(or_true_counts(), handle, indent=2, sort_keys=True)
            handle.write("\n")
        print(f"Baseline actualizada en {OR_TRUE_BASELINE}")
        return 0

    if not os.path.isdir(WORKFLOWS_DIR):
        print(f"⚠️  Directorio {WORKFLOWS_DIR} no encontrado. Ejecutar desde la raíz del repositorio.")
        return 1

    failed = False

    print("═" * 64)
    print("Capa 1 · Claves YAML duplicadas en workflows")
    print("═" * 64)
    any_checked = False
    for path in iter_workflow_files():
        any_checked = True
        dups = check_duplicate_keys(path)
        if dups:
            failed = True
            print(f"  ❌ {path}")
            for key, count, line in dups:
                print(f"       → clave '{key}' duplicada x{count} (cerca de la línea {line})")
        else:
            print(f"  ✅ {path}")
    if not any_checked:
        print(f"  ⏭️  Sin workflows en {WORKFLOWS_DIR}")

    print()
    print("═" * 64)
    print("Capa 2 · Descargas de scripts e instaladores remotos")
    print("═" * 64)
    download_problems = check_no_script_downloads()
    if download_problems:
        failed = True
        for problem in download_problems:
            print(f"  ❌ {problem}")
    else:
        print("  ✅ Sin descargas de scripts sin hash ni curl | bash")

    print()
    print("═" * 64)
    print("Capa 3 · ${VAR:-default} en bloques 'env:' (no se expande en GitHub Actions)")
    print("═" * 64)
    bash_vars = scan_bash_default_vars()
    if bash_vars:
        failed = True
        print("  ❌ Los siguientes usos de bash-default en 'env:' quedarán vacíos:")
        for path, name in bash_vars:
            print(f"       → {path}: {name}")
        print("     Resuelve el fallback dentro de 'run:', donde bash sí lo expande.")
    else:
        print("  ✅ Sin ${VAR:-default} en bloques 'env:'")

    print()
    print("═" * 64)
    print("Capa 4 · Ratchet de '|| true' sin justificar")
    print("═" * 64)
    silent_problems = check_silent_failures()
    if silent_problems:
        failed = True
        for problem in silent_problems:
            print(f"  ❌ {problem}")
    else:
        print("  ✅ Sin '|| true' sin justificar en workflows de seguridad y sin aumentos en el resto")

    print()
    if failed:
        print("❌ Validación de workflows FALLIDA")
        return 1
    print("✅ Validación de workflows OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
