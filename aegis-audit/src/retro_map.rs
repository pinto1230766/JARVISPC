use anyhow::{anyhow, Result};
use regex::Regex;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fs;
use std::path::Path;
use std::sync::OnceLock;
use walkdir::{DirEntry, WalkDir};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LanguageStat {
    pub language: String,
    pub files: usize,
    pub lines: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SymbolHit {
    pub kind: String,
    pub name: String,
    pub file: String,
    pub line: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArchitectureMap {
    pub target: String,
    pub files_count: usize,
    pub total_lines: usize,
    pub languages: Vec<LanguageStat>,
    pub directories: Vec<String>,
    pub manifests_and_entries: Vec<String>,
    pub routes: Vec<SymbolHit>,
    pub models_and_entities: Vec<SymbolHit>,
    #[serde(default)]
    pub infra_and_specs: Vec<SymbolHit>,
    pub markdown: String,
}

const IGNORED_DIRS: &[&str] = &[
    ".git",
    "node_modules",
    "target",
    "dist",
    "build",
    ".venv",
    "venv",
    "__pycache__",
    ".next",
    ".turbo",
    "vendor",
];

const MAX_FILE_BYTES: u64 = 1_500_000;

static ROUTE_RE: OnceLock<Regex> = OnceLock::new();
static MODEL_RE: OnceLock<Regex> = OnceLock::new();
static INFRA_SPEC_RE: OnceLock<Regex> = OnceLock::new();

fn route_regex() -> &'static Regex {
    ROUTE_RE.get_or_init(|| {
        Regex::new(
            r#"(?i)(\.route\s*\(\s*["'][^"']+["']|@(app|router)\.(get|post|put|delete|patch)\s*\(\s*["'][^"']+["']|\b(app|router)\.(get|post|put|delete|patch)\s*\(\s*["'][^"']+["'])"#,
        )
        .unwrap()
    })
}

fn model_regex() -> &'static Regex {
    MODEL_RE.get_or_init(|| {
        Regex::new(
            r#"(?i)^[ \t]*(pub\s+)?(struct|enum|class|interface|type)\s+([A-Za-z_][A-Za-z0-9_]*)|^[ \t]*(?:CREATE|ALTER)\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_."`]+)"#,
        )
        .unwrap()
    })
}

fn infra_spec_regex() -> &'static Regex {
    INFRA_SPEC_RE.get_or_init(|| {
        Regex::new(
            r#"(?i)^[ \t]*(openapi\s*:|"openapi"\s*:|swagger\s*:|"swagger"\s*:|FROM\s+\S+|EXPOSE\s+\d+|image\s*:\s*\S+)"#,
        )
        .unwrap()
    })
}

