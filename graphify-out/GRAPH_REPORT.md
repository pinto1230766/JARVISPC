# Graph Report - JARVISPC  (2026-12-07)

## Corpus Check
- 51 files · ~91,776 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 1071 nodes · 2699 edges · 47 communities (33 shown, 14 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 169 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `92b46b5d`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- JarvisState
- json
- hardware_telemetry.py
- shutil
- server.py
- skill_builder.py
- jarvis_voice.py
- documents_rag.py
- typing
- hardware_telemetry.py
- web_search.py
- .do_POST
- _sanitize_for_log
- time
- server.py
- home_assistant.py
- FloatingPillOverlay
- PiperTTSWorker
- test_pc_rag_web.py
- ._conversation_loop
- test_server_security.py
- JarvisHandler
- patch
- .run
- test_voice_daemon.py
- test_new_packs.py
- test_routes_and_static.py
- xray_teardown.py
- pc_system.py
- pc_media_power.py
- _mock_run_ps
- conftest.py
- main
- pc_control.py
- TestToolsMetadata
- _MinimalCDPClient
- run_chat_turn
- _fetch_pinned
- _configure_win32_api
- test_pc_control.py
- _DuckDuckGoHTMLParser
- _is_forbidden_ip
- _is_ollama_brain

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
- `_handle_slash_command()` --indirect_call--> `format_maison_status()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `_execute_ha_script_route()` --indirect_call--> `ha_control()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `run_chat_turn()` --indirect_call--> `get_ha_compact_catalog()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `test_ollama_payload_sets_reasoning_effort_none()` --calls--> `_build_ollama_payload()`  [EXTRACTED]
  tests/test_new_packs.py → server.py
- `jarvis_state()` --references--> `JarvisState`  [EXTRACTED]
  tests/conftest.py → server.py

## Import Cycles
- None detected.

## Communities (47 total, 14 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.14
Nodes (6): _format_status_markdown(), _handle_slash_command(), JarvisState, main(), _resolve_brain_for_request(), _resolve_model_provider_cfg()

### Community 1 - "json"
Cohesion: 0.06
Nodes (34): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _auth_headers(), main(), _post_bytes(), _post_json() (+26 more)

### Community 2 - "hardware_telemetry.py"
Cohesion: 0.14
Nodes (15): clear_telemetry_cache(), collect_telemetry(), _decode_reg_string(), get_gpu_stats(), _get_nvidia_gpu_stats(), _get_ollama_ps_url(), _get_ollama_vram_gb(), get_ram_stats() (+7 more)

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
Cohesion: 0.13
Nodes (10): decode_audio_to_float32(), find_ffmpeg(), is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), load_openwakeword_model(), match_hotword_transcript(), normalize_phrase() (+2 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.11
Nodes (23): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+15 more)

### Community 8 - "typing"
Cohesion: 0.06
Nodes (34): _cancel_background_task(), _list_background_tasks(), _start_background_task(), _open_url_browser(), _play_youtube_pc(), _search_flights(), _discover_steam_libraries(), _launch_game() (+26 more)

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.14
Nodes (13): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+5 more)

### Community 10 - "web_search.py"
Cohesion: 0.20
Nodes (10): _detect_ddg_captcha(), _fetch_url(), _get_news(), _is_allowed_content_type(), _parse_rss_items(), _safe_get(), _SafeRedirectHandler, _strip_html() (+2 more)

### Community 14 - ".do_POST"
Cohesion: 0.09
Nodes (14): _apply_pronunciation_dict(), _clean_text_for_tts(), _extract_pdf_text_fallback(), _format_voice_status_markdown(), _is_local_vram_brain(), _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form() (+6 more)

### Community 15 - "_sanitize_for_log"
Cohesion: 0.18
Nodes (8): _get_runtime_secrets(), _is_in_bg_task(), _worker(), redact_secrets(), _sanitize_for_log(), _set_bg_task_context(), _write_audit_event(), test_background_tasks_limit_recursion_and_cancel()

### Community 16 - "time"
Cohesion: 0.24
Nodes (10): _consume_confirmation(), _is_allowed_write_path(), _is_sensitive_path(), _issue_confirmation(), _list_dir(), _purge_expired_locked(), _read_file(), _search_files() (+2 more)

### Community 17 - "server.py"
Cohesion: 0.06
Nodes (23): get_openai_tools_schema(), load_all_plugins(), discover_skills(), load_skill_content(), _analyze_images_with_vision_brain(), build_system_prompt(), _find_ffmpeg(), _format_edge_output() (+15 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 20 - "PiperTTSWorker"
Cohesion: 0.14
Nodes (4): _concat_wav_chunks(), PiperTTSWorker, _split_tts_sentences(), test_tts_sentence_splitting_and_wav_concat()

### Community 21 - "test_pc_rag_web.py"
Cohesion: 0.13
Nodes (6): _normalize_news_topic(), test_documents_rag_persistent_index_and_full_pdf_no_12k_truncation(), test_get_news_rss_parser(), test_pc_files_restricts_write_paths_to_project(), test_pc_media_power_coreaudio_and_sleep_confirm(), test_web_search_ssrf_blocked_and_ddg_parser()

### Community 22 - "._conversation_loop"
Cohesion: 0.19
Nodes (3): _worker(), _worker(), make_tray_icon_image()

### Community 23 - "test_server_security.py"
Cohesion: 0.17
Nodes (6): _http_call(), live_mock_server(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413(), test_trace_redaction_and_rotation_max_lines()

### Community 26 - ".run"
Cohesion: 0.12
Nodes (3): build_chime_samples(), JarvisVoiceDaemon, _sig_handler()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "test_new_packs.py"
Cohesion: 0.07
Nodes (34): _build_sd_command(), _exec_generate_local_image(), _exec_qwen_image_status(), _find_model_files(), _find_sd_cli(), _compute_invoice_totals(), _d2(), _exec_create_invoice_pdf() (+26 more)

### Community 29 - "test_routes_and_static.py"
Cohesion: 0.14
Nodes (11): detect_dont_hold_back(), detect_route(), _fold_route_phrase(), is_only_dont_hold_back(), is_openwebui_task_prompt(), _normalize_bare_phrase(), test_detect_route_positives_and_negatives(), test_dont_hold_back_detection() (+3 more)

### Community 30 - "xray_teardown.py"
Cohesion: 0.24
Nodes (7): _detect_stack(), _exec_list_teardowns(), _exec_xray_teardown_site(), _find_browser(), _is_safe_public_url(), _pick_free_port(), test_xray_anti_ssrf_and_stack_detection()

### Community 31 - "pc_system.py"
Cohesion: 0.24
Nodes (10): _consume_confirmation(), _get_cpu_ram_info(), _issue_confirmation(), _open_app_or_path(), _pc_info(), _purge_expired_locked(), _requires_open_confirmation(), _resolve_safe_alias() (+2 more)

### Community 32 - "pc_media_power.py"
Cohesion: 0.30
Nodes (13): _adjust_volume(), _consume_confirmation(), _coreaudio_op(), _coreaudio_ps_op(), _coreaudio_pycaw_op(), _get_volume(), _issue_confirmation(), _lock_pc() (+5 more)

### Community 34 - "conftest.py"
Cohesion: 0.25
Nodes (3): isolated_env(), jarvis_state(), make_test_config()

### Community 35 - "main"
Cohesion: 0.22
Nodes (5): main(), setup_logging(), SingleInstanceMutex, _setup_loggers(), test_single_instance_mutex_prevents_duplicate()

### Community 36 - "pc_control.py"
Cohesion: 0.13
Nodes (8): _escape_ps_wildcard(), _focus_window(), _get_clipboard(), _list_windows(), _run_ps(), _send_keys(), _set_clipboard(), TestEscapePsWildcard

### Community 40 - "run_chat_turn"
Cohesion: 0.12
Nodes (10): _check_deny_before_model(), _check_tool_execution_allowed(), _execute_ha_script_route(), _get_ha_module(), _is_vision_capable_model(), _redact_sensitive_output(), run_chat_turn(), test_deny_before_model_and_redaction() (+2 more)

### Community 41 - "_fetch_pinned"
Cohesion: 0.22
Nodes (3): _fetch_pinned(), _PinnedAddressBackend, _SafeRedirect

### Community 42 - "_configure_win32_api"
Cohesion: 0.25
Nodes (3): _configure_win32_api(), GlobalHotkeyThread, parse_hotkey()

## Knowledge Gaps
- **14 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `.run` to `test_voice_daemon.py`, `main`, `jarvis_voice.py`, `._conversation_loop`?**
  _High betweenness centrality (0.091) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `JarvisState` be split into smaller, more focused modules?**
  _Cohesion score 0.1365079365079365 - nodes in this community are weakly interconnected._
- **Why does `FloatingPillOverlay` connect `FloatingPillOverlay` to `.run`, `jarvis_voice.py`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.06151062867480778 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `conftest.py`, `run_chat_turn`, `hardware_telemetry.py`, `.do_POST`, `_sanitize_for_log`, `_is_ollama_brain`, `server.py`, `test_server_security.py`, `test_routes_and_static.py`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **Should `hardware_telemetry.py` be split into smaller, more focused modules?**
  _Cohesion score 0.14153846153846153 - nodes in this community are weakly interconnected._