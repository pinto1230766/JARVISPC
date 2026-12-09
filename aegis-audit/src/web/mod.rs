use crate::agent_zero;
use crate::artex;
use crate::config::{AppConfig, EnginePreset};
use crate::llm::{self, ChatMessage};
use crate::opencode;
use crate::preflight;
use crate::rag::{self, RagIndex};
use crate::replica;
use crate::report;
use crate::retro_map;
use crate::scanner::{self, system_hardening, ScanOptions, ScanResult};
use crate::skills;
use crate::web_search;
use crate::workspace;
use axum::extract::{Path as AxumPath, Query, State};
use axum::http::{header, HeaderValue, StatusCode};
use axum::response::{Html, IntoResponse, Json, Response};
use axum::routing::{delete, get, post};
use axum::Router;
use serde::{Deserialize, Serialize};
use std::fs;
use std::net::SocketAddr;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use tokio::sync::RwLock;

#[derive(Clone)]
pub struct AppState {
    pub root_dir: PathBuf,
    pub config: Arc<RwLock<AppConfig>>,
}

#[derive(Debug, Deserialize)]
struct CreateWorkspaceReq {
    id: String,
    label: Option<String>,
}

#[derive(Debug, Deserialize)]
struct UpdateMemoryReq {
    context_md: Option<String>,
    memory_md: Option<String>,
    append_memory: Option<String>,
}

#[derive(Debug, Deserialize)]
struct SaveSkillReq {
    content: String,
}

#[derive(Debug, Deserialize)]
struct RagSearchQuery {
    q: String,
    workspace: Option<String>,
    top_k: Option<usize>,
}

#[derive(Debug, Deserialize)]
struct CreateRagDocReq {
    name: String,
    content: String,
}

#[derive(Debug, Deserialize)]
struct ScanReq {
    target_path: String,
    workspace_id: String,
    #[serde(default = "default_true")]
    run_sast: bool,
    #[serde(default = "default_true")]
    run_secrets: bool,
    #[serde(default = "default_true")]
    run_infra: bool,
    #[serde(default = "default_true")]
    run_deps: bool,
    #[serde(default = "default_true")]
    run_cve: bool,
    #[serde(default)]
    run_git_history: bool,
    #[serde(default)]
    run_web_hacking: bool,
    #[serde(default)]
    run_phone_hacking: bool,
    #[serde(default)]
    run_app_hacking: bool,
    #[serde(default)]
    run_social_hacking: bool,
    #[serde(default)]
    run_pc_hacking: bool,
    #[serde(default)]
    run_wifi_hacking: bool,
    #[serde(default)]
    run_game_hacking: bool,
    #[serde(default)]
    stealth_mode: bool,
}

#[derive(Debug, Deserialize)]
struct HeaderScanReq {
    url: String,
    workspace_id: String,
    #[serde(default)]
    stealth_mode: bool,
}

fn default_true() -> bool {
    true
}

#[derive(Debug, Deserialize)]
struct HardeningReq {
    workspace_id: String,
}

#[derive(Debug, Deserialize)]
struct ChatReq {
    workspace_id: String,
    skill_id: Option<String>,
    engine_id: Option<String>,
    model: Option<String>,
    prompt: String,
    #[serde(default)]
    history: Vec<ChatMessage>,
    #[serde(default = "default_true")]
    use_rag: bool,
    #[serde(default)]
    use_web: bool,
    #[serde(default)]
    stealth_mode: bool,
}

#[derive(Debug, Serialize)]
struct ChatResp {
    reply: String,
    engine_used: String,
    model_used: String,
    rag_sources: Vec<String>,
}

#[derive(Debug, Deserialize)]
struct AnalyzeReportReq {
    workspace_id: String,
    engine_id: Option<String>,
    model: Option<String>,
    scan: ScanResult,
}

#[derive(Debug, Deserialize)]
struct CustomEngineReq {
    id: String,
    label: String,
    base_url: String,
    #[serde(default)]
    api_key: String,
    #[serde(default)]
    notes: String,
}

#[derive(Debug, Deserialize)]
struct SaveReplicaArtifactReq {
    content: String,
}

#[derive(Debug, Deserialize)]
struct RunReplicaStageReq {
    brief: String,
    engine_id: Option<String>,
    model: Option<String>,
    #[serde(default = "default_main_tier")]
    model_tier: String,
    #[serde(default = "default_true")]
    use_rag: bool,
    #[serde(default)]
    _use_web: bool,
}

#[derive(Debug, Deserialize)]
struct MaterializeReplicaReq {
    project_name: String,
    brief: String,
    engine_id: Option<String>,
    model: Option<String>,
    #[serde(default = "default_main_tier")]
    model_tier: String,
    #[serde(default)]
    template_kind: Option<String>,
}

#[derive(Debug, Deserialize)]
struct OpenReplicaFolderReq {
    project_slug: String,
}

fn default_main_tier() -> String {
    "main".to_string()
}

pub async fn start_server(
    root_dir: PathBuf,
    bind_addr: &str,
    on_ready_open_url: Option<&str>,
) -> anyhow::Result<()> {
    let config = AppConfig::load_or_default(&root_dir);
    let data_dir_display = root_dir.display().to_string();
    let state = AppState {
        root_dir,
        config: Arc::new(RwLock::new(config)),
    };

    let app = Router::new()
        .route("/", get(serve_ui))
        .route("/ui.css", get(serve_css))
        .route("/api/config", get(get_config).post(update_config))
        .route("/api/preflight", get(get_preflight))
        .route("/api/engines", get(get_engines))
        .route("/api/engines/custom", post(add_custom_engine))
        .route("/api/engines/:id", delete(remove_custom_engine))
        .route("/api/opencode/models", get(get_opencode_models))
        .route("/api/opencode/sync", post(sync_opencode))
        .route("/api/opencode/router/status", get(get_opencode_router_status))
        .route("/api/opencode/router/start", post(start_opencode_router))
        .route("/api/opencode/router/restart", post(restart_opencode_router))
        .route("/api/opencode/router/profile", post(set_opencode_router_profile))
        .route("/api/opencode/strata/start", post(start_opencode_strata))
        .route("/api/opencode/vram/free", post(free_vram))
        .route("/api/opencode/launch", post(launch_opencode))
        .route("/api/hermes/launch", post(launch_hermes))
        .route("/api/agent-zero/status", get(get_agent_zero_status))
        .route("/api/agent-zero/start", post(start_agent_zero))
        .route("/api/agent-zero/stop", post(stop_agent_zero))
        .route("/api/artex/status", get(get_artex_status))
        .route("/api/artex/start", post(start_artex))
        .route("/api/artex/stop", post(stop_artex))
        .route("/api/retro/map", post(run_retro_map))
        .route("/api/retro/analyze", post(analyze_retro_map))
        .route("/api/workspaces", get(list_workspaces).post(create_workspace))
        .route("/api/workspaces/:id", get(get_workspace))
        .route("/api/workspaces/:id/memory", post(update_workspace_memory))
        .route("/api/workspaces/:id/reports/:name", get(get_report))
        .route("/api/workspaces/:id/reports/sarif", get(get_workspace_sarif_latest))
        .route("/api/workspaces/:id/reports/:name/sarif", get(get_workspace_sarif))
        .route("/api/workspaces/:id/diff", get(diff_workspace_scans))
        .route("/api/skills", get(list_skills))
        .route("/api/skills/:id", post(save_skill))
        .route("/api/replica/:workspace_id", get(get_replica_pipeline))
        .route("/api/replica/:workspace_id/projects", get(list_replica_projects))
        .route("/api/replica/:workspace_id/open-folder", post(open_replica_folder))
        .route("/api/replica/:workspace_id/preview/:slug/*file_path", get(preview_replica_file))
        .route("/api/replica/:workspace_id/materialize", post(materialize_replica_project))
        .route("/api/replica/:workspace_id/:stage_id", get(get_replica_stage))
        .route("/api/replica/:workspace_id/:stage_id/save", post(save_replica_stage))
        .route("/api/replica/:workspace_id/:stage_id/run", post(run_replica_stage))
        .route("/api/rag/docs", get(list_rag_docs).post(create_rag_doc))
        .route("/api/rag/search", get(search_rag))
        .route("/api/scan", post(run_scan))
        .route("/api/scan-headers", post(run_headers_scan))
        .route("/api/hardening", post(run_hardening))
        .route("/api/chat", post(chat_with_agent))
        .route("/api/analyze-report", post(analyze_report_with_llm))
        .with_state(state);

    let addr: SocketAddr = bind_addr.parse()?;
    let listener = tokio::net::TcpListener::bind(addr).await?;

    println!("============================================================");
    println!("  AegisAudit — Agent Local de Cybersécurité Défensive");
    println!("  Interface web : http://{}", addr);
    println!("  Dossier données : {}", data_dir_display);
    println!("  Appuyez sur Ctrl+C pour arrêter le serveur.");
    println!("============================================================");

    if let Some(url) = on_ready_open_url {
        let _ = crate::open_browser_window(url);
    }

    axum::serve(listener, app).await?;
    Ok(())
}