pub fn map_project_architecture(target_path: &Path) -> Result<ArchitectureMap> {
    if !target_path.exists() {
        return Err(anyhow!(
            "Le chemin cible n'existe pas: {}",
            target_path.display()
        ));
    }

    let mut lang_counts: HashMap<String, (usize, usize)> = HashMap::new();
    let mut dirs_set: Vec<String> = Vec::new();
    let mut manifests_and_entries: Vec<String> = Vec::new();
    let mut routes: Vec<SymbolHit> = Vec::new();
    let mut models_and_entities: Vec<SymbolHit> = Vec::new();
    let mut infra_and_specs: Vec<SymbolHit> = Vec::new();
    let mut files_count = 0usize;
    let mut total_lines = 0usize;

    for entry in WalkDir::new(target_path)
        .into_iter()
        .filter_entry(|e| !is_ignored_dir(e))
        .filter_map(|e| e.ok())
    {
        let p = entry.path();
        if entry.file_type().is_dir() {
            if entry.depth() > 0 && entry.depth() <= 3 && dirs_set.len() < 60 {
                let rel = display_rel(target_path, p);
                if !rel.is_empty() {
                    dirs_set.push(rel);
                }
            }
            continue;
        }

        if !entry.file_type().is_file() {
            continue;
        }

        let size = fs::metadata(p).map(|m| m.len()).unwrap_or(u64::MAX);
        if size > MAX_FILE_BYTES || is_binary(p) {
            continue;
        }

        let rel = display_rel(target_path, p);
        let fname_lower = p
            .file_name()
            .and_then(|n| n.to_str())
            .map(|s| s.to_ascii_lowercase())
            .unwrap_or_default();

        if is_manifest_or_entry(&fname_lower) && manifests_and_entries.len() < 50 {
            manifests_and_entries.push(rel.clone());
        }

        let content = match fs::read_to_string(p) {
            Ok(c) => c,
            Err(_) => continue,
        };

        files_count += 1;
        let line_count = content.lines().count();
        total_lines += line_count;

        let lang = detect_language(p, &fname_lower);
        let stat = lang_counts.entry(lang).or_insert((0, 0));
        stat.0 += 1;
        stat.1 += line_count;

        for (idx, line) in content.lines().enumerate() {
            let line_no = idx + 1;
            if routes.len() < 40 && route_regex().is_match(line) {
                routes.push(SymbolHit {
                    kind: "Route/API".to_string(),
                    name: line.trim().chars().take(120).collect(),
                    file: rel.clone(),
                    line: line_no,
                });
            }
            if models_and_entities.len() < 40 {
                if let Some(caps) = model_regex().captures(line) {
                    let sym = caps
                        .get(3)
                        .or_else(|| caps.get(4))
                        .map(|m| m.as_str().to_string())
                        .unwrap_or_else(|| line.trim().to_string());
                    let kind = caps
                        .get(2)
                        .map(|m| m.as_str().to_string())
                        .unwrap_or_else(|| "Table SQL".to_string());
                    models_and_entities.push(SymbolHit {
                        kind,
                        name: sym,
                        file: rel.clone(),
                        line: line_no,
                    });
                }
            }
            if infra_and_specs.len() < 40 && infra_spec_regex().is_match(line) {
                let low = line.trim().to_ascii_lowercase();
                let kind = if low.starts_with("openapi")
                    || low.starts_with("\"openapi\"")
                    || low.starts_with("swagger")
                    || low.starts_with("\"swagger\"")
                {
                    "OpenAPI/Swagger"
                } else {
                    "Docker/Compose"
                };
                infra_and_specs.push(SymbolHit {
                    kind: kind.to_string(),
                    name: line.trim().chars().take(120).collect(),
                    file: rel.clone(),
                    line: line_no,
                });
            }
        }
        if infra_and_specs.len() < 40
            && (fname_lower.starts_with("openapi") || fname_lower.starts_with("swagger"))
            && !infra_and_specs.iter().any(|h| h.file == rel)
        {
            infra_and_specs.push(SymbolHit {
                kind: "OpenAPI/Swagger".to_string(),
                name: format!("Spécification {}", rel),
                file: rel.clone(),
                line: 1,
            });
        }
    }

    let mut languages: Vec<LanguageStat> = lang_counts
        .into_iter()
        .map(|(language, (files, lines))| LanguageStat {
            language,
            files,
            lines,
        })
        .collect();
    languages.sort_by(|a, b| b.lines.cmp(&a.lines));

    dirs_set.sort();
    manifests_and_entries.sort();

    let mut map = ArchitectureMap {
        target: target_path.to_string_lossy().to_string(),
        files_count,
        total_lines,
        languages,
        directories: dirs_set,
        manifests_and_entries,
        routes,
        models_and_entities,
        infra_and_specs,
        markdown: String::new(),
    };
    map.markdown = render_architecture_markdown(&map);
    Ok(map)
}

pub fn render_architecture_markdown(map: &ArchitectureMap) -> String {
    let mut md = String::new();
    md.push_str("# Cartographie Architecturale & Fonctionnelle (Clean-Room)\n\n");
    md.push_str(&format!("- **Cible** : `{}`\n", map.target));
    md.push_str(&format!("- **Fichiers source analysés** : {}\n", map.files_count));
    md.push_str(&format!("- **Lignes totales** : {}\n\n", map.total_lines));

    md.push_str("## 1. Stack & Langages détectés\n");
    if map.languages.is_empty() {
        md.push_str("_Aucun fichier source détecté._\n\n");
    } else {
        for l in &map.languages {
            md.push_str(&format!("- **{}** : {} fichiers ({} lignes)\n", l.language, l.files, l.lines));
        }
        md.push('\n');
    }

    md.push_str("## 2. Manifestes & Points d'entrée\n");
    if map.manifests_and_entries.is_empty() {
        md.push_str("_Aucun manifeste standard détecté._\n\n");
    } else {
        for m in &map.manifests_and_entries {
            md.push_str(&format!("- `{}`\n", m));
        }
        md.push('\n');
    }

    md.push_str("## 3. Arborescence principale\n");
    for d in map.directories.iter().take(35) {
        md.push_str(&format!("- `{}/`\n", d));
    }
    md.push('\n');

    md.push_str("## 4. Routes / Endpoints API détectés\n");
    if map.routes.is_empty() {
        md.push_str("_Aucune route HTTP détectée par motifs statiques._\n\n");
    } else {
        for r in &map.routes {
            md.push_str(&format!("- `{}` (`{}:{}`)\n", r.name.replace('`', "'"), r.file, r.line));
        }
        md.push('\n');
    }

    md.push_str("## 5. Modèles, Structures & Entités de données\n");
    if map.models_and_entities.is_empty() {
        md.push_str("_Aucune entité détectée._\n\n");
    } else {
        for e in &map.models_and_entities {
            md.push_str(&format!("- **{}** `{}` (`{}:{}`)\n", e.kind, e.name, e.file, e.line));
        }
        md.push('\n');
    }

    md.push_str("## 6. Spécifications OpenAPI, Schémas SQL & Conteneurs\n");
    if map.infra_and_specs.is_empty() {
        md.push_str("_Aucune spécification OpenAPI ou directive conteneur détectée._\n\n");
    } else {
        for s in &map.infra_and_specs {
            md.push_str(&format!(
                "- **{}** `{}` (`{}:{}`)\n",
                s.kind,
                s.name.replace('`', "'"),
                s.file,
                s.line
            ));
        }
        md.push('\n');
    }

    md
}

