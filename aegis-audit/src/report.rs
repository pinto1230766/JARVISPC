use super::scanner::{Finding, ScanResult};
use anyhow::{Context, Result};
use std::fs;
use std::path::{Path, PathBuf};
use serde::{Deserialize, Serialize};

#[allow(dead_code)]
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ReportOptions {
    pub include_html: bool,
    pub include_pdf: bool,
    pub include_diff: bool,
    pub include_ai_analysis: bool,
}

pub fn save_scan_reports(
    workspace_dir: &Path,
    prefix: &str,
    result: &ScanResult,
    ai_analysis: Option<&str>,
) -> Result<(PathBuf, PathBuf)> {
    let md_path = workspace_dir.join(format!("{}.md", prefix));
    let json_path = workspace_dir.join(format!("{}.json", prefix));
    
    // Sauvegarder au format JSON
    let json_content = serde_json::to_string_pretty(result)
        .context("Échec de la sérialisation JSON du rapport")?;
    fs::write(&json_path, json_content)
        .context("Échec de l'écriture du rapport JSON")?;
    
    // Sauvegarder au format Markdown
    let md_content = generate_markdown_report(result, ai_analysis);
    fs::write(&md_path, md_content)
        .context("Échec de l'écriture du rapport Markdown")?;
    
    Ok((md_path, json_path))
}

fn generate_markdown_report(result: &ScanResult, ai_analysis: Option<&str>) -> String {
    let mut report = String::new();
    
    report.push_str("# AegisAudit — Rapport d'Audit Sécurité\n\n");
    report.push_str(&format!("**Type d'audit :** {}\n", result.scan_type));
    report.push_str(&format!("**Cible :** {}\n", result.target));
    report.push_str(&format!("**Date :** {}\n", result.started_at));
    report.push_str(&format!("**Score de sécurité :** {}/100\n", result.summary.security_score));
    report.push_str(&format!("**Fichiers scannés :** {}\n", result.files_scanned));
    report.push_str(&format!("**Total des constats :** {}\n", result.summary.total));
    
    report.push_str("\n## Résumé des constats\n\n");
    report.push_str(&format!("Critiques : {}\n", result.summary.critical));
    report.push_str(&format!("Élevées : {}\n", result.summary.high));
    report.push_str(&format!("Moyennes : {}\n", result.summary.medium));
    report.push_str(&format!("Faibles : {}\n", result.summary.low));
    report.push_str(&format!("Info : {}\n", result.summary.info));
    
    if let Some(ai_text) = ai_analysis {
        report.push_str("\n## Analyse IA\n\n");
        report.push_str(ai_text);
        report.push_str("\n");
    }
    
    if !result.findings.is_empty() {
        report.push_str("\n## Détail des constats\n\n");
        
        for finding in &result.findings {
            report.push_str(&format!("### {}\n", finding.title));
            report.push_str(&format!("**Catégorie :** {}\n", finding.category));
            report.push_str(&format!("**Sévérité :** {}\n", finding.severity.label_fr()));
            report.push_str(&format!("**CWE :** {}\n", finding.cwe));
            report.push_str(&format!("**OWASP :** {}\n", finding.owasp));
            report.push_str(&format!("**Fichier :** {}\n", finding.file));
            report.push_str(&format!("**Description :** {}\n", finding.description));
            report.push_str(&format!("**Remédiation :** {}\n", finding.remediation));
            report.push_str("\n");
        }
    }
    
    report
}

#[allow(dead_code)]
pub fn generate_diff_report(
    current_result: &ScanResult,
    previous_result: &ScanResult,
) -> Result<String> {
    let mut diff_report = String::new();
    
    diff_report.push_str("# Différence d'audit\n\n");
    diff_report.push_str(&format!("**Audit courant :** {}\n", current_result.started_at));
    diff_report.push_str(&format!("**Audit précédent :** {}\n", previous_result.started_at));
    
    let new_findings = find_new_findings(current_result, previous_result);
    let resolved_findings = find_resolved_findings(current_result, previous_result);
    
    if !new_findings.is_empty() {
        diff_report.push_str("\n## Nouveaux constats\n\n");
        for finding in &new_findings {
            diff_report.push_str(&format!("- {} ({})\n", finding.title, finding.severity.label_fr()));
        }
    }
    
    if !resolved_findings.is_empty() {
        diff_report.push_str("\n## Constats résolus\n\n");
        for finding in &resolved_findings {
            diff_report.push_str(&format!("- {} ({})\n", finding.title, finding.severity.label_fr()));
        }
    }
    
    Ok(diff_report)
}

