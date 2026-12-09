use super::{Finding, Severity, ScanSummary};
use anyhow::Result;
use std::path::Path;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CodeSastResult {
    pub scan_id: String,
    pub target: String,
    pub workspace_id: String,
    pub started_at: String,
    pub files_scanned: usize,
    pub summary: ScanSummary,
    pub findings: Vec<Finding>,
}

pub fn run_code_sast_scan(workspace_id: &str, target_path: &Path) -> Result<CodeSastResult> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    let mut files_scanned = 0usize;

    // Vérification des patterns spécifiques pour les règles SAST A01
    if let Ok(entries) = std::fs::read_dir(target_path) {
        for entry in entries.flatten() {
            if let Ok(metadata) = entry.metadata() {
                if metadata.is_file() {
                    let file_path = entry.path();
                    if let Ok(content) = std::fs::read_to_string(&file_path) {
                        files_scanned += 1;
                        
                        // Vérification IDOR CWE-639
                        check_idor_cwe_639(&content, &file_path, &mut counter, &mut findings);
                        
                        // Vérification BAC rôle string CWE-863
                        check_bac_role_string_cwe_863(&content, &file_path, &mut counter, &mut findings);
                        
                        // Vérification Path traversal CWE-22
                        check_path_traversal_cwe_22(&content, &file_path, &mut counter, &mut findings);
                        
                        // Vérification JWT algorithms: none CWE-347
                        check_jwt_algorithms_none_cwe_347(&content, &file_path, &mut counter, &mut findings);
                    }
                }
            }
        }
    }

    let summary = compute_summary(&findings);
    
    Ok(CodeSastResult {
        scan_id: uuid::Uuid::new_v4().to_string(),
        target: target_path.to_string_lossy().to_string(),
        workspace_id: workspace_id.to_string(),
        started_at: chrono::Utc::now().format("%Y-%m-%d %H:%M:%S UTC").to_string(),
        files_scanned,
        summary,
        findings,
    })
}

fn check_idor_cwe_639(content: &str, file_path: &Path, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Vérification de patterns spécifiques à IDOR CWE-639
    let patterns = [
        "request.*params.*id",
        "request.*query.*id",
        "session.*user.*id",
        "user.*id.*from.*request",
        "access.*resource.*by.*user.*id",
        "get.*by.*id.*from.*database",
    ];
    
    for pattern in &patterns {
        if content.to_lowercase().contains(&pattern.to_lowercase()) {
            findings.push(Finding {
                id: format!("SAST-{:03}", *counter),
                category: "IDOR".to_string(),
                severity: Severity::High,
                title: "Potential IDOR (CWE-639) vulnerability".to_string(),
                description: "Potential Insecure Direct Object Reference vulnerability detected".to_string(),
                file: file_path.to_string_lossy().to_string(),
                line: 0,
                snippet: format!("Pattern '{}' detected", pattern),
                owasp: "A01: Broken Access Control".to_string(),
                cwe: "CWE-639".to_string(),
                remediation: "Validate user access to objects and implement proper authorization checks.".to_string(),
                tool: "Aegis-SAST".to_string(),
            });
            *counter += 1;
        }
    }
}

fn check_bac_role_string_cwe_863(content: &str, file_path: &Path, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Vérification de patterns spécifiques à BAC rôle string CWE-863
    let patterns = [
        "role.*==.*\".*\"",
        "role.*==.*\"admin\"",
        "role.*==.*\"user\"",
        "role.*==.*\"guest\"",
        "role.*in.*\\[.*\\]",
        "role.*==.*get.*role.*from.*session",
        "role.*==.*request.*header",
    ];
    
    for pattern in &patterns {
        if content.to_lowercase().contains(&pattern.to_lowercase()) {
            findings.push(Finding {
                id: format!("SAST-{:03}", *counter),
                category: "BAC Role String".to_string(),
                severity: Severity::Medium,
                title: "Potential BAC Role String (CWE-863) vulnerability".to_string(),
                description: "Potential Broken Access Control due to role string comparison".to_string(),
                file: file_path.to_string_lossy().to_string(),
                line: 0,
                snippet: format!("Pattern '{}' detected", pattern),
                owasp: "A01: Broken Access Control".to_string(),
                cwe: "CWE-863".to_string(),
                remediation: "Use enum-based role comparisons instead of string comparisons to prevent role manipulation.".to_string(),
                tool: "Aegis-SAST".to_string(),
            });
            *counter += 1;
        }
    }
}

fn check_path_traversal_cwe_22(content: &str, file_path: &Path, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Vérification de patterns spécifiques à Path traversal CWE-22
    let patterns = [
        "file.*read.*from.*input",
        "file.*path.*from.*request",
        "open.*file.*with.*user.*input",
        "include.*file.*with.*user.*input",
        "path.*join.*with.*user.*input",
        "file.*upload.*to.*user.*specified.*path",
        "read.*file.*from.*user.*path",
    ];
    
    for pattern in &patterns {
        if content.to_lowercase().contains(&pattern.to_lowercase()) {
            findings.push(Finding {
                id: format!("SAST-{:03}", *counter),
                category: "Path Traversal".to_string(),
                severity: Severity::High,
                title: "Potential Path Traversal (CWE-22) vulnerability".to_string(),
                description: "Potential Path Traversal vulnerability detected".to_string(),
                file: file_path.to_string_lossy().to_string(),
                line: 0,
                snippet: format!("Pattern '{}' detected", pattern),
                owasp: "A05: Security Misconfiguration".to_string(),
                cwe: "CWE-22".to_string(),
                remediation: "Validate and sanitize file paths, use whitelist validation, and implement proper path resolution.".to_string(),
                tool: "Aegis-SAST".to_string(),
            });
            *counter += 1;
        }
    }
}

fn check_jwt_algorithms_none_cwe_347(content: &str, file_path: &Path, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Vérification de patterns spécifiques à JWT algorithms: none CWE-347
    let patterns = [
        "jwt.*algorithms.*none",
        "algorithms.*none",
        "jwt.*verify.*with.*none",
        "jwt.*sign.*with.*none",
        "algorithms.*\\[\"none\"\\]",
        "jwt.*token.*without.*algorithm",
    ];
    
    for pattern in &patterns {
        if content.to_lowercase().contains(&pattern.to_lowercase()) {
            findings.push(Finding {
                id: format!("SAST-{:03}", *counter),
                category: "JWT Algorithms None".to_string(),
                severity: Severity::High,
                title: "Potential JWT Algorithms None (CWE-347) vulnerability".to_string(),
                description: "Potential JWT vulnerability due to use of 'none' algorithm".to_string(),
                file: file_path.to_string_lossy().to_string(),
                line: 0,
                snippet: format!("Pattern '{}' detected", pattern),
                owasp: "A07: Cryptographic Failures".to_string(),
                cwe: "CWE-347".to_string(),
                remediation: "Always specify a proper signing algorithm for JWT tokens and validate the algorithm used.".to_string(),
                tool: "Aegis-SAST".to_string(),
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