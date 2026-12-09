use super::{compute_summary, Finding, ScanResult, Severity};
use anyhow::Result;
use serde::Deserialize;
use std::process::Command;

#[derive(Debug, Deserialize)]
struct PsHardeningOutput {
    defender_realtime: Option<bool>,
    defender_av: Option<bool>,
    firewall_disabled_profiles: Vec<String>,
    uac_enabled: Option<u32>,
    smb1_enabled: Option<bool>,
    rdp_enabled: Option<bool>,
    rdp_nla: Option<u32>,
    ps_exec_policy: String,
    exposed_ports: Vec<u16>,
    local_only_ports: Vec<u16>,
    #[serde(default)]
    ntlm_level: Option<u32>,
    #[serde(default)]
    min_password_length: Option<u32>,
    #[serde(default)]
    smb_signing_required: Option<bool>,
}

/// Exécute un audit réel en lecture seule du système Windows (Defender, Pare-feu, UAC, SMBv1, RDP, PowerShell, Ports, NTLM, Mot de passe, Signature SMB).
pub fn run_windows_hardening_audit(workspace_id: &str) -> Result<ScanResult> {
    let mut findings = Vec::new();
    let mut counter = 1usize;

    let ps_script = r#"
$ErrorActionPreference = 'SilentlyContinue'
$mp = Get-MpComputerStatus
$fw = Get-NetFirewallProfile | Where-Object { -not $_.Enabled } | Select-Object -ExpandProperty Name
$uac = (Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' -Name 'EnableLUA').EnableLUA
$smbCfg = Get-SmbServerConfiguration
$smb = if ($smbCfg) { $smbCfg.EnableSMB1Protocol } else { $null }
$smbSign = if ($smbCfg) { $smbCfg.RequireSecuritySignature } else { $null }
$rdpDeny = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server' -Name 'fDenyTSConnections').fDenyTSConnections
$nla = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp' -Name 'UserAuthentication').UserAuthentication
$ntlm = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' -Name 'LmCompatibilityLevel').LmCompatibilityLevel
$netAcc = (net accounts 2>$null) | Where-Object { $_ -match '(?i)(minimum\s+password\s+length|longueur\s+minimale\s+du\s+mot\s+de\s+passe)' } | Select-Object -First 1
$minPwd = if ($netAcc -match ':\s*(\d+)') { [int]$Matches[1] } else { $null }
$ep = (Get-ExecutionPolicy).ToString()
$conns = Get-NetTCPConnection -State Listen
$exposed = @($conns | Where-Object { $_.LocalAddress -eq '0.0.0.0' -or $_.LocalAddress -eq '::' } | Select-Object -ExpandProperty LocalPort -Unique | Sort-Object)
$localOnly = @($conns | Where-Object { $_.LocalAddress -eq '127.0.0.1' -or $_.LocalAddress -eq '::1' } | Select-Object -ExpandProperty LocalPort -Unique | Sort-Object)

[PSCustomObject]@{
  defender_realtime = if ($mp) { [bool]$mp.RealTimeProtectionEnabled } else { $null }
  defender_av = if ($mp) { [bool]$mp.AntivirusEnabled } else { $null }
  firewall_disabled_profiles = @($fw)
  uac_enabled = if ($null -ne $uac) { [int]$uac } else { $null }
  smb1_enabled = if ($null -ne $smb) { [bool]$smb } else { $null }
  rdp_enabled = if ($null -ne $rdpDeny) { ($rdpDeny -eq 0) } else { $null }
  rdp_nla = if ($null -ne $nla) { [int]$nla } else { $null }
  ps_exec_policy = $ep
  exposed_ports = $exposed
  local_only_ports = $localOnly
  ntlm_level = if ($null -ne $ntlm) { [int]$ntlm } else { $null }
  min_password_length = $minPwd
  smb_signing_required = if ($null -ne $smbSign) { [bool]$smbSign } else { $null }
} | ConvertTo-Json -Compress
"#;

    let output = Command::new("powershell")
        .args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script])
        .output()?;

    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let parsed: PsHardeningOutput = serde_json::from_str(&stdout).map_err(|e| {
        anyhow::anyhow!(
            "Impossible de parser la sortie PowerShell ({}) : {}",
            e,
            stdout
        )
    })?;

    // 1. Windows Defender
    match (parsed.defender_av, parsed.defender_realtime) {
        (Some(true), Some(true)) => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Antivirus / EDR".to_string(),
            severity: Severity::Info,
            title: "Windows Defender actif et protection temps réel activée".to_string(),
            description: "La protection antivirus et temps réel de Microsoft Defender fonctionne.".to_string(),
            file: "Get-MpComputerStatus".to_string(),
            line: 0,
            snippet: "AntivirusEnabled = True, RealTimeProtectionEnabled = True".to_string(),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-693".to_string(),
            remediation: "Aucune action requise.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
        _ => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Antivirus / EDR".to_string(),
            severity: Severity::Critical,
            title: "Protection temps réel Windows Defender désactivée ou inaccessible".to_string(),
            description: "Le poste est exposé sans protection temps réel active.".to_string(),
            file: "Get-MpComputerStatus".to_string(),
            line: 0,
            snippet: format!("Antivirus={:?}, RealTime={:?}", parsed.defender_av, parsed.defender_realtime),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-693".to_string(),
            remediation: "Activer Windows Defender via Sécurité Windows ou Set-MpPreference -DisableRealtimeMonitoring $false.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
    }
    counter += 1;

    // 2. Pare-feu Windows
    if parsed.firewall_disabled_profiles.is_empty() {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Pare-feu".to_string(),
            severity: Severity::Info,
            title: "Pare-feu Windows actif sur tous les profils (Domain, Private, Public)".to_string(),
            description: "Aucun profil réseau n'est désactivé.".to_string(),
            file: "Get-NetFirewallProfile".to_string(),
            line: 0,
            snippet: "Domain=On, Private=On, Public=On".to_string(),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-284".to_string(),
            remediation: "Aucune action requise.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
    } else {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Pare-feu".to_string(),
            severity: Severity::High,
            title: format!("Pare-feu désactivé sur : {}", parsed.firewall_disabled_profiles.join(", ")),
            description: "Un ou plusieurs profils du pare-feu Windows sont désactivés.".to_string(),
            file: "Get-NetFirewallProfile".to_string(),
            line: 0,
            snippet: format!("Profils désactivés : {:?}", parsed.firewall_disabled_profiles),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-284".to_string(),
            remediation: "Activer avec : Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
    }
    counter += 1;

    // 3. UAC
    if parsed.uac_enabled == Some(1) {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Contrôle d'accès".to_string(),
            severity: Severity::Info,
            title: "UAC (Contrôle de compte utilisateur) activé".to_string(),
            description: "EnableLUA = 1 détecté dans le registre.".to_string(),
            file: "HKLM\\...\\Policies\\System".to_string(),
            line: 0,
            snippet: "EnableLUA = 1".to_string(),
            owasp: "A01: Broken Access Control".to_string(),
            cwe: "CWE-250".to_string(),
            remediation: "Aucune action requise.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
    } else {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Contrôle d'accès".to_string(),
            severity: Severity::High,
            title: "UAC désactivé ou non standard".to_string(),
            description: "Le contrôle de compte utilisateur (UAC) est désactivé.".to_string(),
            file: "HKLM\\...\\Policies\\System".to_string(),
            line: 0,
            snippet: format!("EnableLUA = {:?}", parsed.uac_enabled),
            owasp: "A01: Broken Access Control".to_string(),
            cwe: "CWE-250".to_string(),
            remediation: "Activer EnableLUA = 1 dans le registre ou les paramètres UAC.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
    }
    counter += 1;

    // 4. SMBv1
    if parsed.smb1_enabled == Some(true) {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Réseau / SMB".to_string(),
            severity: Severity::Critical,
            title: "Protocole obsolète SMBv1 activé".to_string(),
            description: "SMBv1 est vulnérable à des attaques critiques (type EternalBlue).".to_string(),
            file: "Get-SmbServerConfiguration".to_string(),
            line: 0,
            snippet: "EnableSMB1Protocol = True".to_string(),
            owasp: "A06: Vulnerable and Outdated Components".to_string(),
            cwe: "CWE-327".to_string(),
            remediation: "Désactiver SMBv1 : Set-SmbServerConfiguration -EnableSMB1Protocol $false -Force".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
        counter += 1;
    }

    // 5. RDP / NLA
    if parsed.rdp_enabled == Some(true) && parsed.rdp_nla != Some(1) {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Accès distant".to_string(),
            severity: Severity::High,
            title: "RDP activé sans authentification NLA".to_string(),
            description: "Le Bureau à distance est ouvert sans Network Level Authentication.".to_string(),
            file: "RDP-Tcp".to_string(),
            line: 0,
            snippet: format!("fDenyTSConnections=0, UserAuthentication={:?}", parsed.rdp_nla),
            owasp: "A07: Identification and Authentication Failures".to_string(),
            cwe: "CWE-287".to_string(),
            remediation: "Activer NLA (UserAuthentication = 1) ou désactiver RDP si inutilisé.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
        counter += 1;
    }

    // 6. Politique PowerShell
    if parsed.ps_exec_policy.eq_ignore_ascii_case("Unrestricted")
        || parsed.ps_exec_policy.eq_ignore_ascii_case("Bypass")
    {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "PowerShell".to_string(),
            severity: Severity::Medium,
            title: format!("Politique d'exécution PowerShell permissive ({})", parsed.ps_exec_policy),
            description: "Permet l'exécution de scripts non signés sans avertissement.".to_string(),
            file: "Get-ExecutionPolicy".to_string(),
            line: 0,
            snippet: format!("ExecutionPolicy = {}", parsed.ps_exec_policy),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-284".to_string(),
            remediation: "Utiliser RemoteSigned : Set-ExecutionPolicy RemoteSigned -Scope CurrentUser".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
        counter += 1;
    }

    // 7. Ports exposés sur 0.0.0.0 / ::
    if !parsed.exposed_ports.is_empty() {
        let ports_str = parsed
            .exposed_ports
            .iter()
            .map(|p| p.to_string())
            .collect::<Vec<_>>()
            .join(", ");
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Ports Réseau".to_string(),
            severity: Severity::Medium,
            title: format!("{} ports en écoute sur toutes les interfaces (0.0.0.0 / ::)", parsed.exposed_ports.len()),
            description: "Ces services écoutent sur l'ensemble des cartes réseau (pas uniquement 127.0.0.1).".to_string(),
            file: "Get-NetTCPConnection".to_string(),
            line: 0,
            snippet: format!("Ports exposés (0.0.0.0/::) : [{}] | Ports confinés localhost : {:?}", ports_str, parsed.local_only_ports),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-284".to_string(),
            remediation: "Vérifier que seuls les services nécessaires sont exposés et protégés par le pare-feu.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
    } else {
        findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Ports Réseau".to_string(),
            severity: Severity::Info,
            title: "Aucun port TCP exposé sur 0.0.0.0".to_string(),
            description: "Tous les services en écoute sont confinés sur localhost.".to_string(),
            file: "Get-NetTCPConnection".to_string(),
            line: 0,
            snippet: format!("Ports localhost (127.0.0.1) : {:?}", parsed.local_only_ports),
            owasp: "A05: Security Misconfiguration".to_string(),
            cwe: "CWE-284".to_string(),
            remediation: "Aucune action requise.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        });
    }
    counter += 1;

    // 8. Niveau d'authentification NTLM (CIS / ANSSI)
    match parsed.ntlm_level {
        Some(lvl) if lvl >= 5 => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Authentification / NTLM".to_string(),
            severity: Severity::Info,
            title: format!("Authentification NTLMv2 uniquement active (LmCompatibilityLevel = {})", lvl),
            description: "Les protocoles faibles LM et NTLMv1 sont refusés sur ce poste.".to_string(),
            file: "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Lsa".to_string(),
            line: 0,
            snippet: format!("LmCompatibilityLevel = {}", lvl),
            owasp: "A07: Identification and Authentication Failures".to_string(),
            cwe: "CWE-327".to_string(),
            remediation: "Aucune action requise.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
        Some(lvl) => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Authentification / NTLM".to_string(),
            severity: Severity::Medium,
            title: format!("Niveau NTLM permissif (LmCompatibilityLevel = {})", lvl),
            description: "Le poste peut accepter ou émettre des réponses LM/NTLMv1 vulnérables au cassage hors ligne.".to_string(),
            file: "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Lsa".to_string(),
            line: 0,
            snippet: format!("LmCompatibilityLevel = {}", lvl),
            owasp: "A07: Identification and Authentication Failures".to_string(),
            cwe: "CWE-327".to_string(),
            remediation: "Définir LmCompatibilityLevel = 5 (Send NTLMv2 response only. Refuse LM & NTLM).".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
        None => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Authentification / NTLM".to_string(),
            severity: Severity::Low,
            title: "LmCompatibilityLevel non configuré explicitement dans le registre".to_string(),
            description: "La valeur par défaut du système s'applique sans restriction explicite vers NTLMv2 uniquement.".to_string(),
            file: "HKLM\\SYSTEM\\CurrentControlSet\\Control\\Lsa".to_string(),
            line: 0,
            snippet: "LmCompatibilityLevel = <absent>".to_string(),
            owasp: "A07: Identification and Authentication Failures".to_string(),
            cwe: "CWE-327".to_string(),
            remediation: "Configurer LmCompatibilityLevel = 5 via stratégie locale ou registre.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
    }
    counter += 1;

    // 9. Longueur minimale des mots de passe locaux (net accounts)
    match parsed.min_password_length {
        Some(len) if len >= 12 => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Politique Mots de Passe".to_string(),
            severity: Severity::Info,
            title: format!("Longueur minimale de mot de passe conforme ({} caractères)", len),
            description: "La politique locale impose au moins 12 caractères.".to_string(),
            file: "net accounts".to_string(),
            line: 0,
            snippet: format!("MinimumPasswordLength = {}", len),
            owasp: "A07: Identification and Authentication Failures".to_string(),
            cwe: "CWE-521".to_string(),
            remediation: "Aucune action requise.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
        Some(len) => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Politique Mots de Passe".to_string(),
            severity: Severity::Medium,
            title: format!("Longueur minimale de mot de passe insuffisante ({} caractères)", len),
            description: "Une longueur inférieure à 12 caractères expose les comptes locaux aux attaques par force brute.".to_string(),
            file: "net accounts".to_string(),
            line: 0,
            snippet: format!("MinimumPasswordLength = {}", len),
            owasp: "A07: Identification and Authentication Failures".to_string(),
            cwe: "CWE-521".to_string(),
            remediation: "Imposer au moins 12 à 14 caractères via : net accounts /minpwlen:12 (ou GPO).".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
        None => {}
    }
    counter += 1;

    // 10. Signature SMB serveur obligatoire (RequireSecuritySignature)
    match parsed.smb_signing_required {
        Some(true) => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Réseau / SMB".to_string(),
            severity: Severity::Info,
            title: "Signature SMB serveur obligatoire activée".to_string(),
            description: "Les sessions SMB entrantes doivent être signées, réduisant les risques de relais SMB.".to_string(),
            file: "Get-SmbServerConfiguration".to_string(),
            line: 0,
            snippet: "RequireSecuritySignature = True".to_string(),
            owasp: "A02: Cryptographic Failures".to_string(),
            cwe: "CWE-345".to_string(),
            remediation: "Aucune action requise.".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
        Some(false) => findings.push(Finding {
            id: format!("WIN-{:03}", counter),
            category: "Réseau / SMB".to_string(),
            severity: Severity::Medium,
            title: "Signature SMB serveur non obligatoire".to_string(),
            description: "RequireSecuritySignature est désactivé sur le serveur SMB, exposant au relais de session NTLM.".to_string(),
            file: "Get-SmbServerConfiguration".to_string(),
            line: 0,
            snippet: "RequireSecuritySignature = False".to_string(),
            owasp: "A02: Cryptographic Failures".to_string(),
            cwe: "CWE-345".to_string(),
            remediation: "Activer avec : Set-SmbServerConfiguration -RequireSecuritySignature $true -Force".to_string(),
            tool: "Aegis-Hardening".to_string(),
        }),
        None => {}
    }

    let summary = compute_summary(&findings);
    let checks_count = findings.len();
    Ok(ScanResult {
        scan_id: uuid::Uuid::new_v4().to_string(),
        scan_type: "Audit Durcissement Windows Réel (Lecture Seule)".to_string(),
        target: "Poste Windows Local".to_string(),
        workspace_id: workspace_id.to_string(),
        started_at: chrono::Utc::now()
            .format("%Y-%m-%d %H:%M:%S UTC")
            .to_string(),
        files_scanned: checks_count,
        summary,
        external_tools: Vec::new(),
        findings,
        hacking_findings: None,
    })
}