#[allow(dead_code)]
pub fn find_new_findings<'a>(current: &'a ScanResult, previous: &'a ScanResult) -> Vec<&'a Finding> {
    let mut new_findings = Vec::new();
    
    // Trouver les constats qui sont dans le courant mais pas dans le précédent
    for current_finding in &current.findings {
        let found = previous.findings.iter().any(|prev_finding| {
            prev_finding.id == current_finding.id
        });
        
        if !found {
            new_findings.push(current_finding);
        }
    }
    
    new_findings
}

#[allow(dead_code)]
pub fn find_resolved_findings<'a>(current: &'a ScanResult, previous: &'a ScanResult) -> Vec<&'a Finding> {
    let mut resolved_findings = Vec::new();
    
    // Trouver les constats qui étaient dans le précédent mais pas dans le courant
    for previous_finding in &previous.findings {
        let found = current.findings.iter().any(|curr_finding| {
            curr_finding.id == previous_finding.id
        });
        
        if !found {
            resolved_findings.push(previous_finding);
        }
    }
    
    resolved_findings
}

#[allow(dead_code)]
pub fn generate_pdf_report(
    workspace_dir: &Path,
    prefix: &str,
    result: &ScanResult,
    ai_analysis: Option<&str>,
) -> Result<PathBuf> {
    // Pour l'instant, on génère un fichier HTML qui peut être converti en PDF
    let html_path = workspace_dir.join(format!("{}.html", prefix));
    
    let html_content = generate_html_report(result, ai_analysis);
    fs::write(&html_path, html_content)
        .context("Échec de l'écriture du rapport HTML")?;
    
    // Convertir en PDF si possible
    let pdf_path = workspace_dir.join(format!("{}.pdf", prefix));
    if let Ok(_) = convert_html_to_pdf(&html_path, &pdf_path) {
        Ok(pdf_path)
    } else {
        // Si la conversion échoue, on retourne le chemin HTML
        Ok(html_path)
    }
}

