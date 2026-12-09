# Checklist En-têtes Web, Cookies & Authentification

## En-têtes HTTP Recommandés
- `Strict-Transport-Security: max-age=31536000; includeSubDomains; preload`
- `Content-Security-Policy: default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: geolocation=(), microphone=(), camera=()`

## Configuration Serveur Web (Nginx / Reverse Proxy)
- Masquer la version serveur (`server_tokens off;` dans Nginx, `ServerTokens Prod` dans Apache).
- Désactiver le listing des répertoires (`autoindex off;`).
- Restreindre CORS à une liste exacte de domaines HTTPS de confiance ; ne jamais renvoyer l'en-tête `Origin` arbitrairement avec `Access-Control-Allow-Credentials: true`.

## Sécurité des Cookies & Jetons
- Tous les cookies d'authentification doivent porter `HttpOnly`, `Secure` et `SameSite=Lax` (ou `Strict`).
- Pour les JWT : stocker dans des cookies `HttpOnly` plutôt qu'en `localStorage` quand l'application est exposée au navigateur, utiliser des clés asymétriques (EdDSA/RS256) ou des secrets >= 256 bits et imposer une durée de vie courte avec rotation de refresh token.
