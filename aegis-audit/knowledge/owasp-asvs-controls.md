# OWASP ASVS — Contrôles de Vérification Applicative

## V2 & V3 — Authentification et Gestion de Session
- Exiger au minimum 12 caractères pour les mots de passe ou une authentification sans mot de passe (WebAuthn/FIDO2).
- Hacher avec Argon2id (mémoire >= 19 MiB, itérations >= 2).
- Régénérer l'identifiant de session lors de la connexion et invalider la session côté serveur lors de la déconnexion.
- Définir les cookies de session avec `Secure`, `HttpOnly`, `SameSite=Lax` (ou `Strict`) et préfixe `__Host-`.

## V4 — Contrôle d'Accès
- Centraliser la logique d'autorisation dans un middleware ou une couche dédiée.
- Vérifier l'autorisation au niveau objet (BOLA/IDOR) et au niveau fonction (BFLA) sur chaque endpoint API.

## V5 — Validation, Assainissement et Encodage
- Valider les entrées selon une liste blanche stricte (type, longueur, plage, format) côté serveur.
- Utiliser des parseurs sûrs (éviter XML External Entities / XXE en désactivant les DTD).
- Protéger les chemins de fichiers contre le Path Traversal (canoniser le chemin et vérifier qu'il reste dans le répertoire racine autorisé).

## V14 — Configuration et En-têtes
- Désactiver les méthodes HTTP inutiles et masquer les bannières de version serveur.
- Séparer strictement les configurations de développement, staging et production.
