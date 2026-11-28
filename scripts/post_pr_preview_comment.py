#!/usr/bin/env python3
"""
Script: post_pr_preview_comment.py
Propósito: Inyectar o actualizar comentarios idempotentes en Pull Requests de GitHub
           con el estado, URL y datos FinOps del entorno efímero desplegado o destruido.
"""

import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.request


def get_pr_comments(api_url, repo, pr_number, token, max_pages=20):
    """Comentarios del PR (todas las páginas): la marca puede estar más allá de las 100 primeras."""
    comments = []
    for page in range(1, max_pages + 1):
        url = f"{api_url}/repos/{repo}/issues/{pr_number}/comments?per_page=100&page={page}"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urllib.request.urlopen(req) as resp:
                chunk = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"⚠️ Error al obtener comentarios del PR ({e})")
            break
        comments.extend(chunk)
        if len(chunk) < 100:
            break
    return comments


def post_or_update_comment(api_url, repo, pr_number, token, service_name, action, preview_url, namespace, isolation_mode):
    marker = f"<!-- preview-env-marker:{service_name} -->"
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    if action == "deploy":
        body = f"""{marker}
### 🚀 Entorno Efímero Activo (`{service_name}`)

| Parámetro | Valor |
|---|---|
| **Servicio** | `{service_name}` |
| **URL Efímera** | [{preview_url}]({preview_url}) |
| **Aislamiento** | `{isolation_mode}` (`{namespace}`) |
| **Estado** | 🟢 **Activo y Listo para Validación** |
| **FinOps Quota** | CPU: 500m/1 | RAM: 512Mi/1Gi | Max Pods: 5 |
| **Actualizado** | `{now_utc}` |
| **Ciclo de Vida** | Destrucción automática al fusionar/cerrar el PR (`on: pull_request: closed`) |

> 💡 *Accede directamente a la URL o inspecciona el entorno con:*
> ```bash
> kubectl get pods -n {namespace}
> ```
"""
    else:
        body = f"""{marker}
### 🛑 Entorno Efímero Destruido (`{service_name}`)

| Parámetro | Valor |
|---|---|
| **Servicio** | `{service_name}` |
| **Namespace / Recurso** | `{namespace}` |
| **Estado** | 🔴 **Destruido (Gasto FinOps: $0)** |
| **Fecha de Purgado** | `{now_utc}` |

> 🧹 Todos los recursos temporales han sido purgados del clúster.
"""

    comments = get_pr_comments(api_url, repo, pr_number, token)
    existing_comment_id = None

    for comment in comments:
        if marker in comment.get("body", ""):
            existing_comment_id = comment.get("id")
            break

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    }
    payload = json.dumps({"body": body}).encode("utf-8")

    if existing_comment_id:
        update_url = f"{api_url}/repos/{repo}/issues/comments/{existing_comment_id}"
        req = urllib.request.Request(update_url, data=payload, headers=headers, method="PATCH")
        try:
            with urllib.request.urlopen(req):
                print(f"✅ Comentario del PR #{pr_number} actualizado (Comment ID: {existing_comment_id}).")
        except Exception as e:
            print(f"⚠️ Error al actualizar comentario en PR: {e}")
    else:
        create_url = f"{api_url}/repos/{repo}/issues/{pr_number}/comments"
        req = urllib.request.Request(create_url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req):
                print(f"✅ Nuevo comentario de entorno efímero inyectado en PR #{pr_number}.")
        except Exception as e:
            print(f"⚠️ Error al crear comentario en PR: {e}")


def main():
    parser = argparse.ArgumentParser(description="Inyector de Comentarios de Preview Environments en GitHub PR")
    parser.add_argument("--action", choices=["deploy", "stop"], default="deploy")
    parser.add_argument("--service-name", default=os.getenv("SERVICE_NAME", "app"))
    parser.add_argument("--preview-url", default=os.getenv("PREVIEW_URL", ""))
    parser.add_argument("--namespace", default=os.getenv("PREVIEW_NAMESPACE", ""))
    parser.add_argument("--isolation-mode", default=os.getenv("PREVIEW_ISOLATION_MODE", "namespace"))
    parser.add_argument("--api-url", default=os.getenv("GITHUB_API_URL", "https://api.github.com"))
    parser.add_argument("--repo", default=os.getenv("GITHUB_REPOSITORY", ""))
    parser.add_argument("--pr-number", default=os.getenv("PR_NUMBER", ""))
    parser.add_argument("--token", default=os.getenv("GH_TOKEN", ""))

    args = parser.parse_args()

    if not args.repo or not args.pr_number:
        print("ℹ️ No se detectó contexto de Pull Request (GITHUB_REPOSITORY o PR_NUMBER ausente). Omitiendo.")
        return

    if not args.token:
        print("⚠️ No se detectó GH_TOKEN para comentar en el PR.")
        return

    post_or_update_comment(
        api_url=args.api_url,
        repo=args.repo,
        pr_number=args.pr_number,
        token=args.token,
        service_name=args.service_name,
        action=args.action,
        preview_url=args.preview_url,
        namespace=args.namespace,
        isolation_mode=args.isolation_mode,
    )


if __name__ == "__main__":
    main()
