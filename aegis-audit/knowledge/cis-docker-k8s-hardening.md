# CIS Docker & Kubernetes Hardening (Synthèse Défensive)

## Durcissement Dockerfile
- Toujours déclarer un utilisateur non-root (`RUN adduser --disabled-password app && USER app`).
- Épingler l'image de base par version mineure/patch ou digest SHA256 (jamais `:latest`).
- Utiliser des builds multi-stages pour ne pas embarquer compilateurs, clés SSH ou `.git` dans l'image finale.
- Vérifier l'intégrité des paquets téléchargés au lieu d'exécuter `curl ... | sh`.

## Durcissement Docker Compose
- Ne jamais activer `privileged: true` ni `network_mode: host` sans justification critique documentée.
- Éviter le montage de `/var/run/docker.sock` dans un conteneur applicatif (équivaut à un accès root hôte).
- Lier les ports locaux de développement ou d'administration sur `127.0.0.1:PORT:PORT`.
- Ajouter `security_opt: ["no-new-privileges:true"]`, `cap_drop: ["ALL"]` et `read_only: true` lorsque possible.

## Durcissement Kubernetes & CI/CD
- Dans `securityContext` : `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities: { drop: ["ALL"] }`.
- Définir `resources.limits` (CPU/mémoire) et des `NetworkPolicy` par défaut restrictives.
- Dans GitHub Actions : définir `permissions: contents: read` au niveau workflow, épingler les actions tierces par SHA complet et éviter `pull_request_target` avec checkout de la PR.
