"""
Chargeur automatique des plugins Jarvis.
Tout fichier .py dans E:\\JARVISPC\\plugins\\ (sauf ceux commençant par '_')
qui expose une liste TOOLS est chargé dynamiquement au démarrage.
"""

import importlib.util
import logging
import sys
from pathlib import Path
from typing import Any

PLUGINS_DIR = Path(__file__).resolve().parent
logger = logging.getLogger("jarvis.plugins")


def load_all_plugins() -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Retourne (tools_registry, loaded_plugin_names)."""
    registry: dict[str, dict[str, Any]] = {}
    loaded_names: list[str] = []

    py_files = [p for p in sorted(PLUGINS_DIR.glob("*.py")) if not p.name.startswith("_")]
    expected_modules = {f"jarvis_plugin_{p.stem}" for p in py_files}
    for existing_mod in list(sys.modules.keys()):
        if existing_mod.startswith("jarvis_plugin_") and existing_mod not in expected_modules:
            sys.modules.pop(existing_mod, None)
            logger.info("Module plugin supprimé purgé de sys.modules : %s", existing_mod)

    for py_file in py_files:
        module_name = f"jarvis_plugin_{py_file.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, py_file)
            if spec is None or spec.loader is None:
                continue
            mod = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = mod
            spec.loader.exec_module(mod)
            tools = getattr(mod, "TOOLS", None)
            routing_keywords = getattr(mod, "ROUTING_KEYWORDS", None)
            if isinstance(tools, list):
                for t in tools:
                    if not isinstance(t, dict):
                        continue
                    name = t.get("name")
                    fn = t.get("execute")
                    if name and callable(fn):
                        if name in registry:
                            prev_plugin = registry[name].get("plugin", "?")
                            logger.warning(
                                "Collision de nom d'outil '%s' : plugin '%s' remplace '%s'.",
                                name,
                                py_file.stem,
                                prev_plugin,
                            )
                        registry[name] = {
                            "name": name,
                            "plugin": py_file.stem,
                            "description": t.get("description", ""),
                            "parameters": t.get("parameters", {"type": "object", "properties": {}}),
                            "requires_shell": bool(t.get("requires_shell", False)),
                            "requires_write": bool(t.get("requires_write", False)),
                            "requires_web": bool(t.get("requires_web", False)),
                            "routing_keywords": routing_keywords,
                            "execute": fn,
                        }
                loaded_names.append(py_file.stem)
        except Exception as exc:
            sys.modules.pop(module_name, None)
            logger.error("Erreur chargement plugin %s : %s", py_file.name, exc)
            print(f"[PLUGIN ERREUR] {py_file.name} : {exc}")

    return registry, loaded_names


def get_openai_tools_schema(registry: dict[str, dict[str, Any]], pc_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Convertit le registre de plugins en schémas d'outils OpenAI compatibles."""
    if not bool(pc_cfg.get("enabled", True)):
        return []
    schemas = []
    allow_shell = bool(pc_cfg.get("allow_shell", True))
    allow_write = bool(pc_cfg.get("allow_file_write", True))
    allow_web = bool(pc_cfg.get("allow_web", True))

    for tool in registry.values():
        if tool.get("requires_shell") and not allow_shell:
            continue
        if tool.get("requires_write") and not allow_write:
            continue
        if tool.get("requires_web") and not allow_web:
            continue
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["parameters"],
                },
            }
        )
    return schemas
