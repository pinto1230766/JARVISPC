use super::{Finding, Severity};
use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use std::process::Command;

#[allow(dead_code)]
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CVEOutput {
    pub tool_name: String,
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    pub duration_ms: u128,
}

pub fn run_cargo_audit(target_path: &std::path::Path) -> Result<Vec<Finding>> {
    let _start = std::time::Instant::now();
    let output = Command::new("cargo")
        .args(&["audit", "--format", "json"])
        .current_dir(target_path)
        .output()
        .with_context(|| "Échec de l'exécution de cargo audit")?;

    let _duration = _start.elapsed().as_millis();
    let stdout = String::from_utf8_lossy(&output.stdout).to_string();
    let _stderr = String::from_utf8_lossy(&output.stderr).to_string();

    let findings = parse_cargo_audit_output(&stdout);

    Ok(findings)
}

pub fn run_npm_audit(target_path: &std::path::Path) -> Result<Vec<Finding>> {
    let _start = std::time::Instant::now();
    let output = Command::new("npm")
        .args(&["audit", "--json"])
        .current_dir(target_path)
        .output()
        .with_context(|| "Échec de l'exécution de npm audit")?;

    let _duration = _start.elapsed().as_millis();
    let stdout = String::from_utf8_lossy(&output.stdout).to_string();
    let _stderr = String::from_utf8_lossy(&output.stderr).to_string();

    let findings = parse_npm_audit_output(&stdout);
    
    Ok(findings)
}

pub fn parse_cargo_audit_output(output: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let Ok(json) = serde_json::from_str::<serde_json::Value>(output) else {
        return findings;
    };

    if let Some(vulnerabilities) = json.get("vulnerabilities").and_then(|v| v.as_object()) {
        for (package, value) in vulnerabilities {
            if let Some(vuln) = value.get("vulnerabilities").and_then(|v| v.as_array()) {
                for vulnerability in vuln {
                    let id = vulnerability
                        .get("id")
                        .and_then(|v| v.as_str())
                        .unwrap_or("UNKNOWN")
                        .to_string();
                    let severity = match vulnerability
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
                    let title = vulnerability
                        .get("title")
                        .and_then(|v| v.as_str())
                        .unwrap_or("Vulnérabilité Cargo")
                        .to_string();
                    let description = vulnerability
                        .get("description")
                        .and_then(|v| v.as_str())
                        .unwrap_or("")
                        .to_string();
                    let file = package.to_string();
                    let snippet = id.clone();
                    let remediation = "Mettre à jour le package concerné.".to_string();
                    
                    findings.push(Finding {
                        id: format!("CARGO-{:03}", findings.len() + 1),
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
                        tool: "Aegis-Cargo".to_string(),
                    });
                }
            }
        }
    }
    findings
}

