use super::{Finding, Severity};

pub fn scan_file(file_path: &str, content: &str, counter: &mut usize) -> Vec<Finding> {
    let mut findings = Vec::new();
    
    // Vérification des formats Terraform
    if file_path.ends_with(".tf") || file_path.ends_with(".tf.json") {
        check_terraform_file(content, file_path, counter, &mut findings);
    }
    
    // Vérification des formats Bicep
    if file_path.ends_with(".bicep") {
        check_bicep_file(content, file_path, counter, &mut findings);
    }
    
    // Vérification des formats Helm
    if file_path.ends_with(".yaml") || file_path.ends_with(".yml") {
        check_helm_file(content, file_path, counter, &mut findings);
    }
    
    findings
}

fn check_terraform_file(content: &str, file_path: &str, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Vérification de la présence de ressources sensibles
    if content.contains("resource \"aws_s3_bucket") {
        findings.push(Finding {
            id: format!("IAC-{:03}", *counter),
            category: "Terraform Security".to_string(),
            severity: Severity::Medium,
            title: "S3 Bucket Configuration".to_string(),
            description: "Configuration S3 Bucket dans Terraform".to_string(),
            file: file_path.to_string(),
            line: 0,
            snippet: "aws_s3_bucket resource".to_string(),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Vérifier les configurations S3 Bucket pour éviter les accès publics.".to_string(),
            tool: "Aegis-IaC".to_string(),
        });
        *counter += 1;
    }
    
    // Vérification de la configuration des IAM
    if content.contains("resource \"aws_iam") {
        findings.push(Finding {
            id: format!("IAC-{:03}", *counter),
            category: "IAM Configuration".to_string(),
            severity: Severity::Medium,
            title: "IAM Resource Configuration".to_string(),
            description: "Configuration IAM dans Terraform".to_string(),
            file: file_path.to_string(),
            line: 0,
            snippet: "aws_iam resource".to_string(),
            owasp: "A01: Broken Access Control".to_string(),
            cwe: "CWE-639".to_string(),
            remediation: "Vérifier les permissions IAM pour éviter les accès trop permissifs.".to_string(),
            tool: "Aegis-IaC".to_string(),
        });
        *counter += 1;
    }
    
    // Vérification des clés d'API sensibles
    if content.contains("aws_access_key") {
        findings.push(Finding {
            id: format!("IAC-{:03}", *counter),
            category: "Secrets Management".to_string(),
            severity: Severity::High,
            title: "Sensitive API Keys".to_string(),
            description: "Clés d'API sensibles dans Terraform".to_string(),
            file: file_path.to_string(),
            line: 0,
            snippet: "aws_access_key".to_string(),
            owasp: "A07: Cryptographic Failures".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Utiliser des variables de secrets ou des services de gestion des secrets.".to_string(),
            tool: "Aegis-IaC".to_string(),
        });
        *counter += 1;
    }
}

fn check_bicep_file(content: &str, file_path: &str, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Vérification des ressources Azure
    if content.contains("resource") && content.contains("Microsoft.Storage") {
        findings.push(Finding {
            id: format!("IAC-{:03}", *counter),
            category: "Azure Storage".to_string(),
            severity: Severity::Medium,
            title: "Azure Storage Configuration".to_string(),
            description: "Configuration Azure Storage dans Bicep".to_string(),
            file: file_path.to_string(),
            line: 0,
            snippet: "Microsoft.Storage resource".to_string(),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Vérifier les configurations Azure Storage pour éviter les accès publics.".to_string(),
            tool: "Aegis-IaC".to_string(),
        });
        *counter += 1;
    }
    
    // Vérification des identifiants
    if content.contains("keyVault") {
        findings.push(Finding {
            id: format!("IAC-{:03}", *counter),
            category: "Key Vault Usage".to_string(),
            severity: Severity::Medium,
            title: "Key Vault Usage".to_string(),
            description: "Utilisation de Key Vault dans Bicep".to_string(),
            file: file_path.to_string(),
            line: 0,
            snippet: "keyVault resource".to_string(),
            owasp: "A07: Cryptographic Failures".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Utiliser Key Vault pour gérer les secrets Azure.".to_string(),
            tool: "Aegis-IaC".to_string(),
        });
        *counter += 1;
    }
}

fn check_helm_file(content: &str, file_path: &str, counter: &mut usize, findings: &mut Vec<Finding>) {
    // Vérification des configurations Helm
    if content.contains("apiVersion") && content.contains("helm") {
        findings.push(Finding {
            id: format!("IAC-{:03}", *counter),
            category: "Helm Configuration".to_string(),
            severity: Severity::Low,
            title: "Helm Chart Configuration".to_string(),
            description: "Configuration Helm Chart".to_string(),
            file: file_path.to_string(),
            line: 0,
            snippet: "Helm chart".to_string(),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Vérifier les configurations Helm pour éviter les paramètres sensibles.".to_string(),
            tool: "Aegis-IaC".to_string(),
        });
        *counter += 1;
    }
    
    // Vérification de la gestion des secrets
    if content.contains("secret") {
        findings.push(Finding {
            id: format!("IAC-{:03}", *counter),
            category: "Secrets Management".to_string(),
            severity: Severity::Medium,
            title: "Secrets in Helm".to_string(),
            description: "Utilisation de secrets dans Helm".to_string(),
            file: file_path.to_string(),
            line: 0,
            snippet: "secret resource".to_string(),
            owasp: "A07: Cryptographic Failures".to_string(),
            cwe: "CWE-798".to_string(),
            remediation: "Utiliser des secrets chiffrés dans Helm Charts.".to_string(),
            tool: "Aegis-IaC".to_string(),
        });
        *counter += 1;
    }
}

// Fonction utilitaire pour ajouter un finding (comme demandé dans les instructions)
#[allow(dead_code)]
pub fn push_finding(
    findings: &mut Vec<Finding>,
    id: &str,
    category: &str,
    severity: Severity,
    title: &str,
    description: &str,
    file: &str,
    line: usize,
    snippet: &str,
    owasp: &str,
    cwe: &str,
    remediation: &str,
    tool: &str,
    counter: &mut usize,
) {
    findings.push(Finding {
        id: format!("{}-{:03}", id, *counter),
        category: category.to_string(),
        severity,
        title: title.to_string(),
        description: description.to_string(),
        file: file.to_string(),
        line,
        snippet: snippet.to_string(),
        owasp: owasp.to_string(),
        cwe: cwe.to_string(),
        remediation: remediation.to_string(),
        tool: tool.to_string(),
    });
    *counter += 1;
}