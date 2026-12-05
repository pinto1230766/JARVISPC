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


def _concat_clips_mp4(clip_paths: list[Path], out_mp4: Path) -> Path:
    """Assemble plusieurs clips vidéo en un seul MP4 H.264 fluide via ffmpeg."""
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin or not clip_paths:
        return clip_paths[0]
    if len(clip_paths) == 1:
        return _convert_to_mp4(clip_paths[0])

    list_file = out_mp4.with_suffix(".concat.txt")
    # Convertit d'abord chaque segment en MP4 uniforme pour concat sans accroc
    mp4_parts: list[Path] = []
    for p in clip_paths:
        mp4_parts.append(_convert_to_mp4(p))
    list_file.write_text(
        "\n".join(f"file '{str(p).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in mp4_parts) + "\n",
        encoding="utf-8",
    )
    try:
        res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode == 0 and out_mp4.is_file() and out_mp4.stat().st_size > 1000:
            for p in mp4_parts:
                p.unlink(missing_ok=True)
            return out_mp4
    except Exception:
        pass
    finally:
        list_file.unlink(missing_ok=True)
    return mp4_parts[0]


def _find_ffmpeg() -> str | None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        venv_ff = PROJECT_ROOT / "open-webui-venv" / "Scripts" / "ffmpeg.exe"
        if venv_ff.is_file():
            ffmpeg_bin = str(venv_ff)
    return ffmpeg_bin


def _convert_to_mp4(src_video: Path) -> Path:
    ffmpeg_bin = _find_ffmpeg()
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

    width = max(320, min(832, (int(args.get("width", 576)) // 16) * 16))
    height = max(240, min(480, (int(args.get("height", 320)) // 16) * 16))
    fps = max(8, min(24, int(args.get("fps", 16))))
    steps = max(6, min(40, int(args.get("steps", 14))))
    cfg_scale = max(1.0, min(12.0, float(args.get("cfg_scale", 6.0))))
    flow_shift = max(1.0, min(10.0, float(args.get("flow_shift", 3.0))))
    base_seed = int(args.get("seed", 42))
    negative_prompt = str(args.get("negative_prompt") or "")

    duration_s = float(args.get("duration_seconds") or 0)
    if duration_s > 5.0:
        duration_s = min(30.0, duration_s)
        seg_frames = 81  # ~5.06 s à 16 fps (format Wan 4k+1)
        num_segments = max(2, min(6, round(duration_s / (seg_frames / fps))))
    else:
        raw_frames = max(9, min(81, int(args.get("video_frames", 25))))
        seg_frames = ((raw_frames - 1) // 4) * 4 + 1
        num_segments = 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", prompt[:32]).strip("_") or "video"

    t0 = time.perf_counter()
    clip_paths: list[Path] = []
    stage_hints = [
        "wide establishing shot, golden hour light",
        "smooth aerial dolly forward, vivid orange and magenta sky",
        "cinematic twilight glow, glowing neon city reflections",
        "slow panoramic drift, deep dusk atmosphere",
        "dramatic backlit skyline, shimmering clouds",
        "final serene wide shot, starry twilight horizon",
    ]
    for seg_idx in range(num_segments):
        seg_out = OUTPUT_DIR / f"wan21_{ts}_{slug}_part{seg_idx + 1}.avi"
        seg_prompt = prompt if num_segments == 1 else f"{prompt}, {stage_hints[seg_idx % len(stage_hints)]}"
        seg_seed = (base_seed + seg_idx * 101) if base_seed >= 0 else -1
        cmd = _build_wan_command(
            sd_cli,
            {"diffusion": models["diffusion"], "t5xxl": models["t5xxl"], "vae": models["vae"]},  # type: ignore[dict-item]
            prompt=seg_prompt,
            negative_prompt=negative_prompt,
            out_path=seg_out,
            width=width,
            height=height,
            video_frames=seg_frames,
            fps=fps,
            steps=steps,
            cfg_scale=cfg_scale,
            flow_shift=flow_shift,
            seed=seg_seed,
        )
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
            return {"ok": False, "error": f"Timeout génération vidéo sur le segment {seg_idx + 1}/{num_segments}."}
        except Exception as exc:
            return {"ok": False, "error": f"Erreur lancement stable-diffusion.cpp : {exc}"}

        if proc.returncode != 0 or not seg_out.is_file() or seg_out.stat().st_size <= 1000:
            err = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace").strip()[-350:]
            return {"ok": False, "error": f"Échec segment {seg_idx + 1} (rc={proc.returncode}) : {err}"}
        clip_paths.append(seg_out)

    elapsed = round(time.perf_counter() - t0, 2)
    final_mp4 = OUTPUT_DIR / f"wan21_{ts}_{slug}.mp4"
    final_path = _concat_clips_mp4(clip_paths, final_mp4) if num_segments > 1 else _convert_to_mp4(clip_paths[0])
    total_frames = seg_frames * num_segments
    return {
        "ok": True,
        "video_path": str(final_path),
        "size_kb": round(final_path.stat().st_size / 1024.0, 1),
        "width": width,
        "height": height,
        "video_frames": total_frames,
        "fps": fps,
        "duration_seconds": round(total_frames / fps, 2),
        "segments": num_segments,
        "steps": steps,
        "seconds": elapsed,
        "engine": "Wan 2.1 T2V 1.3B (Vulkan AMD)",
    }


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
                "width": {"type": "integer", "description": "Largeur (défaut: 576, max 832)."},
                "height": {"type": "integer", "description": "Hauteur (défaut: 320, max 480)."},
                "duration_seconds": {"type": "number", "description": "Durée souhaitée en secondes (ex: 15 -> 3 segments de 5 s assemblés en MP4)."},
                "video_frames": {"type": "integer", "description": "Nombre d'images si duration_seconds non fourni (défaut: 25)."},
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
