mod agent_zero;
mod artex;
mod config;
mod llm;
mod opencode;
mod preflight;
mod rag;
mod replica;
mod report;
mod retro_map;
mod scanner;
mod skills;
mod web;
mod web_search;
mod workspace;

use anyhow::Result;
use clap::{Parser, Subcommand};
use config::AppConfig;
use rag::RagIndex;
use scanner::{system_hardening, ScanOptions};
use std::path::{Path, PathBuf};
use std::process::Command;

#[derive(Parser)]
#[command(
    name = "aegis-audit",
    version = "0.1.0",
    about = "Agent local Rust de cybersécurité défensive, audit DevSecOps et durcissement"
)]
struct Cli {
    #[command(subcommand)]
    command: Option<Commands>,
}

#[derive(Subcommand)]
enum Commands {
    /// Démarre l'interface bureau locale (Axum sur 127.0.0.1)
    Serve {
        #[arg(long, default_value_t = 8787)]
        port: u16,
        #[arg(long, default_value_t = false)]
        open: bool,
    },
    /// Détecte les moteurs LLM locaux actifs (Ollama, LM Studio, llama.cpp, Strata)
    Engines,
    /// Audit défensif d'un projet (SAST, secrets masqués, Docker/IaC, dépendances)
    Scan {
        path: PathBuf,
        #[arg(long, default_value = "exemple-interne")]
        workspace: String,
        #[arg(long, default_value_t = false)]
        ai: bool,
        #[arg(long)]
        engine: Option<String>,
        #[arg(long)]
        model: Option<String>,
        #[arg(long, default_value_t = false)]
        offensive: bool,
        /// Active l'analyse hacking offensive
        #[arg(long)]
        hacking: bool,
        /// Mode furtif : masque l'identité de l'outil lors des requêtes externes
        #[arg(long, default_value_t = false)]
        stealth: bool,
    },
    /// Audit de durcissement système Windows en lecture seule
    Hardening {
        #[arg(long, default_value = "exemple-interne")]
        workspace: String,
        #[arg(long, default_value_t = false)]
        ai: bool,
    },
    /// Liste ou crée des workspaces client isolés
    Workspaces {
        #[arg(long)]
        create: Option<String>,
    },
    /// Recherche BM25 dans la base documentaire défensive locale
    Rag {
        query: String,
        #[arg(long, default_value = "exemple-interne")]
        workspace: String,
    },
    /// Diagnostic environnement machine (runtimes, scanners, skills, RAG)
    Preflight,
    /// Affiche l'avancement du pipeline Replica (11 étapes) pour un workspace
    Replica {
        #[arg(long, default_value = "exemple-interne")]
        workspace: String,
    },
    /// Scanne les modèles du disque E: et synchronise opencode.json + llama-router-presets.ini
    OpencodeSync,
    /// Démarre le routeur llama-server (port 8081) exposant tous les GGUF de E:
    OpencodeRouter {
        #[arg(long, default_value_t = 8081)]
        port: u16,
    },
    /// Démarre un profil Strata (gros modèles MoE 125B / 35B sur port 8080)
    OpencodeStrata {
        profile_id: String,
    },
    /// Libère les 24 Go de VRAM en arrêtant llama-server.exe et strata.exe
    VramFree,
}

fn resolve_root_dir() -> PathBuf {
    let has_data = |p: &Path| p.join("config").exists() || p.join("skills").exists();

    let cwd = std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    if has_data(&cwd) {
        return cwd;
    }
    let cwd_sub = cwd.join("aegis-audit");
    if has_data(&cwd_sub) {
        return cwd_sub;
    }

    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            if has_data(parent) {
                return parent.to_path_buf();
            }
            let exe_sub = parent.join("aegis-audit");
            if has_data(&exe_sub) {
                return exe_sub;
            }
            if let Some(grand) = parent.parent().and_then(|p| p.parent()) {
                if has_data(grand) {
                    return grand.to_path_buf();
                }
            }
        }
    }
    cwd
}

#[tokio::main]
async fn main() -> Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "aegis_audit=info".into()),
        )
        .init();

    let cli = Cli::parse();
    let launched_without_args = cli.command.is_none();
    let command = cli.command.unwrap_or(Commands::Serve {
        port: 8787,
        open: true,
    });

    if let Err(err) = run_command_dispatch(command).await {
        eprintln!("\n[ERREUR] AegisAudit : {:#}", err);
        if launched_without_args {
            eprintln!("\nAppuyez sur Entrée pour fermer cette fenêtre...");
            let mut buf = String::new();
            let _ = std::io::stdin().read_line(&mut buf);
        }
        std::process::exit(1);
    }

    Ok(())
}