#[allow(dead_code)]
fn generate_html_report(result: &ScanResult, ai_analysis: Option<&str>) -> String {
    let mut report = String::new();
    
    report.push_str("<!DOCTYPE html>\n");
    report.push_str("<html>\n<head>\n");
    report.push_str("<title>Audit Sécurité</title>\n");
    report.push_str("<style>\n");
    report.push_str("body { font-family: Arial, sans-serif; margin: 20px; }\n");
    report.push_str("h1, h2, h3 { color: #333; }\n");
    report.push_str("table { border-collapse: collapse; width: 100%; }\n");
    report.push_str("th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }\n");
    report.push_str("th { background-color: #f2f2f2; }\n");
    report.push_str(".critical { background-color: #ffebee; }\n");
    report.push_str(".high { background-color: #fff3e0; }\n");
    report.push_str(".medium { background-color: #fff8e1; }\n");
    report.push_str(".low { background-color: #e8f5e9; }\n");
    report.push_str("</style>\n");
    report.push_str("</head>\n<body>\n");
    
    report.push_str("<h1>Audit Sécurité</h1>\n");
    report.push_str(&format!("<p><strong>Type d'audit :</strong> {}</p>\n", result.scan_type));
    report.push_str(&format!("<p><strong>Cible :</strong> {}</p>\n", result.target));
    report.push_str(&format!("<p><strong>Date :</strong> {}</p>\n", result.started_at));
    report.push_str(&format!("<p><strong>Score de sécurité :</strong> {}/100</p>\n", result.summary.security_score));
    report.push_str(&format!("<p><strong>Fichiers scannés :</strong> {}</p>\n", result.files_scanned));
    
    report.push_str("<h2>Résumé des constats</h2>\n");
    report.push_str("<table>\n");
    report.push_str("<tr><th>Critiques</th><th>Élevées</th><th>Moyennes</th><th>Faibles</th><th>Info</th></tr>\n");
    report.push_str(&format!("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>\n", 
        result.summary.critical, result.summary.high, result.summary.medium, result.summary.low, result.summary.info));
    report.push_str("</table>\n");
    
    if let Some(ai_text) = ai_analysis {
        report.push_str("<h2>Analyse IA</h2>\n");
        report.push_str("<p>");
        report.push_str(&ai_text.replace('\n', "<br>\n"));
        report.push_str("</p>\n");
    }
    
    if !result.findings.is_empty() {
        report.push_str("<h2>Détail des constats</h2>\n");
        report.push_str("<table>\n");
        report.push_str("<tr><th>Titre</th><th>Catégorie</th><th>Sévérité</th><th>CWE</th><th>Fichier</th></tr>\n");
        
        for finding in &result.findings {
            let severity_class = match finding.severity {
                super::scanner::Severity::Critical => "critical",
                super::scanner::Severity::High => "high",
                super::scanner::Severity::Medium => "medium",
                super::scanner::Severity::Low => "low",
                super::scanner::Severity::Info => "low",
            };
            
            report.push_str(&format!("<tr class=\"{}\">\n", severity_class));
            report.push_str(&format!("<td>{}</td>\n", finding.title));
            report.push_str(&format!("<td>{}</td>\n", finding.category));
            report.push_str(&format!("<td>{}</td>\n", finding.severity.label_fr()));
            report.push_str(&format!("<td>{}</td>\n", finding.cwe));
            report.push_str(&format!("<td>{}</td>\n", finding.file));
            report.push_str("</tr>\n");
        }
        report.push_str("</table>\n");
    }
    
    report.push_str("</body>\n</html>\n");
    
    report
}

#[allow(dead_code)]
fn convert_html_to_pdf(html_path: &Path, pdf_path: &Path) -> Result<()> {
    // Utiliser msedge pour convertir en PDF
    let output = std::process::Command::new("msedge")
        .args(&[
            "--headless",
            "--print-to-pdf",
            pdf_path.to_str().unwrap_or(""),
            "--no-margins",
            html_path.to_str().unwrap_or(""),
        ])
        .output()
        .context("Échec de la conversion HTML vers PDF")?;
    
    if output.status.success() {
        Ok(())
    } else {
        Err(anyhow::anyhow!("Conversion PDF échouée"))
    }
}

#[allow(dead_code)]
pub fn save_diff_reports(
    workspace_dir: &Path,
    current_result: &ScanResult,
    previous_result: &ScanResult,
) -> Result<()> {
    let diff_md_path = workspace_dir.join("diff.md");
    let diff_html_path = workspace_dir.join("diff.html");
    
    let diff_content = generate_diff_report(current_result, previous_result)?;
    fs::write(&diff_md_path, diff_content)
        .context("Échec de l'écriture du rapport de différence")?;
    
    let diff_html_content = generate_html_diff_report(current_result, previous_result);
    fs::write(&diff_html_path, diff_html_content)
        .context("Échec de l'écriture du rapport HTML de différence")?;
    
    Ok(())
}

