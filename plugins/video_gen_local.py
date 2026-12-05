"""
Plugin Jarvis — Génération vidéo 100 % locale via Wan 2.1 (T2V 1.3B) + stable-diffusion.cpp (Vulkan AMD).
Zéro cloud, zéro coût : tourne sur la RX 7900 XTX locale via Vulkan, avec export MP4 automatique si ffmpeg est présent.
"""

from __future__ import annotations

import datetime
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "captures_screen" / "generated"
SD_DIR = Path(r"E:\tools\stable-diffusion.cpp")
WAN_DIR = Path(r"E:\MODELS_LLM\Wan2.1")

ROUTING_KEYWORDS = [
    "génère une vidéo",
    "genere une video",
    "crée une vidéo",
    "cree une video",
    "vidéo ia",
    "video ia",
    "wan 2.1",
    "wan2.1",
    "animation ia",
]


def _find_sd_cli() -> Path | None:
    if not SD_DIR.is_dir():
        return None
    for name in ("sd-cli.exe", "sd.exe"):
        for p in SD_DIR.rglob(name):
            if p.is_file():
                return p
    return None


def _find_wan_files() -> dict[str, Path | None]:
    res: dict[str, Path | None] = {"diffusion": None, "t5xxl": None, "vae": None}
    if not WAN_DIR.is_dir():
        return res
    for p in sorted(WAN_DIR.rglob("*")):
        if not p.is_file():
            continue
        low = p.name.lower()
        if "wan2.1" in low and "vae" not in low and low.endswith((".safetensors", ".gguf")) and res["diffusion"] is None:
            res["diffusion"] = p
        elif "t5" in low and low.endswith((".gguf", ".safetensors")) and res["t5xxl"] is None:
            res["t5xxl"] = p
        elif "vae" in low and low.endswith((".safetensors", ".gguf")) and res["vae"] is None:
            res["vae"] = p
    return res


def _build_wan_command(
    sd_cli: Path,
    models: dict[str, Path],
    *,
    prompt: str,
    negative_prompt: str,
    out_path: Path,
    width: int,
    height: int,
    video_frames: int,
    fps: int,
    steps: int,
    cfg_scale: float,
    flow_shift: float,
    seed: int,
) -> list[str]:
    cmd = [
        str(sd_cli),
        "-M",
        "vid_gen",
        "--diffusion-model",
        str(models["diffusion"]),
        "--t5xxl",
        str(models["t5xxl"]),
        "--vae",
        str(models["vae"]),
        "-p",
        prompt,
        "-W",
        str(width),
        "-H",
        str(height),
        "--video-frames",
        str(video_frames),
        "--fps",
        str(fps),
        "--steps",
        str(steps),
        "--cfg-scale",
        str(cfg_scale),
        "--flow-shift",
        str(flow_shift),
        "--sampling-method",
        "euler",
        "--offload-to-cpu",
        "-o",
        str(out_path),
    ]
    if negative_prompt.strip():
        cmd.extend(["-n", negative_prompt.strip()])
    if seed >= 0:
        cmd.extend(["-s", str(seed)])
    return cmd


