use super::{Finding, Severity};
use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use std::process::Command;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExternalToolOutput {
    pub tool_name: String,
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    pub duration_ms: u128,
}

pub fn run_json_command(
    cmd: &str,
    args: &[&str],
    _timeout_seconds: u64,
) -> Result<ExternalToolOutput> {
    let start = std::time::Instant::now();
    let output = Command::new(cmd)
        .args(args)
        .output()
        .with_context(|| format!("Échec de l'exécution de la commande : {} {}", cmd, args.join(" ")))?;

    let duration = start.elapsed().as_millis();
    let stdout = String::from_utf8_lossy(&output.stdout).to_string();
    let stderr = String::from_utf8_lossy(&output.stderr).to_string();

    Ok(ExternalToolOutput {
        tool_name: cmd.to_string(),
        exit_code: output.status.code().unwrap_or(-1),
        stdout,
        stderr,
        duration_ms: duration,
    })
}

pub fn parse_semgrep_output(output: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let Ok(json) = serde_json::from_str::<serde_json::Value>(output) else {
        return findings;
    };

    if let Some(results) = json.get("results").and_then(|v| v.as_array()) {
        for result in results {
            if let (Some(check_id), Some(start), Some(severity)) = (
                result.get("check_id").and_then(|v| v.as_str()),
                result.get("start").and_then(|v| v.get("line")).and_then(|v| v.as_u64()),
                result.get("extra").and_then(|v| v.get("severity")).and_then(|v| v.as_str()),
            ) {
                let severity = match severity.to_ascii_lowercase().as_str() {
                    "critical" | "error" => Severity::Critical,
                    "high" => Severity::High,
                    "medium" => Severity::Medium,
                    "low" => Severity::Low,
                    _ => Severity::Info,
                };

                let title = check_id.to_string();
                let description = result
                    .get("extra")
                    .and_then(|v| v.get("message"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("Règle détectée par semgrep")
                    .to_string();
                
                let file = result
                    .get("path")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                
                let line = start as usize;
                let snippet = result
                    .get("lines")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                
                findings.push(Finding {
                    id: format!("SEMGREP-{:03}", findings.len() + 1),
                    category: "SAST Code".to_string(),
                    severity,
                    title,
                    description,
                    file,
                    line,
                    snippet,
                    owasp: "A03: Injection".to_string(),
                    cwe: "CWE-89".to_string(),
                    remediation: "Corriger l'élément détecté par semgrep.".to_string(),
                    tool: "Aegis-Semgrep".to_string(),
                });
            }
        }
    }
    findings
}

pub fn parse_trivy_output(output: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let Ok(json) = serde_json::from_str::<serde_json::Value>(output) else {
        return findings;
    };

    if let Some(results) = json.get("Results").and_then(|v| v.as_array()) {
        for result in results {
            if let Some(vulns) = result.get("Vulnerabilities").and_then(|v| v.as_array()) {
                for vuln in vulns {
                    let _id = vuln
                        .get("VulnerabilityID")
                        .and_then(|v| v.as_str())
                        .unwrap_or("UNKNOWN")
                        .to_string();
                    let severity = match vuln
                        .get("Severity")
                        .and_then(|v| v.as_str())
                        .unwrap_or("UNKNOWN")
                        .to_ascii_lowercase()
                        .as_str()
                    {
                        "critical" | "high" => Severity::High,
                        "medium" => Severity::Medium,
                        "low" => Severity::Low,
                        _ => Severity::Info,
                    };
                    let title = vuln
                        .get("Title")
                        .and_then(|v| v.as_str())
                        .unwrap_or("Vulnérabilité détectée")
                        .to_string();
                    let description = vuln
                        .get("Description")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string();
                    let file = result
                        .get("Target")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string();
                    let snippet = vuln
                        .get("PkgName")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string();
                    let remediation = vuln
                        .get("FixStatus")
                        .and_then(|v| v.as_str())
                        .unwrap_or("Corriger la vulnérabilité")
                        .to_string();
                    
                    findings.push(Finding {
                        id: format!("TRIVY-{:03}", findings.len() + 1),
                        category: "Vulnérabilités".to_string(),
                        severity,
                        title,
                        description,
                        file,
                        line: 0,
                        snippet,
                        owasp: "A07: Cryptographic Failures".to_string(),
                        cwe: "CWE-798".to_string(),
                        remediation,
                        tool: "Aegis-Trivy".to_string(),
                    });
                }
            }
        }
    }
    findings
}

pub fn parse_gitleaks_output(output: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let Ok(json) = serde_json::from_str::<Vec<serde_json::Value>>(output) else {
        return findings;
    };

    for item in json {
        let rule_id = item
            .get("RuleID")
            .and_then(|v| v.as_str())
            .unwrap_or("UNKNOWN")
            .to_string();
        let start_line = item
            .get("StartLine")
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as usize;
        let file = item
            .get("File")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        let description = item
            .get("Description")
            .and_then(|v| v.as_str())
            .unwrap_or("Secret détecté par gitleaks")
            .to_string();
        let snippet = item
            .get("Match")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();

        findings.push(Finding {
            id: format!("GITLEAKS-{:03}", findings.len() + 1),
            category: "Secrets".to_string(),
            severity: Severity::Critical,
            title: rule_id,
            description,
            file,
            line: start_line,
            snippet,
            owasp: "A02 / A07: Cryptographic & Auth Failures".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Révoquer immédiatement le secret détecté.".to_string(),
            tool: "Aegis-Gitleaks".to_string(),
        });
    }
    findings
}

pub fn parse_bandit_output(output: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let Ok(json) = serde_json::from_str::<serde_json::Value>(output) else {
        return findings;
    };

    if let Some(issues) = json.get("issues").and_then(|v| v.as_array()) {
        for issue in issues {
            let _issue_id = issue
                .get("issue_id")
                .and_then(|v| v.as_str())
                .unwrap_or("UNKNOWN")
                .to_string();
            let severity = match issue
                .get("severity")
                .and_then(|v| v.as_str())
                .unwrap_or("UNKNOWN")
                .to_ascii_lowercase()
                .as_str()
            {
                "high" | "critical" => Severity::High,
                "medium" => Severity::Medium,
                "low" => Severity::Low,
                _ => Severity::Info,
            };
            let title = issue
                .get("code")
                .and_then(|v| v.as_str())
                .unwrap_or("Règle détectée")
                .to_string();
            let description = issue
                .get("issue_text")
                .and_then(|v| v.as_str())
                .unwrap_or("Vulnérabilité détectée par bandit")
                .to_string();
            let file = issue
                .get("filename")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let line = issue
                .get("line_number")
                .and_then(|v| v.as_u64())
                .unwrap_or(0) as usize;
            let snippet = issue
                .get("code")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let remediation = "Corriger la vulnérabilité détectée par bandit.".to_string();
            
            findings.push(Finding {
                id: format!("BANDIT-{:03}", findings.len() + 1),
                category: "SAST Code".to_string(),
                severity,
                title,
                description,
                file,
                line,
                snippet,
                owasp: "A03: Injection".to_string(),
                cwe: "CWE-89".to_string(),
                remediation,
                tool: "Aegis-Bandit".to_string(),
            });
        }
    }
    findings
}

pub fn parse_osv_scanner_output(output: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let Ok(json) = serde_json::from_str::<serde_json::Value>(output) else {
        return findings;
    };

    if let Some(results) = json.get("results").and_then(|v| v.as_array()) {
        for result in results {
            if let Some(vulns) = result.get("vulns").and_then(|v| v.as_array()) {
                for vuln in vulns {
                    let id = vuln
                        .get("id")
                        .and_then(|v| v.as_str())
                        .unwrap_or("UNKNOWN")
                        .to_string();
                    let severity = match vuln
                        .get("severity")
                        .and_then(|v| v.as_str())
                        .unwrap_or("UNKNOWN")
                        .to_ascii_lowercase()
                        .as_str()
                    {
                        "critical" | "high" => Severity::High,
                        "medium" => Severity::Medium,
                        "low" => Severity::Low,
                        _ => Severity::Info,
                    };
                    let title = vuln
                        .get("summary")
                        .and_then(|v| v.as_str())
                        .unwrap_or("Vulnérabilité OSV")
                        .to_string();
                    let description = vuln
                        .get("details")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string();
                    let file = result
                        .get("package")
                        .and_then(|v| v.get("name"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string();
                    let snippet = id.clone();
                    let remediation = "Mettre à jour le package concerné.".to_string();
                    
                    findings.push(Finding {
                        id: format!("OSV-{:03}", findings.len() + 1),
                        category: "Vulnérabilités".to_string(),
                        severity,
                        title,
                        description,
                        file,
                        line: 0,
                        snippet,
                        owasp: "A07: Cryptographic Failures".to_string(),
                        cwe: "CWE-798".to_string(),
                        remediation,
                        tool: "Aegis-OSV".to_string(),
                    });
                }
            }
        }
    }
    findings
}

#[cfg(test)]
mod tests {
    use super::*;

    // === run_json_command ===

    #[test]
    fn test_run_json_command_success() {
        // Utiliser cmd /c echo car echo n'est pas un exécutable sur Windows
        let result = run_json_command("cmd", &["/c", "echo", "hello"], 10);
        assert!(result.is_ok());
        let output = result.unwrap();
        assert_eq!(output.tool_name, "cmd");
        assert_eq!(output.exit_code, 0);
        assert!(output.stdout.contains("hello"));
    }

    #[test]
    fn test_external_tool_output_serialization() {
        let output = ExternalToolOutput {
            tool_name: "trivy".to_string(),
            exit_code: 0,
            stdout: "{\"results\":[]}".to_string(),
            stderr: "".to_string(),
            duration_ms: 1234,
        };
        let json = serde_json::to_string(&output).unwrap();
        let parsed: ExternalToolOutput = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed.tool_name, "trivy");
        assert_eq!(parsed.exit_code, 0);
        assert_eq!(parsed.duration_ms, 1234);
    }

    // === parse_semgrep_output ===

    #[test]
    fn test_parse_semgrep_empty() {
        assert!(parse_semgrep_output("").is_empty());
    }

    #[test]
    fn test_parse_semgrep_invalid_json() {
        assert!(parse_semgrep_output("not json").is_empty());
    }

    #[test]
    fn test_parse_semgrep_single_rule() {
        let json = r#"{"results": [{"check_id": "python.lang.security.injection.sql-injection.sql-injection", "start": {"line": 42}, "extra": {"severity": "high", "message": "SQL injection detected"}, "path": "app.py", "lines": "cursor.execute(query)"}]}"#;
        let findings = parse_semgrep_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "SEMGREP-001");
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[0].file, "app.py");
        assert_eq!(findings[0].line, 42);
        assert_eq!(findings[0].tool, "Aegis-Semgrep");
        assert_eq!(findings[0].cwe, "CWE-89");
    }

    #[test]
    fn test_parse_semgrep_multiple_severities() {
        let json = r#"{"results": [
            {"check_id": "sec.critical", "start": {"line": 1}, "extra": {"severity": "critical", "message": "msg"}, "path": "a.py", "lines": ""},
            {"check_id": "sec.error", "start": {"line": 2}, "extra": {"severity": "error", "message": "msg"}, "path": "a.py", "lines": ""},
            {"check_id": "sec.medium", "start": {"line": 3}, "extra": {"severity": "medium", "message": "msg"}, "path": "a.py", "lines": ""},
            {"check_id": "sec.low", "start": {"line": 4}, "extra": {"severity": "low", "message": "msg"}, "path": "a.py", "lines": ""}
        ]}"#;
        let findings = parse_semgrep_output(json);
        assert_eq!(findings.len(), 4);
        assert_eq!(findings[0].severity, Severity::Critical);
        assert_eq!(findings[1].severity, Severity::Critical);   // error → Critical
        assert_eq!(findings[2].severity, Severity::Medium);
        assert_eq!(findings[3].severity, Severity::Low);
    }

    #[test]
    fn test_parse_semgrep_empty_results_array() {
        let json = r#"{"results": []}"#;
        assert!(parse_semgrep_output(json).is_empty());
    }

    // === parse_trivy_output ===

    #[test]
    fn test_parse_trivy_empty() {
        assert!(parse_trivy_output("").is_empty());
    }

    #[test]
    fn test_parse_trivy_invalid_json() {
        assert!(parse_trivy_output("bad").is_empty());
    }

    #[test]
    fn test_parse_trivy_single_vuln() {
        let json = r#"{
            "Results": [
                {
                    "Target": "ubuntu:22.04",
                    "Vulnerabilities": [
                        {
                            "VulnerabilityID": "CVE-2024-1234",
                            "Severity": "high",
                            "Title": "Buffer overflow in libfoo",
                            "Description": "A buffer overflow...",
                            "PkgName": "libfoo",
                            "FixStatus": "fixed"
                        }
                    ]
                }
            ]
        }"#;
        let findings = parse_trivy_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "TRIVY-001");
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[0].file, "ubuntu:22.04");
        assert_eq!(findings[0].title, "Buffer overflow in libfoo");
        assert_eq!(findings[0].tool, "Aegis-Trivy");
    }

    #[test]
    fn test_parse_trivy_no_vulns_in_target() {
        let json = r#"{
            "Results": [
                {
                    "Target": "alpine:3.18",
                    "Vulnerabilities": []
                }
            ]
        }"#;
        assert!(parse_trivy_output(json).is_empty());
    }

    // === parse_gitleaks_output ===

    #[test]
    fn test_parse_gitleaks_empty() {
        assert!(parse_gitleaks_output("").is_empty());
    }

    #[test]
    fn test_parse_gitleaks_invalid_json() {
        assert!(parse_gitleaks_output("not json").is_empty());
    }

    #[test]
    fn test_parse_gitleaks_single_secret() {
        let json = r#"[{"RuleID": "generic-api-key", "StartLine": 15, "File": "config.py", "Description": "API key detected", "Match": "api_key = \"sk-12345\""}]"#;
        let findings = parse_gitleaks_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "GITLEAKS-001");
        assert_eq!(findings[0].severity, Severity::Critical);
        assert_eq!(findings[0].file, "config.py");
        assert_eq!(findings[0].line, 15);
        assert_eq!(findings[0].title, "generic-api-key");
        assert_eq!(findings[0].tool, "Aegis-Gitleaks");
    }

    #[test]
    fn test_parse_gitleaks_multiple_secrets() {
        let json = r#"[
            {"RuleID": "aws-access-key", "StartLine": 1, "File": "a.py", "Description": "AWS key", "Match": "aws_key"},
            {"RuleID": "github-token", "StartLine": 2, "File": "b.py", "Description": "GitHub token", "Match": "gh_token"}
        ]"#;
        let findings = parse_gitleaks_output(json);
        assert_eq!(findings.len(), 2);
        assert_eq!(findings[0].id, "GITLEAKS-001");
        assert_eq!(findings[1].id, "GITLEAKS-002");
    }

    // === parse_bandit_output ===

    #[test]
    fn test_parse_bandit_empty() {
        assert!(parse_bandit_output("").is_empty());
    }

    #[test]
    fn test_parse_bandit_invalid_json() {
        assert!(parse_bandit_output("bad").is_empty());
    }

    #[test]
    fn test_parse_bandit_single_issue() {
        let json = r#"{
            "issues": [
                {
                    "issue_id": "B101",
                    "severity": "high",
                    "code": "assert False",
                    "issue_text": "Assert statement used",
                    "filename": "app.py",
                    "line_number": 10
                }
            ]
        }"#;
        let findings = parse_bandit_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "BANDIT-001");
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[0].file, "app.py");
        assert_eq!(findings[0].line, 10);
        assert_eq!(findings[0].tool, "Aegis-Bandit");
        assert_eq!(findings[0].cwe, "CWE-89");
    }

    #[test]
    fn test_parse_bandit_multiple_severities() {
        let json = r#"{
            "issues": [
                {"issue_id": "B1", "severity": "high", "code": "c1", "issue_text": "t1", "filename": "f1", "line_number": 1},
                {"issue_id": "B2", "severity": "medium", "code": "c2", "issue_text": "t2", "filename": "f2", "line_number": 2},
                {"issue_id": "B3", "severity": "low", "code": "c3", "issue_text": "t3", "filename": "f3", "line_number": 3}
            ]
        }"#;
        let findings = parse_bandit_output(json);
        assert_eq!(findings.len(), 3);
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[1].severity, Severity::Medium);
        assert_eq!(findings[2].severity, Severity::Low);
    }

    // === parse_osv_scanner_output ===

    #[test]
    fn test_parse_osv_empty() {
        assert!(parse_osv_scanner_output("").is_empty());
    }

    #[test]
    fn test_parse_osv_invalid_json() {
        assert!(parse_osv_scanner_output("bad").is_empty());
    }

    #[test]
    fn test_parse_osv_single_result() {
        let json = r#"{
            "results": [
                {
                    "package": {"name": "lodash"},
                    "vulns": [
                        {
                            "id": "CVE-2024-5678",
                            "severity": "high",
                            "summary": "Prototype pollution",
                            "details": "Lodash prototype pollution"
                        }
                    ]
                }
            ]
        }"#;
        let findings = parse_osv_scanner_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "OSV-001");
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[0].file, "lodash");
        assert_eq!(findings[0].title, "Prototype pollution");
        assert_eq!(findings[0].tool, "Aegis-OSV");
    }

    #[test]
    fn test_parse_osv_multiple_results() {
        let json = r#"{
            "results": [
                {"package": {"name": "pkg-a"}, "vulns": [{"id": "CVE-001", "severity": "critical", "summary": "S1", "details": ""}]},
                {"package": {"name": "pkg-b"}, "vulns": [{"id": "CVE-002", "severity": "medium", "summary": "S2", "details": ""}]}
            ]
        }"#;
        let findings = parse_osv_scanner_output(json);
        assert_eq!(findings.len(), 2);
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[1].severity, Severity::Medium);
    }

    #[test]
    fn test_parse_osv_no_vulns_in_result() {
        let json = r#"{
            "results": [
                {"package": {"name": "clean-pkg"}, "vulns": []}
            ]
        }"#;
        assert!(parse_osv_scanner_output(json).is_empty());
    }
}