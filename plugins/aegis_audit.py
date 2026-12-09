"""Plugin Jarvis : greffon d'audit cyberdéfensif aegis-audit (binaire Rust).

Expose trois outils pilotant le CLI `aegis-audit.exe` greffé dans le dépôt :
  - aegis_scan         : audit défensif (SAST, secrets, Docker/IaC, deps) d'un dossier.
  - aegis_hardening    : audit de durcissement Windows en lecture seule.
  - aegis_status       : état du greffon (présence binaire + moteurs LLM détectés).

Le binaire est compilé via scripts\\build-aegis.bat et vit dans
aegis-audit\\target\\release\\aegis-audit.exe. Les rapports sont écrits dans
<repo>\\workspaces\\<workspace>\\ au format .md + .json (convention jarvispc).
"""

import json
import subprocess
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AEGIS_DIR = PROJECT_ROOT / "aegis-audit"
AEGIS_BIN = AEGIS_DIR / "target" / "release" / "aegis-audit.exe"
WORKSPACES_DIR = PROJECT_ROOT / "workspaces"

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ROUTING_KEYWORDS = [
    "aegis",
    "audit",
    "cybersecurite",
    "cybersécurité",
    "securite",
    "sécurité",
    "sécurité informatique",
    "sast",
    "secret",
    "fuites de credentials",
    "hardening",
    "durcissement",
    "devsecops",
    "vulnérabilité",
    "vulnerabilite",
]


def _run_cli(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    """Exécute le binaire aegis-audit.exe.

    Le cwd du subprocess est fixé à PROJECT_ROOT pour que les workspaces soient
    créés sous <repo>\\workspaces\\ (convention jarvispc) et non dans aegis-audit\\.
    """
    return subprocess.run(
        [str(AEGIS_BIN), *args],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=_CREATE_NO_WINDOW,
    )


def _read_report(workspace_id: str) -> dict[str, Any]:
    """Lit le rapport JSON généré dans <repo>\\workspaces\\<workspace>\\."""
    ws_dir = WORKSPACES_DIR / workspace_id
    json_candidates = sorted(ws_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not json_candidates:
        return {}
    with json_candidates[0].open(encoding="utf-8") as fh:
        return json.load(fh)


def aegis_scan(path: str, workspace: str = "projet-audit") -> dict[str, Any]:
    """Audit défensif d'un dossier via le greffon aegis-audit."""
    path_resolved = str(Path(path).resolve())
    if not Path(path_resolved).exists():
        return {"ok": False, "erreur": f"Dossier ou fichier inexistant : {path}"}

    cmd = _run_cli(["scan", path_resolved, "--workspace", workspace])
    if cmd.returncode != 0:
        return {
            "ok": False,
            "erreurs_aegis": True,
            "cmd": " ".join(cmd.args),
            "sortie_stdout": cmd.stdout.strip(),
            "sortie_stderr": cmd.stderr.strip(),
        }

    report = _read_report(workspace)
    findings = report.get("findings", [])
    return {
        "ok": True,
        "outil": "aegis-audit (greffon Rust)",
        "commande": f"scan {path} --workspace {workspace}",
        "cible": path_resolved,
        "workspace": workspace,
        "rapport_json": str(WORKSPACES_DIR / workspace / (report.get("scan_id", "rapport") + ".json"))
        if report.get("scan_id")
        else str(WORKSPACES_DIR / workspace),
        "score_securite": report.get("summary", {}).get("security_score"),
        "total_findings": len(findings),
        "recapitulatif": report.get("summary", {}),
        "outils_externaux": report.get("external_tools", []),
        "findings": findings,
    }


def aegis_hardening(workspace: str = "durcissement-poste") -> dict[str, Any]:
    """Audit de durcissement Windows via le greffon aegis-audit."""
    cmd = _run_cli(["hardening", "--workspace", workspace])
    if cmd.returncode != 0:
        return {
            "ok": False,
            "erreurs_aegis": True,
            "cmd": " ".join(cmd.args),
            "sortie_stdout": cmd.stdout.strip(),
            "sortie_stderr": cmd.stderr.strip(),
        }

    report = _read_report(workspace)
    findings = report.get("findings", [])
    return {
        "ok": True,
        "outil": "aegis-audit (greffon Rust)",
        "commande": f"hardening --workspace {workspace}",
        "cible": report.get("target", "Poste Windows Local"),
        "workspace": workspace,
        "rapport_json": str(WORKSPACES_DIR / workspace / (report.get("scan_id", "rapport") + ".json"))
        if report.get("scan_id")
        else str(WORKSPACES_DIR / workspace),
        "score_securite": report.get("summary", {}).get("security_score"),
        "total_findings": len(findings),
        "recapitulatif": report.get("summary", {}),
        "outils_externaux": report.get("external_tools", []),
        "findings": findings,
    }


def aegis_status() -> dict[str, Any]:
    """État du greffon d'audit aegis-audit."""
    if not AEGIS_BIN.exists():
        return {
            "ok": False,
            "statut": "INFRASTRUCTURE_ABSENTE",
            "binaire": str(AEGIS_BIN),
            "message": (
                "Le binaire aegis-audit.exe est absent. Compilez-le avec "
                r"scripts\\build-aegis.bat avant toute utilisation."
            ),
        }

    info = {
        "ok": True,
        "statut": "INFRASTRUCTURE_PRESENTE",
        "binaire": str(AEGIS_BIN),
        "poids_octets": AEGIS_BIN.stat().st_size,
        "date_modification": Path(AEGIS_BIN).stat().st_mtime,
    }

    engines = _run_cli(["engines"], timeout=60)
    info["moteurs_llm"] = {
        "detectes": engines.returncode == 0,
        "sortie": engines.stdout.strip() or engines.stderr.strip(),
    }
    return info


TOOLS = [
    {
        "name": "aegis_scan",
        "description": (
            "Audit défensif d'un dossier/projet avec le greffon aegis-audit : "
            "SAST, détection de secrets masqués, Docker/IaC et dépendances. "
            "Lecture seule. Génère un rapport Markdown + JSON dans "
            "\\workspaces\\<workspace>\\ (ex: dossier_a_audit, workspace=mon-projet)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Chemin vers le dossier ou fichier à auditer (obligatoire).",
                },
                "workspace": {
                    "type": "string",
                    "description": "Nom du workspace client isolé pour le rapport. Défaut : projet-audit.",
                },
            },
            "required": ["path"],
        },
        "requires_shell": True,
        "requires_write": True,
        "execute": aegis_scan,
    },
    {
        "name": "aegis_hardening",
        "description": (
            "Audit de durcissement du système Windows en lecture seule avec aegis-audit : "
            "antivirus/protection temps réel, mises à jour, services, registre. "
            "Génère un rapport Markdown + JSON dans \\workspaces\\<workspace>\\ (ex: workspace=poste-local)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "workspace": {
                    "type": "string",
                    "description": "Nom du workspace client isolé pour le rapport. Défaut : durcissement-poste.",
                },
            },
        },
        "requires_shell": True,
        "requires_write": True,
        "execute": aegis_hardening,
    },
    {
        "name": "aegis_status",
        "description": (
            "État du greffon d'audit aegis-audit : vérifie la présence du binaire Rust greffé et "
            "liste les moteurs LLM locaux détectés (Ollama, LM Studio...). Aucun argument requis."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
        },
        "requires_shell": True,
        "execute": aegis_status,
    },
]
