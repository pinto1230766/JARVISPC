---
name: Audit Web En-têtes, Auth & Sessions
description: Revue défensive passive des configurations web, en-têtes de sécurité HTTP, CORS, cookies et gestion de session.
domain: Web Security / Configuration
---

# Protocole d'Audit En-têtes Web & Authentification (Passif)

## Objectif
Évaluer la posture défensive d'une application web à partir de sa configuration (Nginx, Apache, Express, Next.js, IIS, etc.) ou de ses réponses HTTP exportées, sans effectuer d'attaque active.

## Points de contrôle essentiels
1. **En-têtes de sécurité HTTP** :
   - `Strict-Transport-Security` (HSTS avec `max-age` >= 31536000 et `includeSubDomains`).
   - `Content-Security-Policy` (CSP stricte sans `'unsafe-inline'` ni `'unsafe-eval'` si possible).
   - `X-Content-Type-Options: nosniff` et `X-Frame-Options: DENY` (ou `frame-ancestors`).
   - `Referrer-Policy: strict-origin-when-cross-origin` et `Permissions-Policy`.
2. **Cookies & Sessions** :
   - Attributs `HttpOnly`, `Secure` et `SameSite=Lax` ou `Strict`.
   - Expiration raisonnable, rotation d'identifiant de session après authentification.
3. **CORS & API** :
   - Interdiction de combiner `Access-Control-Allow-Origin: *` (ou reflet d'origine non validé) avec `Access-Control-Allow-Credentials: true`.
4. **Authentification & JWT** :
   - Algorithme vérifié explicitement (refuser `none`, éviter confusion RS256/HS256), validation `exp`, `iss`, `aud`.
   - Protection anti-brute-force (rate limiting, verrouillage progressif).

## Format de sortie
Fournir un tableau de conformité des en-têtes/contrôles, puis les blocs de configuration exacts à appliquer (Nginx, Reverse Proxy ou middleware applicatif).
