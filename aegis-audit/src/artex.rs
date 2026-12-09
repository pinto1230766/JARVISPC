use anyhow::{anyhow, Result};
use serde::{Deserialize, Serialize};
use std::fs;
use std::net::TcpStream;
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::Duration;

const ARTEX_DIR: &str = r"E:\artex-0.7.0-windows-amd64";
const ARTEX_EXE: &str = r"E:\artex-0.7.0-windows-amd64\Artex.exe";
const ARTEX_PORT: u16 = 8789;
const ARTEX_PROXY_PORT: u16 = 8788;
const PG_PORT: u16 = 5433;
const PG_CONTAINER: &str = "aegis-artex-postgres";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ArtexStatus {
    pub installed: bool,
    pub running: bool,
    pub pg_running: bool,
    pub url: String,
    pub proxy_addr: String,
    pub binary_path: String,
    pub skills_count: usize,
    pub setup_token_hint: String,
}

fn port_open(port: u16) -> bool {
    TcpStream::connect_timeout(
        &format!("127.0.0.1:{}", port).parse().unwrap(),
        Duration::from_millis(350),
    )
    .is_ok()
}

fn read_setup_token_hint() -> String {
    let log_path = Path::new(ARTEX_DIR).join("artex-runtime.log");
    if let Ok(raw) = fs::read_to_string(&log_path) {
        for line in raw.lines().rev() {
            if line.to_lowercase().contains("token") || line.to_lowercase().contains("setup") {
                return line.trim().to_string();
            }
        }
    }
    "Consultez artex-runtime.log au premier lancement pour le Setup Token.".to_string()
}

pub fn get_status() -> ArtexStatus {
    let installed = Path::new(ARTEX_EXE).exists();
    let running = port_open(ARTEX_PORT);
    let pg_running = port_open(PG_PORT);
    let skills_dir = Path::new(ARTEX_DIR).join("skills");
    let skills_count = fs::read_dir(&skills_dir)
        .map(|it| it.filter_map(|e| e.ok()).filter(|e| e.path().is_dir()).count())
        .unwrap_or(0);

    ArtexStatus {
        installed,
        running,
        pg_running,
        url: format!("http://127.0.0.1:{}", ARTEX_PORT),
        proxy_addr: format!("127.0.0.1:{}", ARTEX_PROXY_PORT),
        binary_path: ARTEX_EXE.to_string(),
        skills_count,
        setup_token_hint: read_setup_token_hint(),
    }
}

fn ensure_postgres_container() -> Result<()> {
    if port_open(PG_PORT) {
        return Ok(());
    }
    // Vérifier si Docker daemon tourne
    let info = Command::new("docker").arg("info").output();
    let docker_ok = info.map(|o| o.status.success()).unwrap_or(false);
    if !docker_ok {
        #[cfg(windows)]
        {
            let dd = Path::new(r"C:\Program Files\Docker\Docker\Docker Desktop.exe");
            if dd.exists() {
                let _ = Command::new(dd).spawn();
                return Err(anyhow!(
                    "Artex nécessite PostgreSQL (port 5433). Docker Desktop vient d'être lancé automatiquement : patientez 15 secondes qu'il démarre puis recliquez sur Démarrer Artex."
                ));
            }
        }
        return Err(anyhow!(
            "PostgreSQL (port 5433) non actif et Docker Desktop arrêté. Démarrez Docker Desktop puis réessayez."
        ));
    }

    // Vérifier si le conteneur existe déjà
    let ps = Command::new("docker")
        .args(["ps", "-a", "--filter", &format!("name=^{}$", PG_CONTAINER), "--format", "{{.State}}"])
        .output()?;
    let state = String::from_utf8_lossy(&ps.stdout).trim().to_lowercase();

    if !state.is_empty() {
        let _ = Command::new("docker").args(["start", PG_CONTAINER]).output()?;
    } else {
        let data_vol = format!("{}\\pgdata:/var/lib/postgresql/data", ARTEX_DIR);
        let _ = fs::create_dir_all(Path::new(ARTEX_DIR).join("pgdata"));
        let out = Command::new("docker")
            .args([
                "run",
                "-d",
                "--name",
                PG_CONTAINER,
                "-p",
                "127.0.0.1:5433:5432",
                "-e",
                "POSTGRES_USER=artex",
                "-e",
                "POSTGRES_PASSWORD=artex_local_password",
                "-e",
                "POSTGRES_DB=artex",
                "-v",
                &data_vol,
                "postgres:16-alpine",
            ])
            .output()?;
        if !out.status.success() {
            return Err(anyhow!(
                "Échec création PostgreSQL pour Artex : {}",
                String::from_utf8_lossy(&out.stderr)
            ));
        }
    }

    // Attendre jusqu'à 6s que le port 5433 réponde
    for _ in 0..12 {
        if port_open(PG_PORT) {
            return Ok(());
        }
        std::thread::sleep(Duration::from_millis(500));
    }
    Ok(())
}

pub fn start_artex(active_model: &str) -> Result<String> {
    if !Path::new(ARTEX_EXE).exists() {
        return Err(anyhow!("Binaire introuvable : {}", ARTEX_EXE));
    }
    if port_open(ARTEX_PORT) {
        return Ok(format!("Artex est déjà en ligne sur http://127.0.0.1:{}", ARTEX_PORT));
    }

    ensure_postgres_container()?;

    let model = if active_model.trim().is_empty() {
        "huihui-qwen3-coder-30b-a3b-instruct-abliterated-q4_k_m"
    } else {
        active_model.trim()
    };

    let log_file = fs::File::create(Path::new(ARTEX_DIR).join("artex-runtime.log"))?;
    let err_file = log_file.try_clone()?;

    Command::new(ARTEX_EXE)
        .current_dir(ARTEX_DIR)
        .args([
            "-addr",
            &format!("127.0.0.1:{}", ARTEX_PORT),
            "-proxy",
            &format!("127.0.0.1:{}", ARTEX_PROXY_PORT),
        ])
        .env("ARTEX_CONFIG", Path::new(ARTEX_DIR).join("config.json"))
        .env("ARTEX_LLM_PROVIDER", "openai")
        .env("ARTEX_LLM_BASE_URL", "http://127.0.0.1:8081/v1")
        .env("OPENAI_API_KEY", "local")
        .env("ARTEX_LLM_MODEL", model)
        .stdout(Stdio::from(log_file))
        .stderr(Stdio::from(err_file))
        .spawn()?;

    std::thread::sleep(Duration::from_millis(1200));
    Ok(format!(
        "Artex démarré sur http://127.0.0.1:{} (Proxy HTTP: 127.0.0.1:{}, Modèle: {})",
        ARTEX_PORT, ARTEX_PROXY_PORT, model
    ))
}

pub fn stop_artex() -> Result<String> {
    let _ = Command::new("powershell")
        .args([
            "-NoProfile",
            "-Command",
            "Get-Process -Name 'Artex' -ErrorAction SilentlyContinue | Stop-Process -Force",
        ])
        .output();
    Ok("Processus Artex arrêté.".to_string())
}
