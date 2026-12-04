"""Plugin Jarvis : capture d'écran Windows locale et analyse par modèle vision (Ollama natif / LM Studio)."""

import base64
import json
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CAPTURES_DIR = PROJECT_ROOT / "captures_screen"
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_THINK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)


def _strip_think_tags(text: str) -> str:
    cleaned = _THINK_RE.sub("", text or "")
    if "<think>" in cleaned.lower():
        cleaned = re.split(r"<think>", cleaned, maxsplit=1, flags=re.IGNORECASE)[0]
    return cleaned.strip()


def _guess_mime_type(image_path: Path) -> str:
    ext = image_path.suffix.lower()
    if ext == ".png":
        return "image/png"
    if ext == ".webp":
        return "image/webp"
    if ext == ".gif":
        return "image/gif"
    return "image/jpeg"


def _ollama_chat_url(base_url: str) -> str:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}/api/chat"
    return "http://127.0.0.1:11434/api/chat"


def capture_screen_to_jpeg(output_path: Path, max_width: int = 1280) -> tuple[bool, str]:
    """Capture l'écran principal Windows en JPEG redimensionné (via .NET natif, 0 dépendance pip)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ps_script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$g.Dispose()
if ($bmp.Width -gt {max_width}) {{
    $newH = [int]($bmp.Height * ({max_width} / [double]$bmp.Width))
    $resized = New-Object System.Drawing.Bitmap({max_width}, $newH)
    $g2 = [System.Drawing.Graphics]::FromImage($resized)
    $g2.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g2.DrawImage($bmp, 0, 0, {max_width}, $newH)
    $g2.Dispose()
    $bmp.Dispose()
    $bmp = $resized
}}
$bmp.Save('{str(output_path).replace("'", "''")}', [System.Drawing.Imaging.ImageFormat]::Jpeg)
$bmp.Dispose()
Write-Output "OK"
"""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        if proc.returncode == 0 and output_path.exists():
            return True, str(output_path)
        return False, proc.stderr.strip() or proc.stdout.strip() or "Échec capture écran"
    except Exception as exc:
        return False, str(exc)


def analyze_image_with_local_model(image_path: Path, prompt: str, base_url: str, model: str, api_key: str) -> dict[str, Any]:
    path = Path(image_path)
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")

    # Chemin natif Ollama (/api/chat) : contrôle num_ctx, think=False et keep_alive
    if ":11434" in (base_url or ""):
        url = _ollama_chat_url(base_url)
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt, "images": [b64]}],
            "stream": False,
            "think": False,
            "keep_alive": "10m",
            "options": {"num_ctx": 8192, "temperature": 0.4},
        }
        headers = {"Content-Type": "application/json"}
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                raw_text = (data.get("message") or {}).get("content", "")
                text = _strip_think_tags(raw_text)
                return {"ok": True, "model": data.get("model") or model, "analysis": text}
        except urllib.error.HTTPError as exc:
            err = exc.read().decode("utf-8", errors="replace")
            return {"ok": False, "error": f"HTTP {exc.code} ({model}) : {err[:250]}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # Fallback OpenAI-compatible (LM Studio, Strata, llama.cpp, etc.)
    mime = _guess_mime_type(path)
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }
        ],
        "temperature": 0.4,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            raw_text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            text = _strip_think_tags(raw_text)
            return {"ok": True, "model": data.get("model") or model, "analysis": text}
    except urllib.error.HTTPError as exc:
        err = exc.read().decode("utf-8", errors="replace")
        return {"ok": False, "error": f"HTTP {exc.code} ({model}) : {err[:250]}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _capture_and_see_screen(args: dict[str, Any]) -> dict[str, Any]:
    question = str(args.get("question", "Décris brièvement en français ce qui est affiché sur cet écran.")).strip()
    out_file = CAPTURES_DIR / "latest.jpg"
    ok, info = capture_screen_to_jpeg(out_file)
    if not ok:
        return {"ok": False, "error": info}

    # Lire config.json pour choisir le modèle vision
    cfg_path = PROJECT_ROOT / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig")) if cfg_path.exists() else {}
    vision_cfg = cfg.get("vision", {})
    base_url = vision_cfg.get("base_url", "http://127.0.0.1:11434/v1")
    model = vision_cfg.get("model", cfg.get("brains", {}).get("normal", {}).get("model", "qwen3.8:latest"))
    api_key = vision_cfg.get("api_key", "ollama")

    res = analyze_image_with_local_model(out_file, question, base_url, model, api_key)
    res["screenshot"] = str(out_file)
    return res


TOOLS = [
    {
        "name": "see_screen",
        "description": "Prend une capture de l'écran Windows actuel et l'analyse avec un modèle vision local pour répondre à une question sur ce qui est affiché.",
        "requires_shell": True,
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "Question précise sur ce qui est affiché à l'écran (ex: 'Quelle erreur est affichée ?').",
                }
            },
        },
        "execute": _capture_and_see_screen,
    }
]
