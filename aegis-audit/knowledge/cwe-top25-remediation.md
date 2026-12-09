# CWE Top 25 — Guide de Remédiation Rapide

## CWE-89 : Injection SQL
- Remédiation : utiliser systématiquement des requêtes préparées (`sqlx`, `PDO::prepare`, `cursor.execute(sql, params)`, Prisma/ORM paramétré). Ne jamais formater de chaîne SQL avec `format!`, f-strings ou concaténation `+`.

## CWE-79 : Cross-Site Scripting (XSS)
- Remédiation : utiliser l'auto-échappement du moteur de template, `textContent` au lieu de `innerHTML`, assainir avec DOMPurify si du HTML riche est indispensable, et déployer une Content-Security-Policy restrictive.

## CWE-78 & CWE-95 : Injection de commandes OS / Évaluation de code
- Remédiation : remplacer `os.system` / `subprocess(..., shell=True)` / `child_process.exec` par des appels sans shell (`Command::new` en Rust, `subprocess.run([...], shell=False)` en Python, `execFile` en Node.js). Supprimer `eval()` et `new Function()`.

## CWE-22 : Path Traversal
- Remédiation : rejeter `..`, assainir les identifiants (regex stricte `^[a-zA-Z0-9_-]+$`), résoudre le chemin réel (`canonicalize`) et contrôler qu'il commence par le dossier de base autorisé.

## CWE-502 : Désérialisation non sécurisée
- Remédiation : utiliser JSON ou Protobuf pour l'échange de données. En Python, remplacer `yaml.load` par `yaml.safe_load` et proscrire `pickle` sur toute donnée externe.

## CWE-798 : Identifiants codés en dur
- Remédiation : sortir immédiatement clés API, tokens et mots de passe du code source vers des variables d'environnement injectées ou un gestionnaire de secrets, puis effectuer une rotation des identifiants exposés.
