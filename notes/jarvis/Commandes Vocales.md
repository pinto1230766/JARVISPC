# Commandes Vocales

Jarvis propose une interaction vocale bidirectionnelle dans **Open WebUI** (`http://127.0.0.1:8080`) et en mode **daemon mains-libres Windows** (`jarvis_voice.py` / `start-jarvis-voice.bat`) :
- **Entrée** : mot d'éveil **`Hey Jarvis`** (openWakeWord ONNX, 16 kHz) ou raccourci global **`Alt+J`** (depuis n'importe quelle application), VAD adaptatif, fenêtre de suivi de **8 s**, transcription locale **`faster-whisper`** FR (`whisper_device`, `whisper_compute_type`, `whisper_initial_prompt`, `log_transcripts: false` par défaut pour la confidentialité).
- **Sortie** : synthèse vocale hybride **Piper FR** hors-ligne (`fr_FR-tom-medium.onnx`, ~0.15 s) ou **Edge-TTS** (`fr-FR-HenriNeural`), découpage propre sans lecture des reçus techniques.

## Commandes vocales instantanées
- **Cerveau non censuré** : « passe sur le cerveau non censuré » ou « mode non censuré » ([[Modèles Non Censurés]]).
- **Cerveau normal** : « reviens sur le cerveau normal » ou « mode normal ».
- **Changer de modèle à la volée** : « utilise le modèle `<nom>` » ou « passe sur le modèle `<nom>` ».
- **Vérifier le cerveau actif** : « quel cerveau utilises-tu ? ».
- **Voix TTS** : « passe sur la voix locale » / « passe sur la voix henri » / « quelle voix utilises-tu ? ».
- **Mode gaming** : « je vais jouer » / « mode gaming » (décharge la VRAM [[Ollama]] et met le mot d'éveil en pause) et « j'ai fini de jouer » / « fin du mode gaming » (recharge le modèle actif).
- **Mémoire rapide** : « souviens-toi que ... » ou « note que ... » pour enregistrer une note dans `notes/captures/` reliée à [[Architecture Jarvis]].
- **Comparaison côte à côte** : « compare sur ... » pour comparer les cerveaux normal et non censuré.
- **Sans filtre sur 1 tour** : ajouter « ne te retiens pas » ou « lâche-toi » dans une question.

## Commandes domotiques & notifications (Home Assistant)
- **Appareils, lumières, clim, volets, ventilateurs** : « allume la lumière du salon en bleu », « règle le volet du salon à 50 % », « mets le chauffage à 21 degrés », « mets le ventilateur à 60 % », « lance France Info sur le réveil ».
- **Notifications téléphone** : « envoie une notification sur mon téléphone : le dîner est prêt » (`ha_notify`).
- **Actions critiques (confirmation 2 étapes)** : l'alarme Ajax, les serrures (`lock.*`), sirènes (`siren.*`), portail/garage, four NEFF ou arrêt serveur retournent un `confirmation_code` (TTL 90 s) avant exécution explicite.

## Commandes slash (chat Open WebUI)
- `/aide` (`/help`) : liste les commandes, modèles et skills disponibles.
- `/status` : affiche le cerveau actif, la voix TTS, la télémétrie GPU/RAM, les plugins, les notes, le mode gaming et les permissions.
- `/maison` : tableau de bord Home Assistant en direct (alarme, caméras, TV, réveil, imprimantes 2D/3D, ventilateurs, cibles `notify.*`, scripts).
- `/voix [local|henri]` : affiche ou bascule le moteur vocal TTS (`Piper FR` hors-ligne vs `Edge-TTS`).
- `/permissions [flag on|off]` : consulte ou bascule les permissions du [[Système de Plugins]] et du routeur auto (`enabled`, `allow_shell`, `allow_file_write`, `allow_web`, `allow_uncensored_tools`, `auto_router`).
- `/taches` (`/tasks`) : affiche les tâches exécutées en arrière-plan (3 concurrentes max).
- `/like` et `/dislike` : note la dernière réponse dans l'historique des traces (`traces/interactions.jsonl`).
- `/apprendre` (`/learn`) : analyse vos retours notés et enrichit `PROFIL.md`.
- `/compare <question>` : lance un comparatif direct entre le cerveau normal et le cerveau non censuré.
- `/remember <texte>` : enregistre une note dans `notes/captures/` et met à jour `notes_index.json`.
- `/reload` : recharge les plugins PC à chaud.
- `/skills` : liste les skills Markdown prêts à l'emploi (`/setup-brain`, `/connect-tool`, `/skill-manager`, `/plan-projet`, `/email-pro`, `/graphify`).