def _convert_to_mp4(src_video: Path) -> Path:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        venv_ff = PROJECT_ROOT / "open-webui-venv" / "Scripts" / "ffmpeg.exe"
        if venv_ff.is_file():
            ffmpeg_bin = str(venv_ff)
    if not ffmpeg_bin or src_video.suffix.lower() == ".mp4":
        return src_video
    mp4_path = src_video.with_suffix(".mp4")
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(src_video),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(mp4_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and mp4_path.is_file() and mp4_path.stat().st_size > 1000:
            src_video.unlink(missing_ok=True)
            return mp4_path
    except Exception:
        pass
    return src_video


def _exec_wan_video_status(_args: dict[str, Any]) -> dict[str, Any]:
    sd_cli = _find_sd_cli()
    models = _find_wan_files()
    ready = bool(sd_cli and models["diffusion"] and models["t5xxl"] and models["vae"])
    return {
        "ok": True,
        "ready": ready,
        "sd_cli": str(sd_cli) if sd_cli else None,
        "diffusion_model": str(models["diffusion"]) if models["diffusion"] else None,
        "t5xxl": str(models["t5xxl"]) if models["t5xxl"] else None,
        "vae": str(models["vae"]) if models["vae"] else None,
        "output_dir": str(OUTPUT_DIR),
    }


def _exec_generate_local_video(args: dict[str, Any]) -> dict[str, Any]:
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return {"ok": False, "error": "Le paramètre 'prompt' est requis."}

    sd_cli = _find_sd_cli()
    if sd_cli is None:
        return {"ok": False, "error": f"Binaire stable-diffusion.cpp introuvable dans {SD_DIR}."}

    models = _find_wan_files()
    missing = [k for k, v in models.items() if v is None]
    if missing:
        return {"ok": False, "error": f"Composant(s) Wan 2.1 manquant(s) dans {WAN_DIR} : {', '.join(missing)}"}

    width = max(320, min(832, (int(args.get("width", 640)) // 16) * 16))
    height = max(240, min(480, (int(args.get("height", 384)) // 16) * 16))
    # Wan utilise 4*k + 1 images (ex: 17, 25, 33, 49)
    raw_frames = max(9, min(65, int(args.get("video_frames", 25))))
    video_frames = ((raw_frames - 1) // 4) * 4 + 1
    fps = max(8, min(24, int(args.get("fps", 16))))
    steps = max(6, min(40, int(args.get("steps", 20))))
    cfg_scale = max(1.0, min(12.0, float(args.get("cfg_scale", 6.0))))
    flow_shift = max(1.0, min(10.0, float(args.get("flow_shift", 3.0))))
    seed = int(args.get("seed", -1))
    negative_prompt = str(args.get("negative_prompt") or "")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", prompt[:32]).strip("_") or "video"
    raw_out = OUTPUT_DIR / f"wan21_{ts}_{slug}.avi"

    cmd = _build_wan_command(
        sd_cli,
        {"diffusion": models["diffusion"], "t5xxl": models["t5xxl"], "vae": models["vae"]},  # type: ignore[dict-item]
        prompt=prompt,
        negative_prompt=negative_prompt,
        out_path=raw_out,
        width=width,
        height=height,
        video_frames=video_frames,
        fps=fps,
        steps=steps,
        cfg_scale=cfg_scale,
        flow_shift=flow_shift,
        seed=seed,
    )

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(sd_cli.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=600,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Timeout génération vidéo (> 600 s)."}
    except Exception as exc:
        return {"ok": False, "error": f"Erreur lancement stable-diffusion.cpp : {exc}"}

    elapsed = round(time.perf_counter() - t0, 2)
    if proc.returncode == 0 and raw_out.is_file() and raw_out.stat().st_size > 1000:
        final_path = _convert_to_mp4(raw_out)
        return {
            "ok": True,
            "video_path": str(final_path),
            "size_kb": round(final_path.stat().st_size / 1024.0, 1),
            "width": width,
            "height": height,
            "video_frames": video_frames,
            "fps": fps,
            "steps": steps,
            "seconds": elapsed,
            "engine": "Wan 2.1 T2V 1.3B (Vulkan AMD)",
        }

    err = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace").strip()[-350:]
    return {"ok": False, "error": f"Échec génération vidéo (rc={proc.returncode}) : {err}"}


TOOLS = [
    {
        "name": "generate_local_video",
        "description": (
            "Génère une vidéo 100 % localement sur le GPU AMD (Vulkan) avec Wan 2.1 T2V 1.3B. "
            "Retourne le chemin du fichier vidéo (MP4/AVI) généré."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Description détaillée de la scène vidéo à générer."},
                "negative_prompt": {"type": "string", "description": "Éléments à éviter (optionnel)."},
                "width": {"type": "integer", "description": "Largeur (défaut: 640, max 832)."},
                "height": {"type": "integer", "description": "Hauteur (défaut: 384, max 480)."},
                "video_frames": {"type": "integer", "description": "Nombre d'images (défaut: 25, forme 4k+1)."},
                "fps": {"type": "integer", "description": "Images par seconde (défaut: 16)."},
                "steps": {"type": "integer", "description": "Étapes de débruitage (défaut: 20)."},
                "cfg_scale": {"type": "number", "description": "CFG scale (défaut: 6.0)."},
                "seed": {"type": "integer", "description": "Graine aléatoire (-1 = aléatoire)."},
            },
            "required": ["prompt"],
        },
        "requires_write": True,
        "execute": _exec_generate_local_video,
    },
    {
        "name": "wan_video_status",
        "description": "Vérifie si Wan 2.1 T2V 1.3B (Vulkan AMD) est prêt en local.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _exec_wan_video_status,
    },
]
