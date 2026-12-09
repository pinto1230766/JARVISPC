# Recommandations ANSSI — Synthèse Opérationnelle de Sécurité

Ce document synthétise les mesures essentielles issues du Guide d'hygiène informatique et des guides de durcissement de l'ANSSI pour la sécurisation des postes, serveurs, réseaux et applications.

## 1. Gestion des Identités, Accès et Privilèges (IAM)
- Appliquer le principe du **moindre privilège** : aucun utilisateur quotidien ne doit disposer de droits administrateur permanents.
- Séparer strictement les comptes d'administration des comptes bureautiques (postes dédiés ou élévation contrôlée).
- Exiger une **authentification multifacteur (MFA)** sur tous les accès distants (VPN, SSH, console d'administration, messagerie, cloud).
- Imposer une politique de mots de passe robuste (longueur minimale >= 12 à 16 caractères pour les comptes standards, >= 20 caractères ou clés matérielles pour les administrateurs) et interdire le réemploi entre environnements.
- Désactiver ou supprimer les comptes inactifs, comptes invités et mots de passe par défaut dès la mise en service.

## 2. Durcissement des Postes Windows et Serveurs
- Maintenir actif **Windows Defender** (ou EDR validé) avec protection temps réel et mises à jour de signatures automatiques.
- Activer le **Pare-feu Windows** sur l'ensemble des profils (*Domain*, *Private*, *Public*) avec blocage entrant par défaut.
- Conserver l'**UAC (EnableLUA = 1)** activé au niveau élevé et restreindre les scripts PowerShell (`RemoteSigned` ou `AllSigned`, journalisation *ScriptBlockLogging*).
- Désactiver les protocoles obsolètes ou vulnérables : **SMBv1**, **LLMNR**, **NetBIOS over TCP/IP**, **WDigest** en clair, et forcer **NTLMv2 uniquement** (`LmCompatibilityLevel = 5`) ainsi que la **signature SMB** (`RequireSecuritySignature = $true`).
- Sécuriser **RDP** : exiger NLA (*Network Level Authentication*), restreindre l'accès par VPN/pare-feu et ne jamais exposer le port 3389 directement sur Internet.

## 3. Cloisonnement Réseau & Exposition Minimale
- Segmenter les réseaux par niveau de confiance (utilisateurs, serveurs applicatifs, bases de données, administration/management).
- N'exposer sur `0.0.0.0` que les services strictement nécessaires ; confiner les interfaces d'administration et agents locaux sur `127.0.0.1`.
- Imposer le chiffrement des flux internes et externes (**TLS 1.2 / 1.3**, **SSHv2** avec clés Ed25519/RSA >= 3072 bits).

## 4. Gestion des Correctifs, Secrets et Chaîne Logicielle
- Déployer les correctifs critiques dans un délai court et inventorié (OS, dépendances applicatives, images de conteneurs).
- Ne jamais stocker de secrets, clés API, jetons ou mots de passe en clair dans le code source, les fichiers de configuration versionnés ou l'historique Git.
- Utiliser des coffres-forts de secrets ou variables d'environnement isolées, et effectuer la rotation immédiate de tout secret exposé.
- Vérifier les dépendances tierces (lockfiles figés, audit CVE régulier `cargo audit` / `npm audit` / `osv-scanner`).

## 5. Journalisation, Détection (SIEM) & Sauvegardes
- Centraliser les journaux de sécurité (authentifications réussies/échouées, élévations de privilèges, modifications de comptes/pare-feu, erreurs applicatives) sur un puits de logs horodaté et protégé en intégrité.
- Appliquer la règle de sauvegarde **3-2-1** avec au moins une copie **hors ligne / immuable** testée régulièrement par des exercices de restauration.
