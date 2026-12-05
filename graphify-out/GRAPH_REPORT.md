# Graph Report - JARVISPC  (2026-12-05)

## Corpus Check
- 48 files · ~89,699 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 978 nodes · 2521 edges · 41 communities (31 shown, 10 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 161 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `9af0d712`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- JarvisState
- json
- typing
- main
- server.py
- calculatrice.py
- jarvis_voice.py
- documents_rag.py
- invoice_engine.py
- hardware_telemetry.py
- time
- _clean_text_for_tts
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
- build.py
- .run
- test_voice_daemon.py
- xray_teardown.py
- test_routes_and_static.py
- .set_state
- re
- test_ultron_features.py
- _PinnedAddressBackend
- _configure_win32_api
- _DuckDuckGoHTMLParser
- _MinimalCDPClient
- _is_forbidden_ip
- re
- webbrowser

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
- `test_match_hotword_transcript()` --calls--> `match_hotword_transcript()`  [EXTRACTED]
  tests/test_voice_daemon.py → jarvis_voice.py
- `test_ollama_payload_sets_reasoning_effort_none()` --calls--> `_build_ollama_payload()`  [EXTRACTED]
  tests/test_new_packs.py → server.py

## Import Cycles
- None detected.

## Communities (41 total, 10 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.16
Nodes (6): _format_status_markdown(), _format_voice_status_markdown(), _handle_slash_command(), JarvisState, main(), _run_comparison_markdown()

### Community 1 - "json"
Cohesion: 0.06
Nodes (34): _auth_headers(), main(), _post_bytes(), _post_json(), _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path() (+26 more)

### Community 2 - "typing"
Cohesion: 0.07
Nodes (23): _cancel_background_task(), _list_background_tasks(), _start_background_task(), _cancel_reminder(), _check_due_reminders_once(), _ensure_watcher(), _list_reminders(), _load_reminders() (+15 more)

### Community 3 - "main"
Cohesion: 0.24
Nodes (5): main(), setup_logging(), SingleInstanceMutex, _setup_loggers(), test_single_instance_mutex_prevents_duplicate()

### Community 4 - "server.py"
Cohesion: 0.09
Nodes (14): _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai() (+6 more)

### Community 5 - "calculatrice.py"
Cohesion: 0.23
Nodes (5): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression()

### Community 6 - "jarvis_voice.py"
Cohesion: 0.13
Nodes (9): decode_audio_to_float32(), find_ffmpeg(), is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), load_openwakeword_model(), match_hotword_transcript(), normalize_phrase() (+1 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.11
Nodes (23): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+15 more)

### Community 8 - "invoice_engine.py"
Cohesion: 0.09
Nodes (28): _build_sd_command(), _exec_generate_local_image(), _exec_qwen_image_status(), _find_model_files(), _find_sd_cli(), _compute_invoice_totals(), _d2(), _exec_create_invoice_pdf() (+20 more)

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.07
Nodes (28): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+20 more)

### Community 10 - "time"
Cohesion: 0.05
Nodes (44): _consume_confirmation(), _is_allowed_write_path(), _is_sensitive_path(), _issue_confirmation(), _list_dir(), _purge_expired_locked(), _read_file(), _search_files() (+36 more)

### Community 14 - "_clean_text_for_tts"
Cohesion: 0.22
Nodes (6): _apply_pronunciation_dict(), _clean_text_for_tts(), _strip_actions_footer(), _strip_think_tags(), test_clean_text_for_tts_strips_think_and_footer(), test_pronunciation_dict_in_clean_text_for_tts()

### Community 15 - "Any"
Cohesion: 0.12
Nodes (11): _execute_ha_script_route(), _get_ha_module(), _get_runtime_secrets(), _worker(), redact_secrets(), _resolve_brain_for_request(), _resolve_model_provider_cfg(), _sanitize_for_log() (+3 more)

### Community 16 - "run_chat_turn"
Cohesion: 0.09
Nodes (11): _analyze_images_with_vision_brain(), _check_deny_before_model(), _check_tool_execution_allowed(), _is_local_vram_brain(), _is_ollama_brain(), _is_vision_capable_model(), _redact_sensitive_output(), run_chat_turn() (+3 more)

