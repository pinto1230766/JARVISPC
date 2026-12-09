use super::{Finding, Severity};
use regex::Regex;
use std::sync::OnceLock;

struct SecretRule {
    id: &'static str,
    title: &'static str,
    severity: Severity,
    pattern: Regex,
}

static SECRET_RULES: OnceLock<Vec<SecretRule>> = OnceLock::new();

fn get_rules() -> &'static [SecretRule] {
    SECRET_RULES.get_or_init(|| {
        vec![
            SecretRule {
                id: "SEC-PRIVKEY",
                title: "Clé privée cryptographique exposée dans le code",
                severity: Severity::Critical,
                pattern: Regex::new(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----").unwrap(),
            },
            SecretRule {
                id: "SEC-AWS",
                title: "Clé d'accès AWS potentielle codée en dur",
                severity: Severity::Critical,
                pattern: Regex::new(r"\bAKIA[0-9A-Z]{16}\b").unwrap(),
            },
            SecretRule {
                id: "SEC-GITHUB",
                title: "Jeton GitHub personnel potentiel exposé",
                severity: Severity::Critical,
                pattern: Regex::new(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b").unwrap(),
            },
            SecretRule {
                id: "SEC-ASSIGN",
                title: "Secret, mot de passe ou clé API assigné en dur",
                severity: Severity::High,
                pattern: Regex::new(r#"(?i)\b(api_key|apikey|secret_key|client_secret|db_password|password|passwd|jwt_secret|private_token)\b\s*[:=]\s*["'][^"'\s]{8,}["']"#).unwrap(),
            },
            SecretRule {
                id: "SEC-CONNSTR",
                title: "Chaîne de connexion base de données avec mot de passe intégré",
                severity: Severity::High,
                pattern: Regex::new(r"(?i)(postgres|postgresql|mysql|mongodb|redis)://[^:\s]+:[^@\s]{4,}@").unwrap(),
            },
        ]
    })
}

/// Masque systématiquement les valeurs sensibles avant tout stockage, affichage ou envoi au LLM.
pub fn redact_secret(line: &str) -> String {
    let mut masked = line.trim().to_string();

    let quoted_val = Regex::new(r#"(["'])([^"'\s]{8,})(["'])"#).unwrap();
    masked = quoted_val
        .replace_all(&masked, |caps: &regex::Captures| {
            let val = &caps[2];
            format!("{}{}{}", &caps[1], mask_token(val), &caps[3])
        })
        .to_string();

    let token_rx = Regex::new(r"\b(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b").unwrap();
    masked = token_rx
        .replace_all(&masked, |caps: &regex::Captures| mask_token(&caps[1]))
        .to_string();

    let conn_rx = Regex::new(r"(://[^:\s]+:)([^@\s]{4,})(@)").unwrap();
    masked = conn_rx.replace_all(&masked, "$1***REDACTED***$3").to_string();

    if masked.chars().count() > 160 {
        let mut s: String = masked.chars().take(157).collect();
        s.push_str("...");
        s
    } else {
        masked
    }
}

fn mask_token(val: &str) -> String {
    let chars: Vec<char> = val.chars().collect();
    if chars.len() <= 6 {
        return "***REDACTED***".to_string();
    }
    let prefix: String = chars.iter().take(3).collect();
    let suffix: String = chars.iter().rev().take(2).collect::<Vec<_>>().into_iter().rev().collect();
    format!("{}***REDACTED***{}", prefix, suffix)
}

pub fn scan_file(rel_path: &str, content: &str, counter: &mut usize) -> Vec<Finding> {
    let mut out = Vec::new();
    if rel_path.ends_with("secrets.rs") {
        return out;
    }

    let is_env_example = rel_path.ends_with(".env.example") || rel_path.ends_with(".env.sample");
    if is_env_example {
        return out;
    }

    for (idx, line) in content.lines().enumerate() {
        let line_no = idx + 1;
        let lower = line.to_ascii_lowercase();
        if lower.contains("example") || lower.contains("changeme") || lower.contains("placeholder") || lower.contains("redacted") {
            continue;
        }

        for rule in get_rules() {
            if rule.pattern.is_match(line) {
                let id = format!("{}-{:03}", rule.id, *counter);
                *counter += 1;
                out.push(Finding {
                    id,
                    category: "Secrets".to_string(),
                    severity: rule.severity,
                    title: rule.title.to_string(),
                    description: "Un secret potentiel a été détecté dans le code source ou la configuration. Il a été automatiquement masqué.".to_string(),
                    file: rel_path.to_string(),
                    line: line_no,
                    snippet: redact_secret(line),
                    owasp: "A02 / A07: Cryptographic & Auth Failures".to_string(),
                    cwe: "CWE-798".to_string(),
                    remediation: "Révoquer et renouveler immédiatement ce secret, puis le déplacer dans un coffre-fort ou des variables d'environnement hors dépôt Git.".to_string(),
                    tool: "Aegis-Secrets".to_string(),
                });
            }
        }
    }

    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn redacts_detected_secrets_completely() {
        let secret_val = "SuperSecretToken987654321";
        let sample = format!("api_key = \"{}\"\n", secret_val);
        let mut cnt = 1;
        let findings = scan_file("src/settings.py", &sample, &mut cnt);
        assert_eq!(findings.len(), 1);
        assert!(findings[0].snippet.contains("***REDACTED***"));
        assert!(!findings[0].snippet.contains(secret_val));
    }
}
