# AegisAudit (`E:\AGENTS IA\aegis-audit`) — Sous-projet Rust & Ressources

Ce dossier contient le **code source Rust**, les **scanners défensifs**, les **skills Markdown (`audit-*` et 11 skills MIT `replica-*`)**, la **base RAG BM25 locale (`knowledge/`)**, la **configuration (`config/`)** et les **workspaces isolés (`workspaces/`)** de la plateforme **AegisAudit**, compilée à la racine dans `..\aegis-audit.exe`.

> Documentation principale d'installation et des lanceurs : voir aussi [`..\README.md`](../README.md).

---

## 1. Objectif du projet

**AegisAudit** est une application native **100 % Rust pour Windows**, conçue pour fonctionner **100 % en local et de manière souveraine** sur une station dotée de **32 Go de RAM** et d'une **AMD Radeon RX 7900 XTX (24 Go VRAM)**.

Elle regroupe dans une architecture modulaire deux piliers complémentaires et un hub LLM :

- **Pilier 1 — Cybersécurité Défensive & Audit DevSecOps** :
  - **Scanners natifs** (`src/scanner/`) : SAST (`code_sast.rs`), détection et masquage systématique des secrets en `***REDACTED***` (`secrets.rs`), dépendances / supply chain (`dependencies.rs`), Docker / Kubernetes / IaC (`infra_iac.rs`) et durcissement système Windows / Linux en **lecture seule** (`system_hardening.rs`).
  - **Skills & base RAG locale** : 6 skills défensifs (5 fichiers `skills/audit-*.md` + `skills/threat-modeling-stride.md`) + moteur de recherche **BM25** sur 6 fiches locales (`knowledge/*.md`).
  - **Workspaces clients isolés** (`workspaces/<client>/`) : isolation stricte avec `CONTEXT.md`, `MEMORY.md`, rapports Markdown/JSON et journal `audit_trail.jsonl`.
  - **Cadre strictement défensif** : aucune génération d'exploits, de payloads offensifs, ni attaque active.

- **Pilier 2 — Rétro-Ingénierie & Studio Replica (Clean-Room)** :
  - **Cartographie statique clean-room** (`src/retro_map.rs`) : extraction de la structure d'un dépôt cible (fichiers, lignes, routes, modèles, stack) pour comprendre les fonctionnalités à haut niveau.
  - **Orchestration des 11 skills MIT `replica-*`** (`src/replica.rs` + `skills/replica-*`) : pipeline structuré (`replica-recon`, `replica-architect`, `replica-design`, `replica-build`, `replica-backend`, `replica-diff`, `replica-test`, `replica-entrepreneur`, `replica-brand`, `replica-launch`, `replica-deploy`) pour concevoir des applications **clean-room + Security-by-Design**.

