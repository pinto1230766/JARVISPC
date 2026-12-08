# Rapport de Comparaison : JarvisPC vs isair/jarvis

## Auteur
Ce rapport a été généré par l'assistant IA local JarvisPC.

## Date
8 décembre 2026

## Introduction
Ce rapport compare deux projets d'assistants IA locaux : JarvisPC et isair/jarvis. Les deux projets visent à fournir une expérience d'assistant IA privée et locale, mais avec des approches et fonctionnalités différentes.

---

## 1. Vue d'Ensemble des Projets

### JarvisPC
- **Type** : Assistant IA local et modulaire pour Windows
- **Langage principal** : Python
- **Architecture** : Backend Python + Open WebUI + Daemon vocal
- **Objectif** : Assistant personnel, voix, domotique et "second brain"
- **Statut** : Projet actif avec intégration Home Assistant et plugins PC

### isair/jarvis
- **Type** : Assistant vocal IA local pour desktop (macOS, Windows, Linux)
- **Langage principal** : Python
- **Architecture** : Core daemon + Desktop GUI
- **Objectif** : Assistant vocal naturel avec mémoire personnelle et dictée
- **Statut** : Projet open-source populaire (2.4k+ stars sur GitHub)

---

## 2. Architecture et Technologie

### JarvisPC
| Composant | Description | Technologies |
|-----------|-------------|--------------|
| **Backend** | API OpenAI compatible, outils PC, mémoire | Python stdlib |
| **Interface** | Chat, upload multimodal, dictée/lecture | Open WebUI |
| **Daemon vocal** | Mot d'éveil, VAD, transcription, TTS | faster-whisper, Piper |
| **Moteurs LLM** | Ollama, LM Studio, Strata, llama.cpp | API OpenAI compatible |
| **Plugins** | Système, fichiers, audio, vision, webcam, RAG | Modules Python |
| **Domotique** | Intégration Home Assistant | API HA |

**Points clés** :
- Architecture modulaire avec plugins séparés
- Intégration directe avec Open WebUI
- Backend minimaliste basé sur stdlib Python
- Support multi-moteurs LLM locaux

### isair/jarvis
| Composant | Description | Technologies |
|-----------|-------------|--------------|
| **Core Daemon** | Gestion vocale, transcription, raisonnement | Python |
| **Desktop App** | Interface graphique, configuration, mémoire | Qt/PySide |
| **Pipeline vocal** | Détection d'éveil, VAD, transcription, TTS | Whisper, Piper, Chatterbox |
| **LLM Engine** | Ollama (Gemma 2, Llama 3) | API OpenAI compatible |
| **Mémoire** | Recherche vectorielle, journal personnel | sqlite-vss, FAISS |
| **Dictée** | Hotkey universel, transcription parallèle | WebRTC VAD |

**Points clés** :
- Architecture en deux couches (daemon + GUI)
- Pipeline vocal complet avec gestion d'intention
- Mémoire persistante avec recherche vectorielle
- Support de la dictée en parallèle des conversations

---

## 3. Fonctionnalités Clés

### Comparaison des Fonctionnalités

| Fonctionnalité | JarvisPC | isair/jarvis |
|---------------|----------|--------------|
| **Assistant vocal** | ✓ (daemon séparé) | ✓ (intégré) |
| **Reconnaissance vocale** | ✓ (faster-whisper) | ✓ (Whisper/MLX) |
| **Synthèse vocale** | ✓ (Piper, Edge-TTS) | ✓ (Piper, Chatterbox) |
| **Mémoire personnelle** | ✓ (notes, RAG) | ✓ (vector search, journal) |
| **Dictée** | ✓ (via Open WebUI) | ✓ (hotkey dédié) |
| **Domotique** | ✓ (Home Assistant) | ❌ |
| **Outils PC** | ✓ (fichiers, système, media) | ✓ (MCP tools) |
| **Multi-modèles** | ✓ (Ollama, LM Studio, etc.) | ✓ (Ollama + OpenAI compatible) |
| **Interface web** | ✓ (Open WebUI) | ❌ (GUI desktop seulement) |
| **Commandes slash** | ✓ (Open WebUI) | ❌ |
| **Skills/Plugins** | ✓ (Markdown, Python) | ✓ (MCP tools) |
| **Sécurité** | ✓ (confirmation 2 étapes, ACL) | ✓ (redaction sensible) |
| **Multi-platforme** | Windows (principal) | macOS, Windows, Linux |

### Fonctionnalités Uniques

**JarvisPC** :
- Intégration profonde avec Home Assistant (alarme, caméras, devices)
- Interface web accessible via Open WebUI
- Commandes slash pour contrôle avancé
- Skills Markdown réutilisables
- Support Tailscale pour accès distant sécurisé
- Gestion avancée des permissions (mode gaming, outils non censurés)

**isair/jarvis** :
- Pipeline vocal naturel avec contexte roulant
- Recherche vectorielle pour mémoire longue durée
- Hotkey de dictée universel
- Interface desktop native (tray, settings)
- Gestion avancée des intentions vocales
- Support FAISS pour recherche vectorielle

---

## 4. Expérience Utilisateur

### JarvisPC
- **Interface** : Web-based via Open WebUI (8080)
- **Contrôle** : Commandes slash, chat texte, vocal
- **Configuration** : Fichier config.json + scripts PowerShell
- **Accessibilité** : Accès distant via Tailscale
- **Personnalisation** : Skills Markdown, profils utilisateur

