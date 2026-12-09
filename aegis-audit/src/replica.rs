use crate::workspace;
use anyhow::{anyhow, Context, Result};
use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Component, Path, PathBuf};
use walkdir::WalkDir;

#[derive(Debug, Clone, Copy)]
pub struct ReplicaStageMeta {
    pub order: usize,
    pub skill_id: &'static str,
    pub artifact_name: &'static str,
    pub title_fr: &'static str,
    pub summary_fr: &'static str,
}

pub const REPLICA_STAGES: &[ReplicaStageMeta] = &[
    ReplicaStageMeta {
        order: 1,
        skill_id: "replica-recon",
        artifact_name: "recon.md",
        title_fr: "1. Recon & Cartographie",
        summary_fr: "Analyse des écrans, flux utilisateurs, composants et modèle de données en clean-room.",
    },
    ReplicaStageMeta {
        order: 2,
        skill_id: "replica-architect",
        artifact_name: "architect.md",
        title_fr: "2. Architecture & Sécurité",
        summary_fr: "Choix de stack, schéma BDD, contrats API et architecture Security-by-Design.",
    },
    ReplicaStageMeta {
        order: 3,
        skill_id: "replica-design",
        artifact_name: "design.md",
        title_fr: "3. Design System & Tokens",
        summary_fr: "Palette, typographie, espacements et système de composants propres.",
    },
    ReplicaStageMeta {
        order: 4,
        skill_id: "replica-build",
        artifact_name: "build.md",
        title_fr: "4. Plan de Construction",
        summary_fr: "Découpage écran par écran, tranches verticales et plan d'implémentation.",
    },
    ReplicaStageMeta {
        order: 5,
        skill_id: "replica-backend",
        artifact_name: "backend.md",
        title_fr: "5. Backend, Auth & Données",
        summary_fr: "Authentification sécurisée, autorisations, persistance et intégrations.",
    },
    ReplicaStageMeta {
        order: 6,
        skill_id: "replica-test",
        artifact_name: "test.md",
        title_fr: "6. Tests & QA",
        summary_fr: "Scénarios E2E, cas limites, tests de sécurité et journal d'anomalies.",
    },
    ReplicaStageMeta {
        order: 7,
        skill_id: "replica-diff",
        artifact_name: "diff.md",
        title_fr: "7. Score de Parité (Diff)",
        summary_fr: "Comparaison fonctionnelle et vérification de couverture avant mise en marché.",
    },
    ReplicaStageMeta {
        order: 8,
        skill_id: "replica-entrepreneur",
        artifact_name: "entrepreneur.md",
        title_fr: "8. Différenciation (Entrepreneur)",
        summary_fr: "Transformation des points de friction utilisateurs en améliorations produit.",
    },
    ReplicaStageMeta {
        order: 9,
        skill_id: "replica-brand",
        artifact_name: "brand.md",
        title_fr: "9. Nom & Identité (Brand)",
        summary_fr: "Création d'une identité, d'un nom et d'un positionnement originaux.",
    },
    ReplicaStageMeta {
        order: 10,
        skill_id: "replica-launch",
        artifact_name: "launch.md",
        title_fr: "10. Lancement & Offre (Launch)",
        summary_fr: "Page de présentation, tarification et fiche produit claire.",
    },
    ReplicaStageMeta {
        order: 11,
        skill_id: "replica-deploy",
        artifact_name: "deploy.md",
        title_fr: "11. Préflight Déploiement",
        summary_fr: "Checklist production, durcissement serveur, sauvegardes et mise en ligne.",
    },
];

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReplicaStageState {
    pub order: usize,
    pub skill_id: String,
    pub artifact_name: String,
    pub title_fr: String,
    pub summary_fr: String,
    pub completed: bool,
    pub bytes: u64,
    pub updated_at: String,
    pub preview: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReplicaPipelineState {
    pub workspace_id: String,
    pub completed_count: usize,
    pub total_stages: usize,
    pub stages: Vec<ReplicaStageState>,
}

pub fn find_stage(stage_id: &str) -> Option<&'static ReplicaStageMeta> {
    REPLICA_STAGES
        .iter()
        .find(|s| s.skill_id == stage_id || s.artifact_name == stage_id)
}

pub fn replica_dir(workspaces_dir: &Path, workspace_id: &str) -> Result<PathBuf> {
    let ws = workspace::ensure_workspace(workspaces_dir, workspace_id, None)?;
    let dir = ws.join("replica");
    fs::create_dir_all(&dir)?;
    Ok(dir)
}

