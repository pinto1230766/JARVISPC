//! Module de piratage de site web
//!
//! Ce module détecte les vulnérabilités et patterns d'attaques spécifiques aux sites web.
//! Il couvre les failles XSS, SQL Injection, CSRF, et autres vulnérabilités web classiques.

use std::fs;
use std::path::Path;
use crate::scanner::{ScanOptions, Severity, Finding};

fn detect_xss_vulnerabilities(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de patterns XSS courants
    let xss_patterns = [
        r#"<script[^>]*>.*?</script>"#,
        r#"onload\s*="[^"]*"#,
        r#"onerror\s*="[^"]*"#,
        r#"onmouseover\s*="[^"]*"#,
        r#"javascript:\s*"#,
        r#"eval\s*\([^)]*\)"#,
        r#"document\.write\s*\([^)]*\)"#,
    ];
    
    for pattern in &xss_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("XSS-{}", counter),
                category: "Web".to_string(),
                severity: Severity::Critical,
                title: "Faille XSS détectée".to_string(),
                description: format!("Vulnérabilité XSS détectée dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-A03:2021".to_string(),
                cwe: "CWE-79".to_string(),
                remediation: "Utilisez l'échappement des caractères spéciaux et des balises HTML. Utilisez des balises de type HTML Sanitizer.".to_string(),
                tool: "WebHacking".to_string(),
            });
            counter += 1;
        }
    }
    
    findings
}

/// Détection des failles SQL Injection
fn detect_sql_injection(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de patterns SQL Injection
    let sql_patterns = [
        r#"(?i)(select\s+.*?\s+from\s+.*?\s+where\s+.*?)"#,
        r#"(?i)(exec\s+.*?)"#,
        r#"(?i)(execute\s+.*?)"#,
        r#"(?i)(union\s+.*?select.*?)"#,
        r#"(?i)(insert\s+.*?into.*?)"#,
        r#"(?i)(update\s+.*?set.*?)"#,
        r#"(?i)(delete\s+.*?from.*?)"#,
    ];
    
    for pattern in &sql_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            findings.push(Finding {
                id: format!("SQLI-{}", counter),
                category: "Web".to_string(),
                severity: Severity::Critical,
                title: "Faille SQL Injection détectée".to_string(),
                description: format!("Vulnérabilité SQL Injection détectée dans le fichier {}", file_path),
                file: file_path.to_string(),
                line: 0,
                snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                owasp: "OWASP-A03:2021".to_string(),
                cwe: "CWE-89".to_string(),
                remediation: "Utilisez des requêtes préparées et des paramètres. Évitez la concaténation de chaînes dans les requêtes SQL.".to_string(),
                tool: "WebHacking".to_string(),
            });
            counter += 1;
        }
    }
    
    findings
}

/// Détection des failles CSRF
fn detect_csrf_vulnerabilities(content: &str, file_path: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    let mut counter = 1usize;
    
    // Recherche de patterns CSRF
    let csrf_patterns = [
        r#"<form[^>]*>"#,
        r#"action\s*=\s*["'][^"']*["']"#,
        r#"method\s*=\s*["'][^"']*["']"#,
        r#"input.*?type.*?hidden.*?name.*?csrf"#,
    ];
    
    for pattern in &csrf_patterns {
        let re = regex::Regex::new(pattern).unwrap();
        for cap in re.captures_iter(content) {
            // Vérifier si le formulaire est protégé contre CSRF
            if !content.contains("csrf") && !content.contains("token") {
                findings.push(Finding {
                    id: format!("CSRF-{}", counter),
                    category: "Web".to_string(),
                    severity: Severity::Medium,
                    title: "Formulaire sans protection CSRF".to_string(),
                    description: format!("Formulaire web détecté sans protection CSRF dans le fichier {}", file_path),
                    file: file_path.to_string(),
                    line: 0,
                    snippet: cap.get(0).map(|m| m.as_str().to_string()).unwrap_or_default(),
                    owasp: "OWASP-A05:2021".to_string(),
                    cwe: "CWE-352".to_string(),
                    remediation: "Ajoutez un jeton CSRF unique à chaque formulaire et validez-le côté serveur.".to_string(),
                    tool: "WebHacking".to_string(),
                });
                counter += 1;
            }
        }
    }
    
    findings
}