### Community 17 - "server.py"
Cohesion: 0.07
Nodes (18): get_openai_tools_schema(), load_all_plugins(), _find_ffmpeg(), _format_edge_output(), _format_piper_output(), _get_plugin_keywords(), _is_code_intent(), _is_in_bg_task() (+10 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 20 - "PiperTTSWorker"
Cohesion: 0.14
Nodes (4): _concat_wav_chunks(), PiperTTSWorker, _split_tts_sentences(), test_tts_sentence_splitting_and_wav_concat()

### Community 21 - "web_search.py"
Cohesion: 0.15
Nodes (12): _fetch_pinned(), _fetch_url(), _get_news(), _is_allowed_content_type(), _normalize_news_topic(), _parse_rss_items(), _resolve_public_addresses(), _safe_get() (+4 more)

### Community 23 - "test_server_security.py"
Cohesion: 0.13
Nodes (16): _auth_headers(), check(), extract_completion_text(), http_get(), http_post_bytes(), http_post_json(), http_post_multipart_empty(), main() (+8 more)

### Community 24 - "JarvisHandler"
Cohesion: 0.13
Nodes (7): _extract_pdf_text_fallback(), JarvisHandler, _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form(), PayloadTooLargeError, transcribe_audio_bytes()

### Community 25 - "build.py"
Cohesion: 0.31
Nodes (4): build_graph(), compute_links(), extract_excerpt(), load_notes_dir()

### Community 26 - ".run"
Cohesion: 0.18
Nodes (3): _sig_handler(), _worker(), _worker()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.25
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "xray_teardown.py"
Cohesion: 0.25
Nodes (7): _detect_stack(), _exec_list_teardowns(), _exec_xray_teardown_site(), _find_browser(), _is_safe_public_url(), _pick_free_port(), test_xray_anti_ssrf_and_stack_detection()

### Community 29 - "test_routes_and_static.py"
Cohesion: 0.14
Nodes (11): detect_dont_hold_back(), detect_route(), _fold_route_phrase(), is_only_dont_hold_back(), is_openwebui_task_prompt(), _normalize_bare_phrase(), test_detect_route_positives_and_negatives(), test_dont_hold_back_detection() (+3 more)

### Community 31 - "re"
Cohesion: 0.16
Nodes (11): _backup_skill(), discover_skills(), _list_skills(), load_skill_content(), _parse_frontmatter(), _read_skill(), _sanitize_yaml_scalar(), _save_skill() (+3 more)

### Community 32 - "test_ultron_features.py"
Cohesion: 0.42
Nodes (6): _clean_phone(), _issue_confirm(), _send_email_draft(), _send_whatsapp_message(), _verify_confirm(), test_messaging_requires_two_step_confirmation()

### Community 35 - "_configure_win32_api"
Cohesion: 0.25
Nodes (3): _configure_win32_api(), GlobalHotkeyThread, parse_hotkey()

### Community 36 - "_DuckDuckGoHTMLParser"
Cohesion: 0.18
Nodes (4): _clean_ddg_href(), _detect_ddg_captcha(), _DuckDuckGoHTMLParser, test_web_search_ssrf_blocked_and_ddg_parser()

### Community 42 - "re"
Cohesion: 0.31
Nodes (5): _discover_steam_libraries(), _launch_game(), _list_installed_games(), _open_game_launcher_updates(), _scan_installed_games()

### Community 45 - "webbrowser"
Cohesion: 0.36
Nodes (5): _open_url_browser(), _play_youtube_pc(), _search_flights(), _web_search(), test_browser_youtube_and_flights()

## Knowledge Gaps
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `Any` to `main`, `jarvis_voice.py`, `.run`, `test_voice_daemon.py`, `.set_state`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.0601404741000878 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `typing`, `hardware_telemetry.py`, `Any`, `run_chat_turn`, `server.py`, `test_server_security.py`, `JarvisHandler`, `build.py`, `test_routes_and_static.py`, `re`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.0707070707070707 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `server.py`, `hardware_telemetry.py`, `Any`, `server.py`, `home_assistant.py`, `test_server_security.py`, `JarvisHandler`, `build.py`, `test_routes_and_static.py`, `re`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._
- **Should `server.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09113300492610837 - nodes in this community are weakly interconnected._