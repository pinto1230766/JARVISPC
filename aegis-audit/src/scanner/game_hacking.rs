//! Module de piratage de jeux
//!
//! Ce module détecte les vulnérabilités et patterns d'attaques spécifiques aux jeux.
//! Il couvre les failles de sécurité dans les jeux, vulnérabilités de protocoles de jeu, etc.

use std::path::Path;
use crate::scanner::{ScanOptions, Severity, Finding};

/// Fonction principale d'exécution du module
pub fn run_game_hacking_scan(target_path: &Path, _options: &ScanOptions) -> Result<Vec<Finding>, Box<dyn std::error::Error>> {
    let mut findings = Vec::new();

    // Scanner les fichiers du projet
    if let Ok(entries) = std::fs::read_dir(target_path) {
        for entry in entries {
            if let Ok(entry) = entry {
                let path = entry.path();
                if path.is_file() {
                    if let Ok(content) = std::fs::read_to_string(&path) {
                        let file_path = path.to_string_lossy().to_string();
                        findings.extend(scan_game_content(&file_path, &content, target_path.to_str().unwrap_or("")));
                    }
                }
            }
        }
    }

    Ok(findings)
}

/// Scan le contenu d'un fichier pour les vulnérabilités de jeux
fn scan_game_content(file_path: &str, content: &str, _project_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1;

    // Recherche de vulnérabilités dans les fichiers de jeu
    let game_patterns = [
        r"(?i)debug\s*=\s*true",
        r"(?i)cheat\s*=\s*true",
        r"(?i)god\s*mode",
        r"(?i)infinite\s*ammo",
    ];
    for line in content.lines() {
        for pattern in &game_patterns {
            if regex::Regex::new(pattern).ok().as_ref().map(|r| r.is_match(line)).unwrap_or(false) {
                findings.push(Finding {
                    id: format!("GAME-HACK-{:04}", counter),
                    title: "Vulnérabilité de jeu détectée".to_string(),
                    file: file_path.to_string(),
                    line: content.lines().position(|l| l == line).unwrap_or(0) + 1,
                    snippet: line.trim().to_string(),
                    severity: Severity::High,
                    description: "Une vulnérabilité potentielle dans un jeu a été détectée.".to_string(),
                    category: "Game Security".to_string(),
                    cwe: "CWE-749".to_string(),
                    owasp: "N/A".to_string(),
                    remediation: "Retirer les modes debug/cheat en production.".to_string(),
                    tool: "Aegis-Hacking".to_string(),
                });
                counter += 1;
                break;
            }
        }
    }

    // Vérification des fichiers de configuration de jeux
    let game_files = vec!["game_config.ini", "settings.json", "config.xml"];
    for file in game_files {
        if file_path.contains(file) {
            findings.push(Finding {
                id: format!("GAME-HACK-{:04}", counter),
                title: "Fichier de configuration jeu".to_string(),
                file: file_path.to_string(),
                line: 0,
                snippet: file.to_string(),
                severity: Severity::Medium,
                description: format!("Un fichier de configuration de jeu {} a été trouvé dans le projet.", file),
                category: "Game Security".to_string(),
                cwe: "CWE-200".to_string(),
                owasp: "N/A".to_string(),
                remediation: "Sécuriser les fichiers de configuration.".to_string(),
                tool: "Aegis-Hacking".to_string(),
            });
            counter += 1;
        }
    }

    findings
}
