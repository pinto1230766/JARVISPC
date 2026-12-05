# Graph Report - JARVISPC  (2026-12-04)

## Corpus Check
- 36 files · ~77,381 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 828 nodes · 2094 edges · 39 communities (27 shown, 12 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 137 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- JarvisState
- json
- test_routes_and_static.py
- self_dev.py
- server.py
- calculatrice.py
- jarvis_voice.py
- documents_rag.py
- .do_POST
- hardware_telemetry.py
- pc_system.py
- preflight.py
- run_chat_turn
- server.py
- home_assistant.py
- FloatingPillOverlay
- PiperTTSWorker
- web_search.py
- JarvisVoiceDaemon
- .start_background_task
- JarvisHandler
- pc_media_power.py
- .run
- test_voice_daemon.py
- skill_builder.py
- graphify_tool.py
- get_openai_tools_schema
- test_pc_rag_web.py
- main
- test_server_security.py
- _configure_win32_api
- ._speak_answer
- background_agent.py
- _ThinkStreamFilter

## God Nodes (most connected - your core abstractions)
1. `JarvisState` - 60 edges
2. `run_chat_turn()` - 46 edges
3. `JarvisVoiceDaemon` - 45 edges
4. `ha_control()` - 25 edges
5. `_handle_slash_command()` - 21 edges
6. `_fold_text()` - 18 edges
7. `ha_call_service()` - 18 edges
8. `call_brain_once()` - 17 edges
9. `JarvisHandler` - 17 edges
10. `_ha_control_stream_to_tv()` - 17 edges

## Surprising Connections (you probably didn't know these)
- `_execute_ha_script_route()` --indirect_call--> `ha_control()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `test_detect_route_positives_and_negatives()` --calls--> `detect_route()`  [EXTRACTED]
  tests/test_routes_and_static.py → server.py
- `test_ha_script_vocal_routes_detection_and_negatives()` --calls--> `detect_route()`  [EXTRACTED]
  tests/test_routes_and_static.py → server.py
- `test_select_relevant_tools_custom_routing_keywords()` --calls--> `select_relevant_tools()`  [EXTRACTED]
  tests/test_server_security.py → server.py
- `_handle_slash_command()` --indirect_call--> `format_maison_status()`  [INFERRED]
  server.py → plugins/home_assistant.py

## Import Cycles
- None detected.

## Communities (39 total, 12 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.12
Nodes (8): _analyze_images_with_vision_brain(), _format_help_markdown(), _format_status_markdown(), _format_voice_status_markdown(), _handle_slash_command(), JarvisState, _resolve_brain_for_request(), _resolve_model_provider_cfg()

### Community 1 - "json"
Cohesion: 0.08
Nodes (23): _list_local_models(), _load_local_providers(), _query_provider_models(), _sync_local_models(), _escape_ps_wildcard(), _focus_window(), _get_clipboard(), _list_windows() (+15 more)

### Community 2 - "test_routes_and_static.py"
Cohesion: 0.15
Nodes (6): is_openwebui_task_prompt(), test_detect_route_positives_and_negatives(), test_ha_script_route_execution_in_run_chat_turn(), test_ha_script_vocal_routes_detection_and_negatives(), test_openwebui_task_prompt_detection(), test_select_relevant_tools_ha_media_stream_and_scripts()

### Community 3 - "self_dev.py"
Cohesion: 0.13
Nodes (18): _backup_file(), _dev_create_file(), _dev_edit_code(), _dev_list_code(), _dev_read_code(), _dev_rollback(), _dev_search_code(), _dev_verify_and_reload() (+10 more)

### Community 4 - "server.py"
Cohesion: 0.10
Nodes (17): _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai() (+9 more)

### Community 5 - "calculatrice.py"
Cohesion: 0.23
Nodes (5): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression()

### Community 6 - "jarvis_voice.py"
Cohesion: 0.11
Nodes (10): decode_audio_to_float32(), find_ffmpeg(), is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), load_openwakeword_model(), match_hotword_transcript(), normalize_phrase() (+2 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.12
Nodes (20): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+12 more)

### Community 8 - ".do_POST"
Cohesion: 0.12
Nodes (11): _clean_text_for_tts(), _extract_pdf_text_fallback(), _is_local_vram_brain(), _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form(), _run_comparison_markdown(), _strip_actions_footer() (+3 more)

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.09
Nodes (16): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+8 more)

### Community 10 - "pc_system.py"
Cohesion: 0.08
Nodes (33): clear_telemetry_cache(), collect_telemetry(), _decode_reg_string(), get_gpu_stats(), _get_nvidia_gpu_stats(), _get_ollama_ps_url(), _get_ollama_vram_gb(), get_ram_stats() (+25 more)

### Community 14 - "preflight.py"
Cohesion: 0.20
Nodes (14): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _auth_headers(), check(), extract_completion_text(), http_get() (+6 more)

### Community 15 - "run_chat_turn"
Cohesion: 0.11
Nodes (10): _check_tool_execution_allowed(), _execute_ha_script_route(), _get_ha_module(), _get_runtime_secrets(), redact_secrets(), run_chat_turn(), _sanitize_for_log(), _write_audit_event() (+2 more)

### Community 17 - "server.py"
Cohesion: 0.08
Nodes (21): discover_skills(), load_skill_content(), build_system_prompt(), detect_dont_hold_back(), detect_route(), _find_ffmpeg(), _fold_route_phrase(), _format_edge_output() (+13 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 21 - "web_search.py"
Cohesion: 0.09
Nodes (15): _clean_ddg_href(), _detect_ddg_captcha(), _DuckDuckGoHTMLParser, _fetch_url(), _get_news(), _is_allowed_content_type(), _is_forbidden_ip(), _normalize_news_topic() (+7 more)

### Community 23 - ".start_background_task"
Cohesion: 0.13
Nodes (7): _is_in_bg_task(), _worker(), _set_bg_task_context(), live_mock_server(), test_background_tasks_limit_recursion_and_cancel(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_trace_redaction_and_rotation_max_lines()

### Community 25 - "pc_media_power.py"
Cohesion: 0.30
Nodes (13): _adjust_volume(), _consume_confirmation(), _coreaudio_op(), _coreaudio_ps_op(), _coreaudio_pycaw_op(), _get_volume(), _issue_confirmation(), _lock_pc() (+5 more)

### Community 26 - ".run"
Cohesion: 0.18
Nodes (4): _sig_handler(), _worker(), _worker(), make_tray_icon_image()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "skill_builder.py"
Cohesion: 0.26
Nodes (7): _analyze_plugin_ast(), _backup_plugin(), _consume_confirmation(), _create_plugin(), _issue_confirmation(), _purge_expired_locked(), _reload_plugins()

### Community 29 - "graphify_tool.py"
Cohesion: 0.42
Nodes (7): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify(), _validate_cli_arg()

### Community 32 - "test_pc_rag_web.py"
Cohesion: 0.18
Nodes (3): test_documents_rag_persistent_index_and_full_pdf_no_12k_truncation(), test_pc_files_blocks_sensitive_paths_and_requires_overwrite_confirm(), test_pc_media_power_coreaudio_and_sleep_confirm()

### Community 33 - "main"
Cohesion: 0.24
Nodes (4): main(), setup_logging(), SingleInstanceMutex, test_single_instance_mutex_prevents_duplicate()

### Community 34 - "test_server_security.py"
Cohesion: 0.22
Nodes (4): _http_call(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413(), test_select_relevant_tools_custom_routing_keywords()

### Community 35 - "_configure_win32_api"
Cohesion: 0.25
Nodes (3): _configure_win32_api(), GlobalHotkeyThread, parse_hotkey()

### Community 39 - "background_agent.py"
Cohesion: 0.38
Nodes (3): _cancel_background_task(), _list_background_tasks(), _start_background_task()

## Knowledge Gaps
- **12 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `JarvisVoiceDaemon` to `main`, `._speak_answer`, `jarvis_voice.py`, `.run`, `test_voice_daemon.py`?**
  _High betweenness centrality (0.089) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `JarvisState` be split into smaller, more focused modules?**
  _Cohesion score 0.125 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `test_routes_and_static.py`, `server.py`, `.do_POST`, `hardware_telemetry.py`, `run_chat_turn`, `server.py`, `.start_background_task`?**
  _High betweenness centrality (0.056) - this node is a cross-community bridge._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.08244680851063829 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `test_routes_and_static.py`, `server.py`, `.do_POST`, `hardware_telemetry.py`, `server.py`, `home_assistant.py`, `.start_background_task`, `get_openai_tools_schema`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Should `self_dev.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12903225806451613 - nodes in this community are weakly interconnected._