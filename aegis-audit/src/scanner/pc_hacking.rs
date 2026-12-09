//! Module de piratage de PC
//!
//! Ce module détecte les vulnérabilités et patterns d'attaques spécifiques aux PC.
//! Il couvre les failles de sécurité système, configurations de sécurité, vulnérabilités de gestion des comptes, etc.

use std::path::Path;
use crate::scanner::{ScanOptions, Severity, Finding};

/// Fonction principale d'exécution du module
pub fn run_pc_hacking_scan(target_path: &Path, _options: &ScanOptions) -> Result<Vec<Finding>, Box<dyn std::error::Error>> {
    let mut findings = Vec::new();

    // Scanner les fichiers du projet
    if let Ok(entries) = std::fs::read_dir(target_path) {
        for entry in entries {
            if let Ok(entry) = entry {
                let path = entry.path();
                if path.is_file() {
                    if let Ok(content) = std::fs::read_to_string(&path) {
                        let file_path = path.to_string_lossy().to_string();
                        findings.extend(scan_pc_content(&file_path, &content, target_path.to_str().unwrap_or("")));
                    }
                }
            }
        }
    }

    Ok(findings)
}

/// Scan le contenu d'un fichier pour les vulnérabilités PC
fn scan_pc_content(file_path: &str, content: &str, _project_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1;

    // Vérification des comptes d'administrateur dans les fichiers
    for line in content.lines() {
        if line.contains("admin") || line.contains("administrator") {
            findings.push(Finding {
                id: format!("PC-HACK-{:04}", counter),
                title: "Référence à un compte administrateur".to_string(),
                file: file_path.to_string(),
                line: content.lines().position(|l| l == line).unwrap_or(0) + 1,
                snippet: line.trim().to_string(),
                severity: Severity::High,
                description: "Un compte administrateur est mentionné dans le fichier, ce qui peut faciliter l'accès non autorisé.".to_string(),
                category: "PC Security".to_string(),
                cwe: "CWE-269".to_string(),
                owasp: "A01:2021 – Broken Access Control".to_string(),
                remediation: "Restreindre les comptes administrateurs.".to_string(),
                tool: "Aegis-Hacking".to_string(),
            });
            counter += 1;
        }
    }

    // Vérification des fichiers de configuration sensibles
    let sensitive_files = vec!["config.json", "secrets.json", "settings.xml"];
    for file in sensitive_files {
        if file_path.contains(file) {
            findings.push(Finding {
                id: format!("PC-HACK-{:04}", counter),
                title: "Fichier de configuration sensible".to_string(),
                file: file_path.to_string(),
                line: 0,
                snippet: file.to_string(),
                severity: Severity::Medium,
                description: format!("Un fichier de configuration sensible {} a été trouvé dans le projet.", file),
                category: "PC Security".to_string(),
                cwe: "CWE-538".to_string(),
                owasp: "A01:2021 – Broken Access Control".to_string(),
                remediation: "Sécuriser les fichiers de configuration.".to_string(),
                tool: "Aegis-Hacking".to_string(),
            });
            counter += 1;
        }
    }

    findings
}
