use anyhow::{anyhow, Context, Result};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Skill {
    pub id: String,
    pub name: String,
    pub description: String,
    pub domain: String,
    pub category: String,
    pub order: usize,
    pub content: String,
}

pub fn load_skills(skills_dir: &Path) -> Vec<Skill> {
    let mut skills = Vec::new();
    if !skills_dir.exists() {
        return skills;
    }

    if let Ok(entries) = fs::read_dir(skills_dir) {
        for entry in entries.flatten() {
            let path = entry.path();
            if path.is_file()
                && path
                    .extension()
                    .and_then(|e| e.to_str())
                    .map(|e| e.eq_ignore_ascii_case("md"))
                    .unwrap_or(false)
            {
                if let Ok(raw) = fs::read_to_string(&path) {
                    let id = path
                        .file_stem()
                        .map(|s| s.to_string_lossy().to_string())
                        .unwrap_or_default();
                    skills.push(parse_skill(&id, &raw));
                }
            } else if path.is_dir() {
                let skill_md = path.join("SKILL.md");
                if skill_md.is_file() {
                    if let Ok(raw) = fs::read_to_string(&skill_md) {
                        let id = path
                            .file_name()
                            .map(|s| s.to_string_lossy().to_string())
                            .unwrap_or_default();
                        skills.push(parse_skill(&id, &raw));
                    }
                }
            }
        }
    }

    skills.sort_by(|a, b| {
        a.category
            .cmp(&b.category)
            .then(a.order.cmp(&b.order))
            .then(a.id.cmp(&b.id))
    });
    skills
}

pub fn get_skill(skills_dir: &Path, id: &str) -> Option<Skill> {
    let clean = sanitize_skill_id(id).ok()?;
    let flat_path = skills_dir.join(format!("{}.md", clean));
    if flat_path.is_file() {
        let raw = fs::read_to_string(flat_path).ok()?;
        return Some(parse_skill(&clean, &raw));
    }
    let dir_path = skills_dir.join(&clean).join("SKILL.md");
    if dir_path.is_file() {
        let raw = fs::read_to_string(dir_path).ok()?;
        return Some(parse_skill(&clean, &raw));
    }
    None
}

pub fn save_skill(skills_dir: &Path, id: &str, content: &str) -> Result<Skill> {
    let clean = sanitize_skill_id(id)?;
    fs::create_dir_all(skills_dir)?;
    let dir_skill = skills_dir.join(&clean).join("SKILL.md");
    if dir_skill.is_file() {
        fs::write(&dir_skill, content).context("Impossible de sauvegarder SKILL.md")?;
    } else {
        let path = skills_dir.join(format!("{}.md", clean));
        fs::write(&path, content).context("Impossible de sauvegarder le skill")?;
    }
    Ok(parse_skill(&clean, content))
}

fn sanitize_skill_id(id: &str) -> Result<String> {
    let trimmed = id.trim().trim_end_matches(".md");
    if trimmed.is_empty()
        || trimmed.len() > 64
        || !trimmed
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
    {
        return Err(anyhow!("Identifiant de skill invalide"));
    }
    Ok(trimmed.to_string())
}

fn replica_order(id: &str) -> Option<usize> {
    match id {
        "replica-recon" => Some(1),
        "replica-architect" => Some(2),
        "replica-design" => Some(3),
        "replica-build" => Some(4),
        "replica-backend" => Some(5),
        "replica-test" => Some(6),
        "replica-diff" => Some(7),
        "replica-entrepreneur" => Some(8),
        "replica-brand" => Some(9),
        "replica-launch" => Some(10),
        "replica-deploy" => Some(11),
        _ => None,
    }
}

fn strip_quotes(s: &str) -> String {
    let t = s.trim();
    if (t.starts_with('"') && t.ends_with('"') && t.len() >= 2)
        || (t.starts_with('\'') && t.ends_with('\'') && t.len() >= 2)
    {
        t[1..t.len() - 1].to_string()
    } else {
        t.to_string()
    }
}

fn parse_skill(id: &str, raw: &str) -> Skill {
    let is_replica = id.starts_with("replica-");
    let mut name = id.to_string();
    let mut description = String::new();
    let mut domain = if is_replica {
        "Replica Clean-Room & Product Studio".to_string()
    } else {
        "Cybersécurité Défensive".to_string()
    };

    let category = if is_replica {
        "Replica Studio".to_string()
    } else {
        "Cybersécurité Défensive".to_string()
    };
    let order = replica_order(id).unwrap_or(100);

    let lines: Vec<&str> = raw.lines().collect();
    if lines.first().map(|l| l.trim() == "---").unwrap_or(false) {
        let mut in_multiline_desc = false;
        for line in lines.iter().skip(1) {
            let trimmed = line.trim();
            if trimmed == "---" {
                break;
            }
            if in_multiline_desc {
                if line.starts_with(' ') || line.starts_with('\t') {
                    if !description.is_empty() {
                        description.push(' ');
                    }
                    description.push_str(trimmed);
                    continue;
                } else {
                    in_multiline_desc = false;
                }
            }
            if let Some(val) = trimmed.strip_prefix("name:") {
                let cleaned = strip_quotes(val);
                if !cleaned.is_empty() {
                    name = cleaned;
                }
            } else if let Some(val) = trimmed.strip_prefix("description:") {
                let v = val.trim();
                if v == "|" || v == ">" || v == "|-" || v == ">-" {
                    in_multiline_desc = true;
                } else {
                    description = strip_quotes(v);
                }
            } else if let Some(val) = trimmed.strip_prefix("domain:") {
                let cleaned = strip_quotes(val);
                if !cleaned.is_empty() {
                    domain = cleaned;
                }
            }
        }
    }

    Skill {
        id: id.to_string(),
        name,
        description,
        domain,
        category,
        order,
        content: raw.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn loads_flat_and_directory_skills_with_categories() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let tmp = std::env::temp_dir().join(format!("aegis_skills_test_{}", nonce));
        fs::create_dir_all(tmp.join("replica-recon")).unwrap();
        fs::write(
            tmp.join("audit-code-owasp.md"),
            "---\nname: Audit OWASP\ndescription: Test\ndomain: AppSec\n---\n# Test",
        )
        .unwrap();
        fs::write(
            tmp.join("replica-recon").join("SKILL.md"),
            "---\nname: replica-recon\ndescription: Recon clean-room\n---\n# Recon",
        )
        .unwrap();

        let loaded = load_skills(&tmp);
        assert_eq!(loaded.len(), 2);
        let def = loaded.iter().find(|s| s.id == "audit-code-owasp").unwrap();
        let rep = loaded.iter().find(|s| s.id == "replica-recon").unwrap();
        assert_eq!(def.category, "Cybersécurité Défensive");
        assert_eq!(rep.category, "Replica Studio");
        assert_eq!(rep.order, 1);

        let _ = fs::remove_dir_all(&tmp);
    }
}
