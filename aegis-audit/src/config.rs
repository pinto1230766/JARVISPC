use anyhow::{Context, Result};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EnginePreset {
    pub id: String,
    pub label: String,
    pub base_url: String,
    #[serde(default)]
    pub native_models_url: Option<String>,
    #[serde(default)]
    pub api_key: String,
    #[serde(default)]
    pub notes: String,
}

fn default_true() -> bool {
    true
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AppConfig {
    pub active_engine: String,
    pub active_model: String,
    pub fast_triage_model: String,
    pub bind_addr: String,
    pub temperature: f32,
    #[serde(default = "default_true")]
    pub host_access_enabled: bool,
    pub god_mode: bool,
    pub engines: Vec<EnginePreset>,
}

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            active_engine: "llama_cpp".to_string(),
            active_model: "huihui-qwen3-coder-30b-a3b-instruct-abliterated-q4_k_m".to_string(),
            fast_triage_model: "lfm3-1.7b-uncensored-ad-q6_k".to_string(),
            bind_addr: "127.0.0.1:8787".to_string(),
            temperature: 0.15,
            host_access_enabled: true,
            god_mode: false,
            engines: vec![
                EnginePreset {
                    id: "ollama".to_string(),
                    label: "Ollama (Local)".to_string(),
                    base_url: "http://127.0.0.1:11434/v1".to_string(),
                    native_models_url: Some("http://127.0.0.1:11434/api/tags".to_string()),
                    api_key: String::new(),
                    notes: "Idéal pour démarrer vite et gérer plusieurs modèles GGUF locaux.".to_string(),
                },
                EnginePreset {
                    id: "lm_studio".to_string(),
                    label: "LM Studio".to_string(),
                    base_url: "http://127.0.0.1:1234/v1".to_string(),
                    native_models_url: None,
                    api_key: String::new(),
                    notes: "Interface graphique pratique avec support Vulkan/ROCm sur AMD RX 7900 XTX.".to_string(),
                },
                EnginePreset {
                    id: "llama_cpp".to_string(),
                    label: "llama.cpp Routeur (Disque E:)".to_string(),
                    base_url: "http://127.0.0.1:8081/v1".to_string(),
                    native_models_url: None,
                    api_key: String::new(),
                    notes: "Routeur multi-modèles sur tous les GGUF de E:\\ (port 8081).".to_string(),
                },
                EnginePreset {
                    id: "strata".to_string(),
                    label: "Strata (MoE Engine)".to_string(),
                    base_url: "http://127.0.0.1:8080/v1".to_string(),
                    native_models_url: None,
                    api_key: "strata".to_string(),
                    notes: "Spécialisé pour les grands modèles MoE via tiering VRAM + RAM (port 8080).".to_string(),
                },
            ],
        }
    }
}

impl AppConfig {
    pub fn load_or_default(root: &Path) -> Self {
        let user_cfg = root.join("config").join("aegis_config.json");
        if user_cfg.exists() {
            if let Ok(raw) = fs::read_to_string(&user_cfg) {
                if let Ok(cfg) = serde_json::from_str::<AppConfig>(&raw) {
                    return cfg;
                }
            }
        }
        let default_cfg = root.join("config").join("default_config.json");
        if default_cfg.exists() {
            if let Ok(raw) = fs::read_to_string(&default_cfg) {
                if let Ok(cfg) = serde_json::from_str::<AppConfig>(&raw) {
                    return cfg;
                }
            }
        }
        Self::default()
    }

    pub fn save(&self, root: &Path) -> Result<PathBuf> {
        let cfg_dir = root.join("config");
        fs::create_dir_all(&cfg_dir).context("Impossible de créer le dossier config")?;
        let target = cfg_dir.join("aegis_config.json");
        let serialized = serde_json::to_string_pretty(self)?;
        fs::write(&target, serialized).context("Impossible d'écrire aegis_config.json")?;
        Ok(target)
    }

    pub fn find_engine(&self, id: &str) -> Option<&EnginePreset> {
        self.engines.iter().find(|e| e.id == id)
    }

    pub fn add_or_update_engine(&mut self, preset: EnginePreset) {
        if let Some(existing) = self.engines.iter_mut().find(|e| e.id == preset.id) {
            *existing = preset;
        } else {
            self.engines.push(preset);
        }
    }

    pub fn remove_engine(&mut self, id: &str) -> bool {
        let before = self.engines.len();
        self.engines.retain(|e| e.id != id);
        self.engines.len() != before
    }
}
