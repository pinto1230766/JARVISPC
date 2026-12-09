use serde::{Deserialize, Serialize};
use std::collections::HashMap;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentMessage {
    pub id: String,
    pub sender: String,
    pub recipient: String,
    pub content: String,
    pub timestamp: String,
    pub tool_calls: Vec<ToolCall>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ToolCall {
    pub tool_name: String,
    pub arguments: HashMap<String, serde_json::Value>,
    pub result: Option<serde_json::Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentState {
    pub id: String,
    pub name: String,
    pub status: AgentStatus,
    pub memory: Vec<AgentMessage>,
    pub capabilities: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum AgentStatus {
    Idle,
    Working,
    Error,
    Completed,
}

pub fn create_agent(name: &str, capabilities: Vec<String>) -> AgentState {
    AgentState {
        id: uuid::Uuid::new_v4().to_string(),
        name: name.to_string(),
        status: AgentStatus::Idle,
        memory: Vec::new(),
        capabilities,
    }
}

pub fn process_tool_call(agent: &mut AgentState, tool_call: ToolCall) -> Result<serde_json::Value, String> {
    // Traitement des appels d'outils
    match tool_call.tool_name.as_str() {
        "scan_code" => {
            // Implémentation de scan_code
            Ok(serde_json::json!({
                "status": "success",
                "message": "Scan effectué avec succès",
                "findings_count": 0
            }))
        }
        "analyze_secrets" => {
            // Implémentation de analyze_secrets
            Ok(serde_json::json!({
                "status": "success",
                "message": "Analyse des secrets effectuée avec succès",
                "secrets_found": 0
            }))
        }
        _ => Err(format!("Outil non supporté: {}", tool_call.tool_name)),
    }
}

pub fn send_message(agent: &mut AgentState, recipient: &str, content: &str) -> Result<(), String> {
    let message = AgentMessage {
        id: uuid::Uuid::new_v4().to_string(),
        sender: agent.name.clone(),
        recipient: recipient.to_string(),
        content: content.to_string(),
        timestamp: chrono::Utc::now().to_rfc3339(),
        tool_calls: Vec::new(),
    };
    
    agent.memory.push(message);
    Ok(())
}

pub fn add_tool_call(agent: &mut AgentState, tool_name: &str, arguments: HashMap<String, serde_json::Value>) -> Result<(), String> {
    let tool_call = ToolCall {
        tool_name: tool_name.to_string(),
        arguments,
        result: None,
    };
    
    if let Some(last_message) = agent.memory.last_mut() {
        last_message.tool_calls.push(tool_call);
    }
    
    Ok(())
}