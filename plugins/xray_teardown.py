"""
Plugin Jarvis — Vision X-Ray / Teardown de sites web (100 % local, gratuit, stdlib + Chrome CDP).
Inspiré du pack "Give Your Jarvis X-ray Vision" :
- Lance un profil Chrome/Edge jetable isolé (aucun cookie ni session personnelle).
- Pilote la page via CDP WebSocket pur Python : scroll, performance.getEntriesByType('resource'),
  empreintes JS/DOM/WebGL, détection de bannières de licences, capture d'écran PNG.
- Sauvegarde une fiche technique Markdown prouvée dans notes/captures/teardowns/.
"""

from __future__ import annotations

import base64
import datetime
import ipaddress
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEARDOWNS_DIR = PROJECT_ROOT / "notes" / "captures" / "teardowns"

ROUTING_KEYWORDS = [
    "x-ray",
    "xray",
    "teardown",
    "comment est fait ce site",
    "analyse ce site",
    "stack du site",
    "inspecte ce site",
    "technos du site",
    "reverse site",
]

_LIB_SIGNATURES: list[tuple[str, re.Pattern[str]]] = [
    ("Three.js", re.compile(r"(?:three(?:\.min|\.module)?\.js|THREE\.REVISION|three\.js\s+r?\d+)", re.IGNORECASE)),
    ("GSAP", re.compile(r"(?:gsap(?:\.min)?\.js|GreenSock|ScrollTrigger)", re.IGNORECASE)),
    ("React", re.compile(r"(?:react-dom|__REACT_DEVTOOLS_GLOBAL_HOOK__|data-reactroot|react\.production)", re.IGNORECASE)),
    ("Next.js", re.compile(r"(?:__NEXT_DATA__|/_next/static/)", re.IGNORECASE)),
    ("Nuxt / Vue", re.compile(r"(?:__NUXT__|/_nuxt/|vue(?:\.runtime)?\.global)", re.IGNORECASE)),
    ("Svelte / SvelteKit", re.compile(r"(?:__sveltekit|_app/immutable/)", re.IGNORECASE)),
    ("Vite", re.compile(r"(?:@vite/client|vite/preload-helper)", re.IGNORECASE)),
    ("Tailwind CSS", re.compile(r"(?:tailwindcss|--tw-ring-inset|--tw-translate-x)", re.IGNORECASE)),
    ("Lenis Smooth Scroll", re.compile(r"(?:lenis(?:\.min)?\.js|data-lenis-prevent)", re.IGNORECASE)),
    ("Webflow", re.compile(r"(?:webflow\.js|data-wf-site|website-files\.com)", re.IGNORECASE)),
    ("Framer", re.compile(r"(?:framerusercontent\.com|data-framer-name)", re.IGNORECASE)),
    ("WordPress", re.compile(r"(?:/wp-content/|/wp-includes/)", re.IGNORECASE)),
    ("Shopify", re.compile(r"(?:cdn\.shopify\.com|Shopify\.theme)", re.IGNORECASE)),
    ("Lottie", re.compile(r"(?:lottie(?:\.min)?\.js|lottie-player)", re.IGNORECASE)),
    ("PixiJS", re.compile(r"(?:pixi(?:\.min)?\.js|PIXI\.Application)", re.IGNORECASE)),
    ("Babylon.js", re.compile(r"(?:babylon(?:\.min)?\.js|BABYLON\.Engine)", re.IGNORECASE)),
    ("postprocessing", re.compile(r"(?:EffectComposer|RenderPass|UnrealBloomPass)", re.IGNORECASE)),
]


def _is_safe_public_url(url: str) -> tuple[bool, str]:
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        return False, "Seules les URLs http:// ou https:// sont autorisées."
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return False, f"Hôte local interdit (anti-SSRF) : {host}"
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        return False, f"Résolution DNS impossible pour {host} : {exc}"
    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False, f"Adresse IP privée/locale interdite (anti-SSRF) : {ip_str}"
        except ValueError:
            continue
    return True, host


