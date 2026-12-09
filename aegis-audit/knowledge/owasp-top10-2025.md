# OWASP Top 10 (Référentiel Défensif 2021/2025)

## A01 — Broken Access Control (Contrôle d'accès défaillant)
Vérifier systématiquement côté serveur que l'utilisateur authentifié possède le droit sur la ressource ciblée (prévention IDOR, CWE-639). Refuser par défaut (`deny by default`), éviter les contrôles basés uniquement sur le front-end et désactiver le listing de répertoires.

## A02 — Cryptographic Failures (Défaillances cryptographiques)
Protéger les données sensibles en transit (TLS 1.2/1.3 avec vérification stricte des certificats, jamais `verify=False` ni `danger_accept_invalid_certs`) et au repos (AES-256-GCM). Remplacer MD5, SHA-1, DES et RC4 par SHA-256/SHA-3, et hacher les mots de passe avec Argon2id ou bcrypt.

## A03 — Injection (SQL, Commandes OS, XSS)
Séparer strictement les données des instructions. Utiliser des requêtes préparées/paramétrées pour SQL (CWE-89), éviter tout appel shell (`shell=True`, `os.system`, `child_process.exec`, CWE-78) au profit d'arguments typés, et appliquer un échappement contextuel HTML/DOM au lieu d'injecter via `innerHTML` ou `dangerouslySetInnerHTML` (CWE-79).

## A04 — Insecure Design (Conception non sécurisée)
Intégrer la modélisation des menaces (STRIDE) dès la conception, appliquer des limites de débit (rate limiting), valider les règles métier côté serveur et isoler les tenants.

## A05 — Security Misconfiguration (Mauvaise configuration)
Supprimer les comptes/mots de passe par défaut, désactiver les modes debug et traces détaillées en production, restreindre CORS aux origines explicitement autorisées et appliquer les en-têtes HTTP de sécurité.

## A06 — Vulnerable and Outdated Components (Composants vulnérables)
Maintenir un inventaire SBOM, verrouiller les versions via lockfiles (`Cargo.lock`, `package-lock.json`, `poetry.lock`) et analyser régulièrement les CVE avec `osv-scanner`, `trivy` ou `cargo audit`.

## A07 — Identification and Authentication Failures
Imposer MFA sur les accès critiques, limiter les tentatives de connexion, utiliser des jetons aléatoires cryptographiques (CSPRNG, jamais `Math.random`) et configurer des cookies `HttpOnly`, `Secure`, `SameSite`.

## A08 — Software and Data Integrity Failures
Interdire la désérialisation de données non fiables (`pickle.loads`, `yaml.load` sans `SafeLoader`, `unserialize` PHP, CWE-502). Vérifier les signatures/checksums des artefacts et épingler les actions CI/CD par hash SHA.

## A09 — Security Logging and Monitoring Failures
Journaliser les événements d'authentification, refus d'accès et erreurs critiques sans jamais écrire de secrets, mots de passe ou jetons dans les logs.

## A10 — Server-Side Request Forgery (SSRF)
Valider et restreindre les URLs fournies par l'utilisateur via une liste blanche de domaines/schémas (`https`), bloquer la résolution vers les plages IP privées (`127.0.0.0/8`, `10.0.0.0/8`, `169.254.169.254`) et désactiver les redirections non contrôlées (CWE-918).
