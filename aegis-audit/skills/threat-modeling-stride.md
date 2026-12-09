---
name: Modélisation des Menaces STRIDE & Rapport Client
description: Structuration des menaces par architecture (STRIDE) et rédaction d'un rapport exécutif et technique pour client.
domain: Architecture & GRC
---

# Protocole STRIDE & Rapport Exécutif Client

## Objectif
Transformer des constats techniques et une description d'architecture en une analyse de risques claire pour la direction et exploitable par les développeurs.

## Grille STRIDE
- **S — Spoofing (Usurpation d'identité)** : authentification forte, MFA, gestion des jetons.
- **T — Tampering (Altération de données)** : intégrité en transit (TLS), signatures, contrôle d'entrée.
- **R — Repudiation (Répudiation)** : journalisation sécurisée, horodatage, audit trail immuable.
- **I — Information Disclosure (Divulgation d'information)** : chiffrement au repos, masquage des logs/erreurs, gestion des secrets.
- **D — Denial of Service (Déni de service)** : rate limiting, quotas, limites de taille de requêtes.
- **E — Elevation of Privilege (Élévation de privilèges)** : RBAC/ABAC, isolation conteneurs, moindre privilège.

## Structure du livrable client
1. **Synthèse exécutive** : score de maturité, risques majeurs en langage métier, gains rapides (*Quick Wins*).
2. **Plan d'action priorisé** : J+1 (Critique), J+7 (Élevé), J+30 (Moyen/Structurel).
3. **Annexe technique** : constats vérifiés, références OWASP/CWE/CIS et correctifs.