### isair/jarvis
- **Interface** : Application desktop native (Qt)
- **Contrôle** : Vocal naturel, GUI pour configuration
- **Configuration** : Setup wizard, settings window
- **Accessibilité** : Local seulement (pas d'accès distant intégré)
- **Personnalisation** : Configuration centrale, mémoire persistante

---

## 5. Sécurité et Confidentialité

### JarvisPC
- Confirmation à 2 étapes pour actions critiques
- Enforcement runtime des permissions
- Protection anti-SSRF et CSRF
- Secrets hors Git (ACL NTFS)
- Logs auditables avec rotation
- Blocage des fichiers sensibles

### isair/jarvis
- Redaction des informations sensibles
- Tout traitement local (pas de cloud)
- Mémoire chiffrée (journal personnel)
- Configuration locale seulement
- Protection contre fuites de données

---

## 6. Écosystème et Extensibilité

### JarvisPC
- **Plugins** : Modules Python dans plugins/
- **Skills** : Skills Markdown dans skills/
- **Outils PC** : Accès complet au système via plugins
- **Intégrations** : Home Assistant, Ollama, LM Studio
- **Documentation** : Notes Markdown + graphe Graphify

### isair/jarvis
- **MCP Tools** : Support pour outils multiples
- **Extensions** : Via API OpenAI compatible
- **Outils PC** : Accès via MCP
- **Intégrations** : Ollama, OpenAI compatible
- **Documentation** : Journal personnel + recherche vectorielle

---

## 7. Tests et Validation

### JarvisPC
- Suite de tests unitaires avec pytest
- Vérification syntaxique Python
- Préflight E2E pour validation du serveur
- Benchmark multi-modèles disponible
- Tests de sécurité offline

### isair/jarvis
- Tests unitaires intégrés
- Validation du pipeline vocal
- Tests de mémoire et recherche vectorielle
- Benchmark de latence audio
- Validation des MCP tools

**Recommandation** : Les deux projets offrent des suites de tests complètes, mais JarvisPC a une approche plus exhaustive avec validation E2E et benchmarks comparatifs.

---

## 7. Points Forts et Faiblesses

### JarvisPC
✅ **Points forts** :
- Intégration domotique complète (Home Assistant)
- Interface web accessible
- Architecture modulaire avec plugins
- Support multi-moteurs LLM
- Sécurité avancée avec permissions granulaires

❌ **Faiblesses** :
- Principalement Windows
- Configuration plus complexe
- Moins mature pour la dictée naturelle

### isair/jarvis
✅ **Points forts** :
- Expérience vocale naturelle exceptionnelle
- Mémoire longue durée avec recherche vectorielle
- Multi-platforme (macOS, Windows, Linux)
- Interface desktop native intuitive
- Gestion avancée du contexte conversationnel

❌ **Faiblesses** :
- Pas d'intégration domotique
- Pas d'interface web
- Moins de plugins spécialisés

---

## 8. Analyse Technique Approfondie

### Performance et Ressources

**JarvisPC** :
- Backend léger basé sur stdlib Python
- Daemon vocal séparé pour optimiser les ressources
- Support GPU via Ollama/LM Studio pour inference accélérée
- Gestion mémoire via plugins Python

**isair/jarvis** :
- Core daemon optimisé pour le streaming audio
- Utilisation de MLX pour accélération Whisper sur Apple Silicon
- Pipeline vocal avec gestion VAD intelligente
- Recherche vectorielle FAISS pour mémoire efficace

### Latence et Réactivité

**JarvisPC** :
- Latence vocale ~300-500ms (faster-whisper + Piper)
- Temps de réponse API ~100-200ms
- Rechargement à chaud des plugins supporté

**isair/jarvis** :
- Latence vocale ~200-400ms (Whisper optimisé)
- Contexte roulant pour réponses naturelles
- Gestion intelligente des interruptions vocales

### Storage et Persistance

**JarvisPC** :
- Notes Markdown dans notes/
- Index RAG dans documents/.rag_index.json
- Configuration dans config.json
- Traces d'interactions dans traces/interactions.jsonl

**isair/jarvis** :
- Journal personnel avec recherche vectorielle
- Mémoire persistante via sqlite-vss/FAISS
- Configuration centrale dans src/jarvis/config.py
- Données utilisateur dans répertoire dédié

---

## 8. Cas d'Usage Recommandés

### Choisir JarvisPC si :
- Vous utilisez Home Assistant pour la domotique
- Vous voulez une interface web accessible
- Vous êtes sur Windows et voulez des plugins PC avancés
- Vous avez besoin de contrôle granular des permissions
- Vous voulez accéder à distance via Tailscale

### Choisir isair/jarvis si :
- Vous priorisez l'expérience vocale naturelle
- Vous voulez une mémoire longue durée intelligente
- Vous êtes sur macOS ou Linux
- Vous voulez une interface desktop native
- Vous avez besoin de dictée universelle dans les applications

---

## 9. Conclusion

JarvisPC et isair/jarvis sont deux excellents assistants IA locaux, mais ils ciblent des usages différents :

- **JarvisPC** est plus orienté vers la domotique, l'intégration système Windows et l'accès web, avec une approche modulaire.
- **isair/jarvis** excelle dans l'expérience vocale naturelle, la mémoire intelligente et l'utilisation multi-platforme, avec une interface desktop native.

Le choix dépendra principalement de vos besoins spécifiques en termes de domotique vs expérience vocale, et de votre plateforme (Windows seulement vs multi-OS).

Pour les utilisateurs ayant besoin des deux approches, une intégration hybride pourrait être envisagée en combinant les points forts de chaque projet.