- **Hub Moteurs LLM & Intégration OpenCode** :
  - Support unifié de **Ollama**, **LM Studio**, **`llama.cpp` (`llama-server`)**, **Strata (MoE)** et d'instances OpenAI `/v1` locales ou distantes (`src/llm.rs`, `src/config.rs`).
  - Séparation **Modèle Principal / Modèle Utilitaire**, **Preflight machine** (`src/preflight.rs`) et contrôle **Accès Hôte Lecture Seule (Opt-In)**.
  - Inventaire des LLM sur le disque `E:\` et synchronisation vers **OpenCode** et `..\llama-router-presets.ini` (`src/opencode.rs`).

---

## 2. Toutes les demandes couvertes par le projet

1. **Évaluer et supporter plusieurs moteurs LLM** (**Ollama**, **LM Studio**, **`llama.cpp`**, **Strata**) pour exécuter n'importe quel LLM sur **32 Go RAM + AMD RX 7900 XTX (24 Go VRAM)**.
2. **Auditer tous les systèmes** (code, secrets, dépendances, conteneurs/IaC, durcissement OS) avec une **application native Rust**.
3. **Installer dans `AGENTS IA` puis déplacer vers `E:\AGENTS IA`** en conservant l'intégralité des sources, binaires, presets et lanceurs.
4. **Rendre le `.exe` directement exécutable** : `aegis-audit.exe` lancé sans argument démarre le serveur Axum (`127.0.0.1:8787`) et ouvre automatiquement le navigateur (avec `AegisAudit.lnk` et les `.bat` / `.ps1` à la racine).
5. **Intégrer les fonctions de `Jakeschincariol/replica-skill`** (11 skills MIT) et les principes du **Launcher Agent Zero** (preflight, accès hôte opt-in, séparation modèle principal/utilitaire, instances configurables, workspaces).
6. **Connecter OpenCode à tous les LLM disponibles sur le disque `E:\`**, incluant **Strata** et **`llama.cpp`** pour les plus gros modèles et une commande dédiée pour libérer la VRAM (`vram-free`).
7. **Séparer l'interface web en 2 parties** (**Cybersécurité Défensive** et **Rétro-Ingénierie & Studio Replica**) plus un **Hub Moteurs** commun (`src/web/ui.html`, `src/web/ui.css`, `src/web/mod.rs`).
8. **Supprimer les diagnostics CSS/accessibilité et `cSpell`** : externalisation complète du CSS dans `src/web/ui.css` (0 style inline), labels/attributs `title` et `aria-label` sur les `<select>`, et fichiers `cspell.json` / `.vscode/settings.json`.

---

## 3. Sources fournies et traduction dans le projet

| # | Source fournie | Thème d'origine | Statut | Ce qui a été intégré (et limites retenues) |
| :-: | :--- | :--- | :--- | :--- |
| 1 | [YouTube `Id9GbZ4k4R4` — *CLAUDE for HACKING*](https://www.youtube.com/watch?v=Id9GbZ4k4R4) | Revue de sécurité assistée par IA (SQLi, XSS, SSRF, IDOR) | **Adapté en défensif** | Revue white-box et remédiation dans `src/scanner/code_sast.rs` et `skills/audit-code-owasp.md`. Aucune génération d'exploits ni payloads. |
| 2 | [Hack The Box Academy — *Modules Library*](https://academy.hackthebox.com/app/library/modules) | Apprentissage structuré par modules et check-lists | **Adapté en référentiels locaux** | Modèle par fiches/modules repris dans `knowledge/*.md` et les scanners (`secrets.rs`, `dependencies.rs`, `infra_iac.rs`, `system_hardening.rs`). Sans copie des cours propriétaires HTB. |
| 3 | [YouTube `xCmdZ9iq3Zg` — *Failles web / Burp Suite*](https://www.youtube.com/watch?v=xCmdZ9iq3Zg) | Surface web, en-têtes HTTP, cookies, sessions | **Adapté en défensif** | Vérification passive des en-têtes HSTS/CSP/CORS/cookies/JWT dans `skills/audit-web-headers-auth.md` et `knowledge/web-headers-auth-checklist.md`. Sans proxy offensif ni attaque active. |
| 4 | [YouTube `FKmXR3-s3Sc` — *Méthodologie cybersécurité*](https://www.youtube.com/watch?v=FKmXR3-s3Sc) | Méthodologie et check-lists d'audit | **Adapté en référentiels locaux** | Décliné en check-lists OWASP Top 10 / ASVS / CWE Top 25 / CIS (`knowledge/*.md`, `skills/threat-modeling-stride.md`). Vidéo inaccessible en détail lors de l'analyse, compensée par les référentiels standards. |
| 5 | [GitHub `Jakeschincariol/replica-skill`](https://github.com/Jakeschincariol/replica-skill) | 11 skills MIT de rétro-ingénierie et reconstruction d'apps | **100 % intégré** | Les 11 dossiers MIT et la licence (`skills/replica-*`, `skills/REPLICA-LICENSE-MIT.txt`), orchestrés via `src/replica.rs` et complétés par `src/retro_map.rs`. |
| 6 | [YouTube `YrWH9gx8uRc` — *11 Free AI Skills That Clone Any App*](https://www.youtube.com/watch?v=YrWH9gx8uRc) | Présentation du workflow Replica en 11 étapes | **100 % intégré** | Workflow complet exposé dans le **Pilier 2 — Rétro-Ingénierie & Studio Replica** de `src/web/ui.html` et la commande `replica`. |
| 7 | [Agent Zero Docs — *Launcher / Fresh Machine*](https://www.agent-zero.ai/p/docs/launcher/#fresh-machine) | Onboarding machine neuve, accès hôte opt-in, instances distantes | **Concepts intégrés nativement** | Implémenté en Rust natif (sans Docker Agent Zero) : `src/preflight.rs`, opt-in lecture seule `host_access_enabled` (`src/config.rs`), Modèle Principal / Utilitaire (`src/llm.rs`), instances `/v1`, et mémoire `CONTEXT.md` / `MEMORY.md` (`src/workspace.rs`). |
| 8 | [YouTube `OHiB_66ffu4` — *How Hackers Hack Any Website Using AI*](https://www.youtube.com/watch?v=OHiB_66ffu4) | Automatisation d'audits web par IA | **Partiellement adapté** | Les scénarios offensifs contre des sites ne sont pas repris ; seule l'orientation audit défensif autorisé est conservée. |
| 9 | [YouTube `nQlzP8Yhujg&t=62s` — *10 Free Uncensored AI Tools*](https://www.youtube.com/watch?v=nQlzP8Yhujg&t=62s) | Outils IA gratuits et modèles locaux sans abonnement | **Partiellement adapté** | Support ouvert de tous les GGUF du disque `E:\` et d'endpoints `/v1` compatibles OpenAI sans abonnement, sans contournement de sécurité ni outils hors périmètre. |

---

## 4. Matrice des moteurs LLM (32 Go RAM + AMD RX 7900 XTX 24 Go VRAM)

| Moteur | Endpoint par défaut | Quand l'utiliser |
| :--- | :--- | :--- |
| **Ollama** | `http://127.0.0.1:11434/v1` | Usage quotidien rapide (`qwen3.8:latest`, `qwen2.5:3b`). |
| **LM Studio** | `http://127.0.0.1:1234/v1` | Exploration visuelle de modèles avec backend Vulkan/ROCm. |
| **`llama.cpp` (`llama-server`)** | `http://127.0.0.1:8081/v1` | Routeur multi-modèles sur tous les GGUF du disque `E:\` (`..\llama-router-presets.ini`), contexte long et offload MoE. |
| **Strata** | `http://127.0.0.1:8080/v1` | Très gros modèles MoE (35B / 125B+) par tiering VRAM 24 Go + RAM 32 Go + SSD. |
| **UI Web AegisAudit** | `http://127.0.0.1:8787` | Serveur Axum local servant l'interface à 2 piliers et les routes `/api/*`. |

---

## 5. Lancement, CLI & développement

### Lancement rapide depuis `E:\AGENTS IA`

- Interface graphique : double-cliquer sur `..\aegis-audit.exe`, `..\AegisAudit.lnk` ou `..\Lancer-AegisAudit.bat`.
- OpenCode sur les modèles locaux de `E:\` : `..\Lancer-OpenCode-Local.bat`, `..\Lancer-OpenCode-Strata-125B.bat`, `..\Lancer-OpenCode-Strata-35B.bat`.

### Commandes CLI (`..\aegis-audit.exe` ou `.\target\release\aegis-audit.exe`)

```powershell
# Démarrer le serveur web (port 8787) et ouvrir le navigateur
..\aegis-audit.exe serve --port 8787 --open

# Diagnostic moteurs et machine
..\aegis-audit.exe engines
..\aegis-audit.exe preflight

# Audit défensif d'un projet (avec ou sans IA locale) et durcissement système
..\aegis-audit.exe scan "E:\Chemin\Vers\Projet" --workspace client-demo --ai
..\aegis-audit.exe hardening --workspace exemple-interne

# Workspaces, recherche RAG BM25 et suivi Replica (11 étapes)
..\aegis-audit.exe workspaces --create client-demo
..\aegis-audit.exe rag "injection sql" --workspace exemple-interne
..\aegis-audit.exe replica --workspace exemple-interne

# Synchronisation OpenCode / routeur E: / Strata / libération VRAM
..\aegis-audit.exe opencode-sync
..\aegis-audit.exe opencode-router --port 8081
..\aegis-audit.exe opencode-strata <profile_id>
..\aegis-audit.exe vram-free
```

### Tests & compilation Rust

```powershell
cargo test
cargo build --release
```

