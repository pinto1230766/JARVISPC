# Graph Report - JARVISPC  (2026-12-03)

## Corpus Check
- 36 files · ~77,359 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 828 nodes · 2094 edges · 40 communities (27 shown, 13 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 137 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- JarvisState
- pc_webcam.py
- run_chat_turn
- self_dev.py
- server.py
- skill_builder.py
- jarvis_voice.py
- documents_rag.py
- .do_POST
- hardware_telemetry.py
- pc_system.py
- preflight.py
- _sanitize_for_log
- typing
- server.py
- home_assistant.py
- FloatingPillOverlay
- PiperTTSWorker
- web_search.py
- JarvisVoiceDaemon
- _check_tool_execution_allowed
- JarvisHandler
- _is_ollama_brain
- .run
- test_voice_daemon.py
- re
- pc_vision.py
- pathlib
- test_pc_rag_web.py
- main
- test_server_security.py
- _configure_win32_api
- ._speak_answer
- json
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
8. `JarvisHandler` - 17 edges
9. `_ha_control_stream_to_tv()` - 17 edges
10. `call_brain_once()` - 17 edges

## Surprising Connections (you probably didn't know these)
- `_handle_slash_command()` --indirect_call--> `format_maison_status()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `run_chat_turn()` --indirect_call--> `get_ha_compact_catalog()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `_execute_ha_script_route()` --indirect_call--> `ha_control()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `test_select_relevant_tools_custom_routing_keywords()` --calls--> `select_relevant_tools()`  [EXTRACTED]
  tests/test_server_security.py → server.py
- `test_clean_text_for_tts_strips_think_and_footer()` --calls--> `_clean_text_for_tts()`  [EXTRACTED]
  tests/test_routes_and_static.py → server.py

## Import Cycles
- None detected.

## Communities (40 total, 13 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.12
Nodes (10): _execute_ha_script_route(), _format_status_markdown(), _format_voice_status_markdown(), _get_ha_module(), _handle_slash_command(), JarvisState, _resolve_brain_for_request(), _resolve_model_provider_cfg() (+2 more)

### Community 1 - "pc_webcam.py"
Cohesion: 0.20
Nodes (6): _capture_and_see_webcam(), _capture_via_cv2(), _capture_via_ffmpeg(), capture_webcam_to_jpeg(), _find_ffmpeg(), _list_dshow_video_devices()

### Community 2 - "run_chat_turn"
Cohesion: 0.11
Nodes (14): _analyze_images_with_vision_brain(), detect_dont_hold_back(), detect_route(), _fold_route_phrase(), is_only_dont_hold_back(), _is_vision_capable_model(), _worker(), _normalize_bare_phrase() (+6 more)

### Community 3 - "self_dev.py"
Cohesion: 0.28
Nodes (11): _backup_file(), _dev_create_file(), _dev_edit_code(), _dev_list_code(), _dev_read_code(), _dev_rollback(), _dev_search_code(), _dev_verify_and_reload() (+3 more)

### Community 4 - "server.py"
Cohesion: 0.12
Nodes (12): _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai() (+4 more)

### Community 5 - "skill_builder.py"
Cohesion: 0.12
Nodes (12): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression(), _analyze_plugin_ast(), _backup_plugin(), _consume_confirmation() (+4 more)

### Community 6 - "jarvis_voice.py"
Cohesion: 0.11
Nodes (10): decode_audio_to_float32(), find_ffmpeg(), is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), load_openwakeword_model(), match_hotword_transcript(), normalize_phrase() (+2 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.12
Nodes (20): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+12 more)

### Community 8 - ".do_POST"
Cohesion: 0.10
Nodes (12): _clean_text_for_tts(), _extract_pdf_text_fallback(), _is_local_vram_brain(), is_openwebui_task_prompt(), _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form(), _run_comparison_markdown() (+4 more)

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.13
Nodes (13): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+5 more)

### Community 10 - "pc_system.py"
Cohesion: 0.06
Nodes (53): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify(), _validate_cli_arg(), clear_telemetry_cache() (+45 more)

### Community 14 - "preflight.py"
Cohesion: 0.20
Nodes (14): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _auth_headers(), check(), extract_completion_text(), http_get() (+6 more)

### Community 15 - "_sanitize_for_log"
Cohesion: 0.18
Nodes (4): _get_runtime_secrets(), redact_secrets(), _sanitize_for_log(), test_trace_redaction_and_rotation_max_lines()

### Community 17 - "server.py"
Cohesion: 0.07
Nodes (22): get_openai_tools_schema(), load_all_plugins(), discover_skills(), load_skill_content(), build_system_prompt(), _find_ffmpeg(), _format_edge_output(), _format_help_markdown() (+14 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (72): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+64 more)

### Community 21 - "web_search.py"
Cohesion: 0.07
Nodes (23): _escape_ps_wildcard(), _focus_window(), _get_clipboard(), _list_windows(), _run_ps(), _send_keys(), _set_clipboard(), _parse_frontmatter() (+15 more)

### Community 23 - "_check_tool_execution_allowed"
Cohesion: 0.18
Nodes (5): _check_tool_execution_allowed(), live_mock_server(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_runtime_tool_enforcement_blocks_out_of_schema_and_flags(), dummy_exec()

### Community 26 - ".run"
Cohesion: 0.18
Nodes (4): _sig_handler(), _worker(), _worker(), make_tray_icon_image()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "re"
Cohesion: 0.25
Nodes (6): _backup_skill(), _list_skills(), _read_skill(), _sanitize_yaml_scalar(), _save_skill(), test_plugin_security_flags_graphify_skill_builder_skills_md()

### Community 29 - "pc_vision.py"
Cohesion: 0.30
Nodes (6): analyze_image_with_local_model(), _capture_and_see_screen(), capture_screen_to_jpeg(), _guess_mime_type(), _ollama_chat_url(), _strip_think_tags()

### Community 30 - "pathlib"
Cohesion: 0.32
Nodes (3): isolated_env(), jarvis_state(), make_test_config()

### Community 33 - "main"
Cohesion: 0.24
Nodes (4): main(), setup_logging(), SingleInstanceMutex, test_single_instance_mutex_prevents_duplicate()

### Community 34 - "test_server_security.py"
Cohesion: 0.24
Nodes (4): _http_call(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413(), test_select_relevant_tools_custom_routing_keywords()

### Community 35 - "_configure_win32_api"
Cohesion: 0.25
Nodes (3): _configure_win32_api(), GlobalHotkeyThread, parse_hotkey()

### Community 38 - "json"
Cohesion: 0.31
Nodes (4): _list_local_models(), _load_local_providers(), _query_provider_models(), _sync_local_models()

### Community 39 - "background_agent.py"
Cohesion: 0.38
Nodes (3): _cancel_background_task(), _list_background_tasks(), _start_background_task()

## Knowledge Gaps
- **13 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `JarvisVoiceDaemon` to `main`, `._speak_answer`, `jarvis_voice.py`, `.run`, `test_voice_daemon.py`?**
  _High betweenness centrality (0.089) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `JarvisState` be split into smaller, more focused modules?**
  _Cohesion score 0.12181616832779624 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `run_chat_turn`, `.do_POST`, `hardware_telemetry.py`, `_sanitize_for_log`, `server.py`, `_check_tool_execution_allowed`, `_is_ollama_brain`, `pathlib`?**
  _High betweenness centrality (0.056) - this node is a cross-community bridge._
- **Should `run_chat_turn` be split into smaller, more focused modules?**
  _Cohesion score 0.10952380952380952 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `server.py`, `.do_POST`, `hardware_telemetry.py`, `_sanitize_for_log`, `server.py`, `home_assistant.py`, `_check_tool_execution_allowed`, `_is_ollama_brain`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Should `server.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1225296442687747 - nodes in this community are weakly interconnected._