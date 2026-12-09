use super::{trim_snippet, Finding, Severity};
use std::path::Path;

pub fn scan_file(
    full_path: &Path,
    rel_path: &str,
    content: &str,
    counter: &mut usize,
) -> Vec<Finding> {
    let mut out = Vec::new();
    let file_name = full_path
        .file_name()
        .and_then(|n| n.to_str())
        .map(|s| s.to_ascii_lowercase())
        .unwrap_or_default();

    let parent = full_path.parent();

    match file_name.as_str() {
        "package.json" => {
            if let Some(dir) = parent {
                let has_lock = dir.join("package-lock.json").exists()
                    || dir.join("pnpm-lock.yaml").exists()
                    || dir.join("yarn.lock").exists()
                    || dir.join("bun.lockb").exists();
                if !has_lock {
                    push_dep_finding(
                        &mut out,
                        counter,
                        "DEP-NOLOCK-NPM",
                        Severity::Medium,
                        "Absence de lockfile Node.js (package-lock.json / pnpm-lock / yarn.lock)",
                        rel_path,
                        1,
                        "package.json",
                        "Générer et commiter un lockfile pour garantir l'intégrité des builds et activer 'npm ci' / 'osv-scanner'.",
                    );
                }
            }
            check_wildcard_and_http(rel_path, content, counter, &mut out);
        }
        "cargo.toml" => {
            if let Some(dir) = parent {
                if !dir.join("Cargo.lock").exists() {
                    push_dep_finding(
                        &mut out,
                        counter,
                        "DEP-NOLOCK-CARGO",
                        Severity::Low,
                        "Absence de Cargo.lock à côté de Cargo.toml",
                        rel_path,
                        1,
                        "Cargo.toml",
                        "Pour un binaire applicatif, versionner Cargo.lock afin de figer les dépendances et auditer avec cargo-audit.",
                    );
                }
            }
            check_wildcard_and_http(rel_path, content, counter, &mut out);
        }
        "requirements.txt" => {
            for (idx, line) in content.lines().enumerate() {
                let t = line.trim();
                if t.is_empty() || t.starts_with('#') || t.starts_with('-') {
                    continue;
                }
                if !t.contains("==") {
                    push_dep_finding(
                        &mut out,
                        counter,
                        "DEP-PY-UNPINNED",
                        Severity::Low,
                        "Dépendance Python non épinglée exactement ('==')",
                        rel_path,
                        idx + 1,
                        t,
                        "Épingler les versions exactes (ou utiliser pip-compile / poetry.lock / uv.lock) avec vérification de hash.",
                    );
                }
            }
        }
        "composer.json" | "go.mod" | "pom.xml" | "pyproject.toml" => {
            check_wildcard_and_http(rel_path, content, counter, &mut out);
        }
        _ => {}
    }

    out
}

fn check_wildcard_and_http(
    rel_path: &str,
    content: &str,
    counter: &mut usize,
    out: &mut Vec<Finding>,
) {
    for (idx, line) in content.lines().enumerate() {
        let lower = line.trim().to_ascii_lowercase();
        if lower.contains("http://") && !lower.contains("127.0.0.1") && !lower.contains("localhost") {
            push_dep_finding(
                out,
                counter,
                "DEP-INSECURE-HTTP",
                Severity::High,
                "Source de dépendance ou URL en HTTP non chiffré",
                rel_path,
                idx + 1,
                line,
                "Basculer impérativement vers HTTPS avec vérification d'intégrité.",
            );
        }
        if lower.contains("\"*\"") || lower.contains("\"latest\"") {
            push_dep_finding(
                out,
                counter,
                "DEP-WILDCARD",
                Severity::Medium,
                "Version de dépendance non bornée ('*' ou 'latest')",
                rel_path,
                idx + 1,
                line,
                "Spécifier une plage SemVer maîtrisée et verrouillée dans un lockfile.",
            );
        }
    }
}

