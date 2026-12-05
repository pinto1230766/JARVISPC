# Graph Report - JARVISPC  (2026-12-05)

## Corpus Check
- 43 files · ~82,141 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 900 nodes · 2306 edges · 28 communities (21 shown, 7 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 153 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `cfd11a3d`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- JarvisState
- json
- typing
- self_dev.py
- server.py
- skill_builder.py
- jarvis_voice.py
- documents_rag.py
- ._conversation_loop
- hardware_telemetry.py
- pc_system.py
- run_chat_turn
- server.py
- home_assistant.py
- FloatingPillOverlay
- PiperTTSWorker
- web_search.py
- Any
- test_server_security.py
- .do_POST
- .run
- test_voice_daemon.py
- select_relevant_tools
- main

## God Nodes (most connected - your core abstractions)
1. `JarvisState` - 60 edges
2. `run_chat_turn()` - 46 edges
3. `JarvisVoiceDaemon` - 45 edges
4. `ha_control()` - 25 edges
5. `_handle_slash_command()` - 22 edges
6. `_fold_text()` - 18 edges
7. `ha_call_service()` - 18 edges
8. `call_brain_once()` - 17 edges
9. `JarvisHandler` - 17 edges
10. `_ha_control_stream_to_tv()` - 17 edges

## Surprising Connections (you probably didn't know these)
- `_execute_ha_script_route()` --indirect_call--> `ha_control()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `_handle_slash_command()` --indirect_call--> `format_maison_status()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `run_chat_turn()` --indirect_call--> `get_ha_compact_catalog()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `test_pc_files_restricts_write_paths_to_project()` --calls--> `_write_file()`  [EXTRACTED]
  tests/test_pc_rag_web.py → plugins/pc_files.py
- `test_weather_direct_open_meteo_mocked()` --calls--> `_get_weather()`  [EXTRACTED]
  tests/test_ultron_features.py → plugins/weather_direct.py

## Import Cycles
- None detected.

## Communities (28 total, 7 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.16
Nodes (5): _format_help_markdown(), _format_voice_status_markdown(), _handle_slash_command(), JarvisState, _run_comparison_markdown()

### Community 1 - "json"
Cohesion: 0.06
Nodes (37): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _list_local_models(), _load_local_providers(), _query_provider_models(), _sync_local_models() (+29 more)

### Community 2 - "typing"
Cohesion: 0.05
Nodes (31): _cancel_background_task(), _list_background_tasks(), _start_background_task(), _open_url_browser(), _play_youtube_pc(), _search_flights(), _discover_steam_libraries(), _launch_game() (+23 more)

### Community 3 - "self_dev.py"
Cohesion: 0.07
Nodes (29): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify(), _validate_cli_arg(), _backup_file() (+21 more)

### Community 4 - "server.py"
Cohesion: 0.08
Nodes (15): _analyze_images_with_vision_brain(), _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama() (+7 more)

### Community 5 - "skill_builder.py"
Cohesion: 0.11
Nodes (12): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression(), _analyze_plugin_ast(), _backup_plugin(), _consume_confirmation() (+4 more)

### Community 6 - "jarvis_voice.py"
Cohesion: 0.11
Nodes (7): _configure_win32_api(), decode_audio_to_float32(), find_ffmpeg(), GlobalHotkeyThread, load_openwakeword_model(), parse_hotkey(), run_self_test()

### Community 7 - "documents_rag.py"
Cohesion: 0.12
Nodes (20): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+12 more)

### Community 8 - "._conversation_loop"
Cohesion: 0.24
Nodes (6): is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), match_hotword_transcript(), normalize_phrase(), test_match_hotword_transcript()

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.07
Nodes (27): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+19 more)

### Community 10 - "pc_system.py"
Cohesion: 0.08
Nodes (40): _MEMORYSTATUSEX, _clean_phone(), _issue_confirm(), _send_email_draft(), _send_whatsapp_message(), _verify_confirm(), _consume_confirmation(), _is_allowed_write_path() (+32 more)

### Community 15 - "run_chat_turn"
Cohesion: 0.10
Nodes (13): _check_tool_execution_allowed(), _execute_ha_script_route(), _format_status_markdown(), _get_ha_module(), _get_runtime_secrets(), _is_local_vram_brain(), _is_vision_capable_model(), redact_secrets() (+5 more)

### Community 17 - "server.py"
Cohesion: 0.07
Nodes (22): discover_skills(), load_skill_content(), build_system_prompt(), detect_dont_hold_back(), detect_route(), _find_ffmpeg(), _fold_route_phrase(), _format_edge_output() (+14 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 21 - "web_search.py"
Cohesion: 0.07
Nodes (21): _get_weather(), _http_get_json(), _clean_ddg_href(), _detect_ddg_captcha(), _DuckDuckGoHTMLParser, _fetch_pinned(), _fetch_url(), _get_news() (+13 more)

### Community 23 - "test_server_security.py"
Cohesion: 0.11
Nodes (11): _worker(), _set_bg_task_context(), _http_call(), live_mock_server(), test_background_tasks_limit_recursion_and_cancel(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413() (+3 more)

### Community 24 - ".do_POST"
Cohesion: 0.09
Nodes (14): _apply_pronunciation_dict(), _clean_text_for_tts(), _extract_pdf_text_fallback(), is_openwebui_task_prompt(), JarvisHandler, _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form() (+6 more)

### Community 26 - ".run"
Cohesion: 0.13
Nodes (5): JarvisVoiceDaemon, _sig_handler(), _worker(), _worker(), make_tray_icon_image()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 30 - "select_relevant_tools"
Cohesion: 0.14
Nodes (9): get_openai_tools_schema(), load_all_plugins(), _get_plugin_keywords(), _is_code_intent(), _keyword_matches_text(), _routing_keywords_match(), select_relevant_tools(), _strip_leading_wake_word() (+1 more)

### Community 33 - "main"
Cohesion: 0.24
Nodes (4): main(), setup_logging(), SingleInstanceMutex, test_single_instance_mutex_prevents_duplicate()

## Knowledge Gaps
- **7 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `.run` to `main`, `jarvis_voice.py`, `._conversation_loop`, `Any`, `test_voice_daemon.py`?**
  _High betweenness centrality (0.083) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.05921325051759834 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `typing`, `server.py`, `hardware_telemetry.py`, `run_chat_turn`, `server.py`, `test_server_security.py`?**
  _High betweenness centrality (0.050) - this node is a cross-community bridge._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.053208137715179966 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `typing`, `server.py`, `hardware_telemetry.py`, `server.py`, `home_assistant.py`, `test_server_security.py`, `.do_POST`, `select_relevant_tools`?**
  _High betweenness centrality (0.026) - this node is a cross-community bridge._
- **Should `self_dev.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06533575317604355 - nodes in this community are weakly interconnected._