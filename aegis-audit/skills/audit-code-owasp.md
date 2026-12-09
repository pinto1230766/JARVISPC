---
name: Audit Code OWASP (White-Box)
description: Revue statique défensive du code source selon OWASP Top 10 et CWE, avec propositions de correctifs sécurisés.
domain: AppSec / SAST
---

# Protocole d'Audit Code OWASP (White-Box)

## Objectif
Analyser le code source fourni ou les constats SAST en mode strictement défensif afin d'identifier les vulnérabilités logicielles, éliminer les faux positifs et fournir des correctifs prêts à appliquer.

## Méthodologie
1. **Cartographie des entrées non fiables** : requêtes HTTP, paramètres URL, corps JSON, en-têtes, variables d'environnement, fichiers uploadés.
2. **Contrôle des puits critiques** :
   - Requêtes SQL / NoSQL (vérifier l'usage de requêtes paramétrées, CWE-89).
   - Appels système ou évaluation dynamique (interdire `eval`, `shell=True`, concaténation de commandes, CWE-78 / CWE-95).
   - Rendu HTML / DOM (échappement contextuel, absence de `innerHTML` brut, CWE-79).
   - Contrôle d'accès et IDOR (vérifier que chaque ressource vérifie l'appartenance utilisateur côté serveur, CWE-639).
   - Cryptographie et validation TLS (algorithmes modernes SHA-256+, AES-GCM, Argon2id/bcrypt, vérification des certificats activée).
3. **Priorisation** : classer par impact réel et exploitabilité théorique (Critique, Élevée, Moyenne, Faible).

## Format de sortie attendu
- **Constat** : fichier, ligne, catégorie OWASP/CWE.
- **Analyse de risque** : pourquoi le code est vulnérable (sans générer de payload d'attaque).
- **Correctif recommandé** : extrait de code corrigé et sécurisé.
- **Vérification** : test unitaire ou contrôle à ajouter en CI/CD.
