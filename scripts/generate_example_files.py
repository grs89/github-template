#!/usr/bin/env python3
"""Genera los archivos de ejemplo (*.example) del repositorio que usa las plantillas (job generate_example_files).

Escribe junto al codigo y nunca toca un archivo que ya exista:
  sonar-project.properties.example   raiz; 'multimodule' con 2 o mas modulos, 'flat' si no
  .gitleaks.toml.example             raiz y carpeta de cada servicio: Gitleaks lee el .gitleaks.toml de la carpeta
                                     que escanea y en un monorepo cada servicio se escanea desde la suya
  .checkov.yaml.example              raiz, solo si hay Dockerfile, Terraform o manifiestos de Kubernetes

Servicios: carpetas con Dockerfile hasta 3 niveles, el criterio de generate_init_trigger (03-start/init.yml).

Uso: generate_example_files.py [--root .] [--examples-dir D] [--artifacts-dir example-files] [--list F] [--dry-run]
"""
import argparse
import os
import re
import shutil
import sys

import generate_sonar_properties as gsp

SOURCES = {
    "sonar": "sonar-project.properties.example",
    "gitleaks": "gitleaks.toml.example",
    "checkov": "checkov.yaml.example",
}
SONAR_OUT = "sonar-project.properties.example"
GITLEAKS_OUT = ".gitleaks.toml.example"
CHECKOV_OUT = ".checkov.yaml.example"
SKIP_DIRS = {".git", "node_modules", ".terraform"}
API_VERSION = re.compile(r"^apiVersion:", re.M)
KIND = re.compile(r"^kind:", re.M)


def is_dockerfile(name: str) -> bool:
    return name == "Dockerfile" or name.startswith("Dockerfile.") or name.endswith(".dockerfile")


def find_services(root: str = ".") -> list:
    """Carpetas con Dockerfile hasta 3 niveles, igual que generate_init_trigger ('root' es la raiz del repo)."""
    found = set()
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if ".git" in dirnames:
            dirnames.remove(".git")
        if any(is_dockerfile(f) for f in filenames):
            found.add("root" if rel == "." else rel)
        if depth >= 2:                      # un archivo de una carpeta de nivel 2 ya esta en el nivel 3
            dirnames[:] = []
    return sorted(found)


def _walk_files(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            yield os.path.join(dirpath, name)


def has_iac(root: str, services: list) -> bool:
    """Donde existe checkov_scan: Dockerfile, Terraform o manifiestos de Kubernetes."""
    if services:
        return True
    for path in _walk_files(root):
        if path.endswith(".tf"):
            return True
        if path.endswith((".yml", ".yaml")):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    head = fh.read(8192)
            except OSError:
                continue
            if API_VERSION.search(head) and KIND.search(head):
                return True
    return False


def examples_dir(explicit: str = ""):
    """Carpeta con los tres .example: la indicada, /app/examples (imagen) o examples/ (repo de plantillas)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (explicit, os.path.join(here, "examples"), os.path.join(here, "..", "examples")):
        if candidate and all(os.path.isfile(os.path.join(candidate, n)) for n in SOURCES.values()):
            return candidate
    return None


def _read(directory: str, name: str) -> str:
    with open(os.path.join(directory, name), encoding="utf-8") as fh:
        return fh.read()


def sonar_text(root: str, example: str) -> str:
    modules = gsp.detect_modules(root)
    mode = "multimodule" if len(modules) > 1 else "flat"
    key = os.environ.get("CI_PROJECT_PATH_SLUG") or os.environ.get("CI_PROJECT_NAME") or os.path.basename(os.path.abspath(root))
    cfg = {"key": key, "sources": ".", "tests": gsp.module_tests(root, "") if mode == "flat" else ""}
    return gsp.build(mode, cfg, modules, root, example)


def plan(root: str, directory: str) -> dict:
    """{ruta relativa a root: contenido} de todo lo que corresponde generar."""
    services = find_services(root)
    gitleaks = _read(directory, SOURCES["gitleaks"])
    files = {
        SONAR_OUT: sonar_text(root, _read(directory, SOURCES["sonar"])),
        GITLEAKS_OUT: gitleaks,
    }
    for service in services:
        if service != "root":
            files[os.path.join(service, GITLEAKS_OUT)] = gitleaks
    if has_iac(root, services):
        files[CHECKOV_OUT] = _read(directory, SOURCES["checkov"])
    return files


def write_new(root: str, rel: str, text: str, dry_run: bool) -> bool:
    path = os.path.join(root, rel)
    if os.path.exists(path):
        print(f"⏭️  {rel} ya existe: no se sobrescribe.")
        return False
    if not dry_run:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(f"📄 {rel}{' (simulación)' if dry_run else ''}")
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--examples-dir", default="")
    ap.add_argument("--artifacts-dir", default="", help="copia aqui lo generado, con la misma estructura")
    ap.add_argument("--list", default="", help="escribe aqui las rutas generadas, una por linea")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    directory = examples_dir(args.examples_dir)
    if not directory:
        print(f"❌ No se encontraron {', '.join(SOURCES.values())} (ni en /app/examples ni en examples/).", file=sys.stderr)
        return 1

    generated = [rel for rel, text in sorted(plan(args.root, directory).items())
                 if write_new(args.root, rel, text, args.dry_run)]
    if not args.dry_run:
        if args.artifacts_dir:
            for rel in generated:
                destino = os.path.join(args.artifacts_dir, rel)
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                shutil.copyfile(os.path.join(args.root, rel), destino)
        if args.list:
            with open(args.list, "w", encoding="utf-8") as fh:
                fh.write("".join(f"{rel}\n" for rel in generated))
    print(f"✅ {len(generated)} archivo(s) de ejemplo generado(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
