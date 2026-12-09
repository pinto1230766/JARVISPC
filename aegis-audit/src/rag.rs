use anyhow::{anyhow, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RagChunk {
    pub doc_id: String,
    pub source_name: String,
    pub section_title: String,
    pub content: String,
    #[serde(skip)]
    tokens: Vec<String>,
    #[serde(skip)]
    tf: HashMap<String, usize>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RagSearchHit {
    pub doc_id: String,
    pub source_name: String,
    pub section_title: String,
    pub score: f64,
    pub content: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RagDocumentInfo {
    pub name: String,
    pub path: String,
    pub bytes: u64,
}

#[derive(Debug, Clone)]
pub struct RagIndex {
    chunks: Vec<RagChunk>,
    doc_freq: HashMap<String, usize>,
    avg_doc_len: f64,
}

impl RagIndex {
    pub fn build(knowledge_dir: &Path, workspace_dir: Option<&Path>) -> Self {
        let mut chunks = Vec::new();

        if knowledge_dir.exists() {
            for entry in WalkDir::new(knowledge_dir)
                .into_iter()
                .filter_map(|e| e.ok())
                .filter(|e| e.file_type().is_file())
            {
                let path = entry.path();
                if is_markdown_or_text(path) {
                    if let Ok(text) = fs::read_to_string(path) {
                        let name = path
                            .file_name()
                            .map(|n| n.to_string_lossy().to_string())
                            .unwrap_or_else(|| "doc.md".to_string());
                        chunks.extend(chunk_markdown(&name, &name, &text));
                    }
                }
            }
        }

        if let Some(ws) = workspace_dir {
            for special in ["CONTEXT.md", "MEMORY.md"] {
                let p = ws.join(special);
                if p.exists() {
                    if let Ok(text) = fs::read_to_string(&p) {
                        let source = format!("workspace/{}", special);
                        chunks.extend(chunk_markdown(&source, &source, &text));
                    }
                }
            }
        }

        let mut doc_freq: HashMap<String, usize> = HashMap::new();
        let mut total_len = 0usize;

        for chunk in &chunks {
            total_len += chunk.tokens.len();
            let unique: HashSet<&str> = chunk.tokens.iter().map(|s| s.as_str()).collect();
            for term in unique {
                *doc_freq.entry(term.to_string()).or_insert(0) += 1;
            }
        }

        let avg_doc_len = if chunks.is_empty() {
            1.0
        } else {
            (total_len as f64 / chunks.len() as f64).max(1.0)
        };

        Self {
            chunks,
            doc_freq,
            avg_doc_len,
        }
    }

    pub fn search(&self, query: &str, top_k: usize) -> Vec<RagSearchHit> {
        let q_tokens = tokenize(query);
        if q_tokens.is_empty() || self.chunks.is_empty() {
            return Vec::new();
        }

        let n = self.chunks.len() as f64;
        let k1 = 1.5;
        let b = 0.75;

        let mut scored: Vec<(f64, &RagChunk)> = Vec::new();
        for chunk in &self.chunks {
            if chunk.tokens.is_empty() {
                continue;
            }
            let dl = chunk.tokens.len() as f64;
            let mut score = 0.0;
            let unique_q: HashSet<&String> = q_tokens.iter().collect();

            for term in unique_q {
                let tf = *chunk.tf.get(term).unwrap_or(&0) as f64;
                if tf == 0.0 {
                    continue;
                }
                let df = *self.doc_freq.get(term).unwrap_or(&0) as f64;
                let idf = ((n - df + 0.5) / (df + 0.5) + 1.0).ln();
                let denom = tf + k1 * (1.0 - b + b * (dl / self.avg_doc_len));
                score += idf * ((tf * (k1 + 1.0)) / denom);
            }

            if score > 0.0 {
                scored.push((score, chunk));
            }
        }

        scored.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal));
        scored
            .into_iter()
            .take(top_k)
            .map(|(score, c)| RagSearchHit {
                doc_id: c.doc_id.clone(),
                source_name: c.source_name.clone(),
                section_title: c.section_title.clone(),
                score: (score * 100.0).round() / 100.0,
                content: c.content.clone(),
            })
            .collect()
    }
}

pub fn list_knowledge_docs(knowledge_dir: &Path) -> Vec<RagDocumentInfo> {
    let mut docs = Vec::new();
    if !knowledge_dir.exists() {
        return docs;
    }
    for entry in WalkDir::new(knowledge_dir)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| e.file_type().is_file())
    {
        let p = entry.path();
        if is_markdown_or_text(p) {
            let bytes = fs::metadata(p).map(|m| m.len()).unwrap_or(0);
            let name = p
                .file_name()
                .map(|n| n.to_string_lossy().to_string())
                .unwrap_or_default();
            docs.push(RagDocumentInfo {
                name,
                path: p.to_string_lossy().to_string(),
                bytes,
            });
        }
    }
    docs.sort_by(|a, b| a.name.cmp(&b.name));
    docs
}