async fn run_command_dispatch(command: Commands) -> Result<()> {
    let root = resolve_root_dir();
    let cfg = AppConfig::load_or_default(&root);

    match command {
        Commands::Serve { port, open } => {
            let bind_addr = format!("127.0.0.1:{}", port);
            let url = format!("http://{}", bind_addr);
            let open_opt = if open { Some(url.as_str()) } else { None };
            if let Err(err) = web::start_server(root, &bind_addr, open_opt).await {
                let is_addr_in_use = err
                    .chain()
                    .any(|cause| {
                        cause
                            .downcast_ref::<std::io::Error>()
                            .map(|ioe| ioe.kind() == std::io::ErrorKind::AddrInUse)
                            .unwrap_or(false)
                    });
                if is_addr_in_use && open {
                    println!(
                        "AegisAudit semble déjà actif sur {} — ouverture de la fenêtre...",
                        url
                    );
                    let _ = open_browser_window(&url);
                    tokio::time::sleep(std::time::Duration::from_secs(2)).await;
                    return Ok(());
                }
                return Err(err);
            }
        }
        Commands::Engines => {
            let statuses = llm::discover_engines(&cfg).await;
            println!("=== Moteurs LLM locaux ===");
            for st in statuses {
                let state = if st.online { "EN LIGNE" } else { "HORS LIGNE" };
                println!("- [{}] {} ({})", state, st.label, st.base_url);
                if st.models.is_empty() {
                    println!("    Modèles : aucun détecté");
                } else {
                    println!("    Modèles : {}", st.models.join(", "));
                }
            }
        }
        Commands::Scan {
            path,
            workspace: ws_id,
            ai,
            engine,
            model,
            offensive,
            hacking: _,
            stealth,
        } => {
            let ws_root = root.join("workspaces");
            let ws_dir = workspace::ensure_workspace(&ws_root, &ws_id, None)?;
            let mut scan_options = ScanOptions::default();
            if offensive {
                // Pour l'analyse offensive, on active toutes les options
                scan_options.run_sast = true;
                scan_options.run_secrets = true;
                scan_options.run_infra = true;
                scan_options.run_deps = true;
            }
            scan_options.stealth_mode = stealth;
            let result = scanner::run_project_scan(&path, &ws_id, &scan_options)?;

            let mut ai_text = None;
            if ai {
                ai_text = run_cli_ai_analysis(&root, &cfg, &ws_id, &result, engine, model).await;
            }

            let (md_path, json_path) =
                report::save_scan_reports(&ws_dir, "audit-projet", &result, ai_text.as_deref())?;
            workspace::append_audit_log(
                &ws_root,
                &ws_id,
                "cli_scan",
                &format!(
                    "Cible: {} | Fichiers: {} | Constats: {} | Score: {}/100",
                    path.display(),
                    result.files_scanned,
                    result.summary.total,
                    result.summary.security_score
                ),
            )?;

            println!(
                "Audit terminé : {}/100 ({} fichiers, {} constats: {} critiques, {} élevées, {} moyennes, {} faibles)",
                result.summary.security_score,
                result.files_scanned,
                result.summary.total,
                result.summary.critical,
                result.summary.high,
                result.summary.medium,
                result.summary.low
            );
            println!("Rapport Markdown : {}", md_path.display());
            println!("Rapport JSON     : {}", json_path.display());
        }
        Commands::Hardening {
            workspace: ws_id,
            ai,
        } => {
            let ws_root = root.join("workspaces");
            let ws_dir = workspace::ensure_workspace(&ws_root, &ws_id, None)?;
            let result = system_hardening::run_windows_hardening_audit(&ws_id)?;

            let mut ai_text = None;
            if ai {
                ai_text = run_cli_ai_analysis(&root, &cfg, &ws_id, &result, None, None).await;
            }

            let (md_path, json_path) =
                report::save_scan_reports(&ws_dir, "audit-systeme", &result, ai_text.as_deref())?;
            workspace::append_audit_log(
                &ws_root,
                &ws_id,
                "cli_hardening",
                &format!("Score: {}/100 | Constats: {}", result.summary.security_score, result.summary.total),
            )?;

            println!(
                "Audit durcissement Windows terminé : {}/100 ({} points vérifiés/constats)",
                result.summary.security_score, result.summary.total
            );
            println!("Rapport Markdown : {}", md_path.display());
            println!("Rapport JSON     : {}", json_path.display());
        }
        Commands::Workspaces { create } => {
            let ws_root = root.join("workspaces");
            if let Some(id) = create {
                workspace::ensure_workspace(&ws_root, &id, None)?;
                println!("Workspace '{}' prêt.", id);
            }
            for ws in workspace::list_workspaces(&ws_root) {
                println!("- {} ({} rapports)", ws.id, ws.reports_count);
            }
        }
        Commands::Rag {
            query,
            workspace: ws_id,
        } => {
            let ws_dir = workspace::workspace_path(&root.join("workspaces"), &ws_id).ok();
            let index = RagIndex::build(&root.join("knowledge"), ws_dir.as_deref());
            let hits = index.search(&query, 5);
            if hits.is_empty() {
                println!("Aucun résultat RAG pour '{}'.", query);
            } else {
                for (i, h) in hits.iter().enumerate() {
                    println!(
                        "{}. [{}] {} (score {})\n{}\n",
                        i + 1,
                        h.source_name,
                        h.section_title,
                        h.score,
                        h.content
                    );
                }
            }
        }
        Commands::Preflight => {
            let pf = preflight::run_preflight(&root, &cfg);
            println!("=== Preflight Machine AegisAudit ===");
            println!("OS / Arch        : {} / {}", pf.os, pf.arch);
            println!("Dossier données  : {}", pf.data_dir);
            println!("Accès hôte opt-in: {}", if pf.host_access_enabled { "Activé" } else { "Désactivé" });
            println!(
                "Skills chargés   : {} Défensifs + {} Replica | Docs RAG: {}",
                pf.defensive_skills_count, pf.replica_skills_count, pf.rag_docs_count
            );
            println!("\nRuntimes :");
            for r in pf.runtimes {
                println!(" - {:13}: {}", r.name, if r.installed { "OK" } else { "absent" });
            }
            println!("\nScanners DevSecOps optionnels :");
            for s in pf.scanners {
                println!(" - {:13}: {}", s.name, if s.installed { "OK" } else { "absent" });
            }
        }
        Commands::Replica { workspace: ws_id } => {
            let st = replica::get_pipeline_state(&root.join("workspaces"), &ws_id)?;
            println!(
                "=== Pipeline Replica ({}) : {}/{} étapes terminées ===",
                st.workspace_id, st.completed_count, st.total_stages
            );
            for s in st.stages {
                let mark = if s.completed { "FAIT" } else { "EN ATTENTE" };
                println!(" - [{}] {} ({})", mark, s.title_fr, s.artifact_name);
            }
        }
        Commands::OpencodeSync => {
            let presets = opencode::default_presets_path(&root);
            let oc_json = opencode::default_opencode_config_path();
            let res = opencode::sync_opencode_config(&presets, &oc_json)?;
            println!("=== Synchronisation OpenCode & Disque E: terminée ===");
            println!("Modèles GGUF trouvés sur E: : {}", res.gguf_count);
            println!("Modèles Ollama trouvés      : {}", res.ollama_count);
            println!("Profils Strata trouvés      : {}", res.strata_count);
            println!("Presets llama.cpp           : {}", res.presets_path);
            println!("Configuration OpenCode      : {}", res.opencode_config_path);
            if let Some(bak) = res.backup_path {
                println!("Sauvegarde précédente       : {}", bak);
            }
        }
        Commands::OpencodeRouter { port } => {
            let presets = opencode::default_presets_path(&root);
            let msg = opencode::start_llama_router(&presets, port)?;
            println!("{}", msg);
        }
        Commands::OpencodeStrata { profile_id } => {
            let msg = opencode::start_strata_profile(&profile_id)?;
            println!("{}", msg);
        }
        Commands::VramFree => {
            let msg = opencode::stop_heavy_engines()?;
            println!("{}", msg);
        }
    }

    Ok(())
}