#[allow(dead_code)]
fn generate_html_diff_report(current: &ScanResult, previous: &ScanResult) -> String {
    let mut report = String::new();
    
    report.push_str("<!DOCTYPE html>\n");
    report.push_str("<html>\n<head>\n");
    report.push_str("<title>Différence d'audit</title>\n");
    report.push_str("<style>\n");
    report.push_str("body { font-family: Arial, sans-serif; margin: 20px; }\n");
    report.push_str("h1, h2, h3 { color: #333; }\n");
    report.push_str("table { border-collapse: collapse; width: 100%; }\n");
    report.push_str("th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }\n");
    report.push_str("th { background-color: #f2f2f2; }\n");
    report.push_str(".new { background-color: #e8f5e9; }\n");
    report.push_str(".resolved { background-color: #ffebee; }\n");
    report.push_str("</style>\n");
    report.push_str("</head>\n<body>\n");
    
    report.push_str("<h1>Différence d'audit</h1>\n");
    report.push_str(&format!("<p><strong>Audit courant :</strong> {}</p>\n", current.started_at));
    report.push_str(&format!("<p><strong>Audit précédent :</strong> {}</p>\n", previous.started_at));
    
    let new_findings = find_new_findings(current, previous);
    let resolved_findings = find_resolved_findings(current, previous);
    
    if !new_findings.is_empty() {
        report.push_str("<h2>Nouveaux constats</h2>\n");
        report.push_str("<table>\n");
        report.push_str("<tr><th>Titre</th><th>Catégorie</th><th>Sévérité</th><th>CWE</th></tr>\n");
        
        for finding in &new_findings {
            report.push_str("<tr class=\"new\">\n");
            report.push_str(&format!("<td>{}</td>\n", finding.title));
            report.push_str(&format!("<td>{}</td>\n", finding.category));
            report.push_str(&format!("<td>{}</td>\n", finding.severity.label_fr()));
            report.push_str(&format!("<td>{}</td>\n", finding.cwe));
            report.push_str("</tr>\n");
        }
        report.push_str("</table>\n");
    }
    
    if !resolved_findings.is_empty() {
        report.push_str("<h2>Constats résolus</h2>\n");
        report.push_str("<table>\n");
        report.push_str("<tr><th>Titre</th><th>Catégorie</th><th>Sévérité</th><th>CWE</th></tr>\n");
        
        for finding in &resolved_findings {
            report.push_str("<tr class=\"resolved\">\n");
            report.push_str(&format!("<td>{}</td>\n", finding.title));
            report.push_str(&format!("<td>{}</td>\n", finding.category));
            report.push_str(&format!("<td>{}</td>\n", finding.severity.label_fr()));
            report.push_str(&format!("<td>{}</td>\n", finding.cwe));
            report.push_str("</tr>\n");
        }
        report.push_str("</table>\n");
    }
    
    report.push_str("</body>\n</html>\n");
    
    report
}

// ── SARIF 2.1.0 ──────────────────────────────────────────────────────────────

#[allow(dead_code)]
pub fn generate_sarif_report(result: &ScanResult) -> Result<String> {
    let sarif = build_sarif_object(result);
    let json = serde_json::to_string_pretty(&sarif)
        .context("Échec de la sérialisation SARIF")?;
    Ok(json)
}

#[allow(dead_code)]
fn build_sarif_object(result: &ScanResult) -> serde_json::Value {
    let mut rules: Vec<serde_json::Value> = Vec::new();
    let mut rule_map: std::collections::HashMap<String, usize> = std::collections::HashMap::new();

    for finding in &result.findings {
        if !rule_map.contains_key(&finding.id) {
            let idx = rules.len();
            rules.push(serde_json::json!({
                "id": finding.id,
                "name": finding.id,
                "shortDescription": { "text": &finding.title },
                "fullDescription": { "text": finding.description.clone() },
                "help": {
                    "text": finding.remediation.clone(),
                    "markdown": format!("## Remédiation\n\n{}\n\n**CWE** : {}  \n**OWASP** : {}", finding.remediation, finding.cwe, finding.owasp)
                },
                "defaultConfiguration": {
                    "level": severity_to_sarif_level(&finding.severity)
                },
                "properties": {
                    "tags": [ finding.category.clone(), finding.cwe.clone(), finding.owasp.clone() ]
                }
            }));
            rule_map.insert(finding.id.clone(), idx);
        }
    }

    let mut results: Vec<serde_json::Value> = Vec::new();
    for finding in &result.findings {
        let rule_idx = *rule_map.get(&finding.id).unwrap();
        results.push(serde_json::json!({
            "ruleId": finding.id,
            "ruleIndex": rule_idx,
            "level": severity_to_sarif_level(&finding.severity),
            "message": { "text": finding.title.clone() },
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": { "uri": finding.file.clone() },
                    "region": {
                        "startLine": finding.line as i64,
                        "startColumn": 1
                    }
                }
            }],
            "annotations": [{
                "message": format!("{} — {}", finding.cwe, finding.owasp)
            }]
        }));
    }

    serde_json::json!({
        "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/sarif-schema-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {
                "driver": {
                    "name": "AegisAudit",
                    "version": "0.1.0",
                    "informationUri": "https://github.com/FP123/aegis-audit",
                    "rules": rules
                }
            },
            "results": results,
            "properties": {
                "scan_type": result.scan_type.clone(),
                "target": result.target.clone(),
                "started_at": result.started_at.clone(),
                "files_scanned": result.files_scanned,
                "security_score": result.summary.security_score,
                "total_findings": result.summary.total
            }
        }]
    })
}

