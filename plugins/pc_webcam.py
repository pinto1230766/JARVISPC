"""Plugin Jarvis : capture photo webcam locale Windows et analyse par modèle vision local."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from plugins.pc_vision import analyze_image_with_local_model

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CAPTURES_DIR = PROJECT_ROOT / "captures_screen"
WEBCAM_OUTPUT = CAPTURES_DIR / "webcam_latest.jpg"
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _find_ffmpeg() -> str | None:
    """Recherche ffmpeg.exe dans PATH puis dans open-webui-venv\\Scripts."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    candidates = [
        PROJECT_ROOT / "open-webui-venv" / "Scripts" / "ffmpeg.exe",
        Path(r"E:\JARVISPC\open-webui-venv\Scripts\ffmpeg.exe"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def _list_dshow_video_devices(ffmpeg_exe: str) -> list[str]:
    """Détecte les périphériques vidéo DirectShow exposés par Windows via ffmpeg."""
    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
            capture_output=True,
            text=True,
            timeout=8,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception:
        return []

    output = (proc.stderr or "") + "\n" + (proc.stdout or "")
    lines = output.splitlines()

    # Format récent de ffmpeg : [dshow @ ...] "Nom Caméra" (video)
    modern_devices: list[str] = []
    for line in lines:
        if "Alternative name" in line:
            continue
        if "(video)" in line.lower():
            m = re.search(r'"([^"]+)"', line)
            if m and m.group(1).strip():
                modern_devices.append(m.group(1).strip())
    if modern_devices:
        return modern_devices

    # Format historique : section "DirectShow video devices" suivie de "DirectShow audio devices"
    legacy_devices: list[str] = []
    in_video_section = False
    for line in lines:
        low = line.lower()
        if "directshow video devices" in low:
            in_video_section = True
            continue
        if "directshow audio devices" in low:
            in_video_section = False
            continue
        if in_video_section:
            if "alternative name" in low or "could not enumerate" in low:
                continue
            m = re.search(r'"([^"]+)"', line)
            if m and m.group(1).strip() and m.group(1).strip().lower() != "none":
                legacy_devices.append(m.group(1).strip())
    return legacy_devices


def _capture_via_cv2(output_path: Path, max_width: int = 1280) -> tuple[bool, str]:
    """Tente une capture via OpenCV (cv2.VideoCapture(0)) si installé."""
    try:
        import cv2  # type: ignore
    except ImportError:
        return False, "cv2_missing"

    cap = None
    try:
        backend = getattr(cv2, "CAP_DSHOW", None)
        cap = cv2.VideoCapture(0, backend) if backend is not None else cv2.VideoCapture(0)
        if not cap.isOpened() and backend is not None:
            cap.release()
            cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return False, "OpenCV n'a trouvé aucune webcam accessible sur l'index 0."

        frame = None
        for _ in range(4):
            ok, candidate = cap.read()
            if ok and candidate is not None and candidate.size > 0:
                frame = candidate
        if frame is None:
            return False, "Impossible de lire une image depuis la webcam (OpenCV)."

        h, w = frame.shape[:2]
        if w > max_width:
            new_h = max(1, int(h * (max_width / float(w))))
            frame = cv2.resize(frame, (max_width, new_h), interpolation=cv2.INTER_AREA)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = output_path.with_suffix(".tmp.jpg")
        ok = bool(cv2.imwrite(str(tmp_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88]))
        if ok and tmp_path.exists() and tmp_path.stat().st_size > 0:
            tmp_path.replace(output_path)
            return True, "cv2:0"
        tmp_path.unlink(missing_ok=True)
        return False, "Échec de l'enregistrement de la photo webcam (OpenCV)."
    except Exception as exc:
        return False, f"Erreur OpenCV webcam : {exc}"
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass


def _capture_via_ffmpeg(output_path: Path, max_width: int = 1280) -> tuple[bool, str]:
    """Tente une capture 1 image via ffmpeg DirectShow en auto-détectant le premier périphérique vidéo."""
    ffmpeg_exe = _find_ffmpeg()
    if not ffmpeg_exe:
        return False, "ffmpeg_missing"

    devices = _list_dshow_video_devices(ffmpeg_exe)
    if not devices:
        return False, "Aucune webcam détectée sur ce PC (aucun périphérique vidéo DirectShow trouvé)."

    device = devices[0]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.jpg")

    commands = [
        [
            ffmpeg_exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "dshow",
            "-i",
            f"video={device}",
            "-frames:v",
            "1",
            "-vf",
            f"scale='min({max_width},iw)':-1",
            "-q:v",
            "4",
            "-y",
            str(tmp_path),
        ],
        [
            ffmpeg_exe,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "dshow",
            "-i",
            f"video={device}",
            "-frames:v",
            "1",
            "-y",
            str(tmp_path),
        ],
    ]

    last_err = ""
    for cmd in commands:
        tmp_path.unlink(missing_ok=True)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=12,
                encoding="utf-8",
                errors="replace",
                creationflags=_CREATE_NO_WINDOW,
            )
            if proc.returncode == 0 and tmp_path.exists() and tmp_path.stat().st_size > 0:
                tmp_path.replace(output_path)
                return True, f"ffmpeg:{device}"
            last_err = (proc.stderr or proc.stdout or "").strip()
        except subprocess.TimeoutExpired:
            last_err = "Délai dépassé lors de la capture DirectShow."
        except Exception as exc:
            last_err = str(exc)

    tmp_path.unlink(missing_ok=True)
    detail = f" ({last_err[:200]})" if last_err else ""
    return False, f"Échec de capture webcam sur « {device} »{detail}."


