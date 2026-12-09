use regex::Regex;
use std::time::Duration;

/// Nettoie grossièrement du HTML pour extraire du texte lisible pour le LLM.
fn strip_html_tags(html: &str) -> String {
    let re_script = Regex::new(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>").unwrap();
    let no_scripts = re_script.replace_all(html, " ");
    let re_tags = Regex::new(r"(?is)<[^>]+>").unwrap();
    let text = re_tags.replace_all(&no_scripts, " ");
    let re_ws = Regex::new(r"\s+").unwrap();
    let cleaned = re_ws.replace_all(&text, " ");
    cleaned
        .replace("&amp;", "&")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .trim()
        .to_string()
}

fn extract_urls(text: &str) -> Vec<String> {
    let re = Regex::new(r#"https?://[^\s<>"'\]\)]+"#).unwrap();
    re.find_iter(text).map(|m| m.as_str().to_string()).collect()
}

async fn fetch_youtube_info(client: &reqwest::Client, url: &str) -> Option<String> {
    let oembed_url = format!(
        "https://www.youtube.com/oembed?url={}&format=json",
        urlencoding_simple(url)
    );
    let mut parts = Vec::new();
    if let Ok(resp) = client.get(&oembed_url).send().await {
        if let Ok(json) = resp.json::<serde_json::Value>().await {
            let title = json.get("title").and_then(|v| v.as_str()).unwrap_or("");
            let author = json.get("author_name").and_then(|v| v.as_str()).unwrap_or("");
            if !title.is_empty() {
                parts.push(format!("Vidéo YouTube : \"{}\" par {}", title, author));
            }
        }
    }
    if let Ok(resp) = client.get(url).send().await {
        if let Ok(html) = resp.text().await {
            let re_desc = Regex::new(r#"(?is)<meta\s+name="description"\s+content="([^"]+)""#).unwrap();
            if let Some(cap) = re_desc.captures(&html) {
                parts.push(format!("Description YouTube : {}", cap[1].trim()));
            }
        }
    }
    if parts.is_empty() {
        None
    } else {
        Some(parts.join("\n"))
    }
}

async fn search_duckduckgo(client: &reqwest::Client, query: &str) -> Vec<(String, String)> {
    let url = format!(
        "https://html.duckduckgo.com/html/?q={}",
        urlencoding_simple(query)
    );
    let Ok(resp) = client
        .get(&url)
        .header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")
        .send()
        .await
    else {
        return vec![];
    };
    let Ok(html) = resp.text().await else {
        return vec![];
    };

    let re_title = Regex::new(r#"(?is)<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>"#).unwrap();
    let re_snip = Regex::new(r#"(?is)<a[^>]*class="result__snippet"[^>]*>(.*?)</a>"#).unwrap();

    let titles: Vec<(String, String)> = re_title
        .captures_iter(&html)
        .take(5)
        .map(|c| (c[1].to_string(), strip_html_tags(&c[2])))
        .collect();
    let snips: Vec<String> = re_snip
        .captures_iter(&html)
        .take(5)
        .map(|c| strip_html_tags(&c[1]))
        .collect();

    titles
        .into_iter()
        .enumerate()
        .map(|(i, (href, title))| {
            let snip = snips.get(i).cloned().unwrap_or_default();
            (format!("{} ({})", title, href), snip)
        })
        .collect()
}

fn urlencoding_simple(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(b as char)
            }
            b' ' => out.push('+'),
            _ => out.push_str(&format!("%{:02X}", b)),
        }
    }
    out
}

/// Enrichit le contexte du LLM avec des informations en direct depuis Internet / YouTube.
pub async fn enrich_with_web(prompt: &str, stealth_mode: bool) -> (String, Vec<String>) {
    // En mode stealth, on utilise un UA 100% browser. Sinon on identifie brièvement l'outil.
    let ua = if stealth_mode {
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    } else {
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 AegisAudit/1.0"
    };

    let Ok(client) = reqwest::Client::builder()
        .timeout(Duration::from_secs(8))
        .user_agent(ua)
        .build()
    else {
        return (String::new(), vec![]);
    };

    let mut sections = Vec::new();
    let mut sources = Vec::new();

    let urls = extract_urls(prompt);
    for url in urls.iter().take(2) {
        if url.contains("youtube.com") || url.contains("youtu.be") {
            if let Some(yt_info) = fetch_youtube_info(&client, url).await {
                sections.push(format!("[YouTube {}]\n{}", url, yt_info));
                sources.push(format!("YouTube: {}", url));
                // Compléter avec une recherche web sur le titre YouTube
                if let Some(first_line) = yt_info.lines().next() {
                    let hits = search_duckduckgo(&client, first_line).await;
                    for (t, s) in hits.into_iter().take(3) {
                        sections.push(format!("[Web: {}]\n{}", t, s));
                    }
                }
            }
        } else if let Ok(resp) = client.get(url).send().await {
            if let Ok(html) = resp.text().await {
                let text: String = strip_html_tags(&html).chars().take(3000).collect();
                if !text.is_empty() {
                    sections.push(format!("[Page Web {}]\n{}", url, text));
                    sources.push(format!("URL: {}", url));
                }
            }
        }
    }

    // Si pas d'URL ou question générale nécessitant le web
    if urls.is_empty() {
        let query: String = prompt.chars().take(180).collect();
        let hits = search_duckduckgo(&client, &query).await;
        for (title, snip) in hits {
            sections.push(format!("- {}\n  {}", title, snip));
            sources.push(title);
        }
    }

    if sections.is_empty() {
        (String::new(), sources)
    } else {
        (
            format!(
                "=== CONTEXTE INTERNET / YOUTUBE EN DIRECT ===\n{}\n",
                sections.join("\n\n")
            ),
            sources,
        )
    }
}
