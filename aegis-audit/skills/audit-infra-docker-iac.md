---
name: Audit Infra Docker, K8s & IaC
description: Durcissement des conteneurs Docker, docker-compose, manifestes Kubernetes, Terraform et pipelines CI/CD.
domain: Cloud & Infrastructure
---

# Protocole d'Audit Infrastructure & Conteneurs

## Objectif
Réduire la surface d'attaque des environnements conteneurisés, orchestrateurs et chaînes CI/CD selon les recommandations CIS Benchmarks.

## Contrôles prioritaires
1. **Dockerfiles** :
   - Exécuter avec un utilisateur non-privilégié (`USER nonroot`).
   - Épingler les images de base (version précise ou digest SHA256, éviter `:latest`).
   - Privilégier des images minimales (`distroless`, `alpine`) et des builds multi-stages.
   - Ne jamais stocker de secrets dans `ENV` ou `ARG`.
2. **Docker Compose & Kubernetes** :
   - Interdire `privileged: true`, `hostNetwork: true`, `hostPID: true` et le montage de `/var/run/docker.sock`.
   - Appliquer `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, `capabilities: drop: ["ALL"]`.
   - Restreindre l'exposition réseau (`127.0.0.1` en local, NetworkPolicies en K8s) et définir des limites CPU/RAM.
3. **CI/CD (GitHub Actions / GitLab CI)** :
   - Appliquer le principe du moindre privilège (`permissions: contents: read`).
   - Épingler les actions tierces par commit SHA plutôt que par tag mutable.
   - Sécuriser `pull_request_target` contre l'exécution de code non fiable.
