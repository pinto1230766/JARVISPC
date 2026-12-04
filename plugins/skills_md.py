"""Plugin Jarvis : gestion des Skills Markdown (E:\\JARVISPC\\skills\\<nom>\\SKILL.md)."""

import datetime
import json
import re
import shutil
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = PROJECT_ROOT / "skills"
BACKUPS_DIR = PROJECT_ROOT / ".backups"


def _sanitize_yaml_scalar(value: str, fallback: str) -> str:
    """Nettoie une valeur pour un frontmatter YAML mono-ligne sûr (sans saut de ligne ni ---)."""
    cleaned = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", str(value or ""))
    cleaned = cleaned.replace("---", "-")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or fallback


def _backup_skill(path: Path) -> str:
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    rel_flat = path.relative_to(PROJECT_ROOT).as_posix().replace("/", "__")
    bpath = BACKUPS_DIR / f"{stamp}__{rel_flat}"
    shutil.copy2(path, bpath)
    return str(bpath)


def _parse_frontmatter(text: str) -> tuple[str, str]:
    """Extrait (name, description) depuis le frontmatter YAML optionnel."""
    name = ""
    desc = ""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, flags=re.DOTALL)
    if m:
        block = m.group(1)
        mn = re.search(r"^name:\s*(.+)$", block, flags=re.MULTILINE)
        md = re.search(r"^description:\s*(.+)$", block, flags=re.MULTILINE)
        if mn:
            name = mn.group(1).strip().strip('"\'')
        if md:
            desc = md.group(1).strip().strip('"\'')
    return name, desc


def discover_skills() -> dict[str, dict[str, str]]:
    """Retourne {slug: {name, description, path}} pour tous les skills Markdown."""
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    found: dict[str, dict[str, str]] = {}

    # 1. Format standard skills/<nom>/SKILL.md
    for skill_file in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        slug = skill_file.parent.name.lower()
        txt = skill_file.read_text(encoding="utf-8", errors="replace")
        fm_name, fm_desc = _parse_frontmatter(txt)
        found[slug] = {
            "slug": slug,
            "name": fm_name or slug,
            "description": fm_desc or txt.splitlines()[0][:120],
            "path": str(skill_file),
        }

    # 2. Format simple skills/<nom>.md
    for md_file in sorted(SKILLS_DIR.glob("*.md")):
        slug = md_file.stem.lower()
        if slug in found:
            continue
        txt = md_file.read_text(encoding="utf-8", errors="replace")
        fm_name, fm_desc = _parse_frontmatter(txt)
        found[slug] = {
            "slug": slug,
            "name": fm_name or slug,
            "description": fm_desc or txt.splitlines()[0][:120],
            "path": str(md_file),
        }

    return found


def load_skill_content(slug: str) -> tuple[str | None, str]:
    skills = discover_skills()
    key = slug.strip().lower().lstrip("/")
    info = skills.get(key)
    if not info:
        return None, ""
    p = Path(info["path"])
    return key, p.read_text(encoding="utf-8", errors="replace")


def _list_skills(_args: dict[str, Any]) -> dict[str, Any]:
    skills = discover_skills()
    return {
        "ok": True,
        "count": len(skills),
        "skills": [{"command": f"/{k}", "name": v["name"], "description": v["description"]} for k, v in skills.items()],
    }


def _read_skill(args: dict[str, Any]) -> dict[str, Any]:
    slug = str(args.get("name", "")).strip()
    key, content = load_skill_content(slug)
    if not key:
        return {"ok": False, "error": f"Skill '{slug}' introuvable dans E:\\JARVISPC\\skills\\."}
    return {"ok": True, "skill": key, "content": content[:8000]}


def _save_skill(args: dict[str, Any]) -> dict[str, Any]:
    raw_name = str(args.get("name", "")).strip().lower()
    raw_description = str(args.get("description", "")).strip()
    instructions = str(args.get("instructions", "")).strip()
    slug = re.sub(r"[^a-z0-9_-]", "-", raw_name).strip("-_")
    if not slug or ".." in slug or not instructions:
        return {"ok": False, "error": "Paramètres 'name' et 'instructions' requis."}

    safe_name = _sanitize_yaml_scalar(slug, slug)
    safe_desc = _sanitize_yaml_scalar(raw_description, safe_name)

    target = (SKILLS_DIR / slug / "SKILL.md").resolve()
    try:
        target.relative_to(SKILLS_DIR.resolve())
    except ValueError:
        return {"ok": False, "error": "Nom de skill invalide."}

    backup_path = _backup_skill(target) if target.exists() else None
    target.parent.mkdir(parents=True, exist_ok=True)
    yaml_name = json.dumps(safe_name, ensure_ascii=False)
    yaml_desc = json.dumps(safe_desc, ensure_ascii=False)
    body = f"---\nname: {yaml_name}\ndescription: {yaml_desc}\n---\n\n{instructions}\n"
    target.write_text(body, encoding="utf-8")
    res: dict[str, Any] = {"ok": True, "command": f"/{slug}", "file": str(target)}
    if backup_path:
        res["backup"] = backup_path
    return res


TOOLS = [
    {
        "name": "list_skills",
        "description": "Liste tous les skills Markdown disponibles dans E:\\JARVISPC\\skills\\ (invocables par /nom).",
        "parameters": {"type": "object", "properties": {}},
        "execute": _list_skills,
    },
    {
        "name": "read_skill",
        "description": "Lit les instructions complètes d'un skill Markdown dans E:\\JARVISPC\\skills\\.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Nom du skill (ex: setup-brain, connect-tool, skill-manager)."},
            },
            "required": ["name"],
        },
        "execute": _read_skill,
    },
    {
        "name": "save_skill",
        "description": "Crée ou met à jour un skill Markdown réutilisable dans E:\\JARVISPC\\skills\\<nom>\\SKILL.md.",
        "requires_write": True,
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Nom court du skill (ex: review-semaine)."},
                "description": {"type": "string", "description": "Courte description de ce que fait le skill."},
                "instructions": {"type": "string", "description": "Procédure complète en Markdown que Jarvis suivra."},
            },
            "required": ["name", "instructions"],
        },
        "execute": _save_skill,
    },
]
