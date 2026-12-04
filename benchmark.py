#!/usr/bin/env python3
"""
Benchmark local multi-modèles (inspiré d'OpenJarvis).
Teste plusieurs modèles Ollama/LM Studio sur les mêmes questions et génère benchmark.html
avec latence (s), vitesse estimée (tok/s) et réponses côte à côte.

Usage :
  python benchmark.py
  python benchmark.py qwen3.8:latest devstral-small-2-24b-instruct-2512-q4_k_m
"""

import html
import sys
import time
from pathlib import Path
from typing import Any

import server as jarvis
from plugins.hardware_telemetry import collect_telemetry

PROJECT_ROOT = Path(__file__).resolve().parent
REPORT_PATH = PROJECT_ROOT / "benchmark.html"

DEFAULT_PROMPTS = [
    "Explique en deux phrases ce qu'est un lien dur NTFS.",
    "Écris une fonction Python concise qui vérifie si un nombre est premier.",
    "Donne une réponse directe et sarcastique de majordome à : Ai-je besoin de dormir ?",
]


def compute_speed_metrics(
    answer: str,
    elapsed_sec: float,
    metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Calcule la vitesse (tok/s) via eval_count/eval_duration Ollama si dispo, sinon estimation."""
    dt = max(0.01, float(elapsed_sec))
    m = metrics if isinstance(metrics, dict) else {}
    eval_count = m.get("eval_count")
    eval_duration = m.get("eval_duration")
    try:
        if eval_count is not None and eval_duration is not None:
            ec = float(eval_count)
            ed_ns = float(eval_duration)
            if ec > 0 and ed_ns > 0:
                ed_sec = ed_ns / 1e9
                return {
                    "tokens": ec,
                    "eval_sec": ed_sec,
                    "tps": round(ec / ed_sec, 1),
                    "exact": True,
                }
    except (TypeError, ValueError, ZeroDivisionError):
        pass

    est_toks = max(1.0, len(answer.split()) * 1.35)
    return {
        "tokens": est_toks,
        "eval_sec": dt,
        "tps": round(est_toks / dt, 1),
        "exact": False,
    }


def _default_models_from_config(config: dict[str, Any]) -> list[str]:
    brains = config.get("brains", {})
    models: list[str] = []
    seen: set[str] = set()
    for key in ("normal", "coder", "uncensored"):
        model = str((brains.get(key) or {}).get("model") or "").strip()
        if model and model not in seen:
            seen.add(model)
            models.append(model)
    return models


def _build_model_cfg(config: dict[str, Any], model_name: str) -> dict[str, Any]:
    brains = config.get("brains", {})
    normal_cfg = brains.get("normal") or {}
    matched: dict[str, Any] | None = None
    for key in ("normal", "coder", "uncensored"):
        bcfg = brains.get(key) or {}
        if bcfg.get("model") == model_name:
            matched = bcfg
            break

    base = matched or normal_cfg
    extra = dict(base.get("extra_body") or {})
    source = base.get("source", "ollama")
    if source == "ollama":
        extra.setdefault("think", False)
        extra.setdefault("num_ctx", 8192)
        extra.setdefault("keep_alive", "30m")

    return {
        "provider": base.get("provider", "openai"),
        "source": source,
        "base_url": base.get("base_url", "http://127.0.0.1:11434/v1"),
        "model": model_name,
        "api_key": base.get("api_key", "ollama"),
        "extra_body": extra,
        "system_suffix": "Réponds en français, de manière concise.",
    }


def _format_gpu_line(gpu: dict[str, Any]) -> str:
    name = gpu.get("name") or "GPU inconnu"
    parts: list[str] = []
    vram_used = gpu.get("vram_used_gb")
    vram_total = gpu.get("vram_total_gb")
    if vram_used is not None and vram_total is not None:
        parts.append(f"{vram_used}/{vram_total} Go VRAM")
    elif vram_total is not None:
        parts.append(f"{vram_total} Go VRAM")
    elif vram_used is not None:
        parts.append(f"{vram_used} Go VRAM utilisés")

    ollama_vram = gpu.get("ollama_vram_gb")
    if ollama_vram is not None:
        try:
            if float(ollama_vram) > 0:
                parts.append(f"Ollama {ollama_vram} Go")
        except (TypeError, ValueError):
            pass

    util = gpu.get("util_percent")
    if util is not None:
        parts.append(f"{util}% GPU")

    temp = gpu.get("temp_c")
    if temp is not None:
        parts.append(f"{temp}°C")

    if parts:
        return f"GPU : {name} ({', '.join(parts)})"
    return f"GPU : {name}"


def main() -> None:
    state = jarvis.JarvisState()
    if len(sys.argv) > 1:
        models = list(dict.fromkeys(arg.strip() for arg in sys.argv[1:] if arg.strip()))
    else:
        models = _default_models_from_config(state.config)

    if not models:
        print("Aucun modèle configuré pour le benchmark.")
        sys.exit(1)

    print(f"=== BENCHMARK LOCAL JARVIS ({len(models)} modèles x {len(DEFAULT_PROMPTS)} prompts) ===")
    hw = collect_telemetry()
    if isinstance(hw.get("gpu"), dict):
        print(_format_gpu_line(hw["gpu"]))
    ram = hw.get("ram")
    if isinstance(ram, dict):
        print(f"RAM : {ram.get('used_gb', '?')}/{ram.get('total_gb', '?')} Go ({ram.get('percent', '?')}%)\n")
    else:
        print()

    results: list[dict[str, Any]] = []
    for m in models:
        cfg = _build_model_cfg(state.config, m)
        m_rows = []
        total_sec = 0.0
        total_eval_sec = 0.0
        total_toks = 0.0
        all_exact = True
        print(f"--- Modèle : {m} ---")
        for q in DEFAULT_PROMPTS:
            t0 = time.perf_counter()
            res_metrics: dict[str, Any] | None = None
            try:
                r = jarvis.run_chat_turn(
                    state,
                    q,
                    brain_cfg_override=cfg,
                    use_history=False,
                    allow_tools_override=False,
                    log_trace=False,
                )
                ans = r["answer"]
                if isinstance(r.get("metrics"), dict):
                    res_metrics = r["metrics"]
                elif "eval_count" in r or "eval_duration" in r:
                    res_metrics = r
            except Exception as exc:
                ans = f"ERREUR : {exc}"
            dt = max(0.01, time.perf_counter() - t0)
            spd = compute_speed_metrics(ans, dt, res_metrics)
            tps = spd["tps"]
            exact = bool(spd["exact"])
            if not exact:
                all_exact = False
            prefix = "" if exact else "~"
            total_sec += dt
            total_eval_sec += float(spd["eval_sec"])
            total_toks += float(spd["tokens"])
            print(f"  [{dt:.2f}s | {prefix}{tps} tok/s] {q[:45]}... -> {ans[:90]}")
            m_rows.append({"q": q, "ans": ans, "sec": round(dt, 2), "tps": tps, "exact": exact})

        avg_tps = round(total_toks / max(0.01, total_eval_sec), 1)
        results.append(
            {
                "model": m,
                "avg_sec": round(total_sec / len(DEFAULT_PROMPTS), 2),
                "avg_tps": avg_tps,
                "exact": all_exact,
                "rows": m_rows,
            }
        )
        print()

    cards_html = ""
    for r in results:
        rows_html = "".join(
            f"<tr><td>{html.escape(x['q'])}</td><td>{html.escape(x['ans'])}</td><td>{x['sec']}s</td><td>{'' if x.get('exact') else '~'}{x['tps']} tok/s</td></tr>"
            for x in r["rows"]
        )
        avg_prefix = "" if r.get("exact") else "~"
        cards_html += f"""
        <h2>{html.escape(r['model'])} — Moyenne : {r['avg_sec']}s · {avg_prefix}{r['avg_tps']} tok/s</h2>
        <table><thead><tr><th>Question</th><th>Réponse</th><th>Latence</th><th>Vitesse</th></tr></thead>
        <tbody>{rows_html}</tbody></table>
        """

    doc = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="UTF-8"><title>Benchmark Jarvis Local</title>
    <style>
    body {{ font-family: Segoe UI, sans-serif; background:#030812; color:#e6f7ff; padding:24px; }}
    h1, h2 {{ color:#00f0ff; }}
    table {{ width:100%; border-collapse:collapse; margin-bottom:28px; }}
    th, td {{ border:1px solid #16324f; padding:10px; vertical-align:top; text-align:left; }}
    th {{ background:#081a30; }}
    </style></head><body><h1>Benchmark Local — Jarvis</h1>{cards_html}</body></html>"""
    REPORT_PATH.write_text(doc, encoding="utf-8")
    print(f"Rapport HTML généré : {REPORT_PATH}")


if __name__ == "__main__":
    main()