fn push_dep_finding(
    out: &mut Vec<Finding>,
    counter: &mut usize,
    code: &str,
    severity: Severity,
    title: &str,
    file: &str,
    line: usize,
    snippet: &str,
    remediation: &str,
) {
    let id = format!("{}-{:03}", code, *counter);
    *counter += 1;
    out.push(Finding {
        id,
        category: "Supply Chain / Dépendances".to_string(),
        severity,
        title: title.to_string(),
        description: "Risque d'intégrité ou de reproductibilité sur la chaîne logistique logicielle.".to_string(),
        file: file.to_string(),
        line,
        snippet: trim_snippet(snippet),
        owasp: "A06: Vulnerable & Outdated Components".to_string(),
        cwe: "CWE-1104 / CWE-829".to_string(),
        remediation: remediation.to_string(),
        tool: "Aegis-SupplyChain".to_string(),
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;
    use tempfile::TempDir;

    fn make_temp_file(name: &str, content: &str) -> (TempDir, std::path::PathBuf) {
        let dir = TempDir::new().unwrap();
        let path = dir.path().join(name);
        std::fs::File::create(&path).unwrap().write_all(content.as_bytes()).unwrap();
        (dir, path)
    }

    #[test]
    fn test_scan_cargo_toml_no_lock() {
        let (_dir, path) = make_temp_file("Cargo.toml", "[package]\nname = \"my-app\"\n");
        let _parent = path.parent().unwrap();
        let rel_path = "Cargo.toml";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 1);
        assert!(findings[0].id.starts_with("DEP-NOLOCK-CARGO"));
        assert_eq!(findings[0].severity, Severity::Low);
    }

    #[test]
    fn test_scan_cargo_toml_with_lock() {
        let dir = TempDir::new().unwrap();
        let cargo_toml = dir.path().join("Cargo.toml");
        std::fs::File::create(&cargo_toml).unwrap().write_all(b"[package]\nname = \"my-app\"\n").unwrap();
        std::fs::File::create(dir.path().join("Cargo.lock")).unwrap().write_all(b"").unwrap();
        let rel_path = "Cargo.toml";
        let content = std::fs::read_to_string(&cargo_toml).unwrap();
        let mut counter = 0;
        let findings = scan_file(&cargo_toml, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 0);
    }

    #[test]
    fn test_scan_package_json_no_lock() {
        let (_dir, path) = make_temp_file("package.json", r#"{"name": "my-app"}"#);
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 1);
        assert!(findings[0].id.starts_with("DEP-NOLOCK-NPM"));
        assert_eq!(findings[0].severity, Severity::Medium);
    }

    #[test]
    fn test_scan_package_json_with_lock() {
        let dir = TempDir::new().unwrap();
        let pkg_json = dir.path().join("package.json");
        std::fs::File::create(&pkg_json).unwrap().write_all(b"{}").unwrap();
        std::fs::File::create(dir.path().join("package-lock.json")).unwrap().write_all(b"{}").unwrap();
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&pkg_json).unwrap();
        let mut counter = 0;
        let findings = scan_file(&pkg_json, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 0);
    }

    #[test]
    fn test_scan_requirements_pinned() {
        let (_dir, path) = make_temp_file(
            "requirements.txt",
            "flask==3.0.0\nrequests==2.31.0\nnumpy==1.26.0\n",
        );
        let rel_path = "requirements.txt";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 0);
    }

    #[test]
    fn test_scan_requirements_unpinned() {
        let (_dir, path) = make_temp_file(
            "requirements.txt",
            "flask==3.0.0\nrequests>=2.0\nnumpy\n",
        );
        let rel_path = "requirements.txt";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 2);
        assert!(findings[0].id.starts_with("DEP-PY-UNPINNED"));
        assert_eq!(findings[0].severity, Severity::Low);
    }

    #[test]
    fn test_scan_requirements_comments_and_blanks() {
        let (_dir, path) = make_temp_file(
            "requirements.txt",
            "# This is a comment\n\nflask==3.0.0\n\n--index-url https://pypi.org/simple\n",
        );
        let rel_path = "requirements.txt";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 0);
    }

    #[test]
    fn test_scan_http_in_deps() {
        let (_dir, path) = make_temp_file(
            "package.json",
            r#"{"dependencies": {"my-lib": "http://example.com/lib.tar.gz"}}"#,
        );
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        let http_findings: Vec<_> = findings.iter().filter(|f| f.id.contains("DEP-INSECURE-HTTP")).collect();
        assert!(http_findings.len() >= 1);
        assert_eq!(http_findings[0].severity, Severity::High);
    }

    #[test]
    fn test_scan_http_local_ignored() {
        let (_dir, path) = make_temp_file(
            "package.json",
            r#"{"dependencies": {"local": "http://localhost:3000/lib.tar.gz"}}"#,
        );
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        let http_findings: Vec<_> = findings.iter().filter(|f| f.id.contains("DEP-INSECURE-HTTP")).collect();
        assert_eq!(http_findings.len(), 0);
    }

    #[test]
    fn test_scan_wildcard_version() {
        let (_dir, path) = make_temp_file(
            "package.json",
            r#"{"dependencies": {"my-lib": "*"}}"#,
        );
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        let wildcard_findings: Vec<_> = findings.iter().filter(|f| f.id.contains("DEP-WILDCARD")).collect();
        assert!(wildcard_findings.len() >= 1);
        assert_eq!(wildcard_findings[0].severity, Severity::Medium);
    }

    #[test]
    fn test_scan_latest_version() {
        let (_dir, path) = make_temp_file(
            "package.json",
            r#"{"dependencies": {"my-lib": "latest"}}"#,
        );
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        let wildcard_findings: Vec<_> = findings.iter().filter(|f| f.id.contains("DEP-WILDCARD")).collect();
        assert!(wildcard_findings.len() >= 1);
    }

    #[test]
    fn test_scan_yarn_lock_suppresses_nolock() {
        let dir = TempDir::new().unwrap();
        let pkg_json = dir.path().join("package.json");
        std::fs::File::create(&pkg_json).unwrap().write_all(b"{}").unwrap();
        std::fs::File::create(dir.path().join("yarn.lock")).unwrap().write_all(b"## yarn lockfile").unwrap();
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&pkg_json).unwrap();
        let mut counter = 0;
        let findings = scan_file(&pkg_json, rel_path, &content, &mut counter);
        let nolock: Vec<_> = findings.iter().filter(|f| f.id.contains("NOLOCK")).collect();
        assert_eq!(nolock.len(), 0);
    }

    #[test]
    fn test_scan_pnpm_lock_suppresses_nolock() {
        let dir = TempDir::new().unwrap();
        let pkg_json = dir.path().join("package.json");
        std::fs::File::create(&pkg_json).unwrap().write_all(b"{}").unwrap();
        std::fs::File::create(dir.path().join("pnpm-lock.yaml")).unwrap().write_all(b"lockfileVersion: 6.0").unwrap();
        let rel_path = "package.json";
        let content = std::fs::read_to_string(&pkg_json).unwrap();
        let mut counter = 0;
        let findings = scan_file(&pkg_json, rel_path, &content, &mut counter);
        let nolock: Vec<_> = findings.iter().filter(|f| f.id.contains("NOLOCK")).collect();
        assert_eq!(nolock.len(), 0);
    }

    #[test]
    fn test_scan_composer_json() {
        let (_dir, path) = make_temp_file("composer.json", r#"{"require": {"php": "http://example.com/shellshock"}}"#);
        let rel_path = "composer.json";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        let http_findings: Vec<_> = findings.iter().filter(|f| f.id.contains("DEP-INSECURE-HTTP")).collect();
        assert!(http_findings.len() >= 1);
    }

    #[test]
    fn test_scan_unknown_file() {
        let (_dir, path) = make_temp_file("random.txt", "some content");
        let rel_path = "random.txt";
        let content = std::fs::read_to_string(&path).unwrap();
        let mut counter = 0;
        let findings = scan_file(&path, rel_path, &content, &mut counter);
        assert_eq!(findings.len(), 0);
    }
}