async fn run_cli_ai_analysis(
    root: &Path,
    cfg: &AppConfig,
    ws_id: &str,
    result: &scanner::ScanResult,
    engine_override: Option<String>,
    model_override: Option<String>,
) -> Option<String> {
    let eng_id = engine_override.unwrap_or_else(|| cfg.active_engine.clone());
    let model = model_override.unwrap_or_else(|| cfg.active_model.clone());
    let eng = cfg.find_engine(&eng_id)?;

    let mut digest = String::new();
    for f in result.findings.iter().take(20) {
        digest.push_str(&format!(
            "- [{}] {} ({}:{}) | {}\n",
            f.severity.label_fr(),
            f.title,
            f.file,
            f.line,
            f.cwe
        ));
    }
    let prompt = format!(
        "Synthétise cet audit défensif (score {}/100) et propose un plan de remédiation priorisé :\n{}",
        result.summary.security_score, digest
    );
    let ws_dir = workspace::workspace_path(&root.join("workspaces"), ws_id).ok();
    let idx = RagIndex::build(&root.join("knowledge"), ws_dir.as_deref());
    let rag_ctx = rag::format_rag_context(&idx.search(&digest, 3));
    let msgs = llm::build_guarded_messages(None, None, Some(&rag_ctx), &[], &prompt, cfg.god_mode);

    match llm::chat_completion(&eng.base_url, &eng.api_key, &model, &msgs, cfg.temperature, cfg.god_mode).await {
        Ok(txt) => Some(txt),
        Err(e) => {
            eprintln!("Avertissement analyse IA ignorée : {}", e);
            None
        }
    }
}

pub fn open_browser_window(url: &str) -> Result<()> {
    if std::env::var("AEGIS_NO_BROWSER").as_deref() == Ok("1") {
        return Ok(());
    }
    if cfg!(windows) {
        let edge_candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ];
        for edge in edge_candidates {
            if Path::new(edge).is_file() {
                if Command::new(edge)
                    .arg(format!("--app={}", url))
                    .spawn()
                    .is_ok()
                {
                    return Ok(());
                }
            }
        }
        let _ = Command::new("cmd").args(["/C", "start", "", url]).spawn();
    }
    Ok(())
}