pub fn save_knowledge_doc(knowledge_dir: &Path, raw_name: &str, content: &str) -> Result<PathBuf> {
    fs::create_dir_all(knowledge_dir)?;
    let clean_stem: String = raw_name
        .trim()
        .trim_end_matches(".md")
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '-' || c == '_' {
                c
            } else {
                '-'
            }
        })
        .collect();
    let clean_stem = clean_stem.trim_matches('-').to_string();
    if clean_stem.is_empty() {
        return Err(anyhow!("Nom de document RAG invalide"));
    }
    let path = knowledge_dir.join(format!("{}.md", clean_stem));
    fs::write(&path, content).context("Impossible d'écrire le document RAG")?;
    Ok(path)
}

pub fn format_rag_context(hits: &[RagSearchHit]) -> String {
    if hits.is_empty() {
        return String::new();
    }
    let mut out = String::new();
    for (idx, hit) in hits.iter().enumerate() {
        out.push_str(&format!(
            "### Source {} : {} — {} (score BM25: {})\n{}\n\n",
            idx + 1,
            hit.source_name,
            hit.section_title,
            hit.score,
            hit.content
        ));
    }
    out
}

fn is_markdown_or_text(path: &Path) -> bool {
    matches!(
        path.extension().and_then(|e| e.to_str()).map(|s| s.to_ascii_lowercase()).as_deref(),
        Some("md") | Some("txt")
    )
}

fn chunk_markdown(doc_id: &str, source_name: &str, text: &str) -> Vec<RagChunk> {
    let mut chunks = Vec::new();
    let mut doc_title = String::new();
    let mut current_title = "Introduction".to_string();
    let mut buffer = String::new();

    for line in text.lines() {
        if line.starts_with('#') {
            if !buffer.trim().is_empty() {
                let full_title = combine_titles(&doc_title, &current_title);
                chunks.push(make_chunk(doc_id, source_name, &full_title, &buffer));
                buffer.clear();
            }
            let heading = line.trim_start_matches('#').trim().to_string();
            if line.starts_with("# ") && doc_title.is_empty() {
                doc_title = heading.clone();
            }
            current_title = if heading.is_empty() {
                "Section".to_string()
            } else {
                heading
            };
        } else {
            buffer.push_str(line);
            buffer.push('\n');
            if buffer.len() >= 1100 && line.trim().is_empty() {
                let full_title = combine_titles(&doc_title, &current_title);
                chunks.push(make_chunk(doc_id, source_name, &full_title, &buffer));
                buffer.clear();
            }
        }
    }

    if !buffer.trim().is_empty() {
        let full_title = combine_titles(&doc_title, &current_title);
        chunks.push(make_chunk(doc_id, source_name, &full_title, &buffer));
    }

    chunks
}

fn combine_titles(doc_title: &str, section_title: &str) -> String {
    if doc_title.is_empty() || doc_title == section_title {
        section_title.to_string()
    } else {
        format!("{} — {}", doc_title, section_title)
    }
}

fn make_chunk(doc_id: &str, source_name: &str, section_title: &str, content: &str) -> RagChunk {
    let full = format!("{} {}", section_title, content);
    let tokens = tokenize(&full);
    let mut tf = HashMap::new();
    for t in &tokens {
        *tf.entry(t.clone()).or_insert(0) += 1;
    }
    RagChunk {
        doc_id: doc_id.to_string(),
        source_name: source_name.to_string(),
        section_title: section_title.to_string(),
        content: content.trim().to_string(),
        tokens,
        tf,
    }
}

fn tokenize(input: &str) -> Vec<String> {
    let mut tokens = Vec::new();
    let mut current = String::new();
    for ch in input.chars() {
        if ch.is_alphanumeric() {
            for lc in ch.to_lowercase() {
                current.push(lc);
            }
        } else if !current.is_empty() {
            if current.chars().count() >= 2 {
                tokens.push(normalize_french(&current));
            }
            current.clear();
        }
    }
    if !current.is_empty() && current.chars().count() >= 2 {
        tokens.push(normalize_french(&current));
    }
    tokens
}

fn normalize_french(word: &str) -> String {
    word.chars()
        .map(|c| match c {
            'à' | 'â' | 'ä' => 'a',
            'é' | 'è' | 'ê' | 'ë' => 'e',
            'î' | 'ï' => 'i',
            'ô' | 'ö' => 'o',
            'ù' | 'û' | 'ü' => 'u',
            'ç' => 'c',
            _ => c,
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bm25_ranks_relevant_owasp_chunk_first() {
        let mut chunks = Vec::new();
        chunks.extend(chunk_markdown(
            "docker.md",
            "docker.md",
            "## Docker\nUtiliser USER nonroot et éviter privileged: true.",
        ));
        chunks.extend(chunk_markdown(
            "owasp.md",
            "owasp.md",
            "## Injection SQL CWE-89\nUtiliser des requêtes préparées paramétrées pour bloquer les injections SQL.",
        ));

        let mut doc_freq = HashMap::new();
        let mut total = 0usize;
        for c in &chunks {
            total += c.tokens.len();
            let uniq: HashSet<&str> = c.tokens.iter().map(|s| s.as_str()).collect();
            for u in uniq {
                *doc_freq.entry(u.to_string()).or_insert(0) += 1;
            }
        }
        let idx = RagIndex {
            avg_doc_len: (total as f64 / chunks.len() as f64).max(1.0),
            chunks,
            doc_freq,
        };

        let hits = idx.search("injection sql requêtes préparées", 2);
        assert!(!hits.is_empty());
        assert_eq!(hits[0].source_name, "owasp.md");
    }
}
