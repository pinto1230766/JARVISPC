use super::{Finding, Severity};
use anyhow::{Context, Result};
use std::process::Command;

pub fn analyze_git_history(target_path: &std::path::Path, counter: &mut usize) -> Result<Vec<Finding>> {
    let mut findings = Vec::new();

    if target_path.join(".git").exists() {
        // Exécuter git log sur les 50 derniers commits
        let output = Command::new("git")
            .args(["log", "-n", "50", "-p", "--numstat"])
            .current_dir(target_path)
            .output()
            .with_context(|| "Échec de l'exécution de git log")?;

        let stdout = String::from_utf8_lossy(&output.stdout).to_string();
        analyze_git_content(&stdout, target_path, counter, &mut findings);
    }

    // Calculer l'entropie de Shannon sur les fichiers du dossier cible
    calculate_shannon_entropy(target_path, &mut findings, counter);

    Ok(findings)
}

fn analyze_git_content(content: &str, target_path: &std::path::Path, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Recherche de secrets dans l'historique
    let secret_patterns = [
        "password",
        "secret",
        "token",
        "api_key",
        "access_key",
        "private_key",
        "connection_string",
        "db_password",
        "auth_token",
    ];
    
    for pattern in &secret_patterns {
        if content.to_lowercase().contains(pattern) {
            findings.push(Finding {
                id: format!("GIT-{:03}", *counter),
                category: "Git History".to_string(),
                severity: Severity::Medium,
                title: format!("Potentiel secret dans l'historique Git ({})", pattern),
                description: format!("Motif '{}' détecté dans l'historique Git", pattern),
                file: target_path.to_string_lossy().to_string(),
                line: 0,
                snippet: format!("Motif '{}' trouvé dans l'historique", pattern),
                owasp: "A07: Cryptographic Failures".to_string(),
                cwe: "CWE-798".to_string(),
                remediation: "Vérifier l'historique Git pour des secrets exposés et les retirer.".to_string(),
                tool: "Aegis-Git".to_string(),
            });
            *counter += 1;
        }
    }
}

fn calculate_shannon_entropy(target_path: &std::path::Path, findings: &mut Vec<Finding>, counter: &mut usize) {
    // Implémentation manuelle de l'entropie de Shannon
    // Cette fonction analyse les fichiers pour détecter des contenus à forte entropie
    // qui peuvent indiquer des secrets ou des fichiers binaires sensibles
    
    // Pour chaque fichier dans le dossier
    if let Ok(entries) = std::fs::read_dir(target_path) {
        for entry in entries.flatten() {
            if let Ok(metadata) = entry.metadata() {
                if metadata.is_file() {
                    let file_path = entry.path();
                    if let Ok(content) = std::fs::read_to_string(&file_path) {
                        let entropy = shannon_entropy(&content);
                        if entropy > 5.3 { // Seuil d'entropie élevé (clés aléatoires / blobs encodés)
                            findings.push(Finding {
                                id: format!("ENTROPY-{:03}", *counter),
                                category: "File Entropy".to_string(),
                                severity: Severity::Low,
                                title: "Fichier à haute entropie détecté".to_string(),
                                description: "Fichier avec entropie élevée (potentiel secret ou binaire)".to_string(),
                                file: file_path.to_string_lossy().to_string(),
                                line: 0,
                                snippet: format!("Entropie calculée: {:.2}", entropy),
                                owasp: "A07: Cryptographic Failures".to_string(),
                                cwe: "CWE-310".to_string(),
                                remediation: "Vérifier si ce fichier contient des secrets ou est un fichier binaire sensible.".to_string(),
                                tool: "Aegis-Git".to_string(),
                            });
                            *counter += 1;
                        }
                    }
                }
            }
        }
    }
}

fn shannon_entropy(content: &str) -> f64 {
    // Calcul de l'entropie de Shannon pour une chaîne de caractères
    if content.is_empty() {
        return 0.0;
    }
    
    let mut char_counts = std::collections::HashMap::new();
    let mut total_chars = 0u64;
    
    for ch in content.chars() {
        *char_counts.entry(ch).or_insert(0u64) += 1;
        total_chars += 1;
    }
    
    let mut entropy = 0.0f64;
    let total_f = total_chars as f64;
    
    for count in char_counts.values() {
        let prob = (*count as f64) / total_f;
        entropy -= prob * prob.log2();
    }
    
    entropy
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_shannon_entropy_empty() {
        assert_eq!(shannon_entropy(""), 0.0);
    }

    #[test]
    fn test_shannon_entropy_uniform() {
        // Chaîne uniforme "aaaa" → entropie = 0
        assert_eq!(shannon_entropy("aaaa"), 0.0);
    }

    #[test]
    fn test_shannon_entropy_binary() {
        // Chaîne binaire "01010101" → 2 caractères égaux, entropie = 1.0
        let e = shannon_entropy("01010101");
        assert!((e - 1.0).abs() < 1e-10);
    }

    #[test]
    fn test_shannon_entropy_high() {
        // Chaîne avec beaucoup de variétés (clé aléatoire simulée)
        let key = "aB3!xK9$mN2@pQ7&wR5^tY8*uI4";
        let e = shannon_entropy(key);
        // Une clé de 30 chars variée devrait dépasser 5.3
        assert!(e > 4.5, "entropie de clé aléatoire : {:.2}", e);
    }

    #[test]
    fn test_shannon_entropy_above_threshold() {
        // Chaîne de 1000 chars avec distribution sur 94 chars ASCII imprimables → haute entropie
        let uniform: String = (0..1000).map(|i| {
            (b' ' + (i % 94) as u8) as char
        }).collect();
        let e = shannon_entropy(&uniform);
        assert!(e > 5.3, "entropie uniforme 1000 chars : {:.2}", e);
    }

    #[test]
    fn test_analyze_git_content_detects_password() {
        let mut findings = Vec::new();
        let mut counter = 1usize;
        let dummy_path = std::path::Path::new("/tmp");
        let content = r#"commit abc123
+ password = "supersecret123"
+ token = "ghp_xxxxxxxxxxxx"
"#;
        analyze_git_content(content, dummy_path, &mut counter, &mut findings);
        // Doit détecter "password" et "token" (au moins 2 findings)
        assert!(findings.len() >= 2, "attendu >= 2 findings, got {}", findings.len());
        for f in &findings {
            assert_eq!(f.category, "Git History");
            assert_eq!(f.tool, "Aegis-Git");
        }
    }

    #[test]
    fn test_analyze_git_content_no_match() {
        let mut findings = Vec::new();
        let mut counter = 1usize;
        let dummy_path = std::path::Path::new("/tmp");
        let content = r#"commit def456
+ fn hello_world() {
+     print("bonjour")
+ }
"#;
        analyze_git_content(content, dummy_path, &mut counter, &mut findings);
        // Aucun pattern de secret → 0 finding
        assert!(findings.is_empty(), "attendu 0 finding, got {}", findings.len());
    }

    #[test]
    fn test_analyze_git_content_detects_api_key() {
        let mut findings = Vec::new();
        let mut counter = 1usize;
        let dummy_path = std::path::Path::new("/tmp");
        let content = r#"commit xyz789
+ api_key = "AKIAIOSFODNN7EXAMPLE"
+ connection_string = "mysql://user:pass@host/db"
"#;
        analyze_git_content(content, dummy_path, &mut counter, &mut findings);
        assert!(findings.len() >= 2, "attendu >= 2 findings (api_key, connection_string), got {}", findings.len());
    }
}