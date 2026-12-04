# Graph Report - JARVISPC  (2026-12-02)

## Corpus Check
- 27 files · ~29,706 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 4 file(s) not represented in the graph (top: .bat 3, (none) 1)

## Summary
- 302 nodes · 690 edges · 18 communities (15 shown, 3 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 57 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- JarvisState
- json
- re
- self_dev.py
- server.py
- pathlib
- subprocess
- documents_rag.py
- pathlib
- hardware_telemetry.py
- pc_control.py
- preflight.py
- call_brain_once
- .do_POST
- Any

## God Nodes (most connected - your core abstractions)
1. `JarvisState` - 31 edges
2. `run_chat_turn()` - 22 edges
3. `analyze_image_with_local_model()` - 15 edges
4. `call_brain_once()` - 15 edges
5. `_handle_slash_command()` - 15 edges
6. `main()` - 10 edges
7. `collect_telemetry()` - 10 edges
8. `discover_skills()` - 10 edges
9. `main()` - 9 edges
10. `_run_graphify()` - 9 edges

## Surprising Connections (you probably didn't know these)
- `main()` --calls--> `collect_telemetry()`  [EXTRACTED]
  benchmark.py → plugins/hardware_telemetry.py
- `run_chat_turn()` --calls--> `get_openai_tools_schema()`  [EXTRACTED]
  server.py → plugins/__init__.py
- `_format_status_markdown()` --calls--> `collect_telemetry()`  [EXTRACTED]
  server.py → plugins/hardware_telemetry.py
- `_format_help_markdown()` --calls--> `discover_skills()`  [EXTRACTED]
  server.py → plugins/skills_md.py
- `_handle_slash_command()` --calls--> `discover_skills()`  [EXTRACTED]
  server.py → plugins/skills_md.py

## Import Cycles
- None detected.

## Communities (18 total, 3 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.16
Nodes (6): _format_help_markdown(), _format_status_markdown(), _handle_slash_command(), JarvisState, _resolve_brain_for_request(), _run_comparison_markdown()

### Community 1 - "json"
Cohesion: 0.11
Nodes (18): _ha_call_service(), _ha_camera_snapshot(), _ha_config(), _ha_get_state(), _ha_list_devices(), _ha_request(), analyze_image_with_local_model(), _capture_and_see_screen() (+10 more)

### Community 2 - "re"
Cohesion: 0.17
Nodes (10): discover_skills(), _list_skills(), load_skill_content(), _parse_frontmatter(), _read_skill(), _save_skill(), _fetch_url(), _strip_html() (+2 more)

### Community 3 - "self_dev.py"
Cohesion: 0.12
Nodes (17): _list_dir(), _read_file(), _search_files(), _write_file(), _open_app_or_path(), _pc_info(), _run_powershell(), _backup_file() (+9 more)

### Community 4 - "server.py"
Cohesion: 0.16
Nodes (8): _clean_text_for_tts(), detect_route(), is_only_dont_hold_back(), _is_vision_capable_model(), main(), _normalize_bare_phrase(), _strip_actions_footer(), _strip_think_tags()

### Community 5 - "pathlib"
Cohesion: 0.13
Nodes (5): get_openai_tools_schema(), load_all_plugins(), _create_plugin(), _reload_plugins(), select_relevant_tools()

### Community 6 - "subprocess"
Cohesion: 0.40
Nodes (6): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify()

### Community 7 - "documents_rag.py"
Cohesion: 0.25
Nodes (7): _extract_tokens(), _fallback_extract_pdf_text(), _find_excerpt(), _fold_text(), _list_documents(), _read_doc_text(), _search_documents()

### Community 8 - "pathlib"
Cohesion: 0.32
Nodes (5): _build_model_cfg(), _default_models_from_config(), _format_gpu_line(), main(), main()

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.11
Nodes (18): collect_telemetry(), _decode_reg_string(), get_gpu_stats(), _get_nvidia_gpu_stats(), _get_ollama_vram_gb(), get_ram_stats(), _get_windows_gpu_counters(), _get_windows_gpu_from_registry() (+10 more)

### Community 10 - "pc_control.py"
Cohesion: 0.21
Nodes (8): _list_background_tasks(), _start_background_task(), _focus_window(), _get_clipboard(), _list_windows(), _run_ps(), _send_keys(), _set_clipboard()

### Community 14 - "preflight.py"
Cohesion: 0.17
Nodes (13): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), check(), extract_completion_text(), http_get(), http_post_bytes() (+5 more)

### Community 15 - "call_brain_once"
Cohesion: 0.13
Nodes (9): _analyze_images_with_vision_brain(), call_brain_once(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai(), _normalize_b64_image(), _normalize_tool_calls(), _ollama_chat_url() (+1 more)

### Community 16 - ".do_POST"
Cohesion: 0.21
Nodes (3): _extract_pdf_text_fallback(), is_openwebui_task_prompt(), JarvisHandler

### Community 17 - "Any"
Cohesion: 0.25
Nodes (3): _is_ollama_brain(), _worker(), run_chat_turn()

## Knowledge Gaps
- **3 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisState` connect `JarvisState` to `pathlib`, `Any`, `server.py`, `call_brain_once`?**
  _High betweenness centrality (0.083) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `run_chat_turn()` (e.g. with `.get_permanent_context()` and `.log_trace()`) actually correct?**
  _`run_chat_turn()` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.10960960960960961 - nodes in this community are weakly interconnected._
- **Why does `analyze_image_with_local_model()` connect `json` to `.do_POST`, `server.py`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **Should `self_dev.py` be split into smaller, more focused modules?**
  _Cohesion score 0.125 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `Any` to `JarvisState`, `re`, `server.py`, `pathlib`, `pathlib`, `preflight.py`, `call_brain_once`, `.do_POST`?**
  _High betweenness centrality (0.027) - this node is a cross-community bridge._
- **Should `pathlib` be split into smaller, more focused modules?**
  _Cohesion score 0.1323529411764706 - nodes in this community are weakly interconnected._