pub fn parse_npm_audit_output(output: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let Ok(json) = serde_json::from_str::<serde_json::Value>(output) else {
        return findings;
    };

    if let Some(vulnerabilities) = json.get("vulnerabilities").and_then(|v| v.as_object()) {
        for (package, value) in vulnerabilities {
            if let Some(severity) = value.get("severity").and_then(|v| v.as_str()) {
                let severity = match severity.to_ascii_lowercase().as_str() {
                    "high" | "critical" => Severity::High,
                    "medium" => Severity::Medium,
                    "low" => Severity::Low,
                    _ => Severity::Info,
                };
                let title = value
                    .get("name")
                    .and_then(|v| v.as_str())
                    .unwrap_or("Vulnérabilité NPM")
                    .to_string();
                let description = value
                    .get("via")
                    .and_then(|v| v.as_array())
                    .and_then(|arr| arr.first())
                    .and_then(|v| v.get("name"))
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .to_string();
                let file = package.to_string();
                let snippet = value
                    .get("vulnerabilities")
                    .and_then(|v| v.as_u64())
                    .unwrap_or(0)
                    .to_string();
                let remediation = "Mettre à jour le package concerné.".to_string();

                findings.push(Finding {
                    id: format!("NPM-{:03}", findings.len() + 1),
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
                    tool: "Aegis-NPM".to_string(),
                });
            }
        }
    }
    findings
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_cargo_audit_empty() {
        let findings = parse_cargo_audit_output("");
        assert!(findings.is_empty());
    }

    #[test]
    fn test_parse_cargo_audit_invalid_json() {
        let findings = parse_cargo_audit_output("not json at all");
        assert!(findings.is_empty());
    }

    #[test]
    fn test_parse_cargo_audit_no_vulnerabilities() {
        let json = r#"{"advised_versions": true}"#;
        let findings = parse_cargo_audit_output(json);
        assert!(findings.is_empty());
    }

    #[test]
    fn test_parse_cargo_audit_single_vuln() {
        let json = r#"{
            "vulnerabilities": {
                "serde": {
                    "vulnerabilities": [
                        {
                            "id": "RUSTSEC-2024-0320",
                            "severity": "high",
                            "title": "Stack buffer overflow in serde_yaml",
                            "description": "A buffer overflow vulnerability..."
                        }
                    ]
                }
            }
        }"#;
        let findings = parse_cargo_audit_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "CARGO-001");
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[0].title, "Stack buffer overflow in serde_yaml");
        assert_eq!(findings[0].cwe, "CWE-798");
        assert_eq!(findings[0].tool, "Aegis-Cargo");
    }

    #[test]
    fn test_parse_cargo_audit_multiple_severities() {
        let json = r#"{
            "vulnerabilities": {
                "pkg-a": {
                    "vulnerabilities": [
                        {"id": "CVE-2024-0001", "severity": "critical", "title": "T", "description": ""},
                        {"id": "CVE-2024-0002", "severity": "medium", "title": "M", "description": ""},
                        {"id": "CVE-2024-0003", "severity": "low", "title": "L", "description": ""},
                        {"id": "CVE-2024-0004", "severity": "unknown", "title": "I", "description": ""}
                    ]
                }
            }
        }"#;
        let findings = parse_cargo_audit_output(json);
        assert_eq!(findings.len(), 4);
        assert_eq!(findings[0].severity, Severity::High);    // critical → High
        assert_eq!(findings[1].severity, Severity::Medium);   // medium
        assert_eq!(findings[2].severity, Severity::Low);      // low
        assert_eq!(findings[3].severity, Severity::Info);     // unknown → Info
    }

    #[test]
    fn test_parse_npm_audit_empty() {
        let findings = parse_npm_audit_output("");
        assert!(findings.is_empty());
    }

    #[test]
    fn test_parse_npm_audit_invalid_json() {
        let findings = parse_npm_audit_output("not json");
        assert!(findings.is_empty());
    }

    #[test]
    fn test_parse_npm_audit_no_vulnerabilities() {
        let json = r#"{"ok": true}"#;
        let findings = parse_npm_audit_output(json);
        assert!(findings.is_empty());
    }

    #[test]
    fn test_parse_npm_audit_single_vuln() {
        let json = r#"{
            "vulnerabilities": {
                "event-stream": {
                    "severity": "high",
                    "name": "event-stream",
                    "via": [{"name": "event-stream", "vulnerabilities": ["malicious code"]}],
                    "vulnerabilities": 1
                }
            }
        }"#;
        let findings = parse_npm_audit_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "NPM-001");
        assert_eq!(findings[0].severity, Severity::High);
        assert_eq!(findings[0].title, "event-stream");
        assert_eq!(findings[0].cwe, "CWE-798");
        assert_eq!(findings[0].tool, "Aegis-NPM");
    }

    #[test]
    fn test_parse_npm_audit_multiple_severities() {
        let json = r#"{
            "vulnerabilities": {
                "pkg-high": {
                    "severity": "high",
                    "name": "pkg-high",
                    "via": [{"name": "v1"}],
                    "vulnerabilities": 1
                },
                "pkg-medium": {
                    "severity": "medium",
                    "name": "pkg-medium",
                    "via": [{"name": "v2"}],
                    "vulnerabilities": 2
                },
                "pkg-low": {
                    "severity": "low",
                    "name": "pkg-low",
                    "via": [{"name": "v3"}],
                    "vulnerabilities": 3
                },
                "pkg-info": {
                    "severity": "info",
                    "name": "pkg-info",
                    "via": [{"name": "v4"}],
                    "vulnerabilities": 4
                }
            }
        }"#;
        let findings = parse_npm_audit_output(json);
        // npm audit renvoie high/medium/low/critical/info — "info" n'est pas dans le match, donc → Info
        // Trier par severity pour garantir l'ordre (partialord naturel: Info < Low < Medium < High)
        assert_eq!(findings.len(), 4);
        let mut sevs = findings.iter().map(|f| f.severity.clone()).collect::<Vec<_>>();
        sevs.sort();
        assert_eq!(sevs[0], Severity::Info);   // info → Info (default)
        assert_eq!(sevs[1], Severity::Low);    // low
        assert_eq!(sevs[2], Severity::Medium); // medium
        assert_eq!(sevs[3], Severity::High);   // high
    }

    #[test]
    fn test_parse_cargo_audit_missing_fields() {
        let json = r#"{
            "vulnerabilities": {
                "pkg-missing": {
                    "vulnerabilities": [
                        {"severity": "low"}
                    ]
                }
            }
        }"#;
        let findings = parse_cargo_audit_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "CARGO-001");
        // Missing id → "UNKNOWN", missing title → "Vulnérabilité Cargo"
        assert!(findings[0].title.contains("Vulnérabilité Cargo") || findings[0].title.is_empty());
    }

    #[test]
    fn test_parse_npm_audit_missing_fields() {
        let json = r#"{
            "vulnerabilities": {
                "pkg-missing": {
                    "severity": "low"
                }
            }
        }"#;
        let findings = parse_npm_audit_output(json);
        assert_eq!(findings.len(), 1);
        assert_eq!(findings[0].id, "NPM-001");
        assert_eq!(findings[0].title, "Vulnérabilité NPM");
    }
}