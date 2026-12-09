# Durcissement Système Windows & Linux (CIS / ANSSI)

## Posture Windows Workstation & Serveur
- **Windows Defender / Antimalware** : maintenir la protection en temps réel, la surveillance comportementale et les signatures à jour (`Get-MpComputerStatus`).
- **Pare-feu Windows** : activer les trois profils (Domaine, Privé, Public) avec action entrante par défaut sur `Block` (`Get-NetFirewallProfile`).
- **Contrôle de compte d'utilisateur (UAC)** : garder `EnableLUA = 1` et utiliser un compte standard pour la navigation quotidienne.
- **SMBv1** : désactiver complètement SMBv1 (`Disable-WindowsOptionalFeature -Online -FeatureName SMB1Protocol`) pour prévenir les vulnérabilités historiques de partage réseau.
- **RDP (Bureau à distance)** : désactiver si non nécessaire ; sinon exiger NLA (`UserAuthentication = 1`), restreindre par pare-feu/VPN et activer MFA.
- **PowerShell** : configurer la politique d'exécution sur `RemoteSigned` ou `AllSigned` et activer la journalisation ScriptBlockLogging en entreprise.
- **Services locaux & LLM** : s'assurer que les API locales (Ollama `11434`, LM Studio `1234`, llama.cpp `8080`, Strata `8000`, AegisAudit `8787`) écoutent exclusivement sur `127.0.0.1` et non sur `0.0.0.0`.

## Posture Linux Serveur (Référence)
- Authentification SSH par clé uniquement (`PasswordAuthentication no`, `PermitRootLogin no`).
- Pare-feu `ufw` ou `nftables` actif en politique par défaut `deny incoming`.
- Mises à jour de sécurité automatiques (`unattended-upgrades`), `fail2ban` et séparation des privilèges via `sudo` audité.
