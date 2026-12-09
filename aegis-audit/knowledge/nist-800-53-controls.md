# Contrôles Clés NIST SP 800-53 (Rev. 5) — Référentiel Défensif

Ce guide résume les principales familles de contrôles de sécurité du référentiel **NIST SP 800-53 Rev. 5** utilisées lors des audits d'architecture, de code et d'infrastructure.

## 1. AC — Access Control (Contrôle d'accès)
- **AC-2 (Account Management)** : cycle de vie complet des comptes (création approuvée, revue périodique, révocation immédiate au départ).
- **AC-3 (Access Enforcement)** : vérification systématique des autorisations côté serveur à chaque requête (RBAC/ABAC, prévention IDOR).
- **AC-6 (Least Privilege)** : attribution du minimum de droits requis pour chaque utilisateur, service ou conteneur (`no-new-privileges`, pas de root par défaut).
- **AC-17 (Remote Access)** : chiffrement fort, MFA et journalisation obligatoire de tout accès distant.

## 2. AU — Audit and Accountability (Journalisation et Traçabilité)
- **AU-2 / AU-3 (Event Logging & Content)** : tracer qui, quoi, quand, d'où et le résultat (succès/échec) pour tous les événements critiques sans journaliser de secrets ou mots de passe.
- **AU-9 (Protection of Audit Information)** : protéger les journaux contre la modification ou la suppression non autorisée (append-only, export SIEM).
- **AU-12 (Audit Record Generation)** : générer des logs structurés exploitables sur les composants applicatifs et système.

## 3. CM — Configuration Management (Gestion de configuration)
- **CM-2 (Baseline Configuration)** : maintenir des configurations de référence durcies (benchmarks CIS / ANSSI) sous contrôle de version.
- **CM-6 (Configuration Settings)** : activer les paramètres sécurisés par défaut (en-têtes HTTP HSTS/CSP, signature SMB, désactivation des modes debug en production).
- **CM-7 (Least Functionality)** : supprimer ou désactiver les ports, services, paquets et protocoles inutiles (SMBv1, services hérités).

## 4. IA — Identification and Authentication (Identification et Authentification)
- **IA-2 (Identification and Authentication)** : identifiants uniques et MFA pour les utilisateurs privilégiés et accès réseau.
- **IA-5 (Authenticator Management)** : stockage sécurisé des mots de passe (Argon2id/bcrypt), politique de longueur/complexité, rotation des clés API et certificats, interdiction des secrets codés en dur.

## 5. SC — System and Communications Protection (Protection des systèmes et communications)
- **SC-7 (Boundary Protection)** : pare-feu activé, filtrage entrant/sortant, limitation des ports en écoute sur `0.0.0.0`.
- **SC-8 (Transmission Confidentiality and Integrity)** : TLS moderne sur tous les échanges réseau sensibles ; rejet des protocoles en clair (HTTP non chiffré externe, NTLMv1/LM).
- **SC-13 / SC-28 (Cryptographic Protection)** : algorithmes validés (AES-256-GCM, SHA-256+, ChaCha20) et chiffrement des données sensibles au repos.

## 6. SI — System and Information Integrity (Intégrité des systèmes et informations)
- **SI-2 (Flaw Remediation)** : détection rapide et correction des vulnérabilités (scans SAST, audit CVE des dépendances).
- **SI-3 (Malicious Code Protection)** : antivirus/EDR actif en temps réel et à jour sur les postes et serveurs.
- **SI-10 (Information Input Validation)** : validation stricte de toutes les entrées utilisateur (prévention injections SQL/commande, XSS, Path Traversal).
