"""
Plugin Jarvis — Génération vidéo HD + audio 100 % locale via MiniMax-H3 (GGUF Q4_K) + stable-diffusion.cpp (Vulkan AMD).
Tourne sur RX 7900 XTX 24 Go VRAM en 6 steps HyperFlow Flash (hyperflow-h3-flash-6) avec audio synchronisé.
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
H3_DIR = Path(r"E:\MODELS_LLM\MiniMax-H3")

ROUTING_KEYWORDS = [
    "génère une vidéo",
    "genere une video",
    "crée une vidéo",
    "cree une video",
    "vidéo ia",
    "video ia",
    "minimax",
    "freevideo",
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


def _find_h3_files() -> dict[str, Path | None]:
    res: dict[str, Path | None] = {"diffusion": None, "llm": None, "vae": None, "audio_vae": None}
    if not H3_DIR.is_dir():
        return res
    for p in sorted(H3_DIR.rglob("*")):
        if not p.is_file():
            continue
        low = p.name.lower()
        if "minimax_h3" in low and "vae" not in low and "qwen" not in low and low.endswith(".gguf") and res["diffusion"] is None:
            res["diffusion"] = p
        elif "qwen3vl" in low and low.endswith(".gguf") and res["llm"] is None:
            res["llm"] = p
        elif "video_vae" in low and low.endswith((".safetensors", ".gguf")) and res["vae"] is None:
            res["vae"] = p
        elif "audio_vae" in low and low.endswith((".safetensors", ".gguf")) and res["audio_vae"] is None:
            res["audio_vae"] = p
    return res


def _build_h3_command(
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
    sigmas_preset: str,
    cfg_scale: float,
    seed: int,
) -> list[str]:
    cmd = [
        str(sd_cli),
        "-M",
        "vid_gen",
        "--diffusion-model",
        str(models["diffusion"]),
        "--llm",
        str(models["llm"]),
        "--vae",
        str(models["vae"]),
        "--audio-vae",
        str(models["audio_vae"]),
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
        "--cfg-scale",
        str(cfg_scale),
        "--sigmas",
        sigmas_preset,
        "--offload-to-cpu",
        "--vae-tiling",
        "-o",
        str(out_path),
    ]
    if negative_prompt.strip():
        cmd.extend(["-n", negative_prompt.strip()])
    if seed >= 0:
        cmd.extend(["-s", str(seed)])
    return cmd


def _find_ffmpeg() -> str | None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        venv_ff = PROJECT_ROOT / "open-webui-venv" / "Scripts" / "ffmpeg.exe"
        if venv_ff.is_file():
            ffmpeg_bin = str(venv_ff)
    return ffmpeg_bin


def _ensure_mp4(src_video: Path) -> Path:
    if src_video.suffix.lower() == ".mp4":
        return src_video
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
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
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
                str(mp4_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=90,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and mp4_path.is_file() and mp4_path.stat().st_size > 1000:
            src_video.unlink(missing_ok=True)
            return mp4_path
    except Exception:
        pass
    return src_video


def _exec_video_engine_status(_args: dict[str, Any]) -> dict[str, Any]:
    sd_cli = _find_sd_cli()
    models = _find_h3_files()
    ready = bool(sd_cli and models["diffusion"] and models["llm"] and models["vae"] and models["audio_vae"])
    return {
        "ok": True,
        "ready": ready,
        "engine": "MiniMax-H3 (HyperFlow Flash Vulkan AMD)",
        "sd_cli": str(sd_cli) if sd_cli else None,
        "diffusion_model": str(models["diffusion"]) if models["diffusion"] else None,
        "llm_encoder": str(models["llm"]) if models["llm"] else None,
        "video_vae": str(models["vae"]) if models["vae"] else None,
        "audio_vae": str(models["audio_vae"]) if models["audio_vae"] else None,
        "output_dir": str(OUTPUT_DIR),
    }


def _exec_generate_local_video(args: dict[str, Any]) -> dict[str, Any]:
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return {"ok": False, "error": "Le paramètre 'prompt' est requis."}

    sd_cli = _find_sd_cli()
    if sd_cli is None:
        return {"ok": False, "error": f"Binaire stable-diffusion.cpp introuvable dans {SD_DIR}."}

    models = _find_h3_files()
    missing = [k for k, v in models.items() if v is None]
    if missing:
        return {"ok": False, "error": f"Composant(s) MiniMax-H3 manquant(s) dans {H3_DIR} : {', '.join(missing)}"}

    # MiniMax-H3 natif HD : 1280x704 ou 1344x768 à 24 fps
    width = max(512, min(1344, (int(args.get("width", 1280)) // 32) * 32))
    height = max(320, min(768, (int(args.get("height", 704)) // 32) * 32))
    fps = 24
    duration_s = float(args.get("duration_seconds") or 5.0)
    duration_s = max(2.0, min(10.0, duration_s))
    raw_frames = int(args.get("video_frames") or round(duration_s * fps))
    video_frames = max(48, min(240, ((raw_frames // 4) * 4)))

    preset = str(args.get("sigmas_preset") or "hyperflow-h3-flash-6").strip()
    if preset not in ("hyperflow-h3-flash-4", "hyperflow-h3-flash-6", "hyperflow-h3-flash-8"):
        preset = "hyperflow-h3-flash-6"
    cfg_scale = max(1.0, min(5.0, float(args.get("cfg_scale", 1.0))))
    seed = int(args.get("seed", -1))
    negative_prompt = str(args.get("negative_prompt") or "")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", prompt[:32]).strip("_") or "video"
    out_path = OUTPUT_DIR / f"minimax_h3_{ts}_{slug}.mp4"

    cmd = _build_h3_command(
        sd_cli,
        {
            "diffusion": models["diffusion"],
            "llm": models["llm"],
            "vae": models["vae"],
            "audio_vae": models["audio_vae"],
        },  # type: ignore[dict-item]
        prompt=prompt,
        negative_prompt=negative_prompt,
        out_path=out_path,
        width=width,
        height=height,
        video_frames=video_frames,
        fps=fps,
        sigmas_preset=preset,
        cfg_scale=cfg_scale,
        seed=seed,
    )

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(sd_cli.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=900,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Timeout génération vidéo MiniMax-H3 (> 900 s)."}
    except Exception as exc:
        return {"ok": False, "error": f"Erreur lancement stable-diffusion.cpp : {exc}"}

    elapsed = round(time.perf_counter() - t0, 2)
    actual_out = out_path
    if not actual_out.is_file():
        avi_alt = out_path.with_suffix(".avi")
        if avi_alt.is_file():
            actual_out = _ensure_mp4(avi_alt)

    if proc.returncode == 0 and actual_out.is_file() and actual_out.stat().st_size > 2000:
        return {
            "ok": True,
            "video_path": str(actual_out),
            "size_kb": round(actual_out.stat().st_size / 1024.0, 1),
            "width": width,
            "height": height,
            "video_frames": video_frames,
            "fps": fps,
            "duration_seconds": round(video_frames / fps, 2),
            "sigmas_preset": preset,
            "seconds": elapsed,
            "engine": "MiniMax-H3 Q4_K + Audio (Vulkan AMD)",
        }

    err = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace").strip()[-400:]
    return {"ok": False, "error": f"Échec génération vidéo MiniMax-H3 (rc={proc.returncode}) : {err}"}


TOOLS = [
    {
        "name": "generate_local_video",
        "description": (
            "Génère une vidéo HD 768p avec audio synchronisé 100 % localement sur le GPU AMD (Vulkan) "
            "via MiniMax-H3 (HyperFlow Flash 6 steps). Retourne le chemin du fichier MP4."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Description cinématographique détaillée (image + ambiance sonore)."},
                "negative_prompt": {"type": "string", "description": "Éléments à éviter (optionnel)."},
                "width": {"type": "integer", "description": "Largeur (défaut: 1280, max 1344)."},
                "height": {"type": "integer", "description": "Hauteur (défaut: 704, max 768)."},
                "duration_seconds": {"type": "number", "description": "Durée souhaitée en secondes (2 à 10 s, défaut: 5 s)."},
                "sigmas_preset": {
                    "type": "string",
                    "enum": ["hyperflow-h3-flash-4", "hyperflow-h3-flash-6", "hyperflow-h3-flash-8"],
                    "description": "Preset HyperFlow Flash (défaut: hyperflow-h3-flash-6).",
                },
                "seed": {"type": "integer", "description": "Graine aléatoire (-1 = aléatoire)."},
            },
            "required": ["prompt"],
        },
        "requires_write": True,
        "execute": _exec_generate_local_video,
    },
    {
        "name": "minimax_video_status",
        "description": "Vérifie si MiniMax-H3 (Vidéo HD + Audio, Vulkan AMD) est prêt en local.",
        "parameters": {"type": "object", "properties": {}},
        "execute": _exec_video_engine_status,
    },
]