pub fn get_pipeline_state(workspaces_dir: &Path, workspace_id: &str) -> Result<ReplicaPipelineState> {
    let dir = replica_dir(workspaces_dir, workspace_id)?;
    let mut stages = Vec::with_capacity(REPLICA_STAGES.len());
    let mut completed_count = 0usize;

    for meta in REPLICA_STAGES {
        let p = dir.join(meta.artifact_name);
        if p.is_file() {
            let content = fs::read_to_string(&p).unwrap_or_default();
            let bytes = content.len() as u64;
            let updated_at = fs::metadata(&p)
                .and_then(|m| m.modified())
                .map(|t| {
                    let dt: chrono::DateTime<Utc> = t.into();
                    dt.format("%Y-%m-%d %H:%M").to_string()
                })
                .unwrap_or_default();
            let preview: String = content.chars().take(180).collect();
            if !content.trim().is_empty() {
                completed_count += 1;
            }
            stages.push(ReplicaStageState {
                order: meta.order,
                skill_id: meta.skill_id.to_string(),
                artifact_name: meta.artifact_name.to_string(),
                title_fr: meta.title_fr.to_string(),
                summary_fr: meta.summary_fr.to_string(),
                completed: !content.trim().is_empty(),
                bytes,
                updated_at,
                preview,
            });
        } else {
            stages.push(ReplicaStageState {
                order: meta.order,
                skill_id: meta.skill_id.to_string(),
                artifact_name: meta.artifact_name.to_string(),
                title_fr: meta.title_fr.to_string(),
                summary_fr: meta.summary_fr.to_string(),
                completed: false,
                bytes: 0,
                updated_at: String::new(),
                preview: String::new(),
            });
        }
    }

    Ok(ReplicaPipelineState {
        workspace_id: workspace::sanitize_id(workspace_id)?,
        completed_count,
        total_stages: REPLICA_STAGES.len(),
        stages,
    })
}

pub fn read_stage_artifact(
    workspaces_dir: &Path,
    workspace_id: &str,
    stage_id: &str,
) -> Result<String> {
    let meta = find_stage(stage_id).ok_or_else(|| anyhow!("Étape Replica inconnue: {}", stage_id))?;
    let dir = replica_dir(workspaces_dir, workspace_id)?;
    let p = dir.join(meta.artifact_name);
    if !p.is_file() {
        return Ok(String::new());
    }
    fs::read_to_string(&p).context("Impossible de lire l'artefact Replica")
}

pub fn save_stage_artifact(
    workspaces_dir: &Path,
    workspace_id: &str,
    stage_id: &str,
    content: &str,
) -> Result<PathBuf> {
    let meta = find_stage(stage_id).ok_or_else(|| anyhow!("Étape Replica inconnue: {}", stage_id))?;
    let dir = replica_dir(workspaces_dir, workspace_id)?;
    let p = dir.join(meta.artifact_name);
    fs::write(&p, content).context("Impossible d'écrire l'artefact Replica")?;
    Ok(p)
}

