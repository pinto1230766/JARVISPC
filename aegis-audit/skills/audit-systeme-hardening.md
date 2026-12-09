---
name: Audit Durcissement Système (CIS / ANSSI)
description: Analyse de la posture défensive d'un poste ou serveur Windows/Linux en lecture seule selon CIS et ANSSI.
domain: System Hardening
---

# Protocole d'Audit & Durcissement Système

## Objectif
Évaluer la configuration de sécurité locale du système d'exploitation (Windows ou Linux) sans aucune modification automatique ni action intrusive.

## Axes d'analyse
1. **Protection antivirale & EDR** : Windows Defender actif, protection temps réel, signatures à jour.
2. **Pare-feu hôte** : tous les profils (Domaine, Privé, Public) activés avec politique entrante par défaut bloquée.
3. **Contrôle des privilèges** : UAC activé (`EnableLUA = 1`), séparation comptes admin / utilisateur quotidien, principe du moindre privilège.
4. **Protocoles obsolètes & accès distants** :
   - SMBv1 désactivé.
   - RDP désactivé si inutile, sinon NLA (Network Level Authentication) obligatoire et restriction IP/VPN.
   - Politique d'exécution PowerShell restreinte (`RemoteSigned` ou `AllSigned`).
5. **Exposition réseau locale** : inventorier les ports TCP/UDP en écoute sur `0.0.0.0` et recommander la liaison sur `127.0.0.1` pour les services locaux (dont les moteurs LLM).

## Format de sortie
Synthétiser chaque point de contrôle (Conforme / À durcir / Critique) avec la commande ou stratégie GPO de remédiation validée par l'administrateur.
