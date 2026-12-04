# Configuration PC

Le poste tourne sous Windows avec la configuration matérielle et logicielle dédiée à [[Architecture Jarvis]] :
- **Carte graphique (GPU)** : AMD Radeon RX 7900 XTX avec **24 Go de VRAM** (exécution locale 100 % GPU via [[Ollama]]).
- **Mémoire vive (RAM)** : **32 Go de RAM**.
- **Stockage dédié** : disque `E:\` en NTFS hébergeant le projet Jarvis (`E:\JARVISPC`) ainsi que les dépôts de modèles IA locaux (`E:\MODELS_LLM` et `E:\MODELS_OLLAMA`).

Grâce au [[Système de Plugins]], Jarvis surveille en temps réel la télémétrie matérielle (GPU/VRAM AMD, RAM, espace disque), explore et édite les fichiers, lance des applications et exécute des commandes système avec un reçu vérifié à chaque action.