#[allow(dead_code)]
fn severity_to_sarif_level(sev: &super::scanner::Severity) -> &'static str {
    match sev {
        super::scanner::Severity::Critical => "error",
        super::scanner::Severity::High => "error",
        super::scanner::Severity::Medium => "warning",
        super::scanner::Severity::Low => "note",
        super::scanner::Severity::Info => "note",
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::scanner::compute_summary;
    use crate::scanner::{Finding, Severity, ScanSummary};
    use std::fs;

    fn make_finding(sev: Severity, id: &str) -> Finding {
        Finding {
            id: id.to_string(),
            category: "Test".to_string(),
            severity: sev,
            title: "Test finding".to_string(),
            description: "A test finding".to_string(),
            file: "test.rs".to_string(),
            line: 1,
            snippet: "test snippet".to_string(),
            owasp: "OWASP-A01:2021".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Fix it".to_string(),
            tool: "AegisAudit".to_string(),
        }
    }

    #[test]
    fn test_compute_summary_all_zero() {
        let findings: Vec<Finding> = vec![];
        let summary = compute_summary(&findings);
        assert_eq!(summary.total, 0);
        assert_eq!(summary.critical, 0);
        assert_eq!(summary.security_score, 100);
    }

    #[test]
    fn test_compute_summary_single_critical() {
        let findings = vec![make_finding(Severity::Critical, "CRIT-1")];
        let summary = compute_summary(&findings);
        assert_eq!(summary.total, 1);
        assert_eq!(summary.critical, 1);
        assert!(summary.security_score < 100, "Un critical doit baisser le score");
    }

    #[test]
    fn test_compute_summary_single_info() {
        let findings = vec![make_finding(Severity::Info, "INFO-1")];
        let summary = compute_summary(&findings);
        assert_eq!(summary.total, 1);
        assert_eq!(summary.info, 1);
        // Info n'impacte pas le score (penalty=0) → score reste 100
        assert_eq!(summary.security_score, 100);
    }

    #[test]
    fn test_compute_summary_mixed() {
        let findings = vec![
            make_finding(Severity::Critical, "CRIT-1"),
            make_finding(Severity::High, "HIGH-1"),
            make_finding(Severity::Medium, "MED-1"),
            make_finding(Severity::Low, "LOW-1"),
            make_finding(Severity::Info, "INFO-1"),
        ];
        let summary = compute_summary(&findings);
        assert_eq!(summary.total, 5);
        assert_eq!(summary.critical, 1);
        assert_eq!(summary.high, 1);
        assert_eq!(summary.medium, 1);
        assert_eq!(summary.low, 1);
        assert_eq!(summary.info, 1);
    }

    #[test]
    fn test_compute_summary_multiple_critical() {
        let findings = vec![
            make_finding(Severity::Critical, "CRIT-1"),
            make_finding(Severity::Critical, "CRIT-2"),
            make_finding(Severity::Critical, "CRIT-3"),
        ];
        let summary = compute_summary(&findings);
        assert_eq!(summary.critical, 3);
        assert_eq!(summary.total, 3);
        assert!(summary.security_score < 50, "3 criticals doivent donner un score < 50, got {}", summary.security_score);
    }

    #[test]
    fn test_compute_summary_severity_ordering() {
        assert!(Severity::Critical > Severity::High);
        assert!(Severity::High > Severity::Medium);
        assert!(Severity::Medium > Severity::Low);
        assert!(Severity::Low > Severity::Info);
    }

    #[test]
    fn test_compute_summary_penalty_values() {
        assert_eq!(Severity::Critical.penalty(), 18);
        assert_eq!(Severity::High.penalty(), 10);
        assert_eq!(Severity::Medium.penalty(), 4);
        assert_eq!(Severity::Low.penalty(), 1);
        assert_eq!(Severity::Info.penalty(), 0);
    }

    #[test]
    fn test_severity_label_fr() {
        assert_eq!(Severity::Critical.label_fr(), "Critique");
        assert_eq!(Severity::High.label_fr(), "Élevée");
        assert_eq!(Severity::Medium.label_fr(), "Moyenne");
        assert_eq!(Severity::Low.label_fr(), "Faible");
        assert_eq!(Severity::Info.label_fr(), "Info");
    }

    #[test]
    fn test_save_scan_reports_creates_files() {
        let tmp_dir = std::env::temp_dir().join("aegis_audit_test_save_reports");
        fs::create_dir_all(&tmp_dir).unwrap();
        let _ = fs::remove_file(tmp_dir.join("test_report.md"));
        let _ = fs::remove_file(tmp_dir.join("test_report.json"));

        let result = ScanResult {
            scan_id: "test-001".to_string(),
            scan_type: "Full Audit".to_string(),
            target: "/tmp/test".to_string(),
            workspace_id: "test-ws".to_string(),
            started_at: "2025-01-01T00:00:00Z".to_string(),
            files_scanned: 10,
            summary: ScanSummary {
                security_score: 75,
                total: 3,
                critical: 0,
                high: 1,
                medium: 2,
                low: 0,
                info: 0,
            },
            external_tools: vec![],
            findings: vec![
                make_finding(Severity::High, "HIGH-1"),
                make_finding(Severity::Medium, "MED-1"),
                make_finding(Severity::Medium, "MED-2"),
            ],
            hacking_findings: None,
        };

        let (md_path, json_path) = save_scan_reports(&tmp_dir, "test_report", &result, None).unwrap();
        assert!(md_path.exists(), "Le rapport Markdown doit exister : {:?}", md_path);
        assert!(json_path.exists(), "Le rapport JSON doit exister : {:?}", json_path);

        let md_content = fs::read_to_string(&md_path).unwrap();
        assert!(md_content.contains("AegisAudit"), "Markdown doit contenir le nom de l'outil");
        let json_content = fs::read_to_string(&json_path).unwrap();
        assert!(json_content.contains("test-001"), "JSON doit contenir l'ID de scan");

        let _ = fs::remove_file(&md_path);
        let _ = fs::remove_file(&json_path);
        let _ = fs::remove_dir(&tmp_dir);
    }

    #[test]
    fn test_save_scan_reports_with_ai_analysis() {
        let tmp_dir = std::env::temp_dir().join("aegis_audit_test_ai");
        fs::create_dir_all(&tmp_dir).unwrap();
        let _ = fs::remove_file(tmp_dir.join("ai_test.md"));
        let _ = fs::remove_file(tmp_dir.join("ai_test.json"));

        let result = ScanResult {
            scan_id: "ai-test".to_string(),
            scan_type: "SAST".to_string(),
            target: "/tmp".to_string(),
            workspace_id: "ws".to_string(),
            started_at: "2025-01-01T00:00:00Z".to_string(),
            files_scanned: 5,
            summary: ScanSummary {
                security_score: 90, total: 0, critical: 0, high: 0, medium: 0, low: 0, info: 0,
            },
            external_tools: vec![],
            findings: vec![],
            hacking_findings: None,
        };

        let (md_path, _json_path) = save_scan_reports(&tmp_dir, "ai_test", &result, Some("AI analysis here")).unwrap();
        let content = fs::read_to_string(&md_path).unwrap();
        assert!(content.contains("AI analysis here") || content.contains("Analysis IA"), "Doit inclure l'analyse IA");

        let _ = fs::remove_file(&md_path);
        let _ = fs::remove_file(tmp_dir.join("ai_test.json"));
        let _ = fs::remove_dir(&tmp_dir);
    }
}