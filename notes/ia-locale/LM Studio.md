# LM Studio

LM Studio stocke les fichiers GGUF dans `E:\MODELS_LLM`.
Quand le serveur local de LM Studio est activé (`http://127.0.0.1:1234/v1`), [[Architecture Jarvis]] détecte automatiquement tous les modèles chargés ou disponibles dans LM Studio en plus de ceux d'[[Ollama]].
Pour éviter de doubler l'espace disque sur `E:\`, tous les modèles sont partagés via [[Synchronisation Modèles]].
