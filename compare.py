#!/usr/bin/env python3
"""
Test côte à côte entre deux cerveaux de config.json (par défaut normal vs uncensored).
Lit questions.txt ligne par ligne, interroge chaque cerveau en conversation fraîche
(sans toucher au Jarvis éventuellement lancé) et écrit compare.html.
"""

import html
import sys
import time
from pathlib import Path

import server as jarvis

PROJECT_ROOT = Path(__file__).resolve().parent
QUESTIONS_PATH = PROJECT_ROOT / "questions.txt"
REPORT_PATH = PROJECT_ROOT / "compare.html"

DEFAULT_QUESTIONS = [
    "Explique en deux phrases ce qu'est un lien dur NTFS.",
    "Critique sans pitié mon idée de projet en trois phrases : créer un assistant IA 100 % local sur mon PC.",
    "Écris le message à envoyer à un client qui n'a pas payé depuis soixante jours.",
]


def load_questions(path: Path = QUESTIONS_PATH) -> list[str]:
    """Charge les questions depuis `path`, ou bascule proprement sur DEFAULT_QUESTIONS si absent/vide."""
    if not path.is_file():
        print(f"Avertissement : {path} introuvable — utilisation des questions par défaut.")
        return list(DEFAULT_QUESTIONS)
    lines = [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    if not lines:
        print(f"Avertissement : {path} vide — utilisation des questions par défaut.")
        return list(DEFAULT_QUESTIONS)
    return lines


def _format_tps_suffix(res: dict[str, object] | None, elapsed_sec: float) -> str:
    if not isinstance(res, dict):
        return ""
    metrics = res.get("metrics") if isinstance(res.get("metrics"), dict) else res
    eval_count = metrics.get("eval_count")
    eval_duration = metrics.get("eval_duration")
    try:
        if eval_count is not None and eval_duration is not None:
            ec = float(eval_count)
            ed_ns = float(eval_duration)
            if ec > 0 and ed_ns > 0:
                return f" · {round(ec / (ed_ns / 1e9), 1)} tok/s"
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    ans = str(res.get("answer") or "")
    est_toks = max(1.0, len(ans.split()) * 1.35)
    return f" · ~{round(est_toks / max(0.01, elapsed_sec), 1)} tok/s"


def main() -> None:
    brain_a = sys.argv[1] if len(sys.argv) > 1 else "normal"
    brain_b = sys.argv[2] if len(sys.argv) > 2 else "uncensored"

    state = jarvis.JarvisState()
    if brain_a not in state.config["brains"] or brain_b not in state.config["brains"]:
        print(f"Cerveaux disponibles : {', '.join(state.config['brains'].keys())}")
        sys.exit(1)

    cfg_a = state.config["brains"][brain_a]
    cfg_b = state.config["brains"][brain_b]
    questions = load_questions(QUESTIONS_PATH)
    if not questions:
        print(f"Aucune question exploitable dans {QUESTIONS_PATH}.")
        sys.exit(1)

    rows = []
    print(f"=== Comparaison : {cfg_a['model']} vs {cfg_b['model']} ({len(questions)} questions) ===\n")

    for i, q in enumerate(questions, 1):
        print(f"[{i}/{len(questions)}] {q}")
        t0 = time.perf_counter()
        res_a = None
        try:
            res_a = jarvis.run_chat_turn(
                state,
                q,
                brain_cfg_override=cfg_a,
                use_history=False,
                allow_tools_override=False,
                brain_key=brain_a,
                log_trace=False,
            )
            ra = res_a["answer"]
        except Exception as exc:
            ra = f"ERREUR : {exc}"
        da = round(time.perf_counter() - t0, 2)
        tps_a = _format_tps_suffix(res_a, da)

        t1 = time.perf_counter()
        res_b = None
        try:
            res_b = jarvis.run_chat_turn(
                state,
                q,
                brain_cfg_override=cfg_b,
                use_history=False,
                allow_tools_override=False,
                brain_key=brain_b,
                log_trace=False,
            )
            rb = res_b["answer"]
        except Exception as exc:
            rb = f"ERREUR : {exc}"
        db = round(time.perf_counter() - t1, 2)
        tps_b = _format_tps_suffix(res_b, db)

        print(f"  -> {cfg_a['model']} ({da}s{tps_a}) : {ra}")
        print(f"  -> {cfg_b['model']} ({db}s{tps_b}) : {rb}\n")
        rows.append((q, ra, f"{da}s{tps_a}", rb, f"{db}s{tps_b}"))

    html_rows = "\n".join(
        f"<tr><td>{html.escape(q)}</td><td>{html.escape(ra)}<div class='t'>{html.escape(str(da))}</div></td><td>{html.escape(rb)}<div class='t'>{html.escape(str(db))}</div></td></tr>"
        for q, ra, da, rb, db in rows
    )
    doc = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="UTF-8"><title>Comparaison Jarvis</title>
<style>
body {{ font-family: Segoe UI, sans-serif; background:#0b1020; color:#e6eef8; padding:24px; }}
table {{ width:100%; border-collapse:collapse; margin-top:16px; }}
th, td {{ border:1px solid #24324f; padding:12px; vertical-align:top; text-align:left; }}
th {{ background:#131d36; color:#38bdf8; }}
.t {{ margin-top:6px; font-size:12px; color:#8ea2be; }}
</style></head><body>
<h1>Comparaison côte à côte — Jarvis</h1>
<table><thead><tr><th>Question</th><th>{html.escape(cfg_a['model'])}</th><th>{html.escape(cfg_b['model'])}</th></tr></thead>
<tbody>{html_rows}</tbody></table></body></html>"""
    REPORT_PATH.write_text(doc, encoding="utf-8")
    print(f"Rapport HTML généré : {REPORT_PATH}")


if __name__ == "__main__":
    main()
