"""Fixtures et helpers partagés pour les tests Jarvis (100 % isolés, sans serveur ni HA live)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import server as jarvis  # noqa: E402


def make_test_config(notes_dir: Path, **overrides: Any) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "host": "127.0.0.1",
        "port": 4700,
        "boot_brain": "normal",
        "notes_dir": str(notes_dir),
        "pc_access": {
            "enabled": True,
            "allow_shell": True,
            "allow_file_write": True,
            "allow_web": True,
            "allow_uncensored_tools": False,
            "max_tool_steps": 4,
        },
        "auto_router": {
            "enabled": True,
            "code_model": "devstral-small-2-24b-instruct-2512-q4_k_m",
        },
        "security": {
            "api_token": "test-secret-token",
            "require_auth_non_local": True,
            "redact_traces": True,
            "max_body_mb": 20,
        },
        "brains": {
            "normal": {
                "provider": "openai",
                "source": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "model": "qwen3.8:latest",
                "api_key": "ollama",
                "extra_body": {"think": False, "num_ctx": 8192, "keep_alive": "30m"},
                "system_suffix": "Réponds en français.",
            },
            "coder": {
                "provider": "openai",
                "source": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "model": "devstral-small-2-24b-instruct-2512-q4_k_m",
                "api_key": "ollama",
                "mode": "coder",
                "extra_body": {"think": False, "num_ctx": 16384, "keep_alive": "30m"},
                "system_suffix": "Mode code.",
            },
            "uncensored": {
                "provider": "openai",
                "source": "ollama",
                "base_url": "http://127.0.0.1:11434/v1",
                "model": "qwen3.8-uncensored:latest",
                "api_key": "ollama",
                "extra_body": {"think": False, "num_ctx": 8192, "keep_alive": "30m"},
                "system_suffix": "Direct.",
            },
        },
        "vision": {
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "qwen3.8:latest",
            "api_key": "ollama",
        },
        "local_providers": [
            {"name": "ollama", "label": "Ollama", "base_url": "http://127.0.0.1:11434/v1", "api_key": "ollama"},
        ],
        "tts": {
            "engine": "piper",
            "edge_voice": "fr-FR-HenriNeural",
        },
    }
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """Isole CONFIG_PATH, TRACES_FILE, GRAPH_DATA_PATH et notes_dir dans tmp_path."""
    notes_dir = tmp_path / "notes"
    (notes_dir / "_context").mkdir(parents=True, exist_ok=True)
    (notes_dir / "_context" / "PROFIL.md").write_text("# Profil test\nLangue : français.\n", encoding="utf-8")

    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(make_test_config(notes_dir), ensure_ascii=False, indent=2), encoding="utf-8")

    traces_file = tmp_path / "traces" / "interactions.jsonl"
    graph_path = tmp_path / "notes_index.json"

    monkeypatch.setattr(jarvis, "CONFIG_PATH", cfg_path)
    monkeypatch.setattr(jarvis, "TRACES_FILE", traces_file)
    monkeypatch.setattr(jarvis.graph_builder, "GRAPH_DATA_PATH", graph_path)

    return {
        "tmp_path": tmp_path,
        "notes_dir": notes_dir,
        "config_path": cfg_path,
        "traces_file": traces_file,
        "graph_path": graph_path,
    }


@pytest.fixture()
def jarvis_state(isolated_env: dict[str, Path]) -> jarvis.JarvisState:
    return jarvis.JarvisState()
