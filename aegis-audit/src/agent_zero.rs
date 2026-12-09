use anyhow::{anyhow, Result};
use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

const CONTAINER_NAME: &str = "aegis-agent-zero";
const AGENT_ZERO_IMAGE: &str = "agent0ai/agent-zero:latest";
const AGENT_ZERO_PORT: u16 = 50001;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentZeroStatus {
    pub docker_installed: bool,
    pub docker_running: bool,
    pub container_exists: bool,
    pub container_running: bool,
    pub url: String,
    pub data_dir: String,
    pub llm_gateway_url: String,
}

fn data_dir_path(root_dir: &Path) -> PathBuf {
    // root_dir est typiquement E:\AGENTS IA\aegis-audit -> on place agent-zero-data dans son parent (E:\AGENTS IA\agent-zero-data)
    root_dir
        .parent()
        .unwrap_or(root_dir)
        .join("agent-zero-data")
}

fn is_docker_installed() -> bool {
    Command::new("docker")
        .arg("--version")
        .output()
        .map(|o| o.status.success())
        .unwrap_or(false)
}

fn is_docker_running() -> bool {
    Command::new("docker")
        .arg("info")
        .output()
        .map(|o| o.status.success())
        .unwrap_or(false)
}

pub fn get_status(root_dir: &Path) -> AgentZeroStatus {
    let docker_installed = is_docker_installed();
    let docker_running = if docker_installed {
        is_docker_running()
    } else {
        false
    };

    let mut container_exists = false;
    let mut container_running = false;

    if docker_running {
        if let Ok(out) = Command::new("docker")
            .args([
                "ps",
                "-a",
                "--filter",
                &format!("name=^{}$", CONTAINER_NAME),
                "--format",
                "{{.State}}",
            ])
            .output()
        {
            if out.status.success() {
                let state = String::from_utf8_lossy(&out.stdout).trim().to_lowercase();
                if !state.is_empty() {
                    container_exists = true;
                    container_running = state == "running";
                }
            }
        }
    }

    let data_dir = data_dir_path(root_dir).to_string_lossy().to_string();

    AgentZeroStatus {
        docker_installed,
        docker_running,
        container_exists,
        container_running,
        url: format!("http://127.0.0.1:{}", AGENT_ZERO_PORT),
        data_dir,
        llm_gateway_url: "http://host.docker.internal:8081/v1".to_string(),
    }
}

pub fn start_agent_zero(root_dir: &Path) -> Result<String> {
    if !is_docker_installed() {
        return Err(anyhow!(
            "Docker n'est pas installé ou introuvable dans le PATH."
        ));
    }

    if !is_docker_running() {
        // Tenter de lancer Docker Desktop sur Windows s'il est présent
        #[cfg(windows)]
        {
            let dd = Path::new(r"C:\Program Files\Docker\Docker\Docker Desktop.exe");
            if dd.exists() {
                let _ = Command::new(dd).spawn();
                return Err(anyhow!(
                    "Docker Desktop vient d'être lancé. Patientez 15-20 secondes qu'il démarre puis cliquez à nouveau sur Démarrer."
                ));
            }
        }
        return Err(anyhow!(
            "Le daemon Docker n'est pas démarré. Lancez Docker Desktop puis réessayez."
        ));
    }

    let data_dir = data_dir_path(root_dir);
    fs::create_dir_all(&data_dir)?;

    let st = get_status(root_dir);
    if st.container_running {
        return Ok(format!(
            "Agent Zero est déjà actif sur {}",
            st.url
        ));
    }

    if st.container_exists {
        let out = Command::new("docker")
            .args(["start", CONTAINER_NAME])
            .output()?;
        if !out.status.success() {
            return Err(anyhow!(
                "Impossible de démarrer le conteneur : {}",
                String::from_utf8_lossy(&out.stderr)
            ));
        }
        return Ok(format!(
            "Conteneur Agent Zero redémarré sur {}",
            st.url
        ));
    }

    let volume_arg = format!("{}:/a0", data_dir.to_string_lossy());
    let port_arg = format!("127.0.0.1:{}:80", AGENT_ZERO_PORT);

    let out = Command::new("docker")
        .args([
            "run",
            "-d",
            "--name",
            CONTAINER_NAME,
            "-p",
            &port_arg,
            "-v",
            &volume_arg,
            "--add-host=host.docker.internal:host-gateway",
            AGENT_ZERO_IMAGE,
        ])
        .output()?;

    if !out.status.success() {
        return Err(anyhow!(
            "Erreur lors du lancement Docker d'Agent Zero : {}",
            String::from_utf8_lossy(&out.stderr)
        ));
    }

    Ok(format!(
        "Agent Zero démarré en sandbox Docker sur {} (connectable à http://host.docker.internal:8081/v1)",
        st.url
    ))
}

pub fn stop_agent_zero() -> Result<String> {
    if !is_docker_running() {
        return Err(anyhow!("Docker n'est pas actif."));
    }
    let out = Command::new("docker")
        .args(["stop", CONTAINER_NAME])
        .output()?;
    if !out.status.success() {
        return Err(anyhow!(
            "Erreur arrêt Agent Zero : {}",
            String::from_utf8_lossy(&out.stderr)
        ));
    }
    Ok("Conteneur Agent Zero arrêté proprement.".to_string())
}
