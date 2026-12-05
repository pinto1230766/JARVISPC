# Graph Report - JARVISPC  (2026-12-05)

## Corpus Check
- 48 files · ~89,856 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 979 nodes · 2525 edges · 39 communities (29 shown, 10 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 162 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `f820470f`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- JarvisState
- json
- reminders_routines.py
- graphify_tool.py
- server.py
- skill_builder.py
- jarvis_voice.py
- documents_rag.py
- invoice_engine.py
- hardware_telemetry.py
- time
- .do_POST
- run_chat_turn
- _is_ollama_brain
- server.py
- home_assistant.py
- FloatingPillOverlay
- PiperTTSWorker
- web_search.py
- Any
- test_server_security.py
- JarvisHandler
- _http_get_json
- .run
- test_voice_daemon.py
- xray_teardown.py
- test_routes_and_static.py
- conftest.py
- background_agent.py
- test_ultron_features.py
- test_get_news_rss_parser
- _configure_win32_api
- _MinimalCDPClient
- re
- typing

## God Nodes (most connected - your core abstractions)
1. `JarvisState` - 60 edges
2. `run_chat_turn()` - 48 edges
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
- `test_clean_text_for_tts_strips_think_and_footer()` --calls--> `_clean_text_for_tts()`  [EXTRACTED]
  tests/test_routes_and_static.py → server.py
- `test_ollama_payload_sets_reasoning_effort_none()` --calls--> `_build_ollama_payload()`  [EXTRACTED]
  tests/test_new_packs.py → server.py
- `_handle_slash_command()` --indirect_call--> `format_maison_status()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `run_chat_turn()` --indirect_call--> `get_ha_compact_catalog()`  [INFERRED]
  server.py → plugins/home_assistant.py

## Import Cycles
- None detected.

## Communities (39 total, 10 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.12
Nodes (8): _check_tool_execution_allowed(), _format_help_markdown(), _format_status_markdown(), _format_voice_status_markdown(), _handle_slash_command(), JarvisState, _resolve_brain_for_request(), _resolve_model_provider_cfg()

### Community 1 - "json"
Cohesion: 0.05
Nodes (41): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _auth_headers(), main(), _post_bytes(), _post_json() (+33 more)

### Community 2 - "reminders_routines.py"
Cohesion: 0.35
Nodes (12): _cancel_reminder(), _check_due_reminders_once(), _ensure_watcher(), _list_reminders(), _load_reminders(), _notify_user(), _parse_due_timestamp(), _run_briefing() (+4 more)

### Community 3 - "graphify_tool.py"
Cohesion: 0.42
Nodes (7): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify(), _validate_cli_arg()

### Community 4 - "server.py"
Cohesion: 0.10
Nodes (13): _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai() (+5 more)

### Community 5 - "skill_builder.py"
Cohesion: 0.11
Nodes (12): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression(), _analyze_plugin_ast(), _backup_plugin(), _consume_confirmation() (+4 more)

### Community 6 - "jarvis_voice.py"
Cohesion: 0.09
Nodes (15): decode_audio_to_float32(), find_ffmpeg(), is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), load_openwakeword_model(), main(), match_hotword_transcript() (+7 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.07
Nodes (31): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+23 more)

### Community 8 - "invoice_engine.py"
Cohesion: 0.08
Nodes (30): _compute_invoice_totals(), _d2(), _exec_create_invoice_pdf(), _exec_list_invoices(), _find_headless_browser(), _fmt_money(), _html_to_pdf(), _next_doc_number() (+22 more)

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.07
Nodes (28): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+20 more)

### Community 10 - "time"
Cohesion: 0.07
Nodes (36): _consume_confirmation(), _is_allowed_write_path(), _is_sensitive_path(), _issue_confirmation(), _list_dir(), _purge_expired_locked(), _read_file(), _search_files() (+28 more)

### Community 14 - ".do_POST"
Cohesion: 0.09
Nodes (14): _apply_pronunciation_dict(), _clean_text_for_tts(), _extract_pdf_text_fallback(), _is_local_vram_brain(), is_openwebui_task_prompt(), _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form() (+6 more)

### Community 15 - "run_chat_turn"
Cohesion: 0.09
Nodes (16): _analyze_images_with_vision_brain(), build_system_prompt(), _check_deny_before_model(), _execute_ha_script_route(), _get_ha_module(), _get_runtime_secrets(), _is_in_bg_task(), _is_vision_capable_model() (+8 more)

### Community 17 - "server.py"
Cohesion: 0.08
Nodes (18): get_openai_tools_schema(), load_all_plugins(), _find_ffmpeg(), _format_edge_output(), _format_piper_output(), _get_plugin_keywords(), _is_code_intent(), _keyword_matches_text() (+10 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 20 - "PiperTTSWorker"
Cohesion: 0.14
Nodes (4): _concat_wav_chunks(), PiperTTSWorker, _split_tts_sentences(), test_tts_sentence_splitting_and_wav_concat()

### Community 21 - "web_search.py"
Cohesion: 0.10
Nodes (15): _clean_ddg_href(), _detect_ddg_captcha(), _DuckDuckGoHTMLParser, _fetch_pinned(), _fetch_url(), _get_news(), _is_allowed_content_type(), _normalize_news_topic() (+7 more)

### Community 23 - "test_server_security.py"
Cohesion: 0.13
Nodes (9): _http_call(), live_mock_server(), test_background_tasks_limit_recursion_and_cancel(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413(), test_runtime_tool_enforcement_blocks_out_of_schema_and_flags(), dummy_exec() (+1 more)

### Community 25 - "_http_get_json"
Cohesion: 0.20
Nodes (5): _get_weather(), _http_get_json(), _SafeRedirectHandler, test_game_updater_scans_steam_acf(), test_weather_direct_open_meteo_mocked()

### Community 26 - ".run"
Cohesion: 0.17
Nodes (4): JarvisVoiceDaemon, _sig_handler(), _worker(), _worker()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "xray_teardown.py"
Cohesion: 0.16
Nodes (10): _is_forbidden_ip(), _resolve_public_addresses(), _validate_url_ssrf(), _detect_stack(), _exec_list_teardowns(), _exec_xray_teardown_site(), _find_browser(), _is_safe_public_url() (+2 more)

### Community 29 - "test_routes_and_static.py"
Cohesion: 0.14
Nodes (11): detect_dont_hold_back(), detect_route(), _fold_route_phrase(), is_only_dont_hold_back(), _normalize_bare_phrase(), test_clean_text_for_tts_strips_think_and_footer(), test_detect_route_positives_and_negatives(), test_dont_hold_back_detection() (+3 more)

### Community 30 - "conftest.py"
Cohesion: 0.25
Nodes (3): isolated_env(), jarvis_state(), make_test_config()

### Community 31 - "background_agent.py"
Cohesion: 0.38
Nodes (3): _cancel_background_task(), _list_background_tasks(), _start_background_task()

### Community 32 - "test_ultron_features.py"
Cohesion: 0.38
Nodes (6): _clean_phone(), _issue_confirm(), _send_email_draft(), _send_whatsapp_message(), _verify_confirm(), test_messaging_requires_two_step_confirmation()

### Community 35 - "_configure_win32_api"
Cohesion: 0.25
Nodes (3): _configure_win32_api(), GlobalHotkeyThread, parse_hotkey()

### Community 42 - "re"
Cohesion: 0.31
Nodes (5): _discover_steam_libraries(), _launch_game(), _list_installed_games(), _open_game_launcher_updates(), _scan_installed_games()

### Community 45 - "typing"
Cohesion: 0.22
Nodes (4): _open_url_browser(), _play_youtube_pc(), _search_flights(), test_browser_youtube_and_flights()

## Knowledge Gaps
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `.run` to `test_voice_daemon.py`, `jarvis_voice.py`, `Any`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `JarvisState` be split into smaller, more focused modules?**
  _Cohesion score 0.12317073170731707 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `hardware_telemetry.py`, `.do_POST`, `run_chat_turn`, `_is_ollama_brain`, `server.py`, `test_server_security.py`, `test_routes_and_static.py`, `conftest.py`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.05328005328005328 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `server.py`, `invoice_engine.py`, `hardware_telemetry.py`, `.do_POST`, `_is_ollama_brain`, `server.py`, `home_assistant.py`, `test_server_security.py`, `test_routes_and_static.py`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Should `server.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09523809523809523 - nodes in this community are weakly interconnected._