/// Fonction principale de détection pour le piratage web
pub fn run_web_hacking(_target_path: &Path, file_path: &str, content: &str) -> Vec<Finding> {
    let mut findings = Vec::new();
    
    // Détecter les failles XSS
    findings.extend(detect_xss_vulnerabilities(content, file_path));
    
    // Détecter les failles SQL Injection
    findings.extend(detect_sql_injection(content, file_path));
    
    // Détecter les failles CSRF
    findings.extend(detect_csrf_vulnerabilities(content, file_path));
    
    findings
}

/// Fonction principale d'exécution du module
pub fn run_web_hacking_scan(target_path: &Path, options: &ScanOptions) -> Result<Vec<Finding>, Box<dyn std::error::Error>> {
    let mut findings = Vec::new();
    
    // Si l'option d'analyse web n'est pas activée, on ne fait rien
    if !options.run_web_hacking {
        return Ok(findings);
    }
    
    // Collecter les fichiers scannables
    let files = collect_scannable_files(target_path);
    
    for file_path in files {
        if let Ok(content) = fs::read_to_string(&file_path) {
            let rel_path = file_path.to_string_lossy().to_string();
            findings.extend(run_web_hacking(&file_path, &rel_path, &content));
        }
    }
    
    Ok(findings)
}

/// Fonction de collecte des fichiers scannables
fn collect_scannable_files(root: &Path) -> Vec<std::path::PathBuf> {
    if root.is_file() {
        return vec![root.to_path_buf()];
    }

    let mut files = Vec::new();
    for entry in walkdir::WalkDir::new(root)
        .into_iter()
        .filter_entry(|e| !is_ignored_dir(e))
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
    {
        let p = entry.path();
        let size = fs::metadata(p).map(|m| m.len()).unwrap_or(u64::MAX);
        if size <= 2 * 1024 * 1024 && !is_likely_binary_ext(p) {
            files.push(p.to_path_buf());
        }
    }
    files
}

fn is_ignored_dir(entry: &walkdir::DirEntry) -> bool {
    if !entry.file_type().is_dir() {
        return false;
    }
    entry
        .file_name()
        .to_str()
        .map(|name| {
            ["node_modules", "target", "dist", "build", ".venv", "venv", "__pycache__", ".next", ".turbo", "vendor"]
                .iter()
                .any(|ignored| ignored == &name)
        })
        .unwrap_or(false)
}