def _find_browser() -> str | None:
    for c in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if os.path.isfile(c):
            return c
    for name in ("chrome", "google-chrome", "msedge", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _MinimalCDPClient:
    """Client WebSocket RFC 6455 minimaliste sur socket stdlib pour Chrome DevTools Protocol."""

    def __init__(self, ws_url: str, timeout: float = 20.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        self._msg_id = 0
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(req.encode("ascii"))
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise RuntimeError("Handshake WebSocket CDP fermé.")
            resp += chunk
        if b"101 " not in resp.split(b"\r\n", 1)[0]:
            raise RuntimeError(f"Handshake CDP refusé : {resp[:120]!r}")

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise RuntimeError("Connexion CDP interrompue.")
            buf.extend(chunk)
        return bytes(buf)

    def _send_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        mask_key = os.urandom(4)
        header = bytearray([0x81])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _recv_text(self) -> str:
        while True:
            b1, b2 = self._recv_exact(2)
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else b""
            data = self._recv_exact(length)
            if masked:
                data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
            if opcode == 0x8:
                raise RuntimeError("WebSocket CDP fermé par le navigateur.")
            if opcode == 0x9:  # ping -> pong
                continue
            if opcode in (0x1, 0x0):
                return data.decode("utf-8", errors="replace")

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._msg_id += 1
        req_id = self._msg_id
        self._send_text(json.dumps({"id": req_id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self._recv_text())
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                return msg.get("result") or {}

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


_INSPECT_JS = r"""
(() => {
  const resources = (performance.getEntriesByType('resource') || []).map(r => ({
    name: r.name,
    type: r.initiatorType || '',
    size: r.transferSize || 0,
    duration_ms: Math.round(r.duration || 0)
  }));
  const scripts = Array.from(document.querySelectorAll('script[src]')).map(s => s.src);
  const styles = Array.from(document.querySelectorAll('link[rel="stylesheet"]')).map(l => l.href);
  const canvases = Array.from(document.querySelectorAll('canvas')).map(c => ({
    w: c.width, h: c.height, id: c.id || '', cls: c.className || ''
  }));
  const metaGen = (document.querySelector('meta[name="generator"]') || {}).content || '';
  const metaDesc = (document.querySelector('meta[name="description"]') || {}).content || '';
  const globals = [];
  for (const k of ['THREE', 'gsap', 'ScrollTrigger', 'Lenis', '__NEXT_DATA__', '__NUXT__', 'React', 'Vue', 'PIXI', 'BABYLON', 'Shopify', 'Webflow', 'lottie']) {
    try { if (typeof window[k] !== 'undefined') globals.push(k); } catch (e) {}
  }
  const fonts = [];
  try {
    if (document.fonts) {
      for (const f of document.fonts) {
        if (f.status === 'loaded' && !fonts.includes(f.family)) fonts.push(f.family);
      }
    }
  } catch (e) {}
  return {
    title: document.title || '',
    final_url: location.href,
    meta_generator: metaGen,
    meta_description: metaDesc,
    scripts_count: scripts.length,
    styles_count: styles.length,
    scripts: scripts.slice(0, 40),
    styles: styles.slice(0, 20),
    canvases: canvases.slice(0, 10),
    globals,
    fonts: fonts.slice(0, 15),
    resources_count: resources.length,
    resources: resources.slice(0, 80),
    html_head_sample: (document.documentElement.outerHTML || '').slice(0, 12000)
  };
})()
"""


def _detect_stack(inspect_data: dict[str, Any]) -> list[dict[str, str]]:
    """Détecte les technologies avec preuves explicites (ressources, globales, HTML)."""
    evidence_corpus = "\n".join(
        [
            str(inspect_data.get("meta_generator") or ""),
            "\n".join(inspect_data.get("scripts") or []),
            "\n".join(inspect_data.get("styles") or []),
            "\n".join(str(r.get("name") or "") for r in (inspect_data.get("resources") or [])),
            str(inspect_data.get("html_head_sample") or ""),
        ]
    )
    globals_set = {str(g) for g in (inspect_data.get("globals") or [])}
    detected: list[dict[str, str]] = []
    seen: set[str] = set()

    for g in sorted(globals_set):
        seen.add(g.lower())
        detected.append({"tech": g, "evidence": f"window.{g} présent dans le runtime"})

    for label, pat in _LIB_SIGNATURES:
        if label.lower() in seen:
            continue
        m = pat.search(evidence_corpus)
        if m:
            seen.add(label.lower())
            snippet = m.group(0)[:100]
            detected.append({"tech": label, "evidence": f"motif détecté: `{snippet}`"})

    if inspect_data.get("canvases"):
        detected.append(
            {
                "tech": "Canvas / WebGL",
                "evidence": f"{len(inspect_data['canvases'])} élément(s) <canvas> actif(s)",
            }
        )
    return detected


def _exec_xray_teardown_site(args: dict[str, Any]) -> dict[str, Any]:
    url = str(args.get("url") or "").strip()
    if not url:
        return {"ok": False, "error": "Le paramètre 'url' est requis."}
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url

    ok_url, host_or_err = _is_safe_public_url(url)
    if not ok_url:
        return {"ok": False, "error": host_or_err}

    browser = _find_browser()
    if not browser:
        return {"ok": False, "error": "Aucun navigateur Chrome/Edge trouvé pour le X-Ray Teardown."}

    take_screenshot = bool(args.get("screenshot", True))
    scroll_steps = max(0, min(6, int(args.get("scroll_steps", 3))))
    port = _pick_free_port()
    proc: subprocess.Popen[bytes] | None = None
    cdp: _MinimalCDPClient | None = None

    with tempfile.TemporaryDirectory(prefix="jarvis_xray_profile_") as profile_dir:
        try:
            cmd = [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                "--window-size=1440,900",
                f"--remote-debugging-port={port}",
                f"--user-data-dir={profile_dir}",
                "about:blank",
            ]
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )

            # Attente de la cible CDP /json
            ws_url = ""
            deadline = time.time() + 12.0
            while time.time() < deadline:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as r:
                        targets = json.loads(r.read().decode("utf-8", errors="replace"))
                        for t in targets:
                            if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                                ws_url = str(t["webSocketDebuggerUrl"])
                                break
                        if ws_url:
                            break
                except Exception:
                    time.sleep(0.3)

            if not ws_url:
                return {"ok": False, "error": "Impossible d'ouvrir la session CDP sur le navigateur jetable."}

            cdp = _MinimalCDPClient(ws_url, timeout=25.0)
            cdp.call("Page.enable")
            cdp.call("Runtime.enable")
            cdp.call("Page.navigate", {"url": url})
            time.sleep(3.2)

            # Scroll progressif pour déclencher le lazy-loading
            for _ in range(scroll_steps):
                cdp.call("Runtime.evaluate", {"expression": "window.scrollBy(0, 750);"})
                time.sleep(0.55)
            cdp.call("Runtime.evaluate", {"expression": "window.scrollTo(0, 0);"})
            time.sleep(0.4)

            eval_res = cdp.call("Runtime.evaluate", {"expression": _INSPECT_JS, "returnByValue": True})
            inspect_data = (eval_res.get("result") or {}).get("value") or {}
            if not isinstance(inspect_data, dict):
                inspect_data = {}

            TEARDOWNS_DIR.mkdir(parents=True, exist_ok=True)
            today = datetime.date.today().isoformat()
            slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", host_or_err).strip("-")[:45] or "site"
            note_path = TEARDOWNS_DIR / f"{today}_{slug}.md"
            shot_path: Path | None = None

            if take_screenshot:
                shot_res = cdp.call("Page.captureScreenshot", {"format": "png"})
                b64 = shot_res.get("data")
                if b64:
                    shot_path = TEARDOWNS_DIR / f"{today}_{slug}.png"
                    shot_path.write_bytes(base64.b64decode(b64))

            stack = _detect_stack(inspect_data)
            md_lines = [
                f"# X-Ray Teardown — {inspect_data.get('title') or host_or_err}",
                "",
                f"- **URL analysée** : {inspect_data.get('final_url') or url}",
                f"- **Date** : {datetime.datetime.now().isoformat(timespec='seconds')}",
                f"- **Navigateur isolé** : {Path(browser).name} (profil jetable propre)",
                f"- **Ressources chargées** : {inspect_data.get('resources_count', 0)} ({inspect_data.get('scripts_count', 0)} scripts, {inspect_data.get('styles_count', 0)} CSS)",
                f"- **Polices chargées** : {', '.join(inspect_data.get('fonts') or []) or 'système / non détectées'}",
            ]
            if shot_path:
                md_lines.append(f"- **Capture d'écran** : `{shot_path.name}`")
            if inspect_data.get("meta_generator"):
                md_lines.append(f"- **Meta generator** : `{inspect_data['meta_generator']}`")
            if inspect_data.get("meta_description"):
                md_lines.append(f"- **Description** : {inspect_data['meta_description']}")

            md_lines.append("\n## Stack détectée (avec preuves)")
            if stack:
                for item in stack:
                    md_lines.append(f"- **{item['tech']}** — {item['evidence']}")
            else:
                md_lines.append("- HTML/CSS/JS natif (aucun framework majeur détecté dans les signatures).")

            md_lines.append("\n## Scripts principaux")
            for s in (inspect_data.get("scripts") or [])[:15]:
                md_lines.append(f"- `{s}`")

            md_lines.append("\n## Feuilles de style")
            for s in (inspect_data.get("styles") or [])[:10]:
                md_lines.append(f"- `{s}`")

            md_lines.append("\n## Ressources les plus lourdes")
            heavy = sorted(
                (inspect_data.get("resources") or []),
                key=lambda r: int(r.get("size") or 0),
                reverse=True,
            )[:10]
            for r in heavy:
                kb = round(int(r.get("size") or 0) / 1024.0, 1)
                md_lines.append(f"- `{r.get('type') or 'other'}` · **{kb} Ko** · `{str(r.get('name') or '')[:120]}`")

            note_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

            # Met à jour l'index des notes pour que le teardown soit immédiatement searchable
            try:
                import build as graph_builder

                graph_builder.build_graph()
            except Exception:
                pass

            return {
                "ok": True,
                "url": inspect_data.get("final_url") or url,
                "title": inspect_data.get("title") or host_or_err,
                "stack": stack,
                "resources_count": inspect_data.get("resources_count", 0),
                "scripts_count": inspect_data.get("scripts_count", 0),
                "fonts": inspect_data.get("fonts") or [],
                "note_path": str(note_path),
                "screenshot_path": str(shot_path) if shot_path else None,
            }
        except Exception as exc:
            return {"ok": False, "error": f"Erreur X-Ray Teardown : {exc}"}
        finally:
            if cdp is not None:
                cdp.close()
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=3)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass


def _exec_list_teardowns(args: dict[str, Any]) -> dict[str, Any]:
    limit = max(1, min(50, int(args.get("limit", 15))))
    if not TEARDOWNS_DIR.is_dir():
        return {"ok": True, "count": 0, "teardowns": []}
    files = sorted(TEARDOWNS_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    return {
        "ok": True,
        "count": len(files),
        "teardowns": [{"file": f.name, "path": str(f), "size_bytes": f.stat().st_size} for f in files],
    }


TOOLS = [
    {
        "name": "xray_teardown_site",
        "description": (
            "Inspecte un site web public dans un profil Chrome/Edge jetable isolé (Vision X-Ray) : "
            "détecte la stack technique avec preuves (frameworks, WebGL/Three.js, GSAP, polices, ressources), "
            "prend une capture d'écran et enregistre la fiche teardown dans notes/captures/teardowns/."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL publique du site web à analyser (http/https)."},
                "screenshot": {"type": "boolean", "description": "Prendre une capture PNG (défaut: true)."},
                "scroll_steps": {"type": "integer", "description": "Nombre de scrolls lazy-loading (0 à 6, défaut: 3)."},
            },
            "required": ["url"],
        },
        "requires_web": True,
        "requires_write": True,
        "execute": _exec_xray_teardown_site,
    },
    {
        "name": "list_teardowns",
        "description": "Liste les fiches X-Ray Teardown de sites web déjà sauvegardées dans tes notes.",
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Nombre max de fiches (défaut: 15)."},
            },
        },
        "execute": _exec_list_teardowns,
    },
]
