use anyhow::{anyhow, Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use std::collections::{HashMap, HashSet};
use std::fs;
use std::net::TcpStream;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;
use walkdir::WalkDir;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LocalDiskModel {
    pub id: String,
    pub display_name: String,
    pub path: String,
    pub mmproj_path: Option<String>,
    pub size_gb: f64,
    pub provider: String,
    pub cpu_moe_layers: Option<u32>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StrataProfile {
    pub id: String,
    pub label: String,
    pub config_path: String,
    pub port: u16,
    pub max_context: u32,
    pub has_vision: bool,
    pub backend: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OpenCodeCatalog {
    pub gguf_models: Vec<LocalDiskModel>,
    pub ollama_models: Vec<String>,
    pub strata_profiles: Vec<StrataProfile>,
    pub router_port: u16,
    pub router_online: bool,
    pub strata_port: u16,
    pub strata_online: bool,
    pub presets_path: String,
    pub opencode_config_path: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RouterLiveStatus {
    pub router_online: bool,
    pub loaded_model: Option<String>,
    pub worker_port: Option<u16>,
    pub n_ctx: Option<u64>,
    pub total_slots: Option<u64>,
    pub supports_tool_calls: Option<bool>,
    pub presets_ctx_size: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OpenCodeSyncResult {
    pub gguf_count: usize,
    pub ollama_count: usize,
    pub strata_count: usize,
    pub presets_path: String,
    pub opencode_config_path: String,
    pub backup_path: Option<String>,
}

pub fn default_scan_roots() -> Vec<PathBuf> {
    vec![
        PathBuf::from(r"E:\MODELS_LLM"),
        PathBuf::from(r"E:\Qwen3.8-Flash-Next-3bit"),
        PathBuf::from(r"E:\Strata-0.2.19\Strata-data\models"),
    ]
}

pub fn default_strata_terminal_dir() -> PathBuf {
    PathBuf::from(r"E:\Strata-0.2.19\Strata-0.2.19\terminal")
}

pub fn default_opencode_config_path() -> PathBuf {
    if let Ok(profile) = std::env::var("USERPROFILE") {
        return PathBuf::from(profile)
            .join(".config")
            .join("opencode")
            .join("opencode.json");
    }
    PathBuf::from(".config").join("opencode").join("opencode.json")
}

pub fn default_presets_path(root_dir: &Path) -> PathBuf {
    let parent = root_dir.parent().unwrap_or(root_dir);
    if parent.join("aegis-audit.exe").exists()
        || parent.file_name().and_then(|n| n.to_str()) == Some("AGENTS IA")
    {
        parent.join("llama-router-presets.ini")
    } else {
        root_dir.join("llama-router-presets.ini")
    }
}

pub fn compute_cpu_moe_layers(id_lower: &str, size_gb: f64) -> Option<u32> {
    if size_gb > 40.0 {
        Some(36)
    } else if size_gb > 19.5
        && (id_lower.contains("a3b")
            || id_lower.contains("35b")
            || id_lower.contains("30b")
            || id_lower.contains("moe"))
    {
        Some(4)
    } else {
        None
    }
}

pub fn discover_disk_models(scan_roots: &[PathBuf]) -> Vec<LocalDiskModel> {
    let mut all_gguf: Vec<PathBuf> = Vec::new();
    for root in scan_roots {
        if !root.exists() {
            continue;
        }
        for entry in WalkDir::new(root)
            .into_iter()
            .filter_map(|e| e.ok())
            .filter(|e| e.file_type().is_file())
        {
            let p = entry.path();
            if p.extension()
                .and_then(|e| e.to_str())
                .map(|s| s.eq_ignore_ascii_case("gguf"))
                .unwrap_or(false)
            {
                all_gguf.push(p.to_path_buf());
            }
        }
    }

    let mut by_dir: HashMap<PathBuf, Vec<PathBuf>> = HashMap::new();
    for p in all_gguf {
        if let Some(dir) = p.parent() {
            by_dir.entry(dir.to_path_buf()).or_default().push(p);
        }
    }

    let mut models = Vec::new();
    let mut used_ids = HashSet::new();

    for (dir, files) in by_dir {
        let mmproj_path = files
            .iter()
            .find(|f| {
                f.file_name()
                    .and_then(|n| n.to_str())
                    .map(|n| n.to_ascii_lowercase().starts_with("mmproj"))
                    .unwrap_or(false)
            })
            .map(|p| p.to_string_lossy().to_string());

        let mut total_model_bytes: u64 = 0;
        let mut primary_files: Vec<&PathBuf> = Vec::new();

        for f in &files {
            let name_lower = f
                .file_name()
                .and_then(|n| n.to_str())
                .map(|s| s.to_ascii_lowercase())
                .unwrap_or_default();
            if name_lower.starts_with("mmproj") || name_lower.contains("embed") {
                continue;
            }
            let size = fs::metadata(f).map(|m| m.len()).unwrap_or(0);
            total_model_bytes += size;

            if is_secondary_shard(&name_lower) {
                continue;
            }
            primary_files.push(f);
        }

        if primary_files.is_empty() {
            continue;
        }
        let multi_primary = primary_files.len() > 1;

        for f in primary_files {
            let file_bytes = if multi_primary {
                fs::metadata(f).map(|m| m.len()).unwrap_or(0)
            } else {
                total_model_bytes
            };
            let size_gb = ((file_bytes as f64 / 1_073_741_824.0) * 100.0).round() / 100.0;
            let raw_name = derive_model_name(&dir, f);
            let mut id = slugify_model_id(&raw_name);
            if id.is_empty() {
                id = "local-gguf".to_string();
            }
            let base_id = id.clone();
            let mut suffix = 2usize;
            while used_ids.contains(&id) {
                id = format!("{}-{}", base_id, suffix);
                suffix += 1;
            }
            used_ids.insert(id.clone());

            let cpu_moe_layers = compute_cpu_moe_layers(&id, size_gb);

            models.push(LocalDiskModel {
                id,
                display_name: raw_name,
                path: f.to_string_lossy().to_string(),
                mmproj_path: mmproj_path.clone(),
                size_gb,
                provider: "llamacpp-e".to_string(),
                cpu_moe_layers,
            });
        }
    }

    models.sort_by(|a, b| a.id.cmp(&b.id));
    models
}

pub fn discover_strata_profiles(terminal_dir: &Path) -> Vec<StrataProfile> {
    let mut profiles = Vec::new();
    if !terminal_dir.is_dir() {
        return profiles;
    }

    if let Ok(entries) = fs::read_dir(terminal_dir) {
        for entry in entries.flatten() {
            let p = entry.path();
            if !p.is_file() {
                continue;
            }
            let fname = p
                .file_name()
                .and_then(|n| n.to_str())
                .map(|s| s.to_ascii_lowercase())
                .unwrap_or_default();
            if !fname.starts_with("strata-") || !fname.ends_with(".json") {
                continue;
            }
            if let Ok(raw) = fs::read_to_string(&p) {
                if let Ok(json) = serde_json::from_str::<Value>(&raw) {
                    let id = json
                        .get("model_name")
                        .and_then(|v| v.as_str())
                        .map(String::from)
                        .unwrap_or_else(|| fname.trim_end_matches(".json").to_string());
                    let port = json
                        .get("port")
                        .and_then(|v| v.as_u64())
                        .unwrap_or(8080) as u16;
                    let has_vision = json.get("vision").is_some();
                    let backend = json
                        .get("backend")
                        .and_then(|v| v.as_str())
                        .unwrap_or("hip")
                        .to_string();

                    let mut max_context = 65536u32;
                    if let Some(args) = json.get("args").and_then(|v| v.as_array()) {
                        for pair in args.windows(2) {
                            if pair[0].as_str() == Some("--max-context") {
                                if let Some(c) = pair[1].as_str().and_then(|s| s.parse::<u32>().ok()) {
                                    max_context = c;
                                }
                            }
                        }
                    }

                    let label = if id.contains("iq3_xxs") || id.contains("flash-next") {
                        "Qwen 3.8 Flash Next 125B (Strata HIP 65K)".to_string()
                    } else if id.contains("qwen3.6") {
                        "Qwen 3.6 35B-A3B + Vision (Strata HIP 65K)".to_string()
                    } else {
                        format!("{} (Strata {})", id, backend.to_ascii_uppercase())
                    };

                    profiles.push(StrataProfile {
                        id,
                        label,
                        config_path: p.to_string_lossy().to_string(),
                        port,
                        max_context,
                        has_vision,
                        backend,
                    });
                }
            }
        }
    }

    profiles.sort_by(|a, b| a.id.cmp(&b.id));
    profiles
}

fn is_secondary_shard(name_lower: &str) -> bool {
    if let Some(pos) = name_lower.find("-of-") {
        if pos >= 6 {
            let prefix = &name_lower[pos - 6..pos];
            if prefix.starts_with('-') && prefix[1..].chars().all(|c| c.is_ascii_digit()) {
                return &prefix[1..] != "00001";
            }
        }
    }
    false
}

fn derive_model_name(dir: &Path, file: &Path) -> String {
    let stem = file
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("model");
    let lower = stem.to_ascii_lowercase();
    if lower == "model" {
        return dir
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("model")
            .to_string();
    }
    if let Some(idx) = lower.find("-00001-of-") {
        return stem[..idx].to_string();
    }
    stem.to_string()
}

pub fn slugify_model_id(name: &str) -> String {
    let mut out = String::new();
    let mut last_dash = false;
    for ch in name.chars() {
        let lc = ch.to_ascii_lowercase();
        if lc.is_ascii_alphanumeric() || lc == '.' || lc == '_' || lc == '-' {
            out.push(lc);
            last_dash = false;
        } else if !last_dash {
            out.push('-');
            last_dash = true;
        }
    }
    out.trim_matches('-').to_string()
}

pub fn discover_ollama_models() -> Vec<String> {
    let output = match Command::new("ollama").arg("list").output() {
        Ok(o) if o.status.success() => o,
        _ => return Vec::new(),
    };
    let text = String::from_utf8_lossy(&output.stdout);
    let mut models = Vec::new();
    for (idx, line) in text.lines().enumerate() {
        let trimmed = line.trim();
        if idx == 0 && trimmed.to_ascii_uppercase().starts_with("NAME") {
            continue;
        }
        if trimmed.is_empty() {
            continue;
        }
        if let Some(name) = trimmed.split_whitespace().next() {
            models.push(name.to_string());
        }
    }
    models
}

const QWEN3_CODER_TOOLS_TEMPLATE: &str = r"E:\AGENTS IA\aegis-audit\config\qwen3-coder-tools.jinja";

pub const DEFAULT_ROUTER_CTX_SIZE: u32 = 65536;

#[allow(dead_code)]
pub fn generate_llama_presets_ini(models: &[LocalDiskModel]) -> String {
    generate_llama_presets_ini_with_ctx(models, DEFAULT_ROUTER_CTX_SIZE)
}

pub fn generate_llama_presets_ini_with_ctx(models: &[LocalDiskModel], ctx_size: u32) -> String {
    let safe_ctx = if ctx_size < 4096 { 32768 } else { ctx_size };
    let mut ini = String::new();
    ini.push_str("version = 1\n\n");
    ini.push_str("[*]\n");
    ini.push_str("n-gpu-layers = 99\n");
    ini.push_str(&format!("ctx-size = {}\n", safe_ctx));
    ini.push_str("parallel = 1\n");
    ini.push_str("batch-size = 4096\n");
    ini.push_str("ubatch-size = 1024\n");
    ini.push_str("cache-ram = 12288\n");
    ini.push_str("flash-attn = on\n");
    ini.push_str("cache-type-k = q8_0\n");
    ini.push_str("cache-type-v = q8_0\n\n");

    let has_qwen3_coder_tpl = Path::new(QWEN3_CODER_TOOLS_TEMPLATE).is_file();
    for m in models {
        ini.push_str(&format!("[{}]\n", m.id));
        ini.push_str(&format!("model = {}\n", m.path));
        if let Some(mm) = &m.mmproj_path {
            ini.push_str(&format!("mmproj = {}\n", mm));
        }
        if let Some(moe) = m.cpu_moe_layers {
            ini.push_str(&format!("n-cpu-moe = {}\n", moe));
        }
        if m.id.contains("qwen3-coder") && has_qwen3_coder_tpl {
            ini.push_str(&format!(
                "chat-template-file = {}\n",
                QWEN3_CODER_TOOLS_TEMPLATE
            ));
        }
        ini.push('\n');
    }
    ini
}

pub fn read_presets_ctx_size(presets_path: &Path) -> u32 {
    if let Ok(raw) = fs::read_to_string(presets_path) {
        for line in raw.lines() {
            let trimmed = line.trim();
            if let Some(rest) = trimmed.strip_prefix("ctx-size") {
                if let Some(val) = rest.trim().strip_prefix('=') {
                    if let Ok(n) = val.trim().parse::<u32>() {
                        return n;
                    }
                }
            }
        }
    }
    DEFAULT_ROUTER_CTX_SIZE
}

pub fn sync_opencode_config(
    presets_path: &Path,
    opencode_json_path: &Path,
) -> Result<OpenCodeSyncResult> {
    let ctx_size = read_presets_ctx_size(presets_path);
    sync_opencode_config_with_ctx(presets_path, opencode_json_path, ctx_size)
}

pub fn sync_opencode_config_with_ctx(
    presets_path: &Path,
    opencode_json_path: &Path,
    ctx_size: u32,
) -> Result<OpenCodeSyncResult> {
    let safe_ctx = if ctx_size < 4096 { 32768 } else { ctx_size };
    let output_limit: u32 = if safe_ctx >= 65536 { 16384 } else { 8192 };
    let gguf_models = discover_disk_models(&default_scan_roots());
    let ollama_models = discover_ollama_models();
    let strata_profiles = discover_strata_profiles(&default_strata_terminal_dir());

    if let Some(parent) = presets_path.parent() {
        fs::create_dir_all(parent)?;
    }
    let ini_text = generate_llama_presets_ini_with_ctx(&gguf_models, safe_ctx);
    fs::write(presets_path, &ini_text).context("Impossible d'écrire llama-router-presets.ini")?;

    let mut backup_path = None;
    let mut root_obj: Map<String, Value> = if opencode_json_path.is_file() {
        let raw = fs::read_to_string(opencode_json_path).unwrap_or_default();
        let bak = opencode_json_path.with_extension("json.bak");
        if fs::write(&bak, &raw).is_ok() {
            backup_path = Some(bak.to_string_lossy().to_string());
        }
        serde_json::from_str::<Value>(&raw)
            .ok()
            .and_then(|v| v.as_object().cloned())
            .unwrap_or_default()
    } else {
        Map::new()
    };

    root_obj.insert(
        "$schema".to_string(),
        Value::String("https://opencode.ai/config.json".to_string()),
    );

    let mut providers = root_obj
        .get("provider")
        .and_then(|v| v.as_object())
        .cloned()
        .unwrap_or_default();

    // 1. Provider llamacpp-e (tous les GGUF de E:\ sur port 8081)
    let mut llama_models_map = Map::new();
    for m in &gguf_models {
        let mut tags = Vec::new();
        tags.push(format!("{:.1} Go", m.size_gb));
        if m.mmproj_path.is_some() {
            tags.push("Vision".to_string());
        }
        if let Some(moe) = m.cpu_moe_layers {
            tags.push(format!("MoE offload {}", moe));
        }
        let label = format!("{} ({})", m.display_name, tags.join(", "));
        llama_models_map.insert(
            m.id.clone(),
            serde_json::json!({
                "name": label,
                "tools": true,
                "limit": { "context": safe_ctx, "output": output_limit }
            }),
        );
    }
    providers.insert(
        "llamacpp-e".to_string(),
        serde_json::json!({
            "npm": "@ai-sdk/openai-compatible",
            "name": "Disque E: Routeur llama.cpp (RX 7900 XTX)",
            "options": {
                "baseURL": "http://127.0.0.1:8081/v1",
                "timeout": 600000
            },
            "models": llama_models_map
        }),
    );

    // 2. Provider strata (gros modèles MoE / 65K ROCm HIP sur port 8080)
    if !strata_profiles.is_empty() {
        let mut strata_map = Map::new();
        for sp in &strata_profiles {
            strata_map.insert(
                sp.id.clone(),
                serde_json::json!({
                    "name": sp.label,
                    "tools": true,
                    "limit": { "context": sp.max_context, "output": 16384 }
                }),
            );
        }
        providers.insert(
            "strata".to_string(),
            serde_json::json!({
                "npm": "@ai-sdk/openai-compatible",
                "name": "Strata Local (RX 7900 XTX)",
                "options": {
                    "baseURL": "http://127.0.0.1:8080/v1",
                    "apiKey": "strata",
                    "timeout": 600000
                },
                "models": strata_map
            }),
        );
    }

    // 3. Provider ollama (E:\MODELS_OLLAMA sur port 11434)
    let mut ollama_map = Map::new();
    for om in &ollama_models {
        ollama_map.insert(
            om.clone(),
            serde_json::json!({
                "name": format!("{} (Ollama E:)", om),
                "tools": true,
                "limit": { "context": 32768, "output": 8192 }
            }),
        );
    }
    providers.insert(
        "ollama".to_string(),
        serde_json::json!({
            "npm": "@ai-sdk/openai-compatible",
            "name": "Ollama Local (E:\\MODELS_OLLAMA)",
            "options": {
                "baseURL": "http://127.0.0.1:11434/v1",
                "timeout": 600000
            },
            "models": ollama_map
        }),
    );

    // 4. Correction éventuelle lmstudio baseURL
    if let Some(lm) = providers.get_mut("lmstudio").and_then(|v| v.as_object_mut()) {
        if let Some(opts) = lm.get_mut("options").and_then(|v| v.as_object_mut()) {
            let cur = opts.get("baseURL").and_then(|v| v.as_str()).unwrap_or("");
            if cur == "http://127.0.0" || cur.is_empty() {
                opts.insert(
                    "baseURL".to_string(),
                    Value::String("http://127.0.0.1:1234/v1".to_string()),
                );
            }
        }
    }

    root_obj.insert("provider".to_string(), Value::Object(providers));

    if !root_obj.contains_key("model") {
        let default_model = if let Some(first) = gguf_models.iter().find(|m| m.id.contains("qwen3.6")) {
            format!("llamacpp-e/{}", first.id)
        } else if let Some(sp) = strata_profiles.first() {
            format!("strata/{}", sp.id)
        } else if let Some(coder) = gguf_models
            .iter()
            .find(|m| m.id.contains("huihui-qwen3-coder"))
        {
            format!("llamacpp-e/{}", coder.id)
        } else if let Some(first) = ollama_models.first() {
            format!("ollama/{}", first)
        } else {
            "ollama/qwen3.8:latest".to_string()
        };
        root_obj.insert("model".to_string(), Value::String(default_model));
    }

    if let Some(parent) = opencode_json_path.parent() {
        fs::create_dir_all(parent)?;
    }
    let serialized = serde_json::to_string_pretty(&Value::Object(root_obj))?;
    fs::write(opencode_json_path, serialized).context("Impossible d'écrire opencode.json")?;

    Ok(OpenCodeSyncResult {
        gguf_count: gguf_models.len(),
        ollama_count: ollama_models.len(),
        strata_count: strata_profiles.len(),
        presets_path: presets_path.to_string_lossy().to_string(),
        opencode_config_path: opencode_json_path.to_string_lossy().to_string(),
        backup_path,
    })
}

pub fn is_port_listening(port: u16) -> bool {
    let addr = format!("127.0.0.1:{}", port);
    if let Ok(sock) = addr.parse() {
        TcpStream::connect_timeout(&sock, Duration::from_millis(350)).is_ok()
    } else {
        false
    }
}

pub fn find_llama_server_exe() -> Option<PathBuf> {
    let candidates = [
        PathBuf::from(r"C:\Users\FP123\AppData\Local\Programs\llama.cpp\llama-server.exe"),
        PathBuf::from(r"C:\Users\FP123\Downloads\llama-b12606-bin-win-vulkan-x64\llama-server.exe"),
    ];
    for c in candidates {
        if c.is_file() {
            return Some(c);
        }
    }
    if let Ok(path_var) = std::env::var("PATH") {
        for dir in std::env::split_paths(&path_var) {
            let p = dir.join("llama-server.exe");
            if p.is_file() {
                return Some(p);
            }
        }
    }
    None
}

pub fn stop_heavy_engines() -> Result<String> {
    if cfg!(windows) {
        for img in ["llama-server.exe", "strata.exe", "strata-vision.exe", "strata-vision-hip.exe"] {
            let _ = Command::new("taskkill")
                .args(["/F", "/IM", img])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();
        }
    }
    Ok("VRAM libérée (processus llama-server.exe et strata.exe arrêtés s'ils étaient actifs).".to_string())
}

pub fn start_llama_router(presets_path: &Path, port: u16) -> Result<String> {
    if is_port_listening(port) {
        return Ok(format!(
            "Le routeur llama-server est déjà actif sur 127.0.0.1:{}",
            port
        ));
    }
    if !presets_path.is_file() {
        return Err(anyhow!(
            "Fichier presets introuvable ({}). Lancez d'abord la synchronisation OpenCode.",
            presets_path.display()
        ));
    }
    let exe =
        find_llama_server_exe().ok_or_else(|| anyhow!("llama-server.exe introuvable sur la machine"))?;

    // Avoid VRAM conflict if Strata is currently holding the 24 GB VRAM
    if is_port_listening(8080) {
        let _ = stop_heavy_engines();
        std::thread::sleep(Duration::from_millis(800));
    }

    Command::new(&exe)
        .args([
            "--models-preset",
            &presets_path.to_string_lossy(),
            "--models-max",
            "1",
            "--models-autoload",
            "--sleep-idle-seconds",
            "300",
            "--host",
            "127.0.0.1",
            "--port",
            &port.to_string(),
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .context("Impossible de démarrer llama-server.exe")?;

    Ok(format!(
        "Routeur llama-server démarré sur http://127.0.0.1:{}/v1 avec {}",
        port,
        presets_path.display()
    ))
}

pub fn restart_llama_router(presets_path: &Path, port: u16) -> Result<String> {
    let _ = stop_heavy_engines();
    std::thread::sleep(Duration::from_millis(800));
    start_llama_router(presets_path, port)
}

fn find_llama_worker_ports(router_port: u16) -> Vec<u16> {
    let mut ports = Vec::new();
    if !cfg!(windows) {
        return ports;
    }
    let tl = match Command::new("tasklist")
        .args(["/FI", "IMAGENAME eq llama-server.exe", "/FO", "CSV", "/NH"])
        .output()
    {
        Ok(o) if o.status.success() => String::from_utf8_lossy(&o.stdout).to_string(),
        _ => return ports,
    };
    let mut pids: HashSet<String> = HashSet::new();
    for line in tl.lines() {
        let cols: Vec<&str> = line.split(',').collect();
        if cols.len() >= 2 {
            let pid = cols[1].trim().trim_matches('"');
            if !pid.is_empty() && pid.chars().all(|c| c.is_ascii_digit()) {
                pids.insert(pid.to_string());
            }
        }
    }
    if pids.is_empty() {
        return ports;
    }
    let ns = match Command::new("netstat").args(["-ano", "-p", "TCP"]).output() {
        Ok(o) if o.status.success() => String::from_utf8_lossy(&o.stdout).to_string(),
        _ => return ports,
    };
    for line in ns.lines() {
        if !line.contains("LISTENING") {
            continue;
        }
        let parts: Vec<&str> = line.split_whitespace().collect();
        if parts.len() >= 5 {
            let pid = parts[parts.len() - 1];
            if pids.contains(pid) {
                if let Some(port_str) = parts[1].rsplit(':').next() {
                    if let Ok(p) = port_str.parse::<u16>() {
                        if p != router_port && !ports.contains(&p) {
                            ports.push(p);
                        }
                    }
                }
            }
        }
    }
    ports
}

pub async fn get_router_live_status(presets_path: &Path) -> RouterLiveStatus {
    let router_online = is_port_listening(8081);
    let presets_ctx_size = read_presets_ctx_size(presets_path);
    let mut status = RouterLiveStatus {
        router_online,
        loaded_model: None,
        worker_port: None,
        n_ctx: None,
        total_slots: None,
        supports_tool_calls: None,
        presets_ctx_size,
    };
    if !router_online {
        return status;
    }

    let client = match reqwest::Client::builder()
        .timeout(Duration::from_secs(2))
        .build()
    {
        Ok(c) => c,
        Err(_) => return status,
    };

    if let Ok(resp) = client.get("http://127.0.0.1:8081/models").send().await {
        if let Ok(json) = resp.json::<Value>().await {
            if let Some(arr) = json.get("data").and_then(|v| v.as_array()) {
                for item in arr {
                    let st = item
                        .get("status")
                        .and_then(|s| s.get("value"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    if st == "loaded" {
                        status.loaded_model = item
                            .get("id")
                            .and_then(|v| v.as_str())
                            .map(String::from);
                        break;
                    }
                }
            }
        }
    }

    for wp in find_llama_worker_ports(8081) {
        let url = format!("http://127.0.0.1:{}/props", wp);
        if let Ok(resp) = client.get(&url).send().await {
            if let Ok(props) = resp.json::<Value>().await {
                status.worker_port = Some(wp);
                status.n_ctx = props
                    .get("default_generation_settings")
                    .and_then(|g| g.get("n_ctx"))
                    .and_then(|v| v.as_u64());
                status.total_slots = props.get("total_slots").and_then(|v| v.as_u64());
                status.supports_tool_calls = props
                    .get("chat_template_caps")
                    .and_then(|c| c.get("supports_tool_calls"))
                    .and_then(|v| v.as_bool());
                if status.loaded_model.is_none() {
                    status.loaded_model = props
                        .get("model_path")
                        .and_then(|v| v.as_str())
                        .and_then(|p| Path::new(p).file_stem().and_then(|s| s.to_str()))
                        .map(String::from);
                }
                break;
            }
        }
    }

    status
}

pub fn start_strata_profile(profile_id: &str) -> Result<String> {
    let term_dir = default_strata_terminal_dir();
    let profiles = discover_strata_profiles(&term_dir);
    let profile = profiles
        .into_iter()
        .find(|p| p.id == profile_id || p.id.contains(profile_id))
        .ok_or_else(|| anyhow!("Profil Strata introuvable: {}", profile_id))?;

    let python_exe = term_dir.join(".venv").join("Scripts").join("python.exe");
    let server_py = term_dir.join("serve").join("server.py");
    if !python_exe.is_file() || !server_py.is_file() {
        return Err(anyhow!(
            "Environnement Strata introuvable dans {}",
            term_dir.display()
        ));
    }

    // Free VRAM from any existing llama-server / previous Strata engine
    let _ = stop_heavy_engines();
    std::thread::sleep(Duration::from_millis(800));

    Command::new(&python_exe)
        .current_dir(&term_dir)
        .args([
            &server_py.to_string_lossy().to_string(),
            "--engine",
            "strata",
            "--config",
            &profile.config_path,
            "--port",
            &profile.port.to_string(),
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .context("Impossible de démarrer Strata")?;

    Ok(format!(
        "Strata démarré pour '{}' sur http://127.0.0.1:{}/v1 (VRAM libérée au préalable).",
        profile.label, profile.port
    ))
}

pub fn launch_opencode_terminal(
    root_dir: &Path,
    project_dir: Option<&str>,
    mode: &str,
) -> Result<String> {
    let presets = default_presets_path(root_dir);
    let oc_json = default_opencode_config_path();
    let sync_res = sync_opencode_config(&presets, &oc_json)?;

    let engine_msg = match mode {
        "router" => start_llama_router(&presets, 8081)?,
        "strata-125b" => start_strata_profile("qwen3.8-flash-next")?,
        "strata-35b" => start_strata_profile("qwen3.6-35b")?,
        _ => "OpenCode lancé avec le moteur déjà actif (Ollama / LM Studio / config actuelle).".to_string(),
    };

    let target_dir = match project_dir.map(str::trim).filter(|s| !s.is_empty()) {
        Some(raw) => {
            let p = PathBuf::from(raw);
            if !p.is_dir() {
                return Err(anyhow!("Le dossier projet n'existe pas: {}", raw));
            }
            p
        }
        None => {
            let parent = root_dir.parent().unwrap_or(root_dir);
            if parent.is_dir() {
                parent.to_path_buf()
            } else {
                root_dir.to_path_buf()
            }
        }
    };

    if cfg!(windows) {
        Command::new("cmd")
            .args([
                "/C",
                "start",
                "OpenCode Local",
                "/D",
                &target_dir.to_string_lossy(),
                "cmd",
                "/K",
                "opencode",
            ])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .context("Impossible d'ouvrir le terminal OpenCode")?;
    }

    Ok(format!(
        "{} | {} modèles synchronisés | Terminal OpenCode ouvert dans {}",
        engine_msg,
        sync_res.gguf_count + sync_res.ollama_count + sync_res.strata_count,
        target_dir.display()
    ))
}

pub fn get_catalog(root_dir: &Path) -> OpenCodeCatalog {
    let presets_path = default_presets_path(root_dir);
    let opencode_path = default_opencode_config_path();
    OpenCodeCatalog {
        gguf_models: discover_disk_models(&default_scan_roots()),
        ollama_models: discover_ollama_models(),
        strata_profiles: discover_strata_profiles(&default_strata_terminal_dir()),
        router_port: 8081,
        router_online: is_port_listening(8081),
        strata_port: 8080,
        strata_online: is_port_listening(8080),
        presets_path: presets_path.to_string_lossy().to_string(),
        opencode_config_path: opencode_path.to_string_lossy().to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn discovers_models_pairs_mmproj_and_skips_secondary_shards() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let tmp = std::env::temp_dir().join(format!("aegis_oc_test_{}", nonce));
        let model_dir = tmp.join("Qwen3.6-35B");
        fs::create_dir_all(&model_dir).unwrap();
        fs::write(model_dir.join("Qwen3.6-35B-00001-of-00002.gguf"), b"1234").unwrap();
        fs::write(model_dir.join("Qwen3.6-35B-00002-of-00002.gguf"), b"5678").unwrap();
        fs::write(model_dir.join("mmproj-F16.gguf"), b"mm").unwrap();

        let found = discover_disk_models(&[tmp.clone()]);
        assert_eq!(found.len(), 1);
        assert_eq!(found[0].id, "qwen3.6-35b");
        assert!(found[0].mmproj_path.is_some());

        let ini = generate_llama_presets_ini(&found);
        assert!(ini.contains("version = 1"));
        assert!(ini.contains("ctx-size = 65536"));
        assert!(ini.contains("parallel = 1"));
        assert!(ini.contains("batch-size = 4096"));
        assert!(ini.contains("ubatch-size = 1024"));
        assert!(ini.contains("cache-ram = 12288"));
        assert!(ini.contains("[qwen3.6-35b]"));
        assert!(ini.contains("mmproj = "));

        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn generates_presets_with_custom_context_size() {
        let models = vec![LocalDiskModel {
            id: "demo-model".to_string(),
            display_name: "Demo".to_string(),
            path: r"E:\MODELS_LLM\demo.gguf".to_string(),
            mmproj_path: None,
            size_gb: 8.0,
            provider: "llamacpp-e".to_string(),
            cpu_moe_layers: None,
        }];
        let ini_32k = generate_llama_presets_ini_with_ctx(&models, 32768);
        assert!(ini_32k.contains("ctx-size = 32768"));
        assert!(ini_32k.contains("parallel = 1"));
        assert!(ini_32k.contains("batch-size = 4096"));
    }

    #[test]
    fn computes_moe_offload_layers_for_heavy_models() {
        assert_eq!(compute_cpu_moe_layers("qwen3.8-flash-next-ud-q3_k_xl", 83.32), Some(36));
        assert_eq!(compute_cpu_moe_layers("qwen3.6-35b-a3b-ud-q4_k_xl", 21.28), Some(4));
        assert_eq!(compute_cpu_moe_layers("green-coding-qwen2.5-coder-14b-q4_k_m", 8.37), None);
    }

    #[test]
    fn injects_chat_template_file_for_qwen3_coder_in_presets() {
        let models = vec![LocalDiskModel {
            id: "huihui-qwen3-coder-30b-a3b-instruct-abliterated-q4_k_m".to_string(),
            display_name: "huihui-qwen3-coder-30b".to_string(),
            path: r"E:\MODELS_LLM\huihui.gguf".to_string(),
            mmproj_path: None,
            size_gb: 17.3,
            provider: "llamacpp-e".to_string(),
            cpu_moe_layers: None,
        }];
        let ini = generate_llama_presets_ini(&models);
        assert!(ini.contains("chat-template-file = E:\\AGENTS IA\\aegis-audit\\config\\qwen3-coder-tools.jinja"));
    }
}
