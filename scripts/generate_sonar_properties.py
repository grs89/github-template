#!/usr/bin/env python3
"""Genera y filtra sonar-project.properties para sast/sonarcube-scan_generic.yml.

Subcomandos:
  detect-modules             imprime los modulos del monorepo (carpetas con manifiesto), separados por espacio
  generate --out F [--examples E]
                             escribe F con lo detectado (activo) y, debajo, los ejemplos de E comentados.
                             Lee SONAR_GEN_* del entorno (ver _config_from_env).
  filter --in F --out G      copia F sin sonar.modules ni sus lineas por modulo (para pipelines por servicio)

Modos de generate (SONAR_GEN_MODE):
  flat        proyecto unico: clave, fuentes, tests, exclusiones y cobertura
  multimodule monorepo en un solo job: sonar.modules + ajustes por modulo
  shared      pipeline de un servicio: solo ajustes comunes (la clave y las fuentes las da el pipeline por -D)
"""
import argparse
import os
import sys

MANIFESTS = {"package.json", "requirements.txt", "pyproject.toml", "setup.py", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts"}
IGNORED_DIRS = {"node_modules", "venv", ".venv", ".sonar", ".git"}
TEST_DIRS = ("src/test", "__tests__", "tests", "test")

HEADER = [
    "# sonar-project.properties — generado automáticamente por el pipeline",
    "# Está en el repositorio para que ajustes la configuración de SonarQube: edítalo y haz commit.",
    "# Los parámetros -D del pipeline (clave, fuentes, tests, cobertura) tienen prioridad sobre este archivo.",
    "# Abajo hay ejemplos comentados de todas las opciones; descomenta y ajusta lo que necesites.",
]


def detect_modules(root: str = ".") -> list:
    """Carpetas de primer nivel que contienen un manifiesto de build (monorepo)."""
    mods = []
    for entry in sorted(os.scandir(root), key=lambda e: e.name):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name in IGNORED_DIRS:
            continue
        try:
            if any(f.is_file() and f.name in MANIFESTS for f in os.scandir(entry.path)):
                mods.append(entry.name)
        except OSError:
            pass
    return mods


def module_tests(root: str, module: str) -> str:
    for d in TEST_DIRS:
        if os.path.isdir(os.path.join(root, module, d)):
            return d
    return ""


def comment_out(text: str) -> list:
    """Ejemplos: toda linea con contenido pasa a comentario para no duplicar ni pisar los valores activos."""
    out = []
    for line in text.splitlines():
        out.append(line if not line.strip() or line.lstrip().startswith("#") else f"# {line}")
    return out


def build(mode: str, cfg: dict, modules=None, root: str = ".", examples: str = "") -> str:
    """Contenido del archivo. cfg: key, sources, tests, exclusions, coverage_exclusions, java_binaries,
    jacoco, lcov, pycov, gocov, qg_wait (todas opcionales salvo key en flat/multimodule)."""
    modules = modules or []
    lines = list(HEADER) + [""]

    def opt(prop, value):
        if value:
            lines.append(f"{prop}={value}")

    if mode in ("flat", "multimodule"):
        key = cfg.get("key") or "mi-proyecto"
        lines.append(f"sonar.projectKey={key}")
    if mode == "multimodule":
        lines.append(f"sonar.projectName={cfg.get('key') or 'mi-proyecto'}")
        lines.append(f"sonar.modules={','.join(modules)}")
        lines.append("")
        for mod in modules:
            lines += [f"{mod}.sonar.projectName={cfg.get('key') or 'mi-proyecto'} - {mod}",
                      f"{mod}.sonar.projectBaseDir={mod}", f"{mod}.sonar.sources=."]
            tests = module_tests(root, mod)
            if tests:
                lines += [f"{mod}.sonar.tests={tests}", f"{mod}.sonar.exclusions=**/{tests}/**"]
            lines.append("")
    if mode == "flat":
        opt("sonar.sources", cfg.get("sources") or ".")
        opt("sonar.tests", cfg.get("tests"))
        opt("sonar.java.binaries", cfg.get("java_binaries"))
        opt("sonar.coverage.jacoco.xmlReportPaths", cfg.get("jacoco"))
        opt("sonar.javascript.lcov.reportPaths", cfg.get("lcov"))
        opt("sonar.python.coverage.reportPaths", cfg.get("pycov"))
        opt("sonar.go.coverage.reportPaths", cfg.get("gocov"))
    opt("sonar.exclusions", cfg.get("exclusions"))
    opt("sonar.coverage.exclusions", cfg.get("coverage_exclusions"))
    lines.append(f"sonar.qualitygate.wait={cfg.get('qg_wait') or 'true'}")

    if examples.strip():
        lines += ["", "# " + "=" * 77, "# EJEMPLOS (comentados): descomenta y ajusta", "# " + "=" * 77]
        lines += comment_out(examples)
    return "\n".join(lines) + "\n"


def filter_for_service(text: str) -> str:
    """Quita sonar.modules y las lineas '<modulo>.sonar.*': un pipeline por servicio no debe analizar todos los modulos."""
    mods = []
    for line in text.splitlines():
        if line.strip().startswith("sonar.modules="):
            mods = [m.strip() for m in line.split("=", 1)[1].split(",") if m.strip()]
    prefixes = tuple(f"{m}." for m in mods)
    kept = [l for l in text.splitlines()
            if not l.strip().startswith("sonar.modules=") and not (prefixes and l.strip().startswith(prefixes))]
    return "\n".join(kept) + "\n"


def _config_from_env() -> dict:
    e = os.environ.get
    return {
        "key": e("SONAR_GEN_KEY", ""), "sources": e("SONAR_GEN_SOURCES", ""), "tests": e("SONAR_GEN_TESTS", ""),
        "exclusions": e("SONAR_GEN_EXCLUSIONS", ""), "coverage_exclusions": e("SONAR_COVERAGE_EXCLUSIONS", ""),
        "java_binaries": e("SONAR_GEN_JAVA_BINARIES", ""), "jacoco": e("SONAR_GEN_JACOCO", ""),
        "lcov": e("SONAR_GEN_LCOV", ""), "pycov": e("SONAR_GEN_PYCOV", ""), "gocov": e("SONAR_GEN_GOCOV", ""),
        "qg_wait": e("SONAR_QUALITY_GATE_WAIT", ""),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("detect-modules")
    g = sub.add_parser("generate")
    g.add_argument("--out", required=True)
    g.add_argument("--examples", default="")
    g.add_argument("--root", default=".")
    f = sub.add_parser("filter")
    f.add_argument("--in", dest="src", required=True)
    f.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    if args.cmd == "detect-modules":
        print(" ".join(detect_modules()))
    elif args.cmd == "generate":
        mode = os.environ.get("SONAR_GEN_MODE", "flat")
        if mode not in ("flat", "multimodule", "shared"):
            print(f"modo invalido: {mode}", file=sys.stderr)
            return 2
        examples = ""
        if args.examples and os.path.isfile(args.examples):
            with open(args.examples, encoding="utf-8") as fh:
                examples = fh.read()
        modules = detect_modules(args.root) if mode == "multimodule" else []
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(build(mode, _config_from_env(), modules, args.root, examples))
    else:
        with open(args.src, encoding="utf-8") as fh:
            text = fh.read()
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(filter_for_service(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