pub fn collect_prior_artifacts(
    workspaces_dir: &Path,
    workspace_id: &str,
    up_to_stage_id: &str,
) -> String {
    let current_order = find_stage(up_to_stage_id).map(|m| m.order).unwrap_or(12);
    let dir = match replica_dir(workspaces_dir, workspace_id) {
        Ok(d) => d,
        Err(_) => return String::new(),
    };

    let mut out = String::new();
    const MAX_TOTAL_CHARS: usize = 12_000;

    for meta in REPLICA_STAGES {
        if meta.order >= current_order {
            break;
        }
        let p = dir.join(meta.artifact_name);
        if p.is_file() {
            if let Ok(content) = fs::read_to_string(&p) {
                if content.trim().is_empty() {
                    continue;
                }
                let excerpt: String = content.chars().take(2_500).collect();
                let block = format!("### Artefact précédent : {}\n{}\n\n", meta.artifact_name, excerpt);
                if out.chars().count() + block.chars().count() > MAX_TOTAL_CHARS {
                    break;
                }
                out.push_str(&block);
            }
        }
    }

    out
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MaterializedFile {
    pub path: String,
    pub bytes: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MaterializedProject {
    pub project_slug: String,
    pub output_dir: String,
    pub files: Vec<MaterializedFile>,
    pub total_bytes: usize,
    #[serde(default)]
    pub has_index_html: bool,
}

/// Valide et normalise un chemin relatif issu d'une sortie LLM (interdit absolus, lecteurs Windows et traversées `..`).
pub fn sanitize_relative_path(raw: &str) -> Result<PathBuf> {
    let trimmed = raw.trim().trim_matches('`').trim_matches('"').trim_matches('\'');
    let mut normalized = trimmed.replace('\\', "/");
    while let Some(rest) = normalized.strip_prefix("./") {
        normalized = rest.to_string();
    }
    let normalized = normalized.trim();
    if normalized.is_empty()
        || normalized.starts_with('/')
        || normalized.contains(':')
        || normalized.contains('\0')
    {
        return Err(anyhow!("Chemin relatif invalide : {}", raw));
    }

    let mut clean = PathBuf::new();
    for comp in Path::new(normalized).components() {
        match comp {
            Component::Normal(part) => {
                let s = part.to_string_lossy();
                if s.is_empty() || s == "." || s == ".." {
                    return Err(anyhow!("Segment de chemin interdit : {}", raw));
                }
                clean.push(part);
            }
            Component::CurDir => {}
            Component::ParentDir | Component::RootDir | Component::Prefix(_) => {
                return Err(anyhow!("Traversée ou chemin absolu interdit : {}", raw));
            }
        }
    }

    if clean.as_os_str().is_empty() {
        return Err(anyhow!("Chemin relatif vide : {}", raw));
    }
    Ok(clean)
}

fn strip_optional_code_fence(lines: &[&str]) -> String {
    let mut start = 0usize;
    let mut end = lines.len();
    if start < end && lines[start].trim_start().starts_with("```") {
        start += 1;
    }
    if end > start && lines[end - 1].trim() == "```" {
        end -= 1;
    }
    lines[start..end].join("\n")
}

/// Extrait les couples `(chemin_relatif, contenu)` depuis les marqueurs `=== FILE: ... ===` ... `=== END FILE ===`.
pub fn parse_generated_files(llm_output: &str) -> Vec<(String, String)> {
    let mut results = Vec::new();
    let mut current_path: Option<String> = None;
    let mut buffer: Vec<&str> = Vec::new();

    for raw_line in llm_output.lines() {
        let trimmed = raw_line.trim();
        if let Some(rest) = trimmed.strip_prefix("=== FILE:") {
            if let Some(prev_path) = current_path.take() {
                results.push((prev_path, strip_optional_code_fence(&buffer)));
                buffer.clear();
            }
            if let Some(candidate) = rest.strip_suffix("===") {
                if let Ok(clean_pb) = sanitize_relative_path(candidate) {
                    let clean_str = clean_pb.to_string_lossy().replace('\\', "/");
                    current_path = Some(clean_str);
                }
            }
            continue;
        }
        if trimmed == "=== END FILE ===" {
            if let Some(prev_path) = current_path.take() {
                results.push((prev_path, strip_optional_code_fence(&buffer)));
                buffer.clear();
            }
            continue;
        }
        if current_path.is_some() {
            buffer.push(raw_line);
        }
    }

    if let Some(prev_path) = current_path.take() {
        results.push((prev_path, strip_optional_code_fence(&buffer)));
    }

    results
}

pub fn sanitize_project_slug(name: &str) -> String {
    let raw: String = name
        .trim()
        .to_lowercase()
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || c == '-' || c == '_' { c } else { '-' })
        .collect();
    let trimmed = raw.trim_matches('-');
    if trimmed.is_empty() {
        "projet-replica".to_string()
    } else {
        trimmed.chars().take(64).collect()
    }
}

/// Écrit les fichiers générés dans `workspaces/<ws>/replica/generated/<slug>/` en vérifiant chaque chemin relatif.
pub fn materialize_project(
    workspaces_dir: &Path,
    workspace_id: &str,
    project_name: &str,
    files: &[(String, String)],
) -> Result<MaterializedProject> {
    if files.is_empty() {
        return Err(anyhow!("Aucun fichier à matérialiser."));
    }
    let base_replica = replica_dir(workspaces_dir, workspace_id)?;
    let slug = sanitize_project_slug(project_name);
    let output_root = base_replica.join("generated").join(&slug);
    fs::create_dir_all(&output_root).context("Impossible de créer le dossier de sortie Replica")?;

    let mut written = Vec::new();
    let mut total_bytes = 0usize;

    for (raw_path, content) in files {
        let rel = sanitize_relative_path(raw_path)?;
        let target = output_root.join(&rel);
        if let Some(parent) = target.parent() {
            fs::create_dir_all(parent)?;
        }
        fs::write(&target, content.as_bytes())
            .with_context(|| format!("Impossible d'écrire {}", target.display()))?;
        let bytes = content.len();
        total_bytes += bytes;
        written.push(MaterializedFile {
            path: rel.to_string_lossy().replace('\\', "/"),
            bytes,
        });
    }

    let has_index_html = written
        .iter()
        .any(|f| f.path.eq_ignore_ascii_case("index.html"));

    Ok(MaterializedProject {
        project_slug: slug,
        output_dir: output_root.to_string_lossy().to_string(),
        files: written,
        total_bytes,
        has_index_html,
    })
}

/// Résout le dossier d'un projet généré dans `workspaces/<ws>/replica/generated/<slug>`.
pub fn resolve_generated_dir(
    workspaces_dir: &Path,
    workspace_id: &str,
    project_slug: &str,
) -> Result<PathBuf> {
    let base_replica = replica_dir(workspaces_dir, workspace_id)?;
    let slug = sanitize_project_slug(project_slug);
    Ok(base_replica.join("generated").join(slug))
}

/// Résout de façon sécurisée un fichier à prévisualiser dans `workspaces/<ws>/replica/generated/<slug>/<rel_path>`.
pub fn resolve_preview_file(
    workspaces_dir: &Path,
    workspace_id: &str,
    project_slug: &str,
    rel_path: &str,
) -> Result<PathBuf> {
    let dir = resolve_generated_dir(workspaces_dir, workspace_id, project_slug)?;
    let clean_rel = sanitize_relative_path(rel_path)?;
    let target = dir.join(&clean_rel);
    if !target.is_file() {
        return Err(anyhow!("Fichier introuvable : {}", clean_rel.display()));
    }
    Ok(target)
}

/// Liste tous les projets générés dans `workspaces/<ws>/replica/generated/`.
pub fn list_generated_projects(
    workspaces_dir: &Path,
    workspace_id: &str,
) -> Result<Vec<MaterializedProject>> {
    let base_replica = replica_dir(workspaces_dir, workspace_id)?;
    let gen_root = base_replica.join("generated");
    if !gen_root.is_dir() {
        return Ok(Vec::new());
    }

    let mut projects = Vec::new();
    for entry in fs::read_dir(&gen_root)? {
        let entry = match entry {
            Ok(e) => e,
            Err(_) => continue,
        };
        let path = entry.path();
        if !path.is_dir() {
            continue;
        }
        let slug = entry.file_name().to_string_lossy().to_string();
        let mut files = Vec::new();
        let mut total_bytes = 0usize;

        for w in WalkDir::new(&path).into_iter().filter_map(|e| e.ok()) {
            if !w.file_type().is_file() {
                continue;
            }
            if let Ok(rel) = w.path().strip_prefix(&path) {
                let bytes = w.metadata().map(|m| m.len() as usize).unwrap_or(0);
                total_bytes += bytes;
                files.push(MaterializedFile {
                    path: rel.to_string_lossy().replace('\\', "/"),
                    bytes,
                });
            }
        }
        files.sort_by(|a, b| a.path.cmp(&b.path));
        let has_index_html = files
            .iter()
            .any(|f| f.path.eq_ignore_ascii_case("index.html"));

        projects.push(MaterializedProject {
            project_slug: slug,
            output_dir: path.to_string_lossy().to_string(),
            files,
            total_bytes,
            has_index_html,
        });
    }

    projects.sort_by(|a, b| a.project_slug.cmp(&b.project_slug));
    Ok(projects)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn replica_pipeline_has_11_stages_and_collects_prior_artifacts() {
        assert_eq!(REPLICA_STAGES.len(), 11);
        assert_eq!(REPLICA_STAGES[0].skill_id, "replica-recon");
        assert_eq!(REPLICA_STAGES[10].skill_id, "replica-deploy");

        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let tmp_ws = std::env::temp_dir().join(format!("aegis_replica_test_{}", nonce));
        save_stage_artifact(&tmp_ws, "demo-ws", "replica-recon", "# Recon\n18 écrans")
            .unwrap();
        save_stage_artifact(&tmp_ws, "demo-ws", "replica-architect", "# Architect\nPostgres")
            .unwrap();

        let state = get_pipeline_state(&tmp_ws, "demo-ws").unwrap();
        assert_eq!(state.completed_count, 2);

        let prior = collect_prior_artifacts(&tmp_ws, "demo-ws", "replica-design");
        assert!(prior.contains("recon.md"));
        assert!(prior.contains("architect.md"));

        let _ = fs::remove_dir_all(&tmp_ws);
    }

    #[test]
    fn parse_generated_files_extracts_valid_blocks_and_strips_fences() {
        let output = r#"Voici le projet :
=== FILE: index.html ===
```html
<!doctype html>
<html><body>OK</body></html>
```
=== END FILE ===

=== FILE: src/app.js ===
console.log("hello");
=== END FILE ===
"#;
        let files = parse_generated_files(output);
        assert_eq!(files.len(), 2);
        assert_eq!(files[0].0, "index.html");
        assert!(files[0].1.contains("<!doctype html>"));
        assert!(!files[0].1.contains("```"));
        assert_eq!(files[1].0, "src/app.js");
        assert_eq!(files[1].1, "console.log(\"hello\");");
    }

    #[test]
    fn sanitize_relative_path_rejects_traversal_and_absolute_paths() {
        assert!(sanitize_relative_path("../secret.txt").is_err());
        assert!(sanitize_relative_path("a/../../secret.txt").is_err());
        assert!(sanitize_relative_path(r"C:\evil.txt").is_err());
        assert!(sanitize_relative_path("/etc/passwd").is_err());
        assert!(sanitize_relative_path("").is_err());

        let ok = sanitize_relative_path("./src\\main.rs").unwrap();
        assert_eq!(ok.to_string_lossy().replace('\\', "/"), "src/main.rs");

        let mixed = "=== FILE: ../evil.txt ===\nhack\n=== END FILE ===\n=== FILE: ok.txt ===\nsafe\n=== END FILE ===";
        let parsed = parse_generated_files(mixed);
        assert_eq!(parsed.len(), 1);
        assert_eq!(parsed[0].0, "ok.txt");
    }

    #[test]
    fn materialize_project_writes_files_to_workspace_generated_dir() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let tmp_ws = std::env::temp_dir().join(format!("aegis_materialize_test_{}", nonce));
        let files = vec![
            ("index.html".to_string(), "<h1>Demo</h1>".to_string()),
            ("assets/style.css".to_string(), "body{margin:0}".to_string()),
        ];

        let res = materialize_project(&tmp_ws, "demo-ws", "Mon App Test", &files).unwrap();
        assert_eq!(res.project_slug, "mon-app-test");
        assert_eq!(res.files.len(), 2);

        let out_dir = PathBuf::from(&res.output_dir);
        assert_eq!(fs::read_to_string(out_dir.join("index.html")).unwrap(), "<h1>Demo</h1>");
        assert_eq!(
            fs::read_to_string(out_dir.join("assets").join("style.css")).unwrap(),
            "body{margin:0}"
        );

        let _ = fs::remove_dir_all(&tmp_ws);
    }

    #[test]
    fn list_generated_projects_and_resolve_preview_work_safely() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let tmp_ws = std::env::temp_dir().join(format!("aegis_list_preview_test_{}", nonce));
        let files = vec![
            ("index.html".to_string(), "<h1>Jeu</h1>".to_string()),
            ("js/game.js".to_string(), "console.log(1);".to_string()),
        ];

        materialize_project(&tmp_ws, "demo-ws", "Arcade Demo", &files).unwrap();
        let listed = list_generated_projects(&tmp_ws, "demo-ws").unwrap();
        assert_eq!(listed.len(), 1);
        assert_eq!(listed[0].project_slug, "arcade-demo");
        assert!(listed[0].has_index_html);
        assert_eq!(listed[0].files.len(), 2);

        let resolved = resolve_preview_file(&tmp_ws, "demo-ws", "arcade-demo", "js/game.js").unwrap();
        assert_eq!(fs::read_to_string(resolved).unwrap(), "console.log(1);");

        assert!(resolve_preview_file(&tmp_ws, "demo-ws", "arcade-demo", "../../etc/passwd").is_err());

        let _ = fs::remove_dir_all(&tmp_ws);
    }
}