async fn serve_ui() -> Html<&'static str> {
    Html(include_str!("ui.html"))
}

async fn serve_css() -> impl IntoResponse {
    (
        [(header::CONTENT_TYPE, "text/css; charset=utf-8")],
        include_str!("ui.css"),
    )
}

async fn get_agent_zero_status(State(state): State<AppState>) -> Json<agent_zero::AgentZeroStatus> {
    Json(agent_zero::get_status(&state.root_dir))
}

async fn start_agent_zero(State(state): State<AppState>) -> impl IntoResponse {
    match agent_zero::start_agent_zero(&state.root_dir) {
        Ok(msg) => (StatusCode::OK, Json(serde_json::json!({ "ok": true, "message": msg }))).into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn stop_agent_zero() -> impl IntoResponse {
    match agent_zero::stop_agent_zero() {
        Ok(msg) => (StatusCode::OK, Json(serde_json::json!({ "ok": true, "message": msg }))).into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn get_artex_status() -> Json<artex::ArtexStatus> {
    Json(artex::get_status())
}

async fn start_artex(State(state): State<AppState>) -> impl IntoResponse {
    let model = state.config.read().await.active_model.clone();
    match artex::start_artex(&model) {
        Ok(msg) => (StatusCode::OK, Json(serde_json::json!({ "ok": true, "message": msg }))).into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn stop_artex() -> impl IntoResponse {
    match artex::stop_artex() {
        Ok(msg) => (StatusCode::OK, Json(serde_json::json!({ "ok": true, "message": msg }))).into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn get_config(State(state): State<AppState>) -> Json<AppConfig> {
    let cfg = state.config.read().await.clone();
    Json(cfg)
}

async fn update_config(
    State(state): State<AppState>,
    Json(new_cfg): Json<AppConfig>,
) -> impl IntoResponse {
    if let Err(e) = new_cfg.save(&state.root_dir) {
        return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string());
    }
    *state.config.write().await = new_cfg.clone();
    (StatusCode::OK, Json(serde_json::json!({ "ok": true, "config": new_cfg }))).into_response()
}

async fn get_engines(State(state): State<AppState>) -> Json<Vec<llm::EngineStatus>> {
    let cfg = state.config.read().await.clone();
    let statuses = llm::discover_engines(&cfg).await;
    Json(statuses)
}

async fn list_workspaces(State(state): State<AppState>) -> Json<Vec<workspace::WorkspaceSummary>> {
    let list = workspace::list_workspaces(&state.root_dir.join("workspaces"));
    Json(list)
}

async fn create_workspace(
    State(state): State<AppState>,
    Json(req): Json<CreateWorkspaceReq>,
) -> impl IntoResponse {
    let ws_dir = state.root_dir.join("workspaces");
    match workspace::ensure_workspace(&ws_dir, &req.id, req.label.as_deref()) {
        Ok(_) => {
            let _ = workspace::append_audit_log(&ws_dir, &req.id, "workspace_create", "Workspace initialisé");
            match workspace::get_workspace_detail(&ws_dir, &req.id) {
                Ok(detail) => (StatusCode::OK, Json(detail)).into_response(),
                Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
            }
        }
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn get_workspace(
    State(state): State<AppState>,
    AxumPath(id): AxumPath<String>,
) -> impl IntoResponse {
    let ws_dir = state.root_dir.join("workspaces");
    match workspace::get_workspace_detail(&ws_dir, &id) {
        Ok(detail) => (StatusCode::OK, Json(detail)).into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn update_workspace_memory(
    State(state): State<AppState>,
    AxumPath(id): AxumPath<String>,
    Json(req): Json<UpdateMemoryReq>,
) -> impl IntoResponse {
    let ws_dir = state.root_dir.join("workspaces");
    match workspace::update_workspace_docs(
        &ws_dir,
        &id,
        req.context_md.as_deref(),
        req.memory_md.as_deref(),
        req.append_memory.as_deref(),
    ) {
        Ok(_) => {
            let _ = workspace::append_audit_log(&ws_dir, &id, "memory_update", "CONTEXT/MEMORY mis à jour");
            (StatusCode::OK, Json(serde_json::json!({ "ok": true }))).into_response()
        }
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn get_report(
    State(state): State<AppState>,
    AxumPath((id, name)): AxumPath<(String, String)>,
) -> impl IntoResponse {
    let ws_dir = state.root_dir.join("workspaces");
    match workspace::read_report(&ws_dir, &id, &name) {
        Ok(content) => (
            StatusCode::OK,
            Json(serde_json::json!({ "name": name, "content": content })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::NOT_FOUND, &e.to_string()),
    }
}

async fn list_skills(State(state): State<AppState>) -> Json<Vec<skills::Skill>> {
    Json(skills::load_skills(&state.root_dir.join("skills")))
}

async fn save_skill(
    State(state): State<AppState>,
    AxumPath(id): AxumPath<String>,
    Json(req): Json<SaveSkillReq>,
) -> impl IntoResponse {
    match skills::save_skill(&state.root_dir.join("skills"), &id, &req.content) {
        Ok(skill) => (StatusCode::OK, Json(skill)).into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn list_rag_docs(State(state): State<AppState>) -> Json<Vec<rag::RagDocumentInfo>> {
    Json(rag::list_knowledge_docs(&state.root_dir.join("knowledge")))
}

async fn create_rag_doc(
    State(state): State<AppState>,
    Json(req): Json<CreateRagDocReq>,
) -> impl IntoResponse {
    match rag::save_knowledge_doc(&state.root_dir.join("knowledge"), &req.name, &req.content) {
        Ok(path) => (
            StatusCode::OK,
            Json(serde_json::json!({ "ok": true, "path": path.to_string_lossy() })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn search_rag(
    State(state): State<AppState>,
    Query(q): Query<RagSearchQuery>,
) -> impl IntoResponse {
    let ws_path = q
        .workspace
        .as_deref()
        .and_then(|id| workspace::workspace_path(&state.root_dir.join("workspaces"), id).ok());
    let index = RagIndex::build(&state.root_dir.join("knowledge"), ws_path.as_deref());
    let hits = index.search(&q.q, q.top_k.unwrap_or(5).min(15));
    (StatusCode::OK, Json(hits)).into_response()
}

async fn run_scan(
    State(state): State<AppState>,
    Json(req): Json<ScanReq>,
) -> impl IntoResponse {
    if !state.config.read().await.host_access_enabled {
        return err_json(
            StatusCode::FORBIDDEN,
            "Accès hôte désactivé (mode Agent Zero Opt-In). Activez 'Accès Hôte Lecture Seule' dans l'onglet 1 pour scanner des dossiers locaux.",
        );
    }
    let ws_root = state.root_dir.join("workspaces");
    let ws_dir = match workspace::ensure_workspace(&ws_root, &req.workspace_id, None) {
        Ok(d) => d,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    let options = ScanOptions {
        run_sast: req.run_sast,
        run_secrets: req.run_secrets,
        run_infra: req.run_infra,
        run_deps: req.run_deps,
        run_cve: req.run_cve,
        run_git_history: req.run_git_history,
        run_web_hacking: req.run_web_hacking,
        run_phone_hacking: req.run_phone_hacking,
        run_app_hacking: req.run_app_hacking,
        run_social_hacking: req.run_social_hacking,
        run_pc_hacking: req.run_pc_hacking,
        run_wifi_hacking: req.run_wifi_hacking,
        run_game_hacking: req.run_game_hacking,
        stealth_mode: req.stealth_mode,
    };

    let target = Path::new(&req.target_path);
    let result = match scanner::run_project_scan(target, &req.workspace_id, &options) {
        Ok(r) => r,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    let saved = report::save_scan_reports(&ws_dir, "audit-projet", &result, None);
    let report_name = saved
        .as_ref()
        .ok()
        .and_then(|(md, _)| md.file_name().map(|n| n.to_string_lossy().to_string()));

    let _ = workspace::append_audit_log(
        &ws_root,
        &req.workspace_id,
        "project_scan",
        &format!(
            "Cible: {} | Fichiers: {} | Constats: {} | Score: {}/100",
            req.target_path, result.files_scanned, result.summary.total, result.summary.security_score
        ),
    );

    (
        StatusCode::OK,
        Json(serde_json::json!({
            "scan": result,
            "report_md": report_name
        })),
    )
        .into_response()
}

async fn run_headers_scan(
    State(state): State<AppState>,
    Json(req): Json<HeaderScanReq>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    let ws_dir = match workspace::ensure_workspace(&ws_root, &req.workspace_id, None) {
        Ok(d) => d,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    let findings = match scanner::http_headers::scan_http_headers(&req.url, req.stealth_mode).await {
        Ok(f) => f,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    let summary = scanner::compute_summary(&findings);
    let result = ScanResult {
        scan_id: uuid::Uuid::new_v4().to_string(),
        scan_type: "Audit En-têtes HTTP Passif".to_string(),
        target: req.url.clone(),
        workspace_id: req.workspace_id.clone(),
        started_at: chrono::Utc::now().format("%Y-%m-%d %H:%M:%S UTC").to_string(),
        files_scanned: 1,
        summary,
        external_tools: vec![],
        findings,
        hacking_findings: None,
    };

    let saved = report::save_scan_reports(&ws_dir, "audit-http-headers", &result, None);
    let report_name = saved
        .as_ref()
        .ok()
        .and_then(|(md, _)| md.file_name().map(|n| n.to_string_lossy().to_string()));

    let _ = workspace::append_audit_log(
        &ws_root,
        &req.workspace_id,
        "http_headers_scan",
        &format!("URL: {} | Constats: {} | Score: {}/100", req.url, result.summary.total, result.summary.security_score),
    );

    (
        StatusCode::OK,
        Json(serde_json::json!({
            "scan": result,
            "report_md": report_name
        })),
    )
        .into_response()
}

async fn run_hardening(
    State(state): State<AppState>,
    Json(req): Json<HardeningReq>,
) -> impl IntoResponse {
    if !state.config.read().await.host_access_enabled {
        return err_json(
            StatusCode::FORBIDDEN,
            "Accès hôte désactivé (mode Agent Zero Opt-In). Activez 'Accès Hôte Lecture Seule' dans l'onglet 1 pour auditer le système Windows.",
        );
    }
    let ws_root = state.root_dir.join("workspaces");
    let ws_dir = match workspace::ensure_workspace(&ws_root, &req.workspace_id, None) {
        Ok(d) => d,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    let result = match system_hardening::run_windows_hardening_audit(&req.workspace_id) {
        Ok(r) => r,
        Err(e) => return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    };

    let saved = report::save_scan_reports(&ws_dir, "audit-systeme", &result, None);
    let report_name = saved
        .as_ref()
        .ok()
        .and_then(|(md, _)| md.file_name().map(|n| n.to_string_lossy().to_string()));

    let _ = workspace::append_audit_log(
        &ws_root,
        &req.workspace_id,
        "system_hardening",
        &format!(
            "Audit Windows lecture seule | Score: {}/100 | Constats: {}",
            result.summary.security_score, result.summary.total
        ),
    );

    (
        StatusCode::OK,
        Json(serde_json::json!({
            "scan": result,
            "report_md": report_name
        })),
    )
        .into_response()
}

async fn chat_with_agent(
    State(state): State<AppState>,
    Json(req): Json<ChatReq>,
) -> impl IntoResponse {
    let cfg = state.config.read().await.clone();
    let engine_id = req
        .engine_id
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_engine)
        .to_string();
    let model = req
        .model
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_model)
        .to_string();

    let engine = match cfg.find_engine(&engine_id) {
        Some(e) => e.clone(),
        None => return err_json(StatusCode::BAD_REQUEST, "Moteur LLM inconnu"),
    };

    let ws_root = state.root_dir.join("workspaces");
    let ws_detail = workspace::get_workspace_detail(&ws_root, &req.workspace_id).ok();
    let ws_context = ws_detail.as_ref().map(|d| {
        format!(
            "{}\n\n{}",
            d.context_md.chars().take(1500).collect::<String>(),
            d.memory_md.chars().take(1500).collect::<String>()
        )
    });

    let skill_prompt = req
        .skill_id
        .as_deref()
        .and_then(|sid| skills::get_skill(&state.root_dir.join("skills"), sid))
        .map(|s| s.content);

    let mut rag_sources = Vec::new();
    let mut combined_context = String::new();
    if req.use_rag {
        let ws_dir = workspace::workspace_path(&ws_root, &req.workspace_id).ok();
        let index = RagIndex::build(&state.root_dir.join("knowledge"), ws_dir.as_deref());
        let hits = index.search(&req.prompt, 4);
        for h in &hits {
            rag_sources.push(format!("{} — {} ({})", h.source_name, h.section_title, h.score));
        }
        let rag_txt = rag::format_rag_context(&hits);
        if !rag_txt.is_empty() {
            combined_context.push_str(&rag_txt);
        }
    }
    if req.use_web {
        let (web_txt, web_srcs) = web_search::enrich_with_web(&req.prompt, req.stealth_mode).await;
        if !web_txt.is_empty() {
            if !combined_context.is_empty() {
                combined_context.push_str("\n\n");
            }
            combined_context.push_str(&web_txt);
        }
        rag_sources.extend(web_srcs);
    }
    let rag_context = if combined_context.is_empty() {
        None
    } else {
        Some(combined_context)
    };

    let messages = llm::build_guarded_messages(
        skill_prompt.as_deref(),
        ws_context.as_deref(),
        rag_context.as_deref(),
        &req.history,
        &req.prompt,
        cfg.god_mode,
    );

    match llm::chat_completion(
        &engine.base_url,
        &engine.api_key,
        &model,
        &messages,
        cfg.temperature,
        cfg.god_mode,
    )
    .await
    {
        Ok(reply) => {
            let _ = workspace::append_audit_log(
                &ws_root,
                &req.workspace_id,
                "ai_chat",
                &format!("Moteur: {} | Modèle: {}", engine_id, model),
            );
            (
                StatusCode::OK,
                Json(ChatResp {
                    reply,
                    engine_used: engine_id,
                    model_used: model,
                    rag_sources,
                }),
            )
                .into_response()
        }
        Err(e) => err_json(StatusCode::BAD_GATEWAY, &e.to_string()),
    }
}

async fn analyze_report_with_llm(
    State(state): State<AppState>,
    Json(req): Json<AnalyzeReportReq>,
) -> impl IntoResponse {
    let cfg = state.config.read().await.clone();
    let engine_id = req
        .engine_id
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_engine)
        .to_string();
    let model = req
        .model
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_model)
        .to_string();

    let engine = match cfg.find_engine(&engine_id) {
        Some(e) => e.clone(),
        None => return err_json(StatusCode::BAD_REQUEST, "Moteur LLM inconnu"),
    };

    let mut digest = String::new();
    for f in req.scan.findings.iter().take(25) {
        digest.push_str(&format!(
            "- [{}] {} ({}:{}) | {} | {}\n  Extrait: {}\n",
            f.severity.label_fr(),
            f.title,
            f.file,
            f.line,
            f.owasp,
            f.cwe,
            f.snippet
        ));
    }

    let prompt = format!(
        "Analyse ce résultat d'audit défensif pour la cible '{}' (Score: {}/100, Total constats: {}).\n\
        Fournis :\n1. Une synthèse exécutive des risques prioritaires.\n\
        2. L'identification des éventuels faux positifs probables.\n\
        3. Un plan de remédiation concret (J+1, J+7, J+30) avec exemples de correctifs sécurisés.\n\nConstats :\n{}",
        req.scan.target, req.scan.summary.security_score, req.scan.summary.total, digest
    );

    let ws_root = state.root_dir.join("workspaces");
    let ws_dir = workspace::workspace_path(&ws_root, &req.workspace_id).ok();
    let index = RagIndex::build(&state.root_dir.join("knowledge"), ws_dir.as_deref());
    let hits = index.search(&digest, 4);
    let rag_ctx = rag::format_rag_context(&hits);
    let skill = skills::get_skill(&state.root_dir.join("skills"), "threat-modeling-stride")
        .map(|s| s.content);

    let messages = llm::build_guarded_messages(
        skill.as_deref(),
        None,
        Some(&rag_ctx),
        &[],
        &prompt,
        cfg.god_mode,
    );

    match llm::chat_completion(
        &engine.base_url,
        &engine.api_key,
        &model,
        &messages,
        cfg.temperature,
        cfg.god_mode,
    )
    .await
    {
        Ok(analysis) => {
            let mut saved_name = None;
            if let Ok(dir) = workspace::ensure_workspace(&ws_root, &req.workspace_id, None) {
                if let Ok((md, _)) =
                    report::save_scan_reports(&dir, "audit-ia", &req.scan, Some(&analysis))
                {
                    saved_name = md.file_name().map(|n| n.to_string_lossy().to_string());
                }
            }
            let _ = workspace::append_audit_log(
                &ws_root,
                &req.workspace_id,
                "ai_report_analysis",
                &format!("Moteur: {} | Modèle: {}", engine_id, model),
            );
            (
                StatusCode::OK,
                Json(serde_json::json!({
                    "analysis": analysis,
                    "report_md": saved_name
                })),
            )
                .into_response()
        }
        Err(e) => err_json(StatusCode::BAD_GATEWAY, &e.to_string()),
    }
}

async fn get_preflight(State(state): State<AppState>) -> Json<preflight::PreflightReport> {
    let cfg = state.config.read().await.clone();
    Json(preflight::run_preflight(&state.root_dir, &cfg))
}

async fn add_custom_engine(
    State(state): State<AppState>,
    Json(req): Json<CustomEngineReq>,
) -> impl IntoResponse {
    let clean_id: String = req
        .id
        .trim()
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || c == '-' || c == '_' { c } else { '_' })
        .collect();
    if clean_id.is_empty() || req.base_url.trim().is_empty() {
        return err_json(StatusCode::BAD_REQUEST, "Identifiant et URL /v1 requis.");
    }

    let preset = EnginePreset {
        id: clean_id,
        label: if req.label.trim().is_empty() {
            req.id.trim().to_string()
        } else {
            req.label.trim().to_string()
        },
        base_url: req.base_url.trim().to_string(),
        native_models_url: None,
        api_key: req.api_key.trim().to_string(),
        notes: req.notes.trim().to_string(),
    };

    let mut cfg = state.config.write().await;
    cfg.add_or_update_engine(preset);
    if let Err(e) = cfg.save(&state.root_dir) {
        return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string());
    }
    (StatusCode::OK, Json(serde_json::json!({ "ok": true, "config": cfg.clone() }))).into_response()
}

async fn remove_custom_engine(
    State(state): State<AppState>,
    AxumPath(id): AxumPath<String>,
) -> impl IntoResponse {
    let mut cfg = state.config.write().await;
    if !cfg.remove_engine(&id) {
        return err_json(StatusCode::NOT_FOUND, "Moteur introuvable");
    }
    if cfg.active_engine == id {
        if let Some(first) = cfg.engines.first() {
            cfg.active_engine = first.id.clone();
        }
    }
    if let Err(e) = cfg.save(&state.root_dir) {
        return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string());
    }
    (StatusCode::OK, Json(serde_json::json!({ "ok": true }))).into_response()
}

async fn get_replica_pipeline(
    State(state): State<AppState>,
    AxumPath(workspace_id): AxumPath<String>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    match replica::get_pipeline_state(&ws_root, &workspace_id) {
        Ok(st) => (StatusCode::OK, Json(st)).into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn get_replica_stage(
    State(state): State<AppState>,
    AxumPath((workspace_id, stage_id)): AxumPath<(String, String)>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    match replica::read_stage_artifact(&ws_root, &workspace_id, &stage_id) {
        Ok(content) => (
            StatusCode::OK,
            Json(serde_json::json!({ "stage_id": stage_id, "content": content })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn save_replica_stage(
    State(state): State<AppState>,
    AxumPath((workspace_id, stage_id)): AxumPath<(String, String)>,
    Json(req): Json<SaveReplicaArtifactReq>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    match replica::save_stage_artifact(&ws_root, &workspace_id, &stage_id, &req.content) {
        Ok(p) => {
            let _ = workspace::append_audit_log(
                &ws_root,
                &workspace_id,
                "replica_save",
                &format!("Étape {} sauvegardée manuellement", stage_id),
            );
            (
                StatusCode::OK,
                Json(serde_json::json!({ "ok": true, "path": p.to_string_lossy() })),
            )
                .into_response()
        }
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn run_replica_stage(
    State(state): State<AppState>,
    AxumPath((workspace_id, stage_id)): AxumPath<(String, String)>,
    Json(req): Json<RunReplicaStageReq>,
) -> impl IntoResponse {
    let meta = match replica::find_stage(&stage_id) {
        Some(m) => m,
        None => return err_json(StatusCode::BAD_REQUEST, "Étape Replica inconnue"),
    };
    let skill = match skills::get_skill(&state.root_dir.join("skills"), meta.skill_id) {
        Some(s) => s,
        None => return err_json(StatusCode::NOT_FOUND, "SKILL.md Replica introuvable"),
    };

    let cfg = state.config.read().await.clone();
    let engine_id = req
        .engine_id
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_engine)
        .to_string();

    let default_model = if req.model_tier == "utility" && !cfg.fast_triage_model.trim().is_empty() {
        cfg.fast_triage_model.as_str()
    } else {
        cfg.active_model.as_str()
    };
    let model = req
        .model
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(default_model)
        .to_string();

    let engine = match cfg.find_engine(&engine_id) {
        Some(e) => e.clone(),
        None => return err_json(StatusCode::BAD_REQUEST, "Moteur LLM inconnu"),
    };

    let ws_root = state.root_dir.join("workspaces");
    let ws_detail = workspace::get_workspace_detail(&ws_root, &workspace_id).ok();
    let prior_artifacts = replica::collect_prior_artifacts(&ws_root, &workspace_id, meta.skill_id);

    let mut ws_ctx = String::new();
    if let Some(d) = &ws_detail {
        ws_ctx.push_str(&d.context_md.chars().take(1500).collect::<String>());
        ws_ctx.push_str("\n\n");
    }
    if !prior_artifacts.is_empty() {
        ws_ctx.push_str("## Artefacts Replica des étapes précédentes\n");
        ws_ctx.push_str(&prior_artifacts);
    }

    let rag_ctx = if req.use_rag {
        let ws_dir = workspace::workspace_path(&ws_root, &workspace_id).ok();
        let idx = RagIndex::build(&state.root_dir.join("knowledge"), ws_dir.as_deref());
        let query = format!("{} {} security by design", meta.skill_id, req.brief);
        Some(rag::format_rag_context(&idx.search(&query, 3)))
    } else {
        None
    };

    let user_prompt = format!(
        "Exécute l'étape '{}' ({}) en mode clean-room et Security-by-Design.\n\
        Produis le livrable Markdown complet destiné au fichier `replica/{}`.\n\n\
        Brief / Cible utilisateur :\n{}",
        meta.title_fr, meta.skill_id, meta.artifact_name, req.brief
    );

    let messages = llm::build_guarded_messages(
        Some(&skill.content),
        Some(&ws_ctx),
        rag_ctx.as_deref(),
        &[],
        &user_prompt,
        cfg.god_mode,
    );

    match llm::chat_completion(
        &engine.base_url,
        &engine.api_key,
        &model,
        &messages,
        cfg.temperature,
        cfg.god_mode,
    )
    .await
    {
        Ok(content) => {
            if let Err(e) =
                replica::save_stage_artifact(&ws_root, &workspace_id, meta.skill_id, &content)
            {
                return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string());
            }
            let _ = workspace::append_audit_log(
                &ws_root,
                &workspace_id,
                "replica_run",
                &format!(
                    "Étape {} -> {} (Moteur: {}, Modèle: {})",
                    meta.skill_id, meta.artifact_name, engine_id, model
                ),
            );
            (
                StatusCode::OK,
                Json(serde_json::json!({
                    "ok": true,
                    "stage_id": meta.skill_id,
                    "artifact": meta.artifact_name,
                    "engine_used": engine_id,
                    "model_used": model,
                    "content": content
                })),
            )
                .into_response()
        }
        Err(e) => err_json(StatusCode::BAD_GATEWAY, &e.to_string()),
    }
}

async fn materialize_replica_project(
    State(state): State<AppState>,
    AxumPath(workspace_id): AxumPath<String>,
    Json(req): Json<MaterializeReplicaReq>,
) -> impl IntoResponse {
    if req.brief.trim().is_empty() {
        return err_json(StatusCode::BAD_REQUEST, "Décrivez le projet à générer dans le brief.");
    }

    let cfg = state.config.read().await.clone();
    let engine_id = req
        .engine_id
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_engine)
        .to_string();

    let default_model = if req.model_tier == "utility" && !cfg.fast_triage_model.trim().is_empty() {
        cfg.fast_triage_model.as_str()
    } else {
        cfg.active_model.as_str()
    };
    let model = req
        .model
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(default_model)
        .to_string();

    let engine = match cfg.find_engine(&engine_id) {
        Some(e) => e.clone(),
        None => return err_json(StatusCode::BAD_REQUEST, "Moteur LLM inconnu"),
    };

    let ws_root = state.root_dir.join("workspaces");
    let ws_detail = workspace::get_workspace_detail(&ws_root, &workspace_id).ok();
    let prior_artifacts = replica::collect_prior_artifacts(&ws_root, &workspace_id, "replica-deploy");

    let mut ws_ctx = String::new();
    if let Some(d) = &ws_detail {
        ws_ctx.push_str(&d.context_md.chars().take(1500).collect::<String>());
        ws_ctx.push_str("\n\n");
    }
    if !prior_artifacts.is_empty() {
        ws_ctx.push_str("## Artefacts Replica du workspace\n");
        ws_ctx.push_str(&prior_artifacts);
    }

    let template_guidance = match req.template_kind.as_deref().unwrap_or("") {
        "web" => "CIBLE : Site Web vitrine / portail complet en HTML/CSS/JS pur (`index.html`, `style.css`, `app.js`, `README.md`), responsive, design moderne soigné, sans aucun CDN externe bloquant.",
        "app" => "CIBLE : Application Web interactive autonome (`index.html`, `style.css`, `app.js`, `README.md`), avec gestion d'état complète et persistance locale (`localStorage`), interface ergonomique sans CDN externe.",
        "game" => "CIBLE : Jeu 2D HTML5 Canvas complet et immédiatement jouable (`index.html`, `style.css`, `game.js`, `README.md`), avec écran titre, boucle `requestAnimationFrame`, contrôles clavier/souris réactifs, score, collisions et bouton rejouer.",
        "software" => "CIBLE : Logiciel Desktop autonome en Python standard (`main.py` utilisant `tkinter`, `lancer.bat` sous Windows, `README.md`), interface graphique claire et fonctionnelle sans dépendance lourde obligatoire.",
        _ => "CIBLE : Projet logiciel complet, propre et fonctionnel (application web HTML/CSS/JS, outil Python ou Rust selon le brief), accompagné d'un `README.md`.",
    };

    let system_prompt = format!(
        "Tu es un architecte logiciel et développeur senior en mode clean-room légitime.\n\
        Génère un projet logiciel complet, propre, fonctionnel et sécurisé, sans jamais produire de code offensif, de contournement de sécurité/DRM ni de copie illicite.\n\
        {}\n\
        FORMAT DE SORTIE OBLIGATOIRE — réponds uniquement avec des blocs de fichiers au format exact :\n\
        === FILE: chemin/relatif/fichier.ext ===\n\
        <contenu complet du fichier>\n\
        === END FILE ===\n\
        N'utilise que des chemins relatifs propres (jamais de chemin absolu ni de `..`). Inclus toujours un `README.md`.",
        template_guidance
    );

    let user_prompt = format!(
        "Nom du projet : {}\n\nBrief fonctionnel et pile souhaitée :\n{}",
        if req.project_name.trim().is_empty() {
            "projet-replica"
        } else {
            req.project_name.trim()
        },
        req.brief
    );

    let messages = llm::build_guarded_messages(
        Some(&system_prompt),
        Some(&ws_ctx),
        None,
        &[],
        &user_prompt,
        cfg.god_mode,
    );

    match llm::chat_completion(
        &engine.base_url,
        &engine.api_key,
        &model,
        &messages,
        cfg.temperature,
        cfg.god_mode,
    )
    .await
    {
        Ok(reply) => {
            let parsed = replica::parse_generated_files(&reply);
            let (files_to_write, fallback) = if parsed.is_empty() {
                (vec![("README_GENERATED.md".to_string(), reply.clone())], true)
            } else {
                (parsed, false)
            };

            match replica::materialize_project(&ws_root, &workspace_id, &req.project_name, &files_to_write)
            {
                Ok(project) => {
                    let _ = workspace::append_audit_log(
                        &ws_root,
                        &workspace_id,
                        "replica_materialize",
                        &format!(
                            "Projet '{}' matérialisé ({} fichier(s), {} octets) dans {} (Moteur: {}, Modèle: {})",
                            project.project_slug,
                            project.files.len(),
                            project.total_bytes,
                            project.output_dir,
                            engine_id,
                            model
                        ),
                    );
                    (
                        StatusCode::OK,
                        Json(serde_json::json!({
                            "ok": true,
                            "project": project,
                            "engine_used": engine_id,
                            "model_used": model,
                            "fallback": fallback
                        })),
                    )
                        .into_response()
                }
                Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
            }
        }
        Err(e) => err_json(StatusCode::BAD_GATEWAY, &e.to_string()),
    }
}

async fn list_replica_projects(
    State(state): State<AppState>,
    AxumPath(workspace_id): AxumPath<String>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    match replica::list_generated_projects(&ws_root, &workspace_id) {
        Ok(projects) => (
            StatusCode::OK,
            Json(serde_json::json!({ "projects": projects })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn preview_replica_file(
    State(state): State<AppState>,
    AxumPath((workspace_id, slug, file_path)): AxumPath<(String, String, String)>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    let target = match replica::resolve_preview_file(&ws_root, &workspace_id, &slug, &file_path) {
        Ok(p) => p,
        Err(e) => return err_json(StatusCode::NOT_FOUND, &e.to_string()),
    };
    let bytes = match fs::read(&target) {
        Ok(b) => b,
        Err(e) => return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    };
    let mime = match target
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_ascii_lowercase())
        .as_deref()
    {
        Some("html") | Some("htm") => "text/html; charset=utf-8",
        Some("css") => "text/css; charset=utf-8",
        Some("js") | Some("mjs") => "application/javascript; charset=utf-8",
        Some("json") => "application/json; charset=utf-8",
        Some("svg") => "image/svg+xml",
        Some("png") => "image/png",
        Some("jpg") | Some("jpeg") => "image/jpeg",
        Some("md") | Some("txt") => "text/plain; charset=utf-8",
        _ => "application/octet-stream",
    };
    Response::builder()
        .status(StatusCode::OK)
        .header(header::CONTENT_TYPE, HeaderValue::from_static(mime))
        .body(axum::body::Body::from(bytes))
        .unwrap_or_else(|_| err_json(StatusCode::INTERNAL_SERVER_ERROR, "Erreur construction réponse"))
}

async fn open_replica_folder(
    State(state): State<AppState>,
    AxumPath(workspace_id): AxumPath<String>,
    Json(req): Json<OpenReplicaFolderReq>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    let dir = match replica::resolve_generated_dir(&ws_root, &workspace_id, &req.project_slug) {
        Ok(d) => d,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };
    if !dir.is_dir() {
        return err_json(StatusCode::NOT_FOUND, "Dossier du projet introuvable.");
    }
    #[cfg(target_os = "windows")]
    let spawn_res = std::process::Command::new("explorer").arg(&dir).spawn();
    #[cfg(not(target_os = "windows"))]
    let spawn_res = std::process::Command::new("xdg-open").arg(&dir).spawn();

    match spawn_res {
        Ok(_) => (
            StatusCode::OK,
            Json(serde_json::json!({ "ok": true, "path": dir.to_string_lossy() })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    }
}

async fn get_opencode_models(State(state): State<AppState>) -> Json<opencode::OpenCodeCatalog> {
    Json(opencode::get_catalog(&state.root_dir))
}

async fn sync_opencode(State(state): State<AppState>) -> impl IntoResponse {
    let presets = opencode::default_presets_path(&state.root_dir);
    let oc_json = opencode::default_opencode_config_path();
    match opencode::sync_opencode_config(&presets, &oc_json) {
        Ok(res) => (StatusCode::OK, Json(res)).into_response(),
        Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    }
}

async fn start_opencode_router(State(state): State<AppState>) -> impl IntoResponse {
    let presets = opencode::default_presets_path(&state.root_dir);
    let oc_json = opencode::default_opencode_config_path();
    if !presets.is_file() {
        let _ = opencode::sync_opencode_config(&presets, &oc_json);
    }
    match opencode::start_llama_router(&presets, 8081) {
        Ok(msg) => (
            StatusCode::OK,
            Json(serde_json::json!({ "ok": true, "message": msg })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    }
}

async fn get_opencode_router_status(
    State(state): State<AppState>,
) -> Json<opencode::RouterLiveStatus> {
    let presets = opencode::default_presets_path(&state.root_dir);
    Json(opencode::get_router_live_status(&presets).await)
}

async fn restart_opencode_router(State(state): State<AppState>) -> impl IntoResponse {
    let presets = opencode::default_presets_path(&state.root_dir);
    let oc_json = opencode::default_opencode_config_path();
    if !presets.is_file() {
        let _ = opencode::sync_opencode_config(&presets, &oc_json);
    }
    match opencode::restart_llama_router(&presets, 8081) {
        Ok(msg) => (
            StatusCode::OK,
            Json(serde_json::json!({ "ok": true, "message": msg })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    }
}

#[derive(Debug, Deserialize)]
struct RouterProfileReq {
    ctx_size: u32,
}

async fn set_opencode_router_profile(
    State(state): State<AppState>,
    Json(req): Json<RouterProfileReq>,
) -> impl IntoResponse {
    let ctx_size = match req.ctx_size {
        32768 | 65536 => req.ctx_size,
        _ => {
            return err_json(
                StatusCode::BAD_REQUEST,
                "Profil de contexte non supporté (choisir 32768 ou 65536).",
            )
        }
    };
    let presets = opencode::default_presets_path(&state.root_dir);
    let oc_json = opencode::default_opencode_config_path();
    if let Err(e) = opencode::sync_opencode_config_with_ctx(&presets, &oc_json, ctx_size) {
        return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string());
    }
    match opencode::restart_llama_router(&presets, 8081) {
        Ok(msg) => (
            StatusCode::OK,
            Json(serde_json::json!({
                "ok": true,
                "ctx_size": ctx_size,
                "message": format!("Profil {} tokens appliqué. {}", ctx_size, msg)
            })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    }
}

#[derive(Debug, Deserialize)]
#[allow(dead_code)]
struct DiffQuery {
    base: String,
    current: String,
}

async fn diff_workspace_scans(
    State(state): State<AppState>,
    AxumPath(id): AxumPath<String>,
    Query(_q): Query<DiffQuery>,
) -> axum::response::Response {
    let ws_root = state.root_dir.join("workspaces");
    let ws_dir = match workspace::workspace_path(&ws_root, &id) {
        Ok(p) => p,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };
    let reports_dir = ws_dir.join("reports");

    // Lire et désérialiser les deux rapports JSON
    let load = |name: &str| -> std::result::Result<scanner::ScanResult, String> {
        let path = reports_dir.join(name);
        let content = fs::read_to_string(&path)
            .map_err(|e| format!("Rapport non trouvé : {} — {}", name, e))?;
        serde_json::from_str(&content)
            .map_err(|e| format!("JSON invalide pour {} — {}", name, e))
    };

    let current = match load(&_q.current) {
        Ok(r) => r,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e),
    };
    let previous = match load(&_q.base) {
        Ok(r) => r,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e),
    };

    let diff_md = match report::generate_diff_report(&current, &previous) {
        Ok(s) => s,
        Err(e) => return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    };

    let base_summary = &previous.summary;
    let curr_summary = &current.summary;
    let new_findings = report::find_new_findings(&current, &previous);
    let fixed_findings = report::find_resolved_findings(&current, &previous);

    let body = serde_json::json!({
        "base_report": _q.base,
        "current_report": _q.current,
        "base_score": base_summary.security_score,
        "current_score": curr_summary.security_score,
        "new_findings": new_findings.iter().map(|f| serde_json::json!({
            "id": f.id,
            "title": f.title,
            "severity": f.severity.label_fr(),
            "category": f.category,
            "cwe": f.cwe,
            "owasp": f.owasp,
            "file": f.file,
            "line": f.line,
        })).collect::<Vec<_>>(),
        "fixed_findings": fixed_findings.iter().map(|f| serde_json::json!({
            "id": f.id,
            "title": f.title,
            "severity": f.severity.label_fr(),
            "category": f.category,
        })).collect::<Vec<_>>(),
        "report": diff_md,
    });

    err_json(StatusCode::OK, &body.to_string())
}

#[derive(Debug, Deserialize)]
struct SarifQuery {
    report: String,
}

async fn get_workspace_sarif(
    State(state): State<AppState>,
    AxumPath(id): AxumPath<String>,
    Query(q): Query<SarifQuery>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    let ws_dir = match workspace::workspace_path(&ws_root, &id) {
        Ok(p) => p,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    let report_name = match workspace::sanitize_report_filename(&q.report) {
        Ok(n) => n,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    let json_path = ws_dir.join("reports").join(&report_name);
    let content = match fs::read_to_string(&json_path) {
        Ok(c) => c,
        Err(_) => return err_json(StatusCode::NOT_FOUND, &format!("Rapport non trouvé : {}", report_name)),
    };

    let scan_result: scanner::ScanResult = match serde_json::from_str(&content) {
        Ok(r) => r,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &format!("JSON invalide : {}", e)),
    };

    let sarif_json = match report::generate_sarif_report(&scan_result) {
        Ok(s) => s,
        Err(e) => return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    };

    let mut res = Response::new(axum::body::Body::from(sarif_json));
    res.headers_mut().insert(header::CONTENT_TYPE, HeaderValue::from_static("application/json"));
    res
}

async fn get_workspace_sarif_latest(
    State(state): State<AppState>,
    AxumPath(id): AxumPath<String>,
) -> impl IntoResponse {
    let ws_root = state.root_dir.join("workspaces");
    let ws_dir = match workspace::workspace_path(&ws_root, &id) {
        Ok(p) => p,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    // Trouver le rapport JSON le plus récent
    let reports_dir = ws_dir.join("reports");
    let mut latest_name: Option<String> = None;
    let mut latest_modified: std::time::SystemTime = std::time::SystemTime::UNIX_EPOCH;

    if let Ok(entries) = fs::read_dir(&reports_dir) {
        for entry in entries.flatten() {
            if let Some(name) = entry.file_name().to_str().map(String::from) {
                if name.ends_with(".json") {
                    if let Ok(meta) = entry.metadata() {
                        if let Ok(modified) = meta.modified() {
                            if modified > latest_modified {
                                latest_modified = modified;
                                latest_name = Some(name);
                            }
                        }
                    }
                }
            }
        }
    }

    let report_name = match latest_name {
        Some(n) => n,
        None => return err_json(StatusCode::NOT_FOUND, "Aucun rapport JSON trouvé."),
    };

    let json_path = reports_dir.join(&report_name);
    let content = match fs::read_to_string(&json_path) {
        Ok(c) => c,
        Err(_) => return err_json(StatusCode::NOT_FOUND, &format!("Rapport non trouvé : {}", report_name)),
    };

    let scan_result: scanner::ScanResult = match serde_json::from_str(&content) {
        Ok(r) => r,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &format!("JSON invalide : {}", e)),
    };

    let sarif_json = match report::generate_sarif_report(&scan_result) {
        Ok(s) => s,
        Err(e) => return err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    };

    let mut res = Response::new(axum::body::Body::from(sarif_json));
    res.headers_mut().insert(header::CONTENT_TYPE, HeaderValue::from_static("application/json"));
    res
}

#[derive(Debug, Deserialize)]
struct StartStrataReq {
    profile_id: String,
}

async fn start_opencode_strata(Json(req): Json<StartStrataReq>) -> impl IntoResponse {
    match opencode::start_strata_profile(&req.profile_id) {
        Ok(msg) => (
            StatusCode::OK,
            Json(serde_json::json!({ "ok": true, "message": msg })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    }
}

async fn free_vram() -> impl IntoResponse {
    match opencode::stop_heavy_engines() {
        Ok(msg) => (
            StatusCode::OK,
            Json(serde_json::json!({ "ok": true, "message": msg })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()),
    }
}

#[derive(Debug, Deserialize)]
struct LaunchOpenCodeReq {
    project_dir: Option<String>,
    mode: String,
}

async fn launch_opencode(
    State(state): State<AppState>,
    Json(req): Json<LaunchOpenCodeReq>,
) -> impl IntoResponse {
    match opencode::launch_opencode_terminal(
        &state.root_dir,
        req.project_dir.as_deref(),
        &req.mode,
    ) {
        Ok(msg) => (
            StatusCode::OK,
            Json(serde_json::json!({ "ok": true, "message": msg })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    }
}

async fn launch_hermes(
    State(state): State<AppState>,
    Json(req): Json<LaunchOpenCodeReq>,
) -> impl IntoResponse {
    let cfg = state.config.read().await.clone();
    let dir = req
        .project_dir
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| r"E:\AGENTS IA".to_string());
    let model = if cfg.active_model.trim().is_empty() {
        "huihui-qwen3-coder-30b-a3b-instruct-abliterated-q4_k_m".to_string()
    } else {
        cfg.active_model.clone()
    };

    let ps_cmd = format!(
        "Set-Location '{}'; $env:OPENAI_BASE_URL='http://127.0.0.1:8081/v1'; $env:OPENAI_API_KEY='local'; hermes --in '{}' -m '{}'",
        dir.replace('\'', "''"),
        dir.replace('\'', "''"),
        model.replace('\'', "''")
    );

    match std::process::Command::new("cmd")
        .args(["/C", "start", "Hermes Agent - AegisAudit", "powershell", "-NoExit", "-Command", &ps_cmd])
        .spawn()
    {
        Ok(_) => (
            StatusCode::OK,
            Json(serde_json::json!({
                "ok": true,
                "message": format!("Hermes Agent ouvert dans {} avec le modèle {}", dir, model)
            })),
        )
            .into_response(),
        Err(e) => err_json(StatusCode::BAD_REQUEST, &format!("Impossible de lancer Hermes : {}", e)),
    }
}

#[derive(Debug, Deserialize)]
struct RetroMapReq {
    target_path: String,
    workspace_id: String,
    #[serde(default)]
    save_to_recon: bool,
}

async fn run_retro_map(
    State(state): State<AppState>,
    Json(req): Json<RetroMapReq>,
) -> impl IntoResponse {
    if !state.config.read().await.host_access_enabled {
        return err_json(
            StatusCode::FORBIDDEN,
            "Accès hôte désactivé (mode Agent Zero Opt-In). Activez 'Accès Hôte Lecture Seule' dans le Hub Moteurs.",
        );
    }
    let ws_root = state.root_dir.join("workspaces");
    if let Err(e) = workspace::ensure_workspace(&ws_root, &req.workspace_id, None) {
        return err_json(StatusCode::BAD_REQUEST, &e.to_string());
    }

    let map = match retro_map::map_project_architecture(Path::new(&req.target_path)) {
        Ok(m) => m,
        Err(e) => return err_json(StatusCode::BAD_REQUEST, &e.to_string()),
    };

    if req.save_to_recon {
        let _ = replica::save_stage_artifact(
            &ws_root,
            &req.workspace_id,
            "replica-recon",
            &map.markdown,
        );
    }

    let _ = workspace::append_audit_log(
        &ws_root,
        &req.workspace_id,
        "retro_architecture_map",
        &format!(
            "Cible: {} | Fichiers: {} | Routes: {} | Modèles: {}",
            req.target_path,
            map.files_count,
            map.routes.len(),
            map.models_and_entities.len()
        ),
    );

    (StatusCode::OK, Json(map)).into_response()
}

#[derive(Debug, Deserialize)]
struct RetroAnalyzeReq {
    workspace_id: String,
    engine_id: Option<String>,
    model: Option<String>,
    map_markdown: String,
}

async fn analyze_retro_map(
    State(state): State<AppState>,
    Json(req): Json<RetroAnalyzeReq>,
) -> impl IntoResponse {
    let cfg = state.config.read().await.clone();
    let engine_id = req
        .engine_id
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_engine)
        .to_string();
    let model = req
        .model
        .as_deref()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or(&cfg.active_model)
        .to_string();

    let engine = match cfg.find_engine(&engine_id) {
        Some(e) => e.clone(),
        None => return err_json(StatusCode::BAD_REQUEST, "Moteur LLM inconnu"),
    };

    let skill_recon = skills::get_skill(&state.root_dir.join("skills"), "replica-recon")
        .map(|s| s.content)
        .unwrap_or_default();

    let prompt = format!(
        "À partir de cette cartographie statique en lecture seule d'un projet logiciel, rédige une analyse de rétro-ingénierie fonctionnelle et architecturale en mode clean-room (flux métiers, architecture recommandée, modèle de données, surface API et recommandations Security-by-Design) :\n\n{}",
        req.map_markdown.chars().take(10_000).collect::<String>()
    );

    let messages = llm::build_guarded_messages(Some(&skill_recon), None, None, &[], &prompt, cfg.god_mode);

    match llm::chat_completion(
        &engine.base_url,
        &engine.api_key,
        &model,
        &messages,
        cfg.temperature,
        cfg.god_mode,
    )
    .await
    {
        Ok(analysis) => {
            let ws_root = state.root_dir.join("workspaces");
            let _ = replica::save_stage_artifact(
                &ws_root,
                &req.workspace_id,
                "replica-recon",
                &analysis,
            );
            let _ = workspace::append_audit_log(
                &ws_root,
                &req.workspace_id,
                "retro_ai_analysis",
                &format!("Moteur: {} | Modèle: {}", engine_id, model),
            );
            (
                StatusCode::OK,
                Json(serde_json::json!({
                    "ok": true,
                    "analysis": analysis,
                    "saved_artifact": "replica/recon.md"
                })),
            )
                .into_response()
        }
        Err(e) => err_json(StatusCode::BAD_GATEWAY, &e.to_string()),
    }
}

fn err_json(status: StatusCode, msg: &str) -> axum::response::Response {
    (status, Json(serde_json::json!({ "error": msg }))).into_response()
}


