# Synchronisation Modèles

Le script `E:\JARVISPC\sync-llm.ps1` synchronise les modèles entre [[LM Studio]] (`E:\MODELS_LLM`) et [[Ollama]] (`E:\MODELS_OLLAMA`) sans utiliser d'espace disque supplémentaire.
Il utilise des liens durs NTFS (HardLinks) sur le volume `E:\`.
On peut le relancer à tout moment après un nouveau téléchargement, ou demander directement à Jarvis via le [[Système de Plugins]].