#[cfg(test)]
mod tests {
    use super::PsHardeningOutput;

    #[test]
    fn parses_full_hardening_json_with_cis_fields() {
        let json = r#"{
            "defender_realtime": true,
            "defender_av": true,
            "firewall_disabled_profiles": [],
            "uac_enabled": 1,
            "smb1_enabled": false,
            "rdp_enabled": false,
            "rdp_nla": 1,
            "ps_exec_policy": "RemoteSigned",
            "exposed_ports": [445],
            "local_only_ports": [8081, 8787],
            "ntlm_level": 5,
            "min_password_length": 14,
            "smb_signing_required": true
        }"#;
        let parsed: PsHardeningOutput = serde_json::from_str(json).unwrap();
        assert_eq!(parsed.ntlm_level, Some(5));
        assert_eq!(parsed.min_password_length, Some(14));
        assert_eq!(parsed.smb_signing_required, Some(true));
        assert_eq!(parsed.exposed_ports, vec![445]);
    }

    #[test]
    fn parses_legacy_hardening_json_without_optional_cis_fields() {
        let json = r#"{
            "defender_realtime": true,
            "defender_av": true,
            "firewall_disabled_profiles": ["Public"],
            "uac_enabled": 1,
            "smb1_enabled": false,
            "rdp_enabled": false,
            "rdp_nla": null,
            "ps_exec_policy": "Restricted",
            "exposed_ports": [],
            "local_only_ports": []
        }"#;
        let parsed: PsHardeningOutput = serde_json::from_str(json).unwrap();
        assert_eq!(parsed.ntlm_level, None);
        assert_eq!(parsed.min_password_length, None);
        assert_eq!(parsed.smb_signing_required, None);
        assert_eq!(parsed.firewall_disabled_profiles, vec!["Public"]);
    }
}
