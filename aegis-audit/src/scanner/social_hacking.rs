//! Module de piratage de réseaux sociaux
//!
//! Ce module détecte les vulnérabilités et patterns d'attaques spécifiques aux réseaux sociaux.
//! Il couvre les failles de sécurité des comptes, configurations de partage, vulnérabilités de gestion des identités sociales, etc.

use std::fs;
use std::path::Path;
use crate::scanner::{ScanOptions, Severity, Finding};

/// Détection des vulnérabilités de comptes sociaux
fn detect_social_account_vulnerabilities(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de vulnérabilités de comptes sociaux
    let account_patterns = [
        r#"(?i)(password.*?["'][^"']*["'])"#,
        r#"(?i)(token.*?["'][^"']*["'])"#,
        r#"(?i)(api_key.*?["'][^"']*["'])"#,
        r#"(?i)(secret.*?["'][^"']*["'])"#,
        r#"(?i)(social.*?login.*?["'][^"']*["'])"#,
    ];
    
    for pattern in &account_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            // Vérifier si c'est dans un fichier de configuration
            if file_path.contains("config") || file_path.contains("settings") || file_path.contains("social") {
                findings.push(Finding {
                    id: format!("SOC-{}", counter),
                    category: "Social".to_string(),
                    severity: Severity::Critical,
                    title: "Identifiants sociaux dans un fichier de configuration".to_string(),
                    description: format!("Identifiants sociaux détectés dans le fichier de configuration {}", file_path),
                    file: file_path.to_string(),
                    line: 0,
                    snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                    owasp: "OWASP-A05:2021".to_string(),
                    cwe: "CWE-798".to_string(),
                    remediation: "Déplacez les identifiants sociaux dans des variables d'environnement ou des secrets manager.".to_string(),
                    tool: "SocialHacking".to_string(),
                });
                counter += 1;
            }
        }
    }
    
    findings
}

/// Détection des failles de sécurité des réseaux sociaux
fn detect_social_security_issues(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de failles de sécurité sociales
    let security_patterns = [
        r#"(?i)(social.*?share.*?public)"#,
        r#"(?i)(social.*?post.*?without.*?auth)"#,
        r#"(?i)(social.*?api.*?open)"#,
        r#"(?i)(social.*?account.*?auto.*?login)"#,
        r#"(?i)(social.*?oauth.*?insecure)"#,
    ];
    
    for pattern in &security_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("SEC-{}", counter),
                category: "Social".to_string(),
                severity: Severity::High,
                title: "Faille de sécurité réseau social détectée".to_string(),
                description: format!("Potentielle faille de sécurité réseau social dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-A07:2021".to_string(),
                cwe: "CWE-613".to_string(),
                remediation: "Configurez correctement les paramètres de partage publics. Mettez en place une authentification adéquate pour les API sociales.".to_string(),
                tool: "SocialHacking".to_string(),
            });
            counter += 1;
        }
    }
    
    findings
}

/// Détection des configurations de partage sociales
fn detect_social_sharing_config(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de configurations de partage
    let sharing_patterns = [
        r#"(?i)(social.*?share.*?default.*?public)"#,
        r#"(?i)(social.*?post.*?auto.*?share)"#,
        r#"(?i)(social.*?privacy.*?default.*?public)"#,
        r#"(?i)(social.*?auto.*?post.*?enabled)"#,
        r#"(?i)(social.*?share.*?without.*?approval)"#,
    ];
    
    for pattern in &sharing_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("SHR-{}", counter),
                category: "Social".to_string(),
                severity: Severity::Medium,
                title: "Configuration de partage sociale faible détectée".to_string(),
                description: format!("Configuration de partage sociale faible détectée dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-A05:2021".to_string(),
                cwe: "CWE-16".to_string(),
                remediation: "Réglez les paramètres de partage par défaut pour éviter les publications publiques automatiques.".to_string(),
                tool: "SocialHacking".to_string(),
            });
            counter += 1;
        }
    }
    
    findings
}

/// Fonction principale de détection pour le piratage social
pub fn run_social_hacking(_target_path: &Path, file_path: &str, content: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    
    // Détecter les vulnérabilités de comptes sociaux
    findings.extend(detect_social_account_vulnerabilities(content, file_path));
    
    // Détecter les failles de sécurité
    findings.extend(detect_social_security_issues(content, file_path));
    
    // Détecter les configurations de partage
    findings.extend(detect_social_sharing_config(content, file_path));
    
    findings
}

/// Fonction principale d'exécution du module
pub fn run_social_hacking_scan(target_path: &Path, options: &ScanOptions) -> Result<Vec<Finding>, Box<dyn std::error::Error>>
{
    let mut findings = Vec::new();
    
    // Si l'option d'analyse sociale n'est pas activée, on ne fait rien
    if !options.run_social_hacking {
        return Ok(findings);
    }
    
    // Collecter les fichiers scannables
    let files = collect_scannable_files(target_path);
    
    for file_path in files {
        if let Ok(content) = fs::read_to_string(&file_path) {
            let rel_path = file_path.to_string_lossy().to_string();
            findings.extend(run_social_hacking(&file_path, &rel_path, &content));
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
    fn test_detect_social_account_password_hardcoded() {
        let content = r#"password = "supersecret123""#;
        let findings = detect_social_account_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter mot de passe codé en dur");
        for f in &findings {
            assert_eq!(f.severity, Severity::Critical);
            assert_eq!(f.tool, "SocialHacking");
        }
    }

    #[test]
    fn test_detect_social_account_token_hardcoded() {
        let content = r#"token = "ghp_xxxxxxxxxxxxxxxxxxxx""#;
        let findings = detect_social_account_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter token codé en dur");
    }

    #[test]
    fn test_detect_social_account_api_key() {
        let content = r#"api_key = "AKIAIOSFODNN7EXAMPLE""#;
        let findings = detect_social_account_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter API key codée en dur");
    }

    #[test]
    fn test_detect_social_account_secret() {
        let content = r#"secret = "my_secret_value_12345""#;
        let findings = detect_social_account_vulnerabilities(content, "config.yml");
        assert!(!findings.is_empty(), "Doit détecter secret codé en dur");
    }

    #[test]
    fn test_detect_social_account_clean() {
        let content = r#"username = "john_doe"#;
        let findings = detect_social_account_vulnerabilities(content, "config.yml");
        // Pas de mot de passe, token, api_key ou secret dans cette chaîne
        assert!(findings.is_empty(), "Ne doit pas détecter de vulnérabilité sur du contenu propre");
    }

    #[test]
    fn test_detect_social_account_multiple_secrets() {
        let content = r#"
        password = "admin123"
        token = "ghp_abc123xyz"
        api_key = "sk-xxxxxxxxxxxxxxxx"
        secret = "topsecret"
        "#;
        let findings = detect_social_account_vulnerabilities(content, "config.yml");
        assert!(findings.len() >= 3, "Doit détecter au moins 3 secrets, got {}", findings.len());
    }

    #[test]
    fn test_run_social_hacking_finds_issues() {
        let content = r#"password = "supersecret123""#;
        let findings = run_social_hacking(Path::new("/tmp"), "config.yml", content);
        assert!(!findings.is_empty(), "run_social_hacking doit détecter des vulnérabilités");
    }

    #[test]
    fn test_run_social_hacking_clean() {
        let content = r#"username = "john_doe""#;
        let findings = run_social_hacking(Path::new("/tmp"), "config.yml", content);
        assert!(findings.is_empty(), "run_social_hacking ne doit pas détecter de vulnérabilité");
    }
}