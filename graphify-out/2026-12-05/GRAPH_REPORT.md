# Graph Report - JARVISPC  (2026-12-05)

## Corpus Check
- 47 files · ~88,904 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 968 nodes · 2492 edges · 49 communities (39 shown, 10 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 159 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `46143c94`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- JarvisState
- json
- reminders_routines.py
- shutil
- server.py
- calculatrice.py
- jarvis_voice.py
- documents_rag.py
- invoice_engine.py
- hardware_telemetry.py
- time
- .do_POST
- Any
- run_chat_turn
- server.py
- home_assistant.py
- FloatingPillOverlay
- PiperTTSWorker
- web_search.py
- Any
- test_server_security.py
- JarvisHandler
- test_pc_rag_web.py
- .run
- test_voice_daemon.py
- xray_teardown.py
- test_routes_and_static.py
- pc_system.py
- re
- test_ultron_features.py
- pc_media_power.py
- subprocess
- _configure_win32_api
- _DuckDuckGoHTMLParser
- _MinimalCDPClient
- _validate_url_ssrf
- typing
- pc_vision.py
- re
- graphify_tool.py
- urllib_request
- webbrowser
- background_agent.py
- _ThinkStreamFilter
- test_get_news_rss_parser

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
- `test_match_hotword_transcript()` --calls--> `match_hotword_transcript()`  [EXTRACTED]
  tests/test_voice_daemon.py → jarvis_voice.py

## Import Cycles
- None detected.

## Communities (49 total, 10 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.11
Nodes (9): _analyze_images_with_vision_brain(), _check_tool_execution_allowed(), _format_help_markdown(), _format_status_markdown(), _format_voice_status_markdown(), _handle_slash_command(), JarvisState, _resolve_brain_for_request() (+1 more)

### Community 1 - "json"
Cohesion: 0.08
Nodes (29): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _auth_headers(), main(), _post_bytes(), _post_json() (+21 more)

### Community 2 - "reminders_routines.py"
Cohesion: 0.35
Nodes (12): _cancel_reminder(), _check_due_reminders_once(), _ensure_watcher(), _list_reminders(), _load_reminders(), _notify_user(), _parse_due_timestamp(), _run_briefing() (+4 more)

### Community 3 - "shutil"
Cohesion: 0.31
Nodes (11): _backup_file(), _dev_create_file(), _dev_edit_code(), _dev_list_code(), _dev_read_code(), _dev_rollback(), _dev_search_code(), _dev_verify_and_reload() (+3 more)

### Community 4 - "server.py"
Cohesion: 0.12
Nodes (12): _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai() (+4 more)

### Community 5 - "calculatrice.py"
Cohesion: 0.23
Nodes (5): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression()

### Community 6 - "jarvis_voice.py"
Cohesion: 0.09
Nodes (15): decode_audio_to_float32(), find_ffmpeg(), is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), load_openwakeword_model(), main(), match_hotword_transcript() (+7 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.11
Nodes (23): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+15 more)

### Community 8 - "invoice_engine.py"
Cohesion: 0.10
Nodes (15): _compute_invoice_totals(), _d2(), _exec_create_invoice_pdf(), _exec_list_invoices(), _find_headless_browser(), _fmt_money(), _html_to_pdf(), _next_doc_number() (+7 more)

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.07
Nodes (28): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+20 more)

### Community 10 - "time"
Cohesion: 0.24
Nodes (10): _consume_confirmation(), _is_allowed_write_path(), _is_sensitive_path(), _issue_confirmation(), _list_dir(), _purge_expired_locked(), _read_file(), _search_files() (+2 more)

### Community 14 - ".do_POST"
Cohesion: 0.10
Nodes (13): _apply_pronunciation_dict(), _clean_text_for_tts(), _extract_pdf_text_fallback(), _is_local_vram_brain(), _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form(), _run_comparison_markdown() (+5 more)

### Community 15 - "Any"
Cohesion: 0.15
Nodes (9): _execute_ha_script_route(), _get_ha_module(), _get_runtime_secrets(), _worker(), redact_secrets(), _sanitize_for_log(), _set_bg_task_context(), _write_audit_event() (+1 more)

### Community 16 - "run_chat_turn"
Cohesion: 0.15
Nodes (6): _check_deny_before_model(), _is_ollama_brain(), _is_vision_capable_model(), _redact_sensitive_output(), run_chat_turn(), test_deny_before_model_and_redaction()