fn is_ignored_dir(entry: &DirEntry) -> bool {
    if !entry.file_type().is_dir() {
        return false;
    }
    entry
        .file_name()
        .to_str()
        .map(|name| IGNORED_DIRS.iter().any(|ignored| ignored == &name))
        .unwrap_or(false)
}

fn is_binary(path: &Path) -> bool {
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_ascii_lowercase())
        .unwrap_or_default();
    matches!(
        ext.as_str(),
        "exe" | "dll" | "pdb" | "bin" | "png" | "jpg" | "jpeg" | "gif" | "webp" | "ico" | "pdf"
            | "zip" | "gz" | "tar" | "7z" | "woff" | "woff2" | "ttf" | "gguf" | "safetensors"
    )
}

fn is_manifest_or_entry(fname_lower: &str) -> bool {
    matches!(
        fname_lower,
        "cargo.toml"
            | "package.json"
            | "pyproject.toml"
            | "requirements.txt"
            | "composer.json"
            | "go.mod"
            | "pom.xml"
            | "dockerfile"
            | "docker-compose.yml"
            | "docker-compose.yaml"
            | "main.rs"
            | "main.py"
            | "app.py"
            | "server.py"
            | "index.ts"
            | "index.js"
            | "app.ts"
            | "app.js"
            | "server.ts"
            | "server.js"
    )
}

fn detect_language(path: &Path, fname_lower: &str) -> String {
    if fname_lower == "dockerfile" || fname_lower.starts_with("dockerfile.") {
        return "Docker".to_string();
    }
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_ascii_lowercase())
        .unwrap_or_default();
    match ext.as_str() {
        "rs" => "Rust",
        "ts" | "tsx" => "TypeScript",
        "js" | "jsx" => "JavaScript",
        "py" => "Python",
        "go" => "Go",
        "php" => "PHP",
        "java" => "Java",
        "cs" => "C#",
        "html" | "htm" => "HTML",
        "css" | "scss" => "CSS",
        "sql" => "SQL",
        "yml" | "yaml" => "YAML",
        "json" => "JSON",
        "toml" => "TOML",
        "md" => "Markdown",
        "ps1" | "bat" | "sh" => "Scripts",
        _ => "Autre",
    }
    .to_string()
}

fn display_rel(base: &Path, full: &Path) -> String {
    full.strip_prefix(base)
        .unwrap_or(full)
        .to_string_lossy()
        .replace('\\', "/")
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn maps_project_languages_manifests_routes_and_structs() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let tmp = std::env::temp_dir().join(format!("aegis_retro_test_{}", nonce));
        fs::create_dir_all(tmp.join("src")).unwrap();
        fs::write(tmp.join("Cargo.toml"), "[package]\nname = \"demo\"\n").unwrap();
        fs::write(
            tmp.join("src").join("main.rs"),
            "pub struct Invoice {\n    id: u64,\n}\nfn setup() {\n    app.route(\"/api/invoices\", get(list));\n}\n",
        )
        .unwrap();

        let map = map_project_architecture(&tmp).unwrap();
        assert_eq!(map.files_count, 2);
        assert!(map.manifests_and_entries.iter().any(|m| m.ends_with("Cargo.toml")));
        assert!(map.routes.iter().any(|r| r.name.contains("/api/invoices")));
        assert!(map.models_and_entities.iter().any(|e| e.name == "Invoice"));
        assert!(map.markdown.contains("Cartographie Architecturale"));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn detects_openapi_sql_and_docker_specs() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let tmp = std::env::temp_dir().join(format!("aegis_retro_specs_{}", nonce));
        fs::create_dir_all(&tmp).unwrap();
        fs::write(tmp.join("openapi.yaml"), "openapi: 3.1.0\ninfo:\n  title: Demo\n").unwrap();
        fs::write(
            tmp.join("schema.sql"),
            "CREATE TABLE IF NOT EXISTS users (id INT);\n",
        )
        .unwrap();
        fs::write(tmp.join("Dockerfile"), "FROM rust:1.82\nEXPOSE 8787\n").unwrap();

        let map = map_project_architecture(&tmp).unwrap();
        assert!(map
            .infra_and_specs
            .iter()
            .any(|s| s.kind == "OpenAPI/Swagger"));
        assert!(map
            .infra_and_specs
            .iter()
            .any(|s| s.kind == "Docker/Compose" && s.name.contains("EXPOSE 8787")));
        assert!(map
            .models_and_entities
            .iter()
            .any(|e| e.name.contains("users")));
        assert!(map.markdown.contains("Spécifications OpenAPI"));

        let _ = fs::remove_dir_all(&tmp);
    }
}
