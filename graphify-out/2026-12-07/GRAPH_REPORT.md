# Graph Report - JARVISPC  (2026-12-06)

## Corpus Check
- 50 files · ~90,995 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 1006 nodes · 2598 edges · 43 communities (35 shown, 8 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 169 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d4b66016`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- JarvisState
- json
- json
- shutil
- server.py
- skill_builder.py
- jarvis_voice.py
- documents_rag.py
- typing
- hardware_telemetry.py
- subprocess
- .do_POST
- Any
- time
- server.py
- home_assistant.py
- FloatingPillOverlay
- PiperTTSWorker
- web_search.py
- Any
- test_server_security.py
- JarvisHandler
- pc_vision.py
- .run
- test_voice_daemon.py
- test_new_packs.py
- test_routes_and_static.py
- xray_teardown.py
- os
- invoice_engine.py
- webbrowser
- conftest.py
- main
- pc_control.py
- get_openai_tools_schema
- _MinimalCDPClient
- run_chat_turn
- background_agent.py
- reminders_routines.py

## God Nodes (most connected - your core abstractions)
1. `JarvisState` - 60 edges
2. `run_chat_turn()` - 48 edges
3. `JarvisVoiceDaemon` - 45 edges
4. `ha_control()` - 25 edges
5. `_handle_slash_command()` - 22 edges
6. `_fold_text()` - 18 edges
7. `ha_call_service()` - 18 edges
8. `JarvisHandler` - 17 edges
9. `_ha_control_stream_to_tv()` - 17 edges
10. `call_brain_once()` - 17 edges

## Surprising Connections (you probably didn't know these)
- `test_ollama_payload_sets_reasoning_effort_none()` --calls--> `_build_ollama_payload()`  [EXTRACTED]
  tests/test_new_packs.py → server.py
- `_handle_slash_command()` --indirect_call--> `format_maison_status()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `_execute_ha_script_route()` --indirect_call--> `ha_control()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `run_chat_turn()` --indirect_call--> `get_ha_compact_catalog()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `test_ha_script_vocal_routes_detection_and_negatives()` --calls--> `detect_route()`  [EXTRACTED]
  tests/test_routes_and_static.py → server.py

## Import Cycles
- None detected.

## Communities (43 total, 8 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.12
Nodes (8): _format_status_markdown(), _format_voice_status_markdown(), _handle_slash_command(), JarvisState, main(), _resolve_brain_for_request(), _resolve_model_provider_cfg(), _run_comparison_markdown()

### Community 1 - "json"
Cohesion: 0.20
Nodes (14): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _auth_headers(), check(), extract_completion_text(), http_get() (+6 more)

### Community 2 - "json"
Cohesion: 0.20
Nodes (8): _auth_headers(), main(), _post_bytes(), _post_json(), _list_local_models(), _load_local_providers(), _query_provider_models(), _sync_local_models()

### Community 3 - "shutil"
Cohesion: 0.10
Nodes (25): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify(), _validate_cli_arg(), _backup_file() (+17 more)

### Community 4 - "server.py"
Cohesion: 0.10
Nodes (13): _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai() (+5 more)

### Community 5 - "skill_builder.py"
Cohesion: 0.12
Nodes (12): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression(), _analyze_plugin_ast(), _backup_plugin(), _consume_confirmation() (+4 more)

### Community 6 - "jarvis_voice.py"
Cohesion: 0.10
Nodes (12): _configure_win32_api(), decode_audio_to_float32(), find_ffmpeg(), GlobalHotkeyThread, is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), match_hotword_transcript() (+4 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.11
Nodes (23): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+15 more)

### Community 8 - "typing"
Cohesion: 0.18
Nodes (4): _get_weather(), _http_get_json(), test_game_updater_scans_steam_acf(), test_weather_direct_open_meteo_mocked()

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.07
Nodes (28): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+20 more)

### Community 10 - "subprocess"
Cohesion: 0.23
Nodes (5): _capture_via_cv2(), _capture_via_ffmpeg(), capture_webcam_to_jpeg(), _find_ffmpeg(), _list_dshow_video_devices()

### Community 14 - ".do_POST"
Cohesion: 0.09
Nodes (14): _apply_pronunciation_dict(), _clean_text_for_tts(), _extract_pdf_text_fallback(), _is_local_vram_brain(), is_openwebui_task_prompt(), _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form() (+6 more)

### Community 15 - "Any"
Cohesion: 0.10
Nodes (16): _check_tool_execution_allowed(), _execute_ha_script_route(), _get_ha_module(), _get_plugin_keywords(), _get_runtime_secrets(), _is_in_bg_task(), _worker(), _keyword_matches_text() (+8 more)

### Community 16 - "time"
Cohesion: 0.08
Nodes (39): _clean_phone(), _issue_confirm(), _send_email_draft(), _send_whatsapp_message(), _verify_confirm(), _consume_confirmation(), _is_allowed_write_path(), _is_sensitive_path() (+31 more)

