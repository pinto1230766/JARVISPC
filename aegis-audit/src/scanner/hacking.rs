//! Module d'analyse offensive complet pour le piratage et hacking
//!
//! Ce module détecte les vulnérabilités et patterns d'attaques dans différents domaines :
//! - Sites web et applications
//! - Jeux et serveurs
//! - Réseaux sociaux
//! - Email et téléphonie

use std::path::Path;
use crate::scanner::{ScanOptions, Severity, Finding, HackingScanResult, HackingScanSummary};
use crate::scanner::web_hacking;
use crate::scanner::phone_hacking;
use crate::scanner::app_hacking;
use crate::scanner::social_hacking;
use crate::scanner::pc_hacking;
use crate::scanner::wifi_hacking;
use crate::scanner::game_hacking;

/// Lance l'analyse offensive complète
pub fn run_hacking_scan(
    target_path: &Path,
    options: &ScanOptions,
) -> Result<HackingScanResult, Box<dyn std::error::Error>> {
    let mut findings = Vec::new();
    let mut summary = HackingScanSummary {
        total_attacks: 0,
        critical_attacks: 0,
        high_attacks: 0,
        medium_attacks: 0,
        low_attacks: 0,
    };

    // Analyse des sites web
    if options.run_web_hacking {
        if let Ok(web_findings) = web_hacking::run_web_hacking_scan(target_path, options) {
            findings.extend(web_findings);
            summary.total_attacks += web_findings.len();
        }
    }

    // Analyse téléphonique mobile
    if options.run_phone_hacking {
        if let Ok(phone_findings) = phone_hacking::run_phone_hacking_scan(target_path, options) {
            findings.extend(phone_findings);
            summary.total_attacks += phone_findings.len();
        }
    }

    // Analyse d'applications
    if options.run_app_hacking {
        if let Ok(app_findings) = app_hacking::run_app_hacking_scan(target_path, options) {
            findings.extend(app_findings);
            summary.total_attacks += app_findings.len();
        }
    }

    // Analyse de réseaux sociaux
    if options.run_social_hacking {
        if let Ok(social_findings) = social_hacking::run_social_hacking_scan(target_path, options) {
            findings.extend(social_findings);
            summary.total_attacks += social_findings.len();
        }
    }

    // Analyse PC
    if options.run_pc_hacking {
        if let Ok(pc_findings) = pc_hacking::run_pc_hacking_scan(target_path, options) {
            findings.extend(pc_findings);
            summary.total_attacks += pc_findings.len();
        }
    }

    // Analyse WiFi
    if options.run_wifi_hacking {
        if let Ok(wifi_findings) = wifi_hacking::run_wifi_hacking_scan(target_path, options) {
            findings.extend(wifi_findings);
            summary.total_attacks += wifi_findings.len();
        }
    }

    // Analyse de jeux
    if options.run_game_hacking {
        if let Ok(game_findings) = game_hacking::run_game_hacking_scan(target_path, options) {
            findings.extend(game_findings);
            summary.total_attacks += game_findings.len();
        }
    }

    // Mettre à jour le résumé avec les comptes par gravité
    for finding in &findings {
        match finding.severity {
            Severity::Critical => summary.critical_attacks += 1,
            Severity::High => summary.high_attacks += 1,
            Severity::Medium => summary.medium_attacks += 1,
            Severity::Low => summary.low_attacks += 1,
            Severity::Info => {}
        }
    }

    Ok(HackingScanResult {
        target: target_path.to_string_lossy().to_string(),
        findings,
        summary,
    })
}

/// Ajout des options d'analyse offensive dans ScanOptions
impl ScanOptions {
    pub fn hacking_defaults() -> Self {
        Self {
            run_web_hacking: true,
            run_phone_hacking: true,
            run_app_hacking: true,
            run_social_hacking: true,
            run_pc_hacking: true,
            run_wifi_hacking: true,
            run_game_hacking: true,
            ..Default::default()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    
    #[test]
    fn test_hacking_scan_options_default() {
        // Le Default::default() met les flags hacking à false par sécurité.
        // ScanOptions::hacking_defaults() les active tous.
        let defaults = ScanOptions::default();
        assert!(!defaults.run_web_hacking);
        assert!(!defaults.run_phone_hacking);
        assert!(!defaults.run_app_hacking);
        assert!(!defaults.run_social_hacking);
        assert!(!defaults.run_pc_hacking);
        assert!(!defaults.run_wifi_hacking);
        assert!(!defaults.run_game_hacking);

        let hacking = ScanOptions::hacking_defaults();
        assert!(hacking.run_web_hacking);
        assert!(hacking.run_phone_hacking);
        assert!(hacking.run_app_hacking);
        assert!(hacking.run_social_hacking);
        assert!(hacking.run_pc_hacking);
        assert!(hacking.run_wifi_hacking);
        assert!(hacking.run_game_hacking);
    }
}
