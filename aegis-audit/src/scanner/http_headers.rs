use super::{Finding, Severity};
use anyhow::{anyhow, Result};
use std::time::Duration;

/// UA browser-clone pour le mode furtif (masque l'identité de l'outil).
const STEALTH_UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36";

/// Valide qu'une URL commence par http:// ou https://.
fn validate_http_url(url: &str) -> bool {
    let url = url.trim();
    url.starts_with("http://") || url.starts_with("https://")
}

/// Analyse passive des en-têtes HTTP de sécurité d'une URL cible autorisée.
/// En mode stealth, l'User-Agent est cloné d'un navigateur Chrome pour éviter
/// que la cible ne détecte l'outil AegisAudit (`reqwest/*` est remplacé).
pub async fn scan_http_headers(target_url: &str, stealth_mode: bool) -> Result<Vec<Finding>> {
    let url = target_url.trim();
    if !validate_http_url(url) {
        return Err(anyhow!("URL invalide : doit commencer par http:// ou https://"));
    }

    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(6))
        .user_agent(if stealth_mode { STEALTH_UA } else { "AegisAudit-HTTP-Scanner/1.0" })
        .build()?;

    let resp = client.get(url).send().await?;
    let headers = resp.headers();

    let mut findings = Vec::new();
    let mut counter = 1usize;

    let critical_headers = [
        ("strict-transport-security", "Strict-Transport-Security (HSTS)", Severity::High, "Force l'utilisation de HTTPS et protège contre le downgrade TLS."),
        ("content-security-policy", "Content-Security-Policy (CSP)", Severity::High, "Réduit fortement les risques d'exécution XSS et d'injection de contenu."),
        ("x-content-type-options", "X-Content-Type-Options", Severity::Medium, "Empêche le navigateur de deviner le type MIME (nosniff)."),
        ("x-frame-options", "X-Frame-Options", Severity::Medium, "Protège contre le clickjacking (détournement de clic via iframe)."),
        ("referrer-policy", "Referrer-Policy", Severity::Low, "Limite la fuite d'URLs sensibles via l'en-tête Referer."),
        ("permissions-policy", "Permissions-Policy", Severity::Low, "Restreint l'accès aux API sensibles du navigateur (caméra, micro, géolocalisation)."),
    ];

    for (key, label, sev, desc) in critical_headers {
        if !headers.contains_key(key) {
            findings.push(Finding {
                id: format!("HTTP-{:03}", counter),
                category: "En-têtes HTTP".to_string(),
                severity: sev,
                title: format!("En-tête de sécurité manquant : {}", label),
                description: desc.to_string(),
                file: url.to_string(),
                line: 0,
                snippet: format!("GET {} -> {} absent", url, label),
                owasp: "A05: Security Misconfiguration".to_string(),
                cwe: "CWE-693".to_string(),
                remediation: format!("Configurer le serveur web pour renvoyer l'en-tête '{}'.", label),
                tool: "Aegis-HTTP".to_string(),
            });
            counter += 1;
        }
    }

    if let Some(srv) = headers.get("server").and_then(|v| v.to_str().ok()) {
        findings.push(Finding {
            id: format!("HTTP-{:03}", counter),
            category: "En-têtes HTTP".to_string(),
            severity: Severity::Info,
            title: format!("En-tête Server exposé ({})", srv),
            description: "L'en-tête Server révèle l'identité ou la version du serveur web.".to_string(),
            file: url.to_string(),
            line: 0,
            snippet: format!("Server: {}", srv),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-200".to_string(),
            remediation: "Masquer ou supprimer l'en-tête Server en production.".to_string(),
            tool: "Aegis-HTTP".to_string(),
        });
        counter += 1;
    }

    if let Some(xpb) = headers.get("x-powered-by").and_then(|v| v.to_str().ok()) {
        findings.push(Finding {
            id: format!("HTTP-{:03}", counter),
            category: "En-têtes HTTP".to_string(),
            severity: Severity::Low,
            title: format!("En-tête X-Powered-By exposé ({})", xpb),
            description: "Révèle la pile technologique du backend.".to_string(),
            file: url.to_string(),
            line: 0,
            snippet: format!("X-Powered-By: {}", xpb),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-200".to_string(),
            remediation: "Désactiver X-Powered-By dans la configuration du framework ou du reverse-proxy.".to_string(),
            tool: "Aegis-HTTP".to_string(),
        });
    }

    Ok(findings)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_validate_http_url_no_scheme() {
        assert!(!validate_http_url("example.com"));
        assert!(!validate_http_url("ftp://example.com"));
        assert!(!validate_http_url(""));
        assert!(!validate_http_url("   "));
    }

    #[test]
    fn test_validate_http_url_valid() {
        assert!(validate_http_url("http://example.com"));
        assert!(validate_http_url("https://example.com"));
        assert!(validate_http_url("  https://example.com  "));
    }

    #[test]
    fn test_scan_http_headers_invalid_url_no_scheme() {
        // La validation synchrone rejette d'abord
        assert!(!validate_http_url("example.com"));
        assert!(!validate_http_url("ftp://example.com"));
    }

    #[test]
    fn test_scan_http_headers_empty_url() {
        assert!(!validate_http_url(""));
        assert!(!validate_http_url("   "));
    }
}
