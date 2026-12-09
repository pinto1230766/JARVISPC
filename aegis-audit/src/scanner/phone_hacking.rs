//! Module de piratage de téléphone
//!
//! Ce module détecte les vulnérabilités et patterns d'attaques spécifiques aux téléphones mobiles.
//! Il couvre les failles d'authentification mobile, configurations de sécurité, vulnérabilités d'applications mobiles, etc.

use std::fs;
use std::path::Path;
use crate::scanner::{ScanOptions, Severity, Finding};

/// Détection des configurations de sécurité mobile faibles
fn detect_mobile_security_config(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;

    // Recherche de configurations de sécurité faibles
    let weak_configs = [
        r##"(?i)debuggable\s*=\s*"?true"?"##,
        r##"(?i)allowBackup\s*=\s*"?true"?"##,
        r##"(?i)exported\s*=\s*"?true"?"##,
        r##"(?i)debug\s*=\s*"?true"?"##,
        r##"(?i)test_only\s*=\s*"?true"?"##,
    ];

    for pattern in &weak_configs {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("MOB-{}", counter),
                category: "Mobile".to_string(),
                severity: Severity::High,
                title: "Configuration de sécurité mobile faible détectée".to_string(),
                description: format!("Configuration de sécurité faible détectée dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-M01:2021".to_string(),
                cwe: "CWE-312".to_string(),
                remediation: "Désactivez le mode debug, désactivez la sauvegarde automatique et vérifiez les exportations d'activités.".to_string(),
                tool: "PhoneHacking".to_string(),
            });
            counter += 1;
        }
    }

    findings
}

/// Détection des failles d'authentification mobile
fn detect_mobile_auth_vulnerabilities(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;

    // Recherche de failles d'authentification
    let auth_patterns = [
        r##"(?i)(password\s*=\s*["'][^"']*["'])"##,
        r##"(?i)(login\s*=\s*["'][^"']*["'])"##,
        r##"(?i)(secret\s*=\s*["'][^"']*["'])"##,
        r##"(?i)(key\s*=\s*["'][^"']*["'])"##,
        r##"(?i)(token\s*=\s*["'][^"']*["'])"##,
    ];

    for pattern in &auth_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            // Vérifier si le mot de passe est dans un fichier de configuration
            if file_path.contains("config") || file_path.contains("settings") {
                findings.push(Finding {
                    id: format!("AUTH-{}", counter),
                    category: "Mobile".to_string(),
                    severity: Severity::Medium,
                    title: "Mot de passe dans un fichier de configuration".to_string(),
                    description: format!("Mot de passe ou clé secrète détecté dans le fichier de configuration {}", file_path),
                    file: file_path.to_string(),
                    line: 0,
                    snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                    owasp: "OWASP-M05:2021".to_string(),
                    cwe: "CWE-798".to_string(),
                    remediation: "Déplacez les mots de passe dans des variables d'environnement ou des secrets manager.".to_string(),
                    tool: "PhoneHacking".to_string(),
                });
                counter += 1;
            }
        }
    }

    findings
}

/// Détection des vulnérabilités d'applications mobiles
fn detect_mobile_app_vulnerabilities(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;

    // Recherche de vulnérabilités d'applications mobiles
    let app_vulns = [
        r##"(?i)(javascript_interface\s*=\s*true)"##,
        r##"(?i)(addjavascriptinterface\s*\()"##,
        r##"(?i)(loadurl\s*\()"##,
        r##"(?i)(execjs\s*\()"##,
    ];

    for pattern in &app_vulns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("APP-{}", counter),
                category: "Mobile".to_string(),
                severity: Severity::High,
                title: "Vulnérabilité d'application mobile détectée".to_string(),
                description: format!("Potentielle vulnérabilité d'application mobile dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-M06:2021".to_string(),
                cwe: "CWE-94".to_string(),
                remediation: "Évitez les interfaces JavaScript et utilisez des méthodes de communication sécurisées.".to_string(),
                tool: "PhoneHacking".to_string(),
            });
            counter += 1;
        }
    }

    findings
}