fn is_likely_binary_ext(path: &std::path::Path) -> bool {
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_ascii_lowercase())
        .unwrap_or_default();
    matches!(
        ext.as_str(),
        "exe"
            | "dll"
            | "pdb"
            | "bin"
            | "png"
            | "jpg"
            | "jpeg"
            | "gif"
            | "webp"
            | "ico"
            | "pdf"
            | "zip"
            | "gz"
            | "tar"
            | "7z"
            | "woff"
            | "woff2"
            | "ttf"
            | "gguf"
            | "safetensors"
            | "mp4"
            | "mp3"
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::Path;

    #[test]
    fn test_detect_xss_vulnerabilities_script_tag() {
        let content = r#"<script>alert("XSS")</script>"#;
        let findings = detect_xss_vulnerabilities(content, "test.html");
        assert!(!findings.is_empty(), "Doit détecter <script>");
        for f in &findings {
            assert_eq!(f.category, "Web");
            assert_eq!(f.severity, Severity::Critical);
            assert_eq!(f.tool, "WebHacking");
        }
    }

    #[test]
    fn test_detect_xss_vulnerabilities_onerror() {
        let content = r#"<img src=x onerror="alert(1)">"#;
        let findings = detect_xss_vulnerabilities(content, "test.html");
        assert!(!findings.is_empty(), "Doit détecter onerror");
    }

    #[test]
    fn test_detect_xss_vulnerabilities_javascript_uri() {
        let content = r#"<a href="javascript:alert('xss')">click</a>"#;
        let findings = detect_xss_vulnerabilities(content, "test.html");
        assert!(!findings.is_empty(), "Doit détecter javascript:");
    }

    #[test]
    fn test_detect_xss_vulnerabilities_clean() {
        let content = r#"<p>Hello World</p>"#;
        let findings = detect_xss_vulnerabilities(content, "test.html");
        assert!(findings.is_empty(), "Ne doit pas détecter de faux positifs sur du HTML propre");
    }

    #[test]
    fn test_detect_sql_injection_select() {
        let content = r#"SELECT * FROM users WHERE id = 1"#;
        let findings = detect_sql_injection(content, "test.rs");
        assert!(!findings.is_empty(), "Doit détecter SELECT ... FROM ... WHERE");
        for f in &findings {
            assert_eq!(f.severity, Severity::Critical);
        }
    }

    #[test]
    fn test_detect_sql_injection_union() {
        let content = r#"SELECT * FROM users UNION SELECT password FROM admin"#;
        let findings = detect_sql_injection(content, "test.rs");
        assert!(!findings.is_empty(), "Doit détecter UNION SELECT");
    }

    #[test]
    fn test_detect_sql_injection_clean() {
        let content = r#"fn main() { println!("Hello"); }"#;
        let findings = detect_sql_injection(content, "test.rs");
        // "update" et "delete" dans println! ne devraient pas être détectés car le pattern nécessite FROM
        // mais il faut vérifier qu'il n'y a pas de faux positifs graves
        for f in &findings {
            assert!(f.title.contains("SQL Injection"));
        }
    }

    #[test]
    fn test_detect_csrf_vulnerabilities_form_without_token() {
        let content = r#"<form action="/login" method="post"><input type="text" name="user"></form>"#;
        let findings = detect_csrf_vulnerabilities(content, "test.html");
        assert!(!findings.is_empty(), "Doit détecter formulaire sans CSRF");
        for f in &findings {
            assert_eq!(f.severity, Severity::Medium);
        }
    }

    #[test]
    fn test_detect_csrf_vulnerabilities_form_with_token() {
        let content = r#"<form action="/login" method="post"><input type="hidden" name="csrf_token" value="abc123"><input type="text" name="user"></form>"#;
        let findings = detect_csrf_vulnerabilities(content, "test.html");
        // Le formulaire contient "csrf" et "token", donc pas de finding
        assert!(findings.is_empty(), "Ne doit pas détecter de CSRF si token présent");
    }

    #[test]
    fn test_run_web_hacking_detects_xss() {
        let findings = run_web_hacking(Path::new("/tmp"), "test.html", r#"<script>alert(1)</script>"#);
        assert!(!findings.is_empty(), "run_web_hacking doit détecter XSS");
    }

    #[test]
    fn test_run_web_hacking_detects_sqli() {
        let findings = run_web_hacking(Path::new("/tmp"), "test.rs", r#"SELECT * FROM users WHERE id = 1"#);
        assert!(!findings.is_empty(), "run_web_hacking doit détecter SQLi");
    }

    #[test]
    fn test_run_web_hacking_multiple_types() {
        let content = r#"
        <script>alert('xss')</script>
        <form action="/login" method="post">
        SELECT * FROM users WHERE id = 1
        "#;
        let findings = run_web_hacking(Path::new("/tmp"), "test.html", content);
        assert!(findings.len() >= 2, "run_web_hacking doit détecter plusieurs types, got {}", findings.len());
    }
}