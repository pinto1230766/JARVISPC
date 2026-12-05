"""
Plugin Jarvis — Génération d'images 100 % locale via Qwen-Image-2.1 (GGUF Q8_0) + stable-diffusion.cpp (Vulkan AMD).
Zéro cloud, zéro coût : utilise la RX 7900 XTX locale via Vulkan.
"""

from __future__ import annotations

import datetime
import re
import subprocess
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "captures_screen" / "generated"
SD_DIR = Path(r"E:\tools\stable-diffusion.cpp")
MODEL_DIR = Path(r"E:\MODELS_LLM\Qwen-Image-2.1")

ROUTING_KEYWORDS = [
    "génère une image",
    "genere une image",
    "crée une image",
    "cree une image",
    "dessine",
    "illustration",
    "qwen-image",
    "qwen image",
    "image ia",
    "photo ia",
]


def _find_sd_cli() -> Path | None:
    if not SD_DIR.is_dir():
        return None
    for name in ("sd-cli.exe", "sd.exe"):
        for p in SD_DIR.rglob(name):
            if p.is_file():
                return p
    return None


def _find_model_files() -> dict[str, Path | None]:
    res: dict[str, Path | None] = {"diffusion": None, "llm": None, "vae": None}
    if not MODEL_DIR.is_dir():
        return res
    for p in sorted(MODEL_DIR.rglob("*")):
        if not p.is_file():
            continue
        low = p.name.lower()
        if low.endswith(".gguf") and "qwen-image" in low and res["diffusion"] is None:
            res["diffusion"] = p
        elif low.endswith(".gguf") and ("qwen3-vl" in low or "qwen2.5-vl" in low) and res["llm"] is None:
            res["llm"] = p
        elif "vae" in low and low.endswith((".safetensors", ".gguf")) and res["vae"] is None:
            res["vae"] = p
    return res


def _build_sd_command(
    sd_cli: Path,
    models: dict[str, Path],
    *,
    prompt: str,
    negative_prompt: str,
    out_path: Path,
    width: int,
    height: int,
    steps: int,
    cfg_scale: float,
    seed: int,
) -> list[str]:
    cmd = [
        str(sd_cli),
        "--diffusion-model",
        str(models["diffusion"]),
        "--llm",
        str(models["llm"]),
        "--vae",
        str(models["vae"]),
        "-p",
        prompt,
        "-W",
        str(width),
        "-H",
        str(height),
        "--steps",
        str(steps),
        "--cfg-scale",
        str(cfg_scale),
        "--offload-to-cpu",
        "-o",
        str(out_path),
    ]
    if negative_prompt.strip():
        cmd.extend(["-n", negative_prompt.strip()])
    if seed >= 0:
        cmd.extend(["-s", str(seed)])
    return cmd


def _exec_qwen_image_status(_args: dict[str, Any]) -> dict[str, Any]:
    sd_cli = _find_sd_cli()
    models = _find_model_files()
    ready = bool(sd_cli and models["diffusion"] and models["llm"] and models["vae"])
    return {
        "ok": True,
        "ready": ready,
        "sd_cli": str(sd_cli) if sd_cli else None,
        "diffusion_model": str(models["diffusion"]) if models["diffusion"] else None,
        "llm_encoder": str(models["llm"]) if models["llm"] else None,
        "vae": str(models["vae"]) if models["vae"] else None,
        "output_dir": str(OUTPUT_DIR),
    }


def _exec_generate_local_image(args: dict[str, Any]) -> dict[str, Any]:
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return {"ok": False, "error": "Le paramètre 'prompt' est requis."}

    sd_cli = _find_sd_cli()
    if sd_cli is None:
        return {"ok": False, "error": f"Binaire stable-diffusion.cpp introuvable dans {SD_DIR}."}

    models = _find_model_files()
    missing = [k for k, v in models.items() if v is None]
    if missing:
        return {
            "ok": False,
            "error": f"Composant(s) Qwen-Image-2.1 manquant(s) dans {MODEL_DIR} : {', '.join(missing)}",
        }

    width = max(512, min(1536, (int(args.get("width", 1024)) // 64) * 64))
    height = max(512, min(1536, (int(args.get("height", 1024)) // 64) * 64))
    steps = max(4, min(50, int(args.get("steps", 20))))
    cfg_scale = max(1.0, min(10.0, float(args.get("cfg_scale", 1.0))))
    seed = int(args.get("seed", -1))
    negative_prompt = str(args.get("negative_prompt") or "")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", prompt[:36]).strip("_") or "image"
    out_path = OUTPUT_DIR / f"qwen21_{ts}_{slug}.png"

    cmd = _build_sd_command(
        sd_cli,
        {"diffusion": models["diffusion"], "llm": models["llm"], "vae": models["vae"]},  # type: ignore[dict-item]
        prompt=prompt,
        negative_prompt=negative_prompt,
        out_path=out_path,
        width=width,
        height=height,
        steps=steps,
        cfg_scale=cfg_scale,
        seed=seed,
    )

    t0 = time.perf_counter()
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(sd_cli.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=300,
            creationflags=creationflags,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Timeout génération image (> 300 s)."}
    except Exception as exc:
        return {"ok": False, "error": f"Erreur lancement stable-diffusion.cpp : {exc}"}

    elapsed = round(time.perf_counter() - t0, 2)
    if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 1000:
        return {
            "ok": True,
            "image_path": str(out_path),
            "size_kb": round(out_path.stat().st_size / 1024.0, 1),
            "width": width,
            "height": height,
            "steps": steps,
            "seconds": elapsed,
            "engine": "Qwen-Image-2.1 (GGUF Q8_0 / Vulkan)",
        }

    err = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace").strip()[-350:]
    return {"ok": False, "error": f"Échec génération image (rc={proc.returncode}) : {err}"}


TOOLS = [
    {
        "name": "generate_local_image",
        "description": (
            "Génère une image 100 % localement sur le GPU AMD (Vulkan) avec Qwen-Image-2.1 (GGUF Q8_0). "
            "Retourne le chemin du fichier PNG généré."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Description détaillée de l'image à générer."},
                "negative_prompt": {"type": "string", "description": "Éléments à éviter (optionnel)."},
                "width": {"type": "integer", "description": "Largeur en pixels (défaut: 1024)."},
                "height": {"type": "integer", "description": "Hauteur en pixels (défaut: 1024)."},
                "steps": {"type": "integer", "description": "Nombre d'étapes (défaut: 20)."},
                "cfg_scale": {"type": "number", "description": "CFG scale (défaut: 1.0 pour Qwen-Image-2.1)."},
                "seed": {"type": "integer", "description": "Graine aléatoire (-1 = aléatoire)."},
            },
            "required": ["prompt"],
        },
        "requires_write": True,
        "execute": _exec_generate_local_image,
    },
    {
        "name": "qwen_image_status",
        "description": "Vérifie si Qwen-Image-2.1 (GGUF Q8_0 + VAE + Qwen3-VL + stable-diffusion.cpp Vulkan) est prêt en local.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _exec_qwen_image_status,
    },
]
