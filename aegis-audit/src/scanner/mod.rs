pub mod app_hacking;
pub mod code_sast;
pub mod cve_scanner;
pub mod dependencies;
pub mod external_tools;
pub mod game_hacking;
pub mod git_history;
pub mod http_headers;
pub mod infra_iac;
pub mod pc_hacking;
pub mod phone_hacking;
pub mod secrets;
pub mod social_hacking;
pub mod system_hardening;
pub mod web_hacking;
pub mod wifi_hacking;

use anyhow::{anyhow, Result};
use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::{DirEntry, WalkDir};

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub enum Severity {
    Info,
    Low,
    Medium,
    High,
    Critical,
}

impl Severity {
    pub fn label_fr(&self) -> &'static str {
        match self {
            Severity::Critical => "Critique",
            Severity::High => "Élevée",
            Severity::Medium => "Moyenne",
            Severity::Low => "Faible",
            Severity::Info => "Info",
        }
    }

    pub fn penalty(&self) -> i32 {
        match self {
            Severity::Critical => 18,
            Severity::High => 10,
            Severity::Medium => 4,
            Severity::Low => 1,
            Severity::Info => 0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Finding {
    pub id: String,
    pub category: String,
    pub severity: Severity,
    pub title: String,
    pub description: String,
    pub file: String,
    pub line: usize,
    pub snippet: String,
    pub owasp: String,
    pub cwe: String,
    pub remediation: String,
    pub tool: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ScanOptions {
    pub run_sast: bool,
    pub run_secrets: bool,
    pub run_infra: bool,
    pub run_deps: bool,
    #[serde(default = "default_true_opt")]
    pub run_cve: bool,
    #[serde(default)]
    pub run_git_history: bool,
    #[serde(default)]
    pub run_web_hacking: bool,
    #[serde(default)]
    pub run_phone_hacking: bool,
    #[serde(default)]
    pub run_app_hacking: bool,
    #[serde(default)]
    pub run_social_hacking: bool,
    #[serde(default)]
    pub run_pc_hacking: bool,
    #[serde(default)]
    pub run_wifi_hacking: bool,
    #[serde(default)]
    pub run_game_hacking: bool,
    /// Mode furtif : masque l'identité de l'outil lors des requêtes réseau externes.
    #[serde(default)]
    pub stealth_mode: bool,
}

fn default_true_opt() -> bool {
    true
}

impl Default for ScanOptions {
    fn default() -> Self {
        Self {
            run_sast: true,
            run_secrets: true,
            run_infra: true,
            run_deps: true,
            run_cve: true,
            run_git_history: false,
            run_web_hacking: false,
            run_phone_hacking: false,
            run_app_hacking: false,
            run_social_hacking: false,
            run_pc_hacking: false,
            run_wifi_hacking: false,
            run_game_hacking: false,
            stealth_mode: false,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExternalToolStatus {
    pub name: String,
    pub installed: bool,
    pub purpose: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ScanSummary {
    pub security_score: u8,
    pub total: usize,
    pub critical: usize,
    pub high: usize,
    pub medium: usize,
    pub low: usize,
    pub info: usize,
}

/// Résumé des résultats d'un scan hacking
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HackingScanSummary {
    pub total_attacks: usize,
    pub critical_attacks: usize,
    pub high_attacks: usize,
    pub medium_attacks: usize,
    pub low_attacks: usize,
}

/// Résultats d'un scan hacking / offensive
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HackingScanResult {
    pub target: String,
    pub findings: Vec<Finding>,
    pub summary: HackingScanSummary,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ScanResult {
    pub scan_id: String,
    pub scan_type: String,
    pub target: String,
    pub workspace_id: String,
    pub started_at: String,
    pub files_scanned: usize,
    pub summary: ScanSummary,
    pub external_tools: Vec<ExternalToolStatus>,
    pub findings: Vec<Finding>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub hacking_findings: Option<HackingScanResult>,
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

const MAX_FILE_BYTES: u64 = 2 * 1024 * 1024;

pub fn detect_external_tools() -> Vec<ExternalToolStatus> {
    let candidates = [
        ("semgrep", "SAST multi-langages avancé (optionnel)"),
        (
            "trivy",
            "Vulnérabilités conteneurs, IaC et SBOM (optionnel)",
        ),
        (
            "gitleaks",
            "Détection historique de secrets Git (optionnel)",
        ),
        ("bandit", "Analyse statique Python (optionnel)"),
        ("osv-scanner", "Base CVE OSV sur lockfiles (optionnel)"),
    ];
    candidates
        .iter()
        .map(|(name, purpose)| ExternalToolStatus {
            name: (*name).to_string(),
            installed: command_exists(name),
            purpose: (*purpose).to_string(),
        })
        .collect()
}

fn command_exists(cmd: &str) -> bool {
    if let Ok(path_var) = std::env::var("PATH") {
        let exts: Vec<&str> = if cfg!(windows) {
            vec!["", ".exe", ".cmd", ".bat"]
        } else {
            vec![""]
        };
        for dir in std::env::split_paths(&path_var) {
            for ext in &exts {
                let candidate = dir.join(format!("{}{}", cmd, ext));
                if candidate.is_file() {
                    return true;
                }
            }
        }
    }
    false
}

pub fn run_project_scan(
    target_path: &Path,
    workspace_id: &str,
    options: &ScanOptions,
) -> Result<ScanResult> {
    if !target_path.exists() {
        return Err(anyhow!(
            "Le chemin cible n'existe pas: {}",
            target_path.display()
        ));
    }

    let files = collect_scannable_files(target_path);
    let mut findings = Vec::new();
    let mut counter = 1usize;

    for file_path in &files {
        let rel = display_relative(target_path, file_path);
        let content = match fs::read_to_string(file_path) {
            Ok(c) => c,
            Err(_) => continue,
        };

        if options.run_secrets {
            findings.extend(secrets::scan_file(&rel, &content, &mut counter));
        }
        if options.run_sast {
            let result = code_sast::run_code_sast_scan(workspace_id, target_path);
            if let Ok(scan_result) = result {
                findings.extend(scan_result.findings);
            }
        }
        if options.run_infra {
            findings.extend(infra_iac::scan_file(&rel, &content, &mut counter));
        }
        if options.run_deps {
            findings.extend(dependencies::scan_file(
                file_path,
                &rel,
                &content,
                &mut counter,
            ));
        }
    }

    // Exécution des outils externes détectés
    let external_tools = detect_external_tools();
    for tool in &external_tools {
        if tool.installed {
            match tool.name.as_str() {
                "semgrep" => {
                    if let Ok(output) = external_tools::run_json_command(
                        "semgrep",
                        &["--json", "--quiet", target_path.to_str().unwrap_or(".")],
                        180,
                    ) {
                        if !output.stdout.is_empty() {
                            findings.extend(external_tools::parse_semgrep_output(&output.stdout));
                        }
                    }
                }
                "trivy" => {
                    if let Ok(output) = external_tools::run_json_command(
                        "trivy",
                        &[
                            "--format",
                            "json",
                            "--output",
                            "trivy-output.json",
                            target_path.to_str().unwrap_or("."),
                        ],
                        180,
                    ) {
                        if !output.stdout.is_empty() {
                            findings.extend(external_tools::parse_trivy_output(&output.stdout));
                        }
                    }
                }
                "gitleaks" => {
                    if let Ok(output) = external_tools::run_json_command(
                        "gitleaks",
                        &["--json", "--path", target_path.to_str().unwrap_or(".")],
                        180,
                    ) {
                        if !output.stdout.is_empty() {
                            findings.extend(external_tools::parse_gitleaks_output(&output.stdout));
                        }
                    }
                }
                "bandit" => {
                    if let Ok(output) = external_tools::run_json_command(
                        "bandit",
                        &[
                            "--format",
                            "json",
                            "--output",
                            "bandit-output.json",
                            "-r",
                            target_path.to_str().unwrap_or("."),
                        ],
                        180,
                    ) {
                        if !output.stdout.is_empty() {
                            findings.extend(external_tools::parse_bandit_output(&output.stdout));
                        }
                    }
                }
                "osv-scanner" => {
                    if let Ok(output) = external_tools::run_json_command(
                        "osv-scanner",
                        &["--json", "--lockfile", target_path.to_str().unwrap_or(".")],
                        180,
                    ) {
                        if !output.stdout.is_empty() {
                            findings
                                .extend(external_tools::parse_osv_scanner_output(&output.stdout));
                        }
                    }
                }
                _ => {}
            }
        }
    }

    // Audit CVE des dépendances (cargo audit / npm audit si disponibles)
    // En mode stealth, on skip ces appels car ils contactent les registres externes (crates.io, npmjs.org)
    if options.run_cve && !options.stealth_mode {
        if target_path.join("Cargo.lock").exists() {
            if let Ok(cve_findings) = cve_scanner::run_cargo_audit(target_path) {
                findings.extend(cve_findings);
            }
        }
        if target_path.join("package-lock.json").exists() {
            if let Ok(npm_findings) = cve_scanner::run_npm_audit(target_path) {
                findings.extend(npm_findings);
            }
        }
    }

    // Audit préventif de l'historique Git et de l'entropie
    if options.run_git_history {
        if let Ok(git_findings) = git_history::analyze_git_history(target_path, &mut counter) {
            findings.extend(git_findings);
        }
    }

    // Scans hacking (optionnels, activés via ScanOptions::hacking_defaults())
    let mut hacking_findings_opt = None;
    let mut hack_findings = Vec::new();
    let mut hack_summary = HackingScanSummary {
        total_attacks: 0,
        critical_attacks: 0,
        high_attacks: 0,
        medium_attacks: 0,
        low_attacks: 0,
    };

    if options.run_web_hacking {
        if let Ok(web_findings) = web_hacking::run_web_hacking_scan(target_path, options) {
            hack_findings.extend(web_findings);
        }
    }
    if options.run_phone_hacking {
        if let Ok(phone_findings) = phone_hacking::run_phone_hacking_scan(target_path, options) {
            hack_findings.extend(phone_findings);
        }
    }
    if options.run_app_hacking {
        if let Ok(app_findings) = app_hacking::run_app_hacking_scan(target_path, options) {
            hack_findings.extend(app_findings);
        }
    }
    if options.run_social_hacking {
        if let Ok(social_findings) = social_hacking::run_social_hacking_scan(target_path, options) {
            hack_findings.extend(social_findings);
        }
    }
    if options.run_pc_hacking {
        if let Ok(pc_findings) = pc_hacking::run_pc_hacking_scan(target_path, options) {
            hack_findings.extend(pc_findings);
        }
    }
    if options.run_wifi_hacking {
        if let Ok(wifi_findings) = wifi_hacking::run_wifi_hacking_scan(target_path, options) {
            hack_findings.extend(wifi_findings);
        }
    }
    if options.run_game_hacking {
        if let Ok(game_findings) = game_hacking::run_game_hacking_scan(target_path, options) {
            hack_findings.extend(game_findings);
        }
    }

    if !hack_findings.is_empty() {
        for f in &hack_findings {
            match f.severity {
                Severity::Critical => hack_summary.critical_attacks += 1,
                Severity::High => hack_summary.high_attacks += 1,
                Severity::Medium => hack_summary.medium_attacks += 1,
                Severity::Low => hack_summary.low_attacks += 1,
                Severity::Info => {}
            }
        }
        hack_summary.total_attacks = hack_findings.len();
        hacking_findings_opt = Some(HackingScanResult {
            target: target_path.to_string_lossy().to_string(),
            findings: hack_findings.clone(),
            summary: hack_summary,
        });
        findings.extend(hack_findings);
    }

    findings.sort_by(|a, b| a.severity.cmp(&b.severity).then(a.file.cmp(&b.file)));

    let summary = compute_summary(&findings);
    Ok(ScanResult {
        scan_id: uuid::Uuid::new_v4().to_string(),
        scan_type: "Audit Code, Secrets, Infra & Dépendances (Lecture Seule)".to_string(),
        target: target_path.to_string_lossy().to_string(),
        workspace_id: workspace_id.to_string(),
        started_at: Utc::now().format("%Y-%m-%d %H:%M:%S UTC").to_string(),
        files_scanned: files.len(),
        summary,
        external_tools,
        findings,
        hacking_findings: hacking_findings_opt,
    })
}

pub fn compute_summary(findings: &[Finding]) -> ScanSummary {
    let mut critical = 0;
    let mut high = 0;
    let mut medium = 0;
    let mut low = 0;
    let mut info = 0;
    let mut penalty_sum = 0i32;

    for f in findings {
        match f.severity {
            Severity::Critical => critical += 1,
            Severity::High => high += 1,
            Severity::Medium => medium += 1,
            Severity::Low => low += 1,
            Severity::Info => info += 1,
        }
        penalty_sum += f.severity.penalty();
    }

    let score = (100 - penalty_sum.min(95)).max(5) as u8;
    ScanSummary {
        security_score: if findings.is_empty() { 100 } else { score },
        total: findings.len(),
        critical,
        high,
        medium,
        low,
        info,
    }
}

fn collect_scannable_files(root: &Path) -> Vec<PathBuf> {
    if root.is_file() {
        return vec![root.to_path_buf()];
    }

    let mut files = Vec::new();
    for entry in WalkDir::new(root)
        .into_iter()
        .filter_entry(|e| !is_ignored_dir(e))
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
    {
        let p = entry.path();
        let size = fs::metadata(p).map(|m| m.len()).unwrap_or(u64::MAX);
        if size <= MAX_FILE_BYTES && !is_likely_binary_ext(p) {
            files.push(p.to_path_buf());
        }
    }
    files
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

fn is_likely_binary_ext(path: &Path) -> bool {
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_ascii_lowercase())
        .unwrap_or_default();
    matches!(
        ext.as_str(),
        "exe"
            | "dll"
            | "pdb"
            | "bin"
            | "png"
            | "jpg"
            | "jpeg"
            | "gif"
            | "webp"
            | "ico"
            | "pdf"
            | "zip"
            | "gz"
            | "tar"
            | "7z"
            | "woff"
            | "woff2"
            | "ttf"
            | "gguf"
            | "safetensors"
            | "mp4"
            | "mp3"
    )
}

fn display_relative(base: &Path, full: &Path) -> String {
    if base.is_file() {
        return full
            .file_name()
            .map(|n| n.to_string_lossy().to_string())
            .unwrap_or_else(|| full.to_string_lossy().to_string());
    }
    full.strip_prefix(base)
        .unwrap_or(full)
        .to_string_lossy()
        .replace('\\', "/")
}

pub fn trim_snippet(line: &str) -> String {
    let trimmed = line.trim();
    if trimmed.chars().count() > 160 {
        let mut s: String = trimmed.chars().take(157).collect();
        s.push_str("...");
        s
    } else {
        trimmed.to_string()
    }
}