### Community 17 - "server.py"
Cohesion: 0.09
Nodes (21): discover_skills(), load_skill_content(), build_system_prompt(), detect_dont_hold_back(), detect_route(), _find_ffmpeg(), _fold_route_phrase(), _format_edge_output() (+13 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 20 - "PiperTTSWorker"
Cohesion: 0.14
Nodes (4): _concat_wav_chunks(), PiperTTSWorker, _split_tts_sentences(), test_tts_sentence_splitting_and_wav_concat()

### Community 21 - "web_search.py"
Cohesion: 0.05
Nodes (23): _clean_ddg_href(), _detect_ddg_captcha(), _DuckDuckGoHTMLParser, _fetch_pinned(), _fetch_url(), _get_news(), _is_allowed_content_type(), _is_forbidden_ip() (+15 more)

### Community 22 - "Any"
Cohesion: 0.20
Nodes (3): build_chime_samples(), load_openwakeword_model(), make_tray_icon_image()

### Community 23 - "test_server_security.py"
Cohesion: 0.15
Nodes (8): _http_call(), live_mock_server(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413(), test_runtime_tool_enforcement_blocks_out_of_schema_and_flags(), dummy_exec(), test_trace_redaction_and_rotation_max_lines()

### Community 25 - "pc_vision.py"
Cohesion: 0.22
Nodes (7): analyze_image_with_local_model(), _capture_and_see_screen(), capture_screen_to_jpeg(), _guess_mime_type(), _ollama_chat_url(), _strip_think_tags(), _capture_and_see_webcam()

### Community 26 - ".run"
Cohesion: 0.11
Nodes (4): JarvisVoiceDaemon, _sig_handler(), _worker(), _worker()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "test_new_packs.py"
Cohesion: 0.08
Nodes (24): _build_sd_command(), _exec_generate_local_image(), _exec_qwen_image_status(), _find_model_files(), _find_sd_cli(), _exec_add_topic_monitor(), _exec_list_topic_monitors(), _exec_proactive_health_check() (+16 more)

### Community 29 - "test_routes_and_static.py"
Cohesion: 0.22
Nodes (3): test_ha_script_route_execution_in_run_chat_turn(), test_ha_script_vocal_routes_detection_and_negatives(), test_select_relevant_tools_ha_media_stream_and_scripts()

### Community 30 - "xray_teardown.py"
Cohesion: 0.24
Nodes (7): _detect_stack(), _exec_list_teardowns(), _exec_xray_teardown_site(), _find_browser(), _is_safe_public_url(), _pick_free_port(), test_xray_anti_ssrf_and_stack_detection()

### Community 31 - "os"
Cohesion: 0.31
Nodes (5): _discover_steam_libraries(), _launch_game(), _list_installed_games(), _open_game_launcher_updates(), _scan_installed_games()

### Community 32 - "invoice_engine.py"
Cohesion: 0.25
Nodes (10): _compute_invoice_totals(), _d2(), _exec_create_invoice_pdf(), _exec_list_invoices(), _find_headless_browser(), _fmt_money(), _html_to_pdf(), _next_doc_number() (+2 more)

### Community 33 - "webbrowser"
Cohesion: 0.50
Nodes (4): _open_url_browser(), _play_youtube_pc(), _search_flights(), test_browser_youtube_and_flights()

### Community 34 - "conftest.py"
Cohesion: 0.25
Nodes (3): isolated_env(), jarvis_state(), make_test_config()

### Community 35 - "main"
Cohesion: 0.22
Nodes (5): main(), setup_logging(), SingleInstanceMutex, _setup_loggers(), test_single_instance_mutex_prevents_duplicate()

### Community 36 - "pc_control.py"
Cohesion: 0.36
Nodes (7): _escape_ps_wildcard(), _focus_window(), _get_clipboard(), _list_windows(), _run_ps(), _send_keys(), _set_clipboard()

### Community 40 - "run_chat_turn"
Cohesion: 0.13
Nodes (7): _analyze_images_with_vision_brain(), _check_deny_before_model(), _is_ollama_brain(), _is_vision_capable_model(), _redact_sensitive_output(), run_chat_turn(), test_deny_before_model_and_redaction()

### Community 42 - "background_agent.py"
Cohesion: 0.38
Nodes (3): _cancel_background_task(), _list_background_tasks(), _start_background_task()

### Community 45 - "reminders_routines.py"
Cohesion: 0.35
Nodes (12): _cancel_reminder(), _check_due_reminders_once(), _ensure_watcher(), _list_reminders(), _load_reminders(), _notify_user(), _parse_due_timestamp(), _run_briefing() (+4 more)

## Knowledge Gaps
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisState` connect `JarvisState` to `conftest.py`, `run_chat_turn`, `hardware_telemetry.py`, `.do_POST`, `Any`, `server.py`, `test_server_security.py`, `test_routes_and_static.py`?**
  _High betweenness centrality (0.071) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `JarvisState` be split into smaller, more focused modules?**
  _Cohesion score 0.125 - nodes in this community are weakly interconnected._
- **Why does `JarvisVoiceDaemon` connect `.run` to `test_voice_daemon.py`, `main`, `jarvis_voice.py`, `Any`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **Should `shutil` be split into smaller, more focused modules?**
  _Cohesion score 0.10121951219512196 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `server.py`, `get_openai_tools_schema`, `hardware_telemetry.py`, `.do_POST`, `Any`, `server.py`, `home_assistant.py`, `test_server_security.py`, `test_routes_and_static.py`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._
- **Should `server.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09523809523809523 - nodes in this community are weakly interconnected._