---
name: Audit Secrets & Supply Chain
description: Gestion des secrets exposés, rotation des clés, lockfiles et sécurité de la chaîne logistique logicielle (SBOM).
domain: DevSecOps / Supply Chain
---

# Protocole d'Audit Secrets & Supply Chain

## Objectif
Éradiquer les secrets codés en dur dans les dépôts et renforcer l'intégrité des dépendances tierces.

## Règle stricte de confidentialité
- Ne jamais recopier un secret complet dans un rapport ou un prompt ; utiliser uniquement des versions masquées (`***REDACTED***`).

## Méthodologie
1. **Secrets détectés** :
   - Identifier le type (clé cloud, token API, clé privée, mot de passe DB, secret JWT).
   - Planifier la **révocation et rotation immédiate** (considérer tout secret commité dans Git comme compromis même après suppression).
   - Migrer vers un coffre-fort (Variables d'environnement sécurisées, Vault, Windows Credential Manager, Azure Key Vault / AWS Secrets Manager) et configurer `.gitignore` + hook pre-commit (`gitleaks`).
2. **Supply Chain & Dépendances** :
   - Vérifier la présence de lockfiles déterministes (`Cargo.lock`, `package-lock.json`, `poetry.lock`, etc.).
   - Épingler les versions exactes et éviter les sources HTTP non chiffrées.
   - Intégrer `osv-scanner` / `trivy` / `cargo audit` en CI/CD et générer un SBOM (CycloneDX/SPDX).
