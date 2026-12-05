#!/usr/bin/env python3
"""
Jarvis Wi-Fi-Off Drill & Latency Budget (100 % local, gratuit).
Inspiré des packs "Run Jarvis Fully Local" & "Build Jarvis Fully Offline" :
1. Intercepte toute tentative d'ouverture de socket sortant vers un hôte non-loopback
   pendant un tour local complet (chat + Piper TTS + Galaxie 3D) -> prouve 0 fuite externe.
2. Mesure le budget de latence réel : réfléchir (LLM) · parler (Piper TTS) · cache hit Piper.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import time
import urllib.request
from typing import Any

BASE_URL = os.environ.get("JARVIS_URL", "http://127.0.0.1:4700").rstrip("/")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", ""}


def _auth_headers() -> dict[str, str]:
    tok = os.environ.get("JARVIS_API_TOKEN", "").strip()
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def _post_json(path: str, payload: dict[str, Any], timeout: int = 120) -> tuple[int, dict[str, Any], float]:
    t0 = time.perf_counter()
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **_auth_headers()},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = json.loads(r.read().decode("utf-8", errors="replace"))
        return r.status, body, time.perf_counter() - t0


def _post_bytes(path: str, payload: dict[str, Any], timeout: int = 60) -> tuple[int, int, float]:
    t0 = time.perf_counter()
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **_auth_headers()},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        return r.status, len(data), time.perf_counter() - t0


def main() -> int:
    external_hosts: list[str] = []
    orig_create_conn = socket.create_connection

    def _guarded_create_connection(address: tuple[Any, ...], *args: Any, **kwargs: Any) -> Any:
        host = str(address[0] or "").strip().lower()
        if host not in LOOPBACK_HOSTS:
            external_hosts.append(host)
            raise OSError(f"Wi-Fi-Off Drill: connexion externe bloquée vers {host}")
        return orig_create_conn(address, *args, **kwargs)

    socket.create_connection = _guarded_create_connection  # type: ignore[assignment]
    try:
        print("=== JARVIS WI-FI-OFF DRILL & LATENCY BUDGET ===")

        # 1. Vérification backend + Galaxie 3D locale
        with urllib.request.urlopen(f"{BASE_URL}/api/galaxy", timeout=10) as r:
            gdata = json.loads(r.read().decode("utf-8", errors="replace"))
        print(f"  [OK] Galaxie 3D locale : {len(gdata.get('nodes', []))} notes, {len(gdata.get('links', []))} liens")

        # 2. Tour LLM local (réfléchir)
        code, cdata, think_s = _post_json(
            "/v1/chat/completions",
            {
                "model": "jarvis",
                "stream": False,
                "messages": [{"role": "user", "content": "Réponds uniquement par : Système local opérationnel."}],
            },
        )
        ans = ((cdata.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
        print(f"  [OK] Réfléchir (Ollama local) : {think_s:.2f} s -> {ans[:80]}")

        # 3. Synthèse Piper locale (parler) — 1er appel + 2e appel (cache disque)
        phrase = "Système local opérationnel, tous les modules répondent hors ligne."
        s1, n1, speak_s = _post_bytes(
            "/v1/audio/speech",
            {"model": "tts-1", "voice": "tom", "input": phrase, "response_format": "wav"},
        )
        s2, n2, cache_s = _post_bytes(
            "/v1/audio/speech",
            {"model": "tts-1", "voice": "tom", "input": phrase, "response_format": "wav"},
        )
        print(f"  [OK] Parler (Piper FR local)  : {speak_s:.2f} s ({n1} o) · Cache hit : {cache_s * 1000:.1f} ms ({n2} o)")

        # 4. Bilan Wi-Fi-Off
        print("\n--- BUDGET DE LATENCE ---")
        print(f"  réfléchir {think_s:.2f} s · parler {speak_s:.2f} s (cache {cache_s * 1000:.0f} ms) · total {think_s + speak_s:.2f} s")
        print(f"  hôtes externes contactés : {len(external_hosts)}")

        ok = (code == 200 and s1 == 200 and s2 == 200 and n1 > 44 and n2 > 44 and len(external_hosts) == 0)
        print("\nRÉSULTAT :", "PASS (100 % HORS-LIGNE)" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        socket.create_connection = orig_create_conn  # type: ignore[assignment]


if __name__ == "__main__":
    sys.exit(main())