/// Fonction principale de détection pour le piratage de téléphone
pub fn run_phone_hacking(_target_path: &Path, file_path: &str, content: &str) -> Vec<Finding> {
    let mut findings = Vec::new();

    // Détecter les configurations de sécurité faibles
    findings.extend(detect_mobile_security_config(content, file_path));

    // Détecter les failles d'authentification
    findings.extend(detect_mobile_auth_vulnerabilities(content, file_path));

    // Détecter les vulnérabilités d'applications
    findings.extend(detect_mobile_app_vulnerabilities(content, file_path));

    findings
}

/// Fonction principale d'exécution du module
pub fn run_phone_hacking_scan(target_path: &Path, options: &ScanOptions) -> Result<Vec<Finding>, Box<dyn std::error::Error>> {
    let mut findings = Vec::new();

    // Si l'option d'analyse mobile n'est pas activée, on ne fait rien
    if !options.run_phone_hacking {
        return Ok(findings);
    }

    // Collecter les fichiers scannables
    let files = collect_scannable_files(target_path);

    for file_path in files {
        if let Ok(content) = fs::read_to_string(&file_path) {
            let rel_path = file_path.to_string_lossy().to_string();
            findings.extend(run_phone_hacking(&file_path, &rel_path, &content));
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
    fn test_detect_mobile_security_debuggable() {
        let content = r##"<application android:debuggable="true">"##;
        let findings = detect_mobile_security_config(content, "AndroidManifest.xml");
        assert!(!findings.is_empty(), "Doit détecter debuggable=true");
        for f in &findings {
            assert_eq!(f.category, "Mobile");
            assert_eq!(f.severity, Severity::High);
        }
    }

    #[test]
    fn test_detect_mobile_security_allow_backup() {
        let content = r##"<application android:allowBackup="true">"##;
        let findings = detect_mobile_security_config(content, "AndroidManifest.xml");
        assert!(!findings.is_empty(), "Doit détecter allowBackup=true");
    }

    #[test]
    fn test_detect_mobile_security_exported() {
        let content = r##"<activity android:name=".MainActivity" android:exported="true">"##;
        let findings = detect_mobile_security_config(content, "AndroidManifest.xml");
        assert!(!findings.is_empty(), "Doit détecter exported=true");
    }

    #[test]
    fn test_detect_mobile_security_clean_manifest() {
        let content = r##"<application android:debuggable="false" android:allowBackup="false">"##;
        let findings = detect_mobile_security_config(content, "AndroidManifest.xml");
        assert!(findings.is_empty(), "Ne doit pas détecter de vulnérabilités sur un manifeste sécurisé");
    }

    #[test]
    fn test_detect_mobile_security_multiple_issues() {
        let content = r##"
        <application android:debuggable="true" android:allowBackup="true">
        <activity android:exported="true" android:test_only="true">
        "##;
        let findings = detect_mobile_security_config(content, "AndroidManifest.xml");
        assert!(findings.len() >= 2, "Doit détecter au moins 2 vulnérabilités, got {}", findings.len());
    }

    #[test]
    fn test_run_phone_hacking_finds_issues() {
        let content = r##"<application android:debuggable="true" android:allowBackup="true">"##;
        let findings = run_phone_hacking(Path::new("/tmp"), "AndroidManifest.xml", content);
        assert!(!findings.is_empty(), "run_phone_hacking doit détecter des vulnérabilités");
    }

    #[test]
    fn test_run_phone_hacking_clean() {
        let content = r##"<application android:debuggable="false">"##;
        let findings = run_phone_hacking(Path::new("/tmp"), "AndroidManifest.xml", content);
        assert!(findings.is_empty(), "run_phone_hacking ne doit pas détecter de vulnérabilité");
    }
}
