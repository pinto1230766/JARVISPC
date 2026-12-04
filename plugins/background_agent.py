"""Plugin Jarvis : lancement et suivi de tâches autonomes en arrière-plan (Background Agent)."""

from typing import Any

# Callbacks injectés par server.py
_START_TASK_CB = None
_LIST_TASKS_CB = None
_CANCEL_TASK_CB = None

ROUTING_KEYWORDS = [
    "arrière-plan",
    "arriere-plan",
    "tâche de fond",
    "tache de fond",
    "background",
    "start_background_task",
    "list_background_tasks",
    "cancel_background_task",
]


def set_task_callbacks(start_cb, list_cb, cancel_cb=None) -> None:
    global _START_TASK_CB, _LIST_TASKS_CB, _CANCEL_TASK_CB
    _START_TASK_CB = start_cb
    _LIST_TASKS_CB = list_cb
    _CANCEL_TASK_CB = cancel_cb


def _start_background_task(args: dict[str, Any]) -> dict[str, Any]:
    if _START_TASK_CB is None:
        return {"ok": False, "error": "Gestionnaire de tâches de fond non initialisé."}
    title = str(args.get("title", "Tâche en arrière-plan")).strip()
    prompt = str(args.get("prompt", "")).strip()
    if not prompt:
        return {"ok": False, "error": "Paramètre 'prompt' requis."}
    task = _START_TASK_CB(title, prompt)
    if not isinstance(task, dict):
        return {"ok": False, "error": "Réponse invalide du gestionnaire de tâches."}
    if task.get("ok") is False:
        return task
    return {"ok": True, "task_id": task["id"], "title": task["title"], "status": task["status"]}


def _list_background_tasks(_args: dict[str, Any]) -> dict[str, Any]:
    if _LIST_TASKS_CB is None:
        return {"ok": False, "error": "Gestionnaire de tâches de fond non initialisé."}
    tasks = _LIST_TASKS_CB()
    return {"ok": True, "count": len(tasks), "tasks": tasks}


def _cancel_background_task(args: dict[str, Any]) -> dict[str, Any]:
    if _CANCEL_TASK_CB is None:
        return {"ok": False, "error": "Annulation de tâche non initialisée."}
    task_id = str(args.get("task_id", "")).strip()
    if not task_id:
        return {"ok": False, "error": "Paramètre 'task_id' requis."}
    return _CANCEL_TASK_CB(task_id)


TOOLS = [
    {
        "name": "start_background_task",
        "description": "Lance une tâche longue autonome en arrière-plan sans bloquer la conversation vocale (max 3 actives, sans récursion).",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Titre court de la tâche."},
                "prompt": {"type": "string", "description": "Instruction complète que Jarvis exécutera en arrière-plan."},
            },
            "required": ["title", "prompt"],
        },
        "requires_shell": False,
        "requires_write": False,
        "requires_web": False,
        "execute": _start_background_task,
    },
    {
        "name": "list_background_tasks",
        "description": "Liste les tâches de fond lancées par Jarvis avec leur statut (running/done/error/cancelled) et leur résultat.",
        "parameters": {"type": "object", "properties": {}},
        "requires_shell": False,
        "requires_write": False,
        "requires_web": False,
        "execute": _list_background_tasks,
    },
    {
        "name": "cancel_background_task",
        "description": "Annule une tâche d'arrière-plan en cours à partir de son identifiant task_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Identifiant de la tâche à annuler."},
            },
            "required": ["task_id"],
        },
        "requires_shell": False,
        "requires_write": False,
        "requires_web": False,
        "execute": _cancel_background_task,
    },
]
