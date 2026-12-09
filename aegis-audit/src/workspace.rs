use anyhow::{anyhow, Context, Result};
use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WorkspaceSummary {
    pub id: String,
    pub reports_count: usize,
    pub has_memory: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReportEntry {
    pub name: String,
    pub bytes: u64,
    pub modified: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WorkspaceDetail {
    pub id: String,
    pub context_md: String,
    pub memory_md: String,
    pub reports: Vec<ReportEntry>,
    pub audit_trail_tail: Vec<String>,
}

pub fn sanitize_id(raw: &str) -> Result<String> {
    let trimmed = raw.trim();
    if trimmed.is_empty()
        || trimmed.len() > 64
        || !trimmed
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
    {
        return Err(anyhow!(
            "Identifiant workspace invalide (autorisé: lettres, chiffres, '-' et '_', max 64)"
        ));
    }
    Ok(trimmed.to_string())
}

pub fn workspace_path(workspaces_dir: &Path, id: &str) -> Result<PathBuf> {
    let clean = sanitize_id(id)?;
    Ok(workspaces_dir.join(clean))
}

pub fn list_workspaces(workspaces_dir: &Path) -> Vec<WorkspaceSummary> {
    let mut items = Vec::new();
    if !workspaces_dir.exists() {
        return items;
    }

    if let Ok(entries) = fs::read_dir(workspaces_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            if p.is_dir() {
                if let Some(name) = p.file_name().and_then(|n| n.to_str()) {
                    if sanitize_id(name).is_ok() {
                        let reports_dir = p.join("reports");
                        let reports_count = fs::read_dir(&reports_dir)
                            .map(|rd| {
                                rd.flatten()
                                    .filter(|e| e.path().is_file())
                                    .count()
                            })
                            .unwrap_or(0);
                        items.push(WorkspaceSummary {
                            id: name.to_string(),
                            reports_count,
                            has_memory: p.join("MEMORY.md").exists(),
                        });
                    }
                }
            }
        }
    }

    items.sort_by(|a, b| a.id.cmp(&b.id));
    items
}

pub fn ensure_workspace(workspaces_dir: &Path, id: &str, label: Option<&str>) -> Result<PathBuf> {
    let ws_dir = workspace_path(workspaces_dir, id)?;
    fs::create_dir_all(ws_dir.join("reports"))?;

    let ctx_path = ws_dir.join("CONTEXT.md");
    if !ctx_path.exists() {
        let display = label.unwrap_or(id);
        let initial_ctx = format!(
            "# Contexte Client : {}\n\n- **Périmètre autorisé** : À renseigner (dossiers/applications audités en lecture seule)\n- **Priorités** : OWASP Top 10, secrets, durcissement système/infra\n- **Confidentialité** : Données 100 % locales dans ce workspace\n",
            display
        );
        fs::write(&ctx_path, initial_ctx)?;
    }

    let mem_path = ws_dir.join("MEMORY.md");
    if !mem_path.exists() {
        let initial_mem = format!(
            "# Mémoire Persistante d'Audit — {}\n\n- Workspace créé le {}.\n",
            id,
            Utc::now().format("%Y-%m-%d %H:%M UTC")
        );
        fs::write(&mem_path, initial_mem)?;
    }

    Ok(ws_dir)
}

pub fn get_workspace_detail(workspaces_dir: &Path, id: &str) -> Result<WorkspaceDetail> {
    let ws_dir = ensure_workspace(workspaces_dir, id, None)?;
    let context_md = fs::read_to_string(ws_dir.join("CONTEXT.md")).unwrap_or_default();
    let memory_md = fs::read_to_string(ws_dir.join("MEMORY.md")).unwrap_or_default();

    let mut reports = Vec::new();
    let reports_dir = ws_dir.join("reports");
    if let Ok(entries) = fs::read_dir(&reports_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            if p.is_file() {
                let name = p
                    .file_name()
                    .map(|n| n.to_string_lossy().to_string())
                    .unwrap_or_default();
                let meta = fs::metadata(&p).ok();
                let bytes = meta.as_ref().map(|m| m.len()).unwrap_or(0);
                let modified = meta
                    .and_then(|m| m.modified().ok())
                    .map(|t| {
                        let dt: chrono::DateTime<Utc> = t.into();
                        dt.format("%Y-%m-%d %H:%M:%S").to_string()
                    })
                    .unwrap_or_default();
                reports.push(ReportEntry {
                    name,
                    bytes,
                    modified,
                });
            }
        }
    }
    reports.sort_by(|a, b| b.name.cmp(&a.name));

    let trail_path = ws_dir.join("audit_trail.jsonl");
    let audit_trail_tail = if trail_path.exists() {
        fs::read_to_string(&trail_path)
            .unwrap_or_default()
            .lines()
            .rev()
            .take(25)
            .map(String::from)
            .collect()
    } else {
        Vec::new()
    };

    Ok(WorkspaceDetail {
        id: sanitize_id(id)?,
        context_md,
        memory_md,
        reports,
        audit_trail_tail,
    })
}

pub fn update_workspace_docs(
    workspaces_dir: &Path,
    id: &str,
    context_md: Option<&str>,
    memory_md: Option<&str>,
    append_memory: Option<&str>,
) -> Result<()> {
    let ws_dir = ensure_workspace(workspaces_dir, id, None)?;
    if let Some(ctx) = context_md {
        fs::write(ws_dir.join("CONTEXT.md"), ctx)?;
    }
    if let Some(mem) = memory_md {
        fs::write(ws_dir.join("MEMORY.md"), mem)?;
    }
    if let Some(note) = append_memory {
        if !note.trim().is_empty() {
            let mem_path = ws_dir.join("MEMORY.md");
            let mut file = OpenOptions::new().create(true).append(true).open(mem_path)?;
            writeln!(
                file,
                "\n## Note ({})\n{}",
                Utc::now().format("%Y-%m-%d %H:%M"),
                note.trim()
            )?;
        }
    }
    Ok(())
}

pub fn read_report(workspaces_dir: &Path, id: &str, report_name: &str) -> Result<String> {
    let ws_dir = workspace_path(workspaces_dir, id)?;
    let clean_name = sanitize_report_filename(report_name)?;
    let path = ws_dir.join("reports").join(clean_name);
    fs::read_to_string(&path).with_context(|| format!("Rapport introuvable: {}", report_name))
}

pub fn sanitize_report_filename(name: &str) -> Result<String> {
    let trimmed = name.trim();
    if trimmed.is_empty()
        || trimmed.contains("..")
        || trimmed.contains('/')
        || trimmed.contains('\\')
        || !trimmed
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.')
    {
        return Err(anyhow!("Nom de rapport invalide"));
    }
    Ok(trimmed.to_string())
}

pub fn append_audit_log(
    workspaces_dir: &Path,
    id: &str,
    action: &str,
    detail: &str,
) -> Result<()> {
    let ws_dir = ensure_workspace(workspaces_dir, id, None)?;
    let trail_path = ws_dir.join("audit_trail.jsonl");
    let mut file = OpenOptions::new()
        .create(true)
        .append(true)
        .open(trail_path)?;
    let entry = serde_json::json!({
        "timestamp": Utc::now().to_rfc3339(),
        "action": action,
        "detail": detail,
    });
    writeln!(file, "{}", entry)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sanitize_id_blocks_path_traversal() {
        assert!(sanitize_id("../secret").is_err());
        assert!(sanitize_id("client\\a").is_err());
        assert!(sanitize_id("client/a").is_err());
        assert!(sanitize_id("").is_err());
        assert_eq!(sanitize_id("client-acme_01").unwrap(), "client-acme_01");
    }
}
