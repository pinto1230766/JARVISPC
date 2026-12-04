"""Plugin Jarvis : gestion et synchronisation des modèles locaux (Ollama, LM Studio, Strata, llama.cpp)."""

import json
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_DEFAULT_PROVIDERS: list[dict[str, str]] = [
    {"name": "ollama", "label": "Ollama", "base_url": "http://127.0.0.1:11434/v1", "api_key": "ollama"},
    {"name": "lmstudio", "label": "LM Studio", "base_url": "http://127.0.0.1:1234/v1", "api_key": "lm-studio"},
    {"name": "strata", "label": "Strata", "base_url": "http://127.0.0.1:8091/v1", "api_key": "strata"},
    {"name": "llamacpp", "label": "llama.cpp", "base_url": "http://127.0.0.1:8090/v1", "api_key": "llamacpp"},
]


def _load_local_providers() -> list[dict[str, str]]:
    """Lit les fournisseurs locaux (ollama, lmstudio, strata, llamacpp) depuis config.json."""
    cfg_path = PROJECT_ROOT / "config.json"
    providers: dict[str, dict[str, str]] = {p["name"]: dict(p) for p in _DEFAULT_PROVIDERS}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
            for item in cfg.get("local_providers", []):
                if isinstance(item, dict) and item.get("name") and item.get("base_url"):
                    name = str(item["name"]).strip().lower()
                    providers[name] = {
                        "name": name,
                        "label": str(item.get("label") or name),
                        "base_url": str(item["base_url"]).strip(),
                        "api_key": str(item.get("api_key") or name),
                    }
            # Support optionnel de clés directes cfg["strata"] / cfg["llamacpp"] si présentes
            for key in ("strata", "llamacpp"):
                sub = cfg.get(key)
                if isinstance(sub, dict) and sub.get("base_url"):
                    providers[key] = {
                        "name": key,
                        "label": str(sub.get("label") or key),
                        "base_url": str(sub["base_url"]).strip(),
                        "api_key": str(sub.get("api_key") or key),
                    }
        except Exception:
            pass
    return list(providers.values())


def _query_provider_models(base_url: str, api_key: str) -> list[str]:
    url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {api_key}"})
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return [m.get("id", "") for m in data.get("data", []) if m.get("id")]
    except Exception:
        return []


def _list_local_models(_args: dict[str, Any]) -> dict[str, Any]:
    providers = _load_local_providers()
    by_name: dict[str, list[str]] = {}
    provider_details: dict[str, dict[str, Any]] = {}
    for p in providers:
        models = _query_provider_models(p["base_url"], p["api_key"])
        name = p["name"]
        by_name[name] = models
        provider_details[name] = {
            "label": p["label"],
            "base_url": p["base_url"],
            "count": len(models),
            "models": models,
        }

    ollama = by_name.get("ollama", [])
    lmstudio = by_name.get("lmstudio", [])
    strata = by_name.get("strata", [])
    llamacpp = by_name.get("llamacpp", [])
    return {
        "ok": True,
        "ollama_count": len(ollama),
        "ollama_models": ollama,
        "lmstudio_count": len(lmstudio),
        "lmstudio_models": lmstudio,
        "strata_count": len(strata),
        "strata_models": strata,
        "llamacpp_count": len(llamacpp),
        "llamacpp_models": llamacpp,
        "providers": provider_details,
    }


def _sync_local_models(args: dict[str, Any]) -> dict[str, Any]:
    dry_run = bool(args.get("dry_run", False))
    script = PROJECT_ROOT / "sync-llm.ps1"
    if not script.exists():
        return {"ok": False, "error": f"Script introuvable : {script}"}
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    if dry_run:
        cmd.append("-DryRun")
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-1500:],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


TOOLS = [
    {
        "name": "list_local_models",
        "description": "Liste tous les modèles LLM locaux actuellement détectés sur Ollama, LM Studio, Strata et llama.cpp.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _list_local_models,
    },
    {
        "name": "sync_local_models",
        "description": "Lance la synchronisation zéro-duplication (HardLinks NTFS) entre LM Studio et Ollama.",
        "requires_shell": True,
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "dry_run": {"type": "boolean", "description": "Simuler sans rien modifier (défaut false)."},
            },
        },
        "execute": _sync_local_models,
    },
]

