# Benchmark Complet des LLM Locaux — PC Francis (RX 7900 XTX 24 Go VRAM)

*(Copie synchronisée de `E:\JARVISPC\BENCHMARK_LLM_LOCAL.md`)*

- **Date** : 2026-12-08
- **Matériel** : AMD Radeon **RX 7900 XTX (24 Go VRAM)** · **32 Go RAM système** · SSD NVMe `E:\` (`124,1 Go` libres)
- **Périmètre** : **31 modèles locaux** inventoriés (21 Ollama + 9 LM Studio + 1 garde-fou 73 Go) + audit **Strata 0.2.19** (`Qwen3.8-Flash-Next-125B`)
- **Données brutes JSON** : `E:\JARVISPC\notes\_research\llm_benchmark_results.json`
- **Script utilitaire de réparation shards** : `E:\JARVISPC\scripts\fix_missing_shards.ps1`

## 🏆 Podiums Synthétiques
- **Meilleur Coder** : 🥇 `cyber-tiel-coder-35b-a3b-mtp-ttq-4.87bpw-q4_k_m:latest` (Ollama, **`128,5 t/s`**, **`100,0/100`**, Tools ✅) · 🥈 `qwen3.8:latest` (`98,9/100`, `67,8 t/s`) · 🥉 `swift-1.5-qwen3.8-27b-heretic-gsq-rco-iq3_s-mtp:latest` (`92,8/100`, `11,3 Go`).
- **Meilleur Généraliste** : 🥇 `imperum-rstrip-s15-l12-39-x1.5.q4_k_m:latest` (Ollama, **`144,8 t/s`**, **`100,0/100`**) · 🥈 `qwen3.6-35b-a3b-ud-q4_k_xl:latest` (`124,5 t/s`, `100,0/100`, Tools ✅) · 🥉 `qwen3.8-27b-turbo-fable-cold-fusion-735-882-heretic-uncensored-neo-coder-max-mtp` (LM Studio, `87,3 t/s`, **`100,0/100`**, **N°1 Global Tout-Terrain `93,6/100`**).
- **Meilleur Uncensored** : 🥇 `huihui-qwen3-coder-30b-a3b-instruct-abliterated-q4_k_m:latest` (**`164,6 t/s`**, **`100,0/100`**) · 🥈 `imperum` (`144,8 t/s`, `100,0/100`) · 🥉 `hermes3.6-35b-a3b-uncensored-genesis-apex-compact:latest` (`141,1 t/s`, `100,0/100`, Tools ✅) · `cyber-tiel-coder` (`128,5 t/s`, `100,0/100`).

Voir le rapport complet et détaillé dans `E:\JARVISPC\BENCHMARK_LLM_LOCAL.md`.
