---
name: graphify
description: Construit et interroge le graphe de connaissances local Graphify (code, architecture, dépendances, PDFs) pour comprendre un projet sans lire tous les fichiers.
---
# Skill : Graphify (Graphe de connaissances local)

Lorsque Monsieur invoque `/graphify` ou pose une question sur l'architecture ou les dépendances du projet :
1. Si le graphe n'existe pas encore ou que Monsieur demande de reconstruire, utilise `graphify_build`.
2. Pour une question générale d'architecture, utilise `graphify_query`.
3. Pour inspecter une fonction, classe ou module précis, utilise `graphify_explain`.
4. Pour comprendre comment deux composants sont reliés, utilise `graphify_path`.
5. Synthétise toujours le résultat clairement en français en citant les fichiers et relations clés.