def capture_webcam_to_jpeg(output_path: Path = WEBCAM_OUTPUT, max_width: int = 1280) -> tuple[bool, str]:
    """Capture une image de la webcam locale via cv2 si disponible, sinon via ffmpeg DirectShow."""
    ok, info = _capture_via_cv2(output_path, max_width=max_width)
    if ok:
        return True, info

    cv2_err = info
    ok_ff, info_ff = _capture_via_ffmpeg(output_path, max_width=max_width)
    if ok_ff:
        return True, info_ff

    if cv2_err == "cv2_missing" and info_ff == "ffmpeg_missing":
        return (
            False,
            "Impossible de capturer la webcam : ni OpenCV (cv2) ni ffmpeg n'est disponible sur ce PC.",
        )
    if info_ff == "ffmpeg_missing":
        return False, cv2_err
    return False, info_ff


def _capture_and_see_webcam(args: dict[str, Any]) -> dict[str, Any]:
    question = str(
        args.get("question") or "Décris brièvement en français ce que tu vois devant la webcam."
    ).strip()
    ok, info = capture_webcam_to_jpeg(WEBCAM_OUTPUT)
    if not ok:
        return {"ok": False, "error": info}

    cfg_path = PROJECT_ROOT / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig")) if cfg_path.exists() else {}
    vision_cfg = cfg.get("vision", {})
    base_url = vision_cfg.get("base_url", "http://127.0.0.1:11434/v1")
    model = vision_cfg.get("model", cfg.get("brains", {}).get("normal", {}).get("model", "qwen3.8:latest"))
    api_key = vision_cfg.get("api_key", "ollama")

    res = analyze_image_with_local_model(WEBCAM_OUTPUT, question, base_url, model, api_key)
    res["image"] = str(WEBCAM_OUTPUT)
    res["device"] = info
    return res


TOOLS = [
    {
        "name": "see_webcam",
        "description": "Prend une photo depuis la webcam locale du PC Windows et l'analyse avec un modèle vision local pour répondre à une question.",
        "requires_shell": True,
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "Question précise sur ce qui est visible devant la webcam (ex: 'Que vois-tu devant ma caméra ?').",
                }
            },
        },
        "execute": _capture_and_see_webcam,
    }
]
