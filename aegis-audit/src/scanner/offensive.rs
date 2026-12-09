use super::{Finding, Severity, ScanResult, ScanSummary};
use anyhow::{Context, Result};
use std::fs;
use std::path::Path;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OffensiveScanResult {
    pub scan_id: String,
    pub target: String,
    pub workspace_id: String,
    pub started_at: String,
    pub files_scanned: usize,
    pub summary: ScanSummary,
    pub findings: Vec<Finding>,
    pub attack_vectors: Vec<AttackVector>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AttackVector {
    pub id: String,
    pub name: String,
    pub category: String,
    pub severity: Severity,
    pub description: String,
    pub exploitability: f32, // 0.0 à 1.0
    pub impact: f32, // 0.0 à 1.0
    pub recommendation: String,
}

pub fn run_offensive_scan(workspace_id: &str, target_path: &Path) -> Result<OffensiveScanResult> {
    let mut findings = Vec::new();
    let mut attack_vectors = Vec::new();
    let mut counter = 1usize;
    let mut files_scanned = 0usize;

    // Vérification des patterns spécifiques pour les attaques web
    if let Ok(entries) = std::fs::read_dir(target_path) {
        for entry in entries.flatten() {
            if let Ok(metadata) = entry.metadata() {
                if metadata.is_file() {
                    let file_path = entry.path();
                    if let Ok(content) = std::fs::read_to_string(&file_path) {
                        files_scanned += 1;
                        
                        // Vérification des vulnérabilités web classiques
                        check_web_vulnerabilities(&content, &file_path, &mut counter, &mut findings, &mut attack_vectors);
                        
                        // Vérification des patterns d'agents
                        check_agent_patterns(&content, &file_path, &mut counter, &mut findings, &mut attack_vectors);
                    }
                }
            }
        }
    }

    let summary = compute_summary(&findings);
    
    Ok(OffensiveScanResult {
        scan_id: uuid::Uuid::new_v4().to_string(),
        target: target_path.to_string_lossy().to_string(),
        workspace_id: workspace_id.to_string(),
        started_at: chrono::Utc::now().format("%Y-%m-%d %H:%M:%S UTC").to_string(),
        files_scanned,
        summary,
        findings,
        attack_vectors,
    })
}

fn check_web_vulnerabilities(content: &str, file_path: &Path, counter: &mut usize, findings: &mut Vec<Finding>, attack_vectors: &mut Vec<AttackVector>) {
    // Vérification des vulnérabilités XSS
    if content.to_lowercase().contains("document.write") || content.to_lowercase().contains("innerHTML") {
        findings.push(Finding {
            id: format!("OFF-{:03}", *counter),
            category: "XSS".to_string(),
            severity: Severity::High,
            title: "Potential XSS vulnerability".to_string(),
            description: "Use of document.write or innerHTML detected".to_string(),
            file: file_path.to_string_lossy().to_string(),
            line: 0,
            snippet: "document.write or innerHTML detected".to_string(),
            owasp: "A03: Injection".to_string(),
            cwe: "CWE-79".to_string(),
            remediation: "Use proper input sanitization and output encoding.".to_string(),
            tool: "Aegis-Offensive".to_string(),
        });
        *counter += 1;
        
        // Ajouter un vecteur d'attaque
        attack_vectors.push(AttackVector {
            id: format!("AV-{:03}", *counter),
            name: "Cross-site Scripting".to_string(),
            category: "Web".to_string(),
            severity: Severity::High,
            description: "XSS vulnerability detected in the code".to_string(),
            exploitability: 0.7,
            impact: 0.6,
            recommendation: "Implement proper input validation and output encoding.".to_string(),
        });
        *counter += 1;
    }

    // Vérification des vulnérabilités CSRF
    if content.to_lowercase().contains("csrf") || content.to_lowercase().contains("token") {
        findings.push(Finding {
            id: format!("OFF-{:03}", *counter),
            category: "CSRF".to_string(),
            severity: Severity::Medium,
            title: "Potential CSRF vulnerability".to_string(),
            description: "CSRF token usage detected".to_string(),
            file: file_path.to_string_lossy().to_string(),
            line: 0,
            snippet: "CSRF token usage detected".to_string(),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-352".to_string(),
            remediation: "Ensure proper CSRF token implementation and validation.".to_string(),
            tool: "Aegis-Offensive".to_string(),
        });
        *counter += 1;
    }
}

fn check_agent_patterns(content: &str, file_path: &Path, counter: &mut usize, findings: &mut Vec<Finding>, attack_vectors: &mut Vec<AttackVector>) {
    // Vérification des patterns d'agents Zero
    let patterns = [
        "agent.*run",
        "agent.*execute",
        "agent.*invoke",
        "agent.*schedule",
        "agent.*plan",
        "agent.*task",
        "agent.*workflow",
        "agent.*orchestration",
        "agent.*coordinator",
    ];
    
    for pattern in &patterns {
        if content.to_lowercase().contains(&pattern.to_lowercase()) {
            findings.push(Finding {
                id: format!("OFF-{:03}", *counter),
                category: "Agent Pattern".to_string(),
                severity: Severity::Medium,
                title: "Agent pattern detected".to_string(),
                description: "Pattern of agent-based execution detected".to_string(),
                file: file_path.to_string_lossy().to_string(),
                line: 0,
                snippet: format!("Pattern '{}' detected", pattern),
                owasp: "A01: Broken Access Control".to_string(),
                cwe: "CWE-639".to_string(),
                remediation: "Ensure proper agent coordination and access control.".to_string(),
                tool: "Aegis-Offensive".to_string(),
            });
            *counter += 1;
            
            // Ajouter un vecteur d'attaque
            attack_vectors.push(AttackVector {
                id: format!("AV-{:03}", *counter),
                name: "Agent Execution".to_string(),
                category: "Agent".to_string(),
                severity: Severity::Medium,
                description: "Agent-based execution pattern detected".to_string(),
                exploitability: 0.5,
                impact: 0.4,
                recommendation: "Review agent permissions and execution contexts.".to_string(),
            });
            *counter += 1;
        }
    }
}

fn compute_summary(findings: &[Finding]) -> ScanSummary {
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