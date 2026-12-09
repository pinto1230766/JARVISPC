use crate::config::AppConfig;
use crate::rag;
use crate::scanner;
use crate::skills;
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ToolCheck {
    pub name: String,
    pub installed: bool,
    pub category: String,
    pub purpose: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PreflightReport {
    pub os: String,
    pub arch: String,
    pub data_dir: String,
    pub host_access_enabled: bool,
    pub defensive_skills_count: usize,
    pub replica_skills_count: usize,
    pub rag_docs_count: usize,
    pub runtimes: Vec<ToolCheck>,
    pub scanners: Vec<ToolCheck>,
}

pub fn run_preflight(root_dir: &Path, config: &AppConfig) -> PreflightReport {
    let loaded_skills = skills::load_skills(&root_dir.join("skills"));
    let defensive_skills_count = loaded_skills
        .iter()
        .filter(|s| s.category == "Cybersécurité Défensive")
        .count();
    let replica_skills_count = loaded_skills
        .iter()
        .filter(|s| s.category == "Replica Studio")
        .count();
    let rag_docs_count = rag::list_knowledge_docs(&root_dir.join("knowledge")).len();

    let runtimes = vec![
        check_runtime("ollama", "Moteur LLM", "Inférence locale et gestion de modèles GGUF"),
        check_runtime("llama-server", "Moteur LLM", "Serveur llama.cpp haute performance GPU/VRAM"),
        check_runtime("docker", "Conteneurs", "Sandbox et exécution isolée (style Agent Zero)"),
        check_runtime("python", "Runtime", "Scripts d'analyse et outils des skills"),
        check_runtime("git", "Versioning", "Clonage et audit de dépôts locaux"),
        check_runtime("node", "Runtime JS", "Projets Node.js / front-end / tests"),
        check_runtime("rustc", "Compilateur", "Chaîne de compilation Rust native"),
    ];

    let scanners = scanner::detect_external_tools()
        .into_iter()
        .map(|t| ToolCheck {
            name: t.name,
            installed: t.installed,
            category: "Scanner DevSecOps".to_string(),
            purpose: t.purpose,
        })
        .collect();

    PreflightReport {
        os: std::env::consts::OS.to_string(),
        arch: std::env::consts::ARCH.to_string(),
        data_dir: root_dir.to_string_lossy().to_string(),
        host_access_enabled: config.host_access_enabled,
        defensive_skills_count,
        replica_skills_count,
        rag_docs_count,
        runtimes,
        scanners,
    }
}

fn check_runtime(name: &str, category: &str, purpose: &str) -> ToolCheck {
    ToolCheck {
        name: name.to_string(),
        installed: cmd_in_path(name),
        category: category.to_string(),
        purpose: purpose.to_string(),
    }
}

fn cmd_in_path(cmd: &str) -> bool {
    if let Ok(path_var) = std::env::var("PATH") {
        let exts: Vec<&str> = if cfg!(windows) {
            vec!["", ".exe", ".cmd", ".bat"]
        } else {
            vec![""]
        };
        for dir in std::env::split_paths(&path_var) {
            for ext in &exts {
                if dir.join(format!("{}{}", cmd, ext)).is_file() {
                    return true;
                }
            }
        }
    }
    false
}
