#!/usr/bin/env python3
"""
Indexeur de la base de connaissances Jarvis (Python 3, bibliothèque standard uniquement).
Scanne tous les fichiers .md dans notes_dir et génère notes_index.json (JSON pur).
CRITIQUE : chaque nœud possède un id numérique strictement égal à son index dans nodes.
"""

import json
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config.json"
GRAPH_DATA_PATH = PROJECT_ROOT / "notes_index.json"

WIKILINK_RE = re.compile(r"\[\[([^\[\]|]+)(?:\|[^\[\]]+)?\]\]")


def load_notes_dir() -> Path:
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        nd = cfg.get("notes_dir")
        if nd:
            return Path(nd)
    return PROJECT_ROOT / "notes"


def extract_excerpt(text: str, max_chars: int = 700) -> str:
    cleaned = text.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[:max_chars].rsplit(" ", 1)[0] + "..."


def compute_links(nodes: list[dict], texts: list[str]) -> list[dict]:
    links = []
    seen = set()

    # Table d'indexation par titre normalisé
    label_to_ids: dict[str, list[int]] = {}
    for n in nodes:
        key = n["label"].strip().lower()
        label_to_ids.setdefault(key, []).append(n["id"])

    # Extraction des wikilinks par note
    note_wikilinks: list[set[str]] = []
    for txt in texts:
        wls = {m.group(1).strip().lower() for m in WIKILINK_RE.finditer(txt)}
        note_wikilinks.append(wls)

    def add_link(a: int, b: int):
        if a == b:
            return
        pair = (min(a, b), max(a, b))
        if pair not in seen:
            seen.add(pair)
            links.append({"source": pair[0], "target": pair[1]})

    for i, txt in enumerate(texts):
        txt_lower = txt.lower()
        # 1. Liens par wikilinks explicites [[Titre]]
        for wl in note_wikilinks[i]:
            if wl in label_to_ids:
                for target_id in label_to_ids[wl]:
                    add_link(i, target_id)

        # 2. Liens par mention du titre d'une autre note (longueur >= 4)
        for j, other in enumerate(nodes):
            if i == j:
                continue
            other_label = other["label"].strip().lower()
            if len(other_label) >= 4 and other_label in txt_lower:
                add_link(i, j)

        # 3. Liens par wikilinks partagés
        if note_wikilinks[i]:
            for j in range(i + 1, len(nodes)):
                if note_wikilinks[i] & note_wikilinks[j]:
                    add_link(i, j)

    return links


def build_graph(notes_dir: Path | None = None) -> dict:
    if notes_dir is None:
        notes_dir = load_notes_dir()
    notes_dir.mkdir(parents=True, exist_ok=True)

    md_files = sorted(notes_dir.rglob("*.md"), key=lambda p: str(p).lower())
    nodes = []
    texts = []

    for idx, md_path in enumerate(md_files):
        try:
            content = md_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            content = ""

        rel = md_path.relative_to(notes_dir)
        group = rel.parent.as_posix() if rel.parent != Path(".") else "racine"
        label = md_path.stem

        nodes.append(
            {
                "id": idx,  # CRITIQUE : id == index dans nodes
                "label": label,
                "group": group,
                "path": str(md_path),
                "rel_path": rel.as_posix(),
                "excerpt": extract_excerpt(content, 700),
            }
        )
        texts.append(content)

    links = compute_links(nodes, texts)
    graph = {"nodes": nodes, "links": links}

    json_content = json.dumps(graph, ensure_ascii=False, indent=2) + "\n"
    GRAPH_DATA_PATH.write_text(json_content, encoding="utf-8")
    return graph


if __name__ == "__main__":
    g = build_graph()
    print(f"Graphe généré : {len(g['nodes'])} notes, {len(g['links'])} liens -> {GRAPH_DATA_PATH}")