### Community 17 - "server.py"
Cohesion: 0.07
Nodes (22): get_openai_tools_schema(), load_all_plugins(), discover_skills(), load_skill_content(), build_system_prompt(), _find_ffmpeg(), _format_edge_output(), _format_piper_output() (+14 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 20 - "PiperTTSWorker"
Cohesion: 0.14
Nodes (4): _concat_wav_chunks(), PiperTTSWorker, _split_tts_sentences(), test_tts_sentence_splitting_and_wav_concat()

### Community 21 - "web_search.py"
Cohesion: 0.17
Nodes (10): _fetch_pinned(), _fetch_url(), _get_news(), _is_allowed_content_type(), _normalize_news_topic(), _parse_rss_items(), _PinnedAddressBackend, _safe_get() (+2 more)

### Community 23 - "test_server_security.py"
Cohesion: 0.13
Nodes (8): _http_call(), live_mock_server(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413(), test_runtime_tool_enforcement_blocks_out_of_schema_and_flags(), dummy_exec(), test_trace_redaction_and_rotation_max_lines()

### Community 25 - "test_pc_rag_web.py"
Cohesion: 0.21
Nodes (3): test_documents_rag_persistent_index_and_full_pdf_no_12k_truncation(), test_pc_files_restricts_write_paths_to_project(), test_pc_media_power_coreaudio_and_sleep_confirm()

### Community 26 - ".run"
Cohesion: 0.17
Nodes (4): JarvisVoiceDaemon, _sig_handler(), _worker(), _worker()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "xray_teardown.py"
Cohesion: 0.26
Nodes (6): _detect_stack(), _exec_list_teardowns(), _exec_xray_teardown_site(), _find_browser(), _pick_free_port(), test_xray_anti_ssrf_and_stack_detection()

### Community 29 - "test_routes_and_static.py"
Cohesion: 0.14
Nodes (11): detect_dont_hold_back(), detect_route(), _fold_route_phrase(), is_only_dont_hold_back(), is_openwebui_task_prompt(), _normalize_bare_phrase(), test_detect_route_positives_and_negatives(), test_dont_hold_back_detection() (+3 more)

### Community 30 - "pc_system.py"
Cohesion: 0.28
Nodes (10): _consume_confirmation(), _get_cpu_ram_info(), _issue_confirmation(), _open_app_or_path(), _pc_info(), _purge_expired_locked(), _requires_open_confirmation(), _resolve_safe_alias() (+2 more)

### Community 31 - "re"
Cohesion: 0.20
Nodes (7): _backup_skill(), _list_skills(), _parse_frontmatter(), _read_skill(), _sanitize_yaml_scalar(), _save_skill(), test_plugin_security_flags_graphify_skill_builder_skills_md()

### Community 32 - "test_ultron_features.py"
Cohesion: 0.21
Nodes (8): _clean_phone(), _issue_confirm(), _send_email_draft(), _send_whatsapp_message(), _verify_confirm(), test_game_updater_scans_steam_acf(), test_messaging_requires_two_step_confirmation(), test_weather_direct_open_meteo_mocked()

### Community 33 - "pc_media_power.py"
Cohesion: 0.30
Nodes (13): _adjust_volume(), _consume_confirmation(), _coreaudio_op(), _coreaudio_ps_op(), _coreaudio_pycaw_op(), _get_volume(), _issue_confirmation(), _lock_pc() (+5 more)

### Community 34 - "subprocess"
Cohesion: 0.20
Nodes (6): _capture_and_see_webcam(), _capture_via_cv2(), _capture_via_ffmpeg(), capture_webcam_to_jpeg(), _find_ffmpeg(), _list_dshow_video_devices()

### Community 35 - "_configure_win32_api"
Cohesion: 0.25
Nodes (3): _configure_win32_api(), GlobalHotkeyThread, parse_hotkey()

### Community 36 - "_DuckDuckGoHTMLParser"
Cohesion: 0.18
Nodes (4): _clean_ddg_href(), _detect_ddg_captcha(), _DuckDuckGoHTMLParser, test_web_search_ssrf_blocked_and_ddg_parser()

### Community 39 - "_validate_url_ssrf"
Cohesion: 0.29
Nodes (4): _is_forbidden_ip(), _resolve_public_addresses(), _validate_url_ssrf(), _is_safe_public_url()

### Community 40 - "typing"
Cohesion: 0.21
Nodes (7): _analyze_plugin_ast(), _backup_plugin(), _consume_confirmation(), _create_plugin(), _issue_confirmation(), _purge_expired_locked(), _reload_plugins()

### Community 41 - "pc_vision.py"
Cohesion: 0.30
Nodes (6): analyze_image_with_local_model(), _capture_and_see_screen(), capture_screen_to_jpeg(), _guess_mime_type(), _ollama_chat_url(), _strip_think_tags()

### Community 42 - "re"
Cohesion: 0.30
Nodes (5): _discover_steam_libraries(), _launch_game(), _list_installed_games(), _open_game_launcher_updates(), _scan_installed_games()

### Community 43 - "graphify_tool.py"
Cohesion: 0.42
Nodes (7): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify(), _validate_cli_arg()

### Community 44 - "urllib_request"
Cohesion: 0.24
Nodes (3): _get_weather(), _http_get_json(), _SafeRedirectHandler

### Community 45 - "webbrowser"
Cohesion: 0.44
Nodes (5): _open_url_browser(), _play_youtube_pc(), _search_flights(), _web_search(), test_browser_youtube_and_flights()

### Community 46 - "background_agent.py"
Cohesion: 0.38
Nodes (3): _cancel_background_task(), _list_background_tasks(), _start_background_task()

## Knowledge Gaps
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `.run` to `test_voice_daemon.py`, `jarvis_voice.py`, `Any`?**
  _High betweenness centrality (0.077) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `JarvisState` be split into smaller, more focused modules?**
  _Cohesion score 0.1126984126984127 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `invoice_engine.py`, `hardware_telemetry.py`, `.do_POST`, `Any`, `run_chat_turn`, `server.py`, `test_server_security.py`, `test_routes_and_static.py`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.0824829931972789 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `server.py`, `hardware_telemetry.py`, `.do_POST`, `Any`, `server.py`, `home_assistant.py`, `test_server_security.py`, `test_routes_and_static.py`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._
- **Should `server.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1225296442687747 - nodes in this community are weakly interconnected._