//! Module de piratage d'applications
//!
//! Ce module détecte les vulnérabilités et patterns d'attaques spécifiques aux applications.
//! Il couvre les failles de gestion des sessions, dépendances vulnérables, configurations d'applications, etc.

use std::fs;
use std::path::Path;
use crate::scanner::{ScanOptions, Severity, Finding};

/// Détection des vulnérabilités de gestion des sessions
fn detect_session_vulnerabilities(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de vulnérabilités de gestion des sessions
    let session_patterns = [
        r#"(?i)(httponly\s*=\s*false)"#,
        r#"(?i)(secure\s*=\s*false)"#,
        r#"(?i)(samesite\s*=\s*none)"#,
        r#"(?i)(timeout\s*=\s*0)"#,
        r#"(?i)(token.*?expired)"#,
    ];
    
    for pattern in &session_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("SESS-{}", counter),
                category: "Application".to_string(),
                severity: Severity::High,
                title: "Vulnérabilité de gestion des sessions détectée".to_string(),
                description: format!("Potentielle vulnérabilité de gestion des sessions dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-A07:2021".to_string(),
                cwe: "CWE-613".to_string(),
                remediation: "Configurez correctement les cookies de session avec HttpOnly, Secure, SameSite. Mettez en place un timeout de session approprié.".to_string(),
                tool: "AppHacking".to_string(),
            });
            counter += 1;
        }
    }
    
    findings
}

/// Détection des dépendances vulnérables
fn detect_vulnerable_dependencies(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de dépendances vulnérables (exemples)
    let dep_patterns = [
        r#"(?i)(npm.*?vulnerable)"#,
        r#"(?i)(yarn.*?vulnerable)"#,
        r#"(?i)(pip.*?vulnerable)"#,
        r#"(?i)(cargo.*?vulnerable)"#,
        r#"(?i)(nuget.*?vulnerable)"#,
    ];
    
    for pattern in &dep_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("DEP-{}", counter),
                category: "Application".to_string(),
                severity: Severity::Medium,
                title: "Dépendance vulnérable détectée".to_string(),
                description: format!("Dépendance vulnérable détectée dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-A06:2021".to_string(),
                cwe: "CWE-1037".to_string(),
                remediation: "Mettez à jour les dépendances vulnérables. Utilisez des outils de vérification de dépendances comme npm audit, cargo audit, etc.".to_string(),
                tool: "AppHacking".to_string(),
            });
            counter += 1;
        }
    }
    
    findings
}

/// Détection des failles de configuration d'application
fn detect_app_config_vulnerabilities(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de configurations d'applications faibles
    let config_patterns = [
        r#"(?i)(debug.*?true)"#,
        r#"(?i)(log_level.*?debug)"#,
        r#"(?i)(show_errors.*?true)"#,
        r#"(?i)(display_errors.*?true)"#,
        r#"(?i)(api_key.*?["'][^"']*["'])"#,
        r#"(?i)(secret.*?["'][^"']*["'])"#,
    ];
    
    for pattern in &config_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("CFG-{}", counter),
                category: "Application".to_string(),
                severity: Severity::Medium,
                title: "Configuration d'application faible détectée".to_string(),
                description: format!("Configuration faible d'application détectée dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-A05:2021".to_string(),
                cwe: "CWE-16".to_string(),
                remediation: "Désactivez le mode debug, configurez le niveau de log approprié, et sécurisez les clés secrètes.".to_string(),
                tool: "AppHacking".to_string(),
            });
            counter += 1;
        }
    }
    
    findings
}

/// Fonction principale de détection pour le piratage d'applications
pub fn run_app_hacking(_target_path: &Path, file_path: &str, content: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    
    // Détecter les vulnérabilités de gestion des sessions
    findings.extend(detect_session_vulnerabilities(content, file_path));
    
    // Détecter les dépendances vulnérables
    findings.extend(detect_vulnerable_dependencies(content, file_path));
    
    // Détecter les failles de configuration
    findings.extend(detect_app_config_vulnerabilities(content, file_path));
    
    findings
}

/// Fonction principale d'exécution du module
pub fn run_app_hacking_scan(target_path: &Path, options: &ScanOptions) -> Result<Vec<Finding>, Box<dyn std::error::Error>>
{
    let mut findings = Vec::new();
    
    // Si l'option d'analyse d'application n'est pas activée, on ne fait rien
    if !options.run_app_hacking {
        return Ok(findings);
    }
    
    // Collecter les fichiers scannables
    let files = collect_scannable_files(target_path);
    
    for file_path in files {
        if let Ok(content) = fs::read_to_string(&file_path) {
            let rel_path = file_path.to_string_lossy().to_string();
            findings.extend(run_app_hacking(&file_path, &rel_path, &content));
        }
    }
    
    Ok(findings)
}

/// Fonction de collecte des fichiers scannables
fn collect_scannable_files(root: &Path) -> Vec<std::path::PathBuf> {
    if root.is_file() {
        return vec![root.to_path_buf()];
    }

    let mut files = Vec::new();
    for entry in walkdir::WalkDir::new(root)
        .into_iter()
        .filter_entry(|e| !is_ignored_dir(e))
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
    {
        let p = entry.path();
        let size = fs::metadata(p).map(|m| m.len()).unwrap_or(u64::MAX);
        if size <= 2 * 1024 * 1024 && !is_likely_binary_ext(p) {
            files.push(p.to_path_buf());
        }
    }
    files
}

fn is_ignored_dir(entry: &walkdir::DirEntry) -> bool {
    if !entry.file_type().is_dir() {
        return false;
    }
    entry
        .file_name()
        .to_str()
        .map(|name| {
            ["node_modules", "target", "dist", "build", ".venv", "venv", "__pycache__", ".next", ".turbo", "vendor"]
                .iter()
                .any(|ignored| ignored == &name)
        })
        .unwrap_or(false)
}

fn is_likely_binary_ext(path: &std::path::Path) -> bool {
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

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::Path;

    #[test]
    fn test_detect_session_vulnerabilities_httponly_false() {
        let content = r#"session.cookie.httponly = false"#;
        let findings = detect_session_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter httponly=false");
        for f in &findings {
            assert_eq!(f.severity, Severity::High);
            assert_eq!(f.tool, "AppHacking");
        }
    }

    #[test]
    fn test_detect_session_vulnerabilities_secure_false() {
        let content = r#"session.cookie.secure = false"#;
        let findings = detect_session_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter secure=false");
    }

    #[test]
    fn test_detect_session_vulnerabilities_samesite_none() {
        let content = r#"session.cookie.samesite = none"#;
        let findings = detect_session_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter samesite=none");
    }

    #[test]
    fn test_detect_session_vulnerabilities_timeout_zero() {
        let content = r#"session.timeout = 0"#;
        let findings = detect_session_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter timeout=0");
    }

    #[test]
    fn test_detect_session_vulnerabilities_clean() {
        let content = r#"session.cookie.httponly = true
session.cookie.secure = true
session.cookie.samesite = strict
session.timeout = 3600"#;
        let findings = detect_session_vulnerabilities(content, "config.yml");
        assert!(findings.is_empty(), "Ne doit pas détecter de vulnérabilité avec configuration sécurisée");
    }

    #[test]
    fn test_run_app_hacking_detects_issues() {
        let content = r#"session.cookie.httponly = false
session.cookie.secure = false"#;
        let findings = run_app_hacking(Path::new("/tmp"), "config.yml", content);
        assert!(!findings.is_empty(), "run_app_hacking doit détecter des vulnérabilités de session");
    }

    #[test]
    fn test_run_app_hacking_clean() {
        let content = r#"session.cookie.httponly = true"#;
        let findings = run_app_hacking(Path::new("/tmp"), "config.yml", content);
        assert!(findings.is_empty(), "run_app_hacking ne doit pas détecter de vulnérabilité");
    }

    #[test]
    fn test_detect_session_vulnerabilities_expired() {
        let content = r#"session.token.expired = true"#;
        let findings = detect_session_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter token expired");
    }
}