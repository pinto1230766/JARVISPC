# Graph Report - JARVISPC  (2026-12-05)

## Corpus Check
- 47 files · ~88,725 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 6 file(s) not represented in the graph (top: .bat 4, (none) 2)

## Summary
- 966 nodes · 2485 edges · 40 communities (30 shown, 10 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 159 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c97910e4`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- JarvisState
- json
- typing
- shutil
- server.py
- calculatrice.py
- jarvis_voice.py
- documents_rag.py
- invoice_engine.py
- hardware_telemetry.py
- pc_system.py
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
- select_relevant_tools
- re
- conftest.py
- main
- _fetch_pinned
- _configure_win32_api
- _DuckDuckGoHTMLParser
- _MinimalCDPClient
- _is_forbidden_ip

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
- `test_ollama_payload_sets_reasoning_effort_none()` --calls--> `_build_ollama_payload()`  [EXTRACTED]
  tests/test_new_packs.py → server.py
- `_handle_slash_command()` --indirect_call--> `format_maison_status()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `run_chat_turn()` --indirect_call--> `get_ha_compact_catalog()`  [INFERRED]
  server.py → plugins/home_assistant.py
- `test_plugin_security_flags_graphify_skill_builder_skills_md()` --calls--> `_sanitize_yaml_scalar()`  [EXTRACTED]
  tests/test_pc_rag_web.py → plugins/skills_md.py

## Import Cycles
- None detected.

## Communities (40 total, 10 thin omitted)

### Community 0 - "JarvisState"
Cohesion: 0.16
Nodes (7): _check_tool_execution_allowed(), _format_status_markdown(), _format_voice_status_markdown(), _handle_slash_command(), JarvisState, main(), _run_comparison_markdown()

### Community 1 - "json"
Cohesion: 0.05
Nodes (41): build_graph(), compute_links(), extract_excerpt(), load_notes_dir(), _auth_headers(), main(), _post_bytes(), _post_json() (+33 more)

### Community 2 - "typing"
Cohesion: 0.07
Nodes (28): _cancel_background_task(), _list_background_tasks(), _start_background_task(), _open_url_browser(), _play_youtube_pc(), _search_flights(), _discover_steam_libraries(), _launch_game() (+20 more)

### Community 3 - "shutil"
Cohesion: 0.17
Nodes (18): _find_graphify_exe(), _graphify_build(), _graphify_explain(), _graphify_path(), _graphify_query(), _run_graphify(), _validate_cli_arg(), _backup_file() (+10 more)

### Community 4 - "server.py"
Cohesion: 0.10
Nodes (13): _build_ollama_payload(), _build_openai_payload(), call_brain_once(), call_brain_stream(), _extract_ollama_usage(), _extract_text_and_images(), _format_messages_for_ollama(), _format_messages_for_openai() (+5 more)

### Community 5 - "calculatrice.py"
Cohesion: 0.23
Nodes (5): calculatrice(), _calculatrice_tool(), _eval_ast_node(), evaluate_expression(), _normalize_expression()

### Community 6 - "jarvis_voice.py"
Cohesion: 0.12
Nodes (10): decode_audio_to_float32(), find_ffmpeg(), is_cancel_phrase(), is_closing_phrase(), is_whisper_hallucination(), load_openwakeword_model(), match_hotword_transcript(), normalize_phrase() (+2 more)

### Community 7 - "documents_rag.py"
Cohesion: 0.12
Nodes (20): _chunk_pages(), _cosine_sim(), _extract_document_pages(), _extract_docx_pages(), _extract_pdf_pages(), _extract_text_pages(), _extract_tokens(), _fallback_extract_pdf_text() (+12 more)

### Community 8 - "invoice_engine.py"
Cohesion: 0.16
Nodes (12): _compute_invoice_totals(), _d2(), _exec_create_invoice_pdf(), _exec_list_invoices(), _find_headless_browser(), _fmt_money(), _html_to_pdf(), _next_doc_number() (+4 more)

### Community 9 - "hardware_telemetry.py"
Cohesion: 0.07
Nodes (28): _build_model_cfg(), compute_speed_metrics(), _default_models_from_config(), _format_gpu_line(), main(), _format_tps_suffix(), load_questions(), main() (+20 more)

### Community 10 - "pc_system.py"
Cohesion: 0.06
Nodes (46): _clean_phone(), _issue_confirm(), _send_email_draft(), _send_whatsapp_message(), _verify_confirm(), _consume_confirmation(), _is_allowed_write_path(), _is_sensitive_path() (+38 more)

### Community 14 - ".do_POST"
Cohesion: 0.09
Nodes (14): _apply_pronunciation_dict(), _clean_text_for_tts(), _extract_pdf_text_fallback(), _is_local_vram_brain(), is_openwebui_task_prompt(), _emit_sse_delta(), _ensure_sse_headers(), _parse_multipart_form() (+6 more)

### Community 15 - "Any"
Cohesion: 0.11
Nodes (11): _execute_ha_script_route(), _get_ha_module(), _get_runtime_secrets(), _is_in_bg_task(), _keyword_matches_text(), redact_secrets(), _resolve_brain_for_request(), _resolve_model_provider_cfg() (+3 more)

### Community 16 - "run_chat_turn"
Cohesion: 0.11
Nodes (9): _analyze_images_with_vision_brain(), _check_deny_before_model(), _is_ollama_brain(), _is_vision_capable_model(), _worker(), _redact_sensitive_output(), run_chat_turn(), _set_bg_task_context() (+1 more)

### Community 17 - "server.py"
Cohesion: 0.10
Nodes (14): discover_skills(), load_skill_content(), build_system_prompt(), _find_ffmpeg(), _format_edge_output(), _format_help_markdown(), _format_piper_output(), _is_code_intent() (+6 more)

### Community 18 - "home_assistant.py"
Cohesion: 0.05
Nodes (71): _apply_light_options(), _blocked_critical_response(), _build_control_action_key(), _build_printer_lines(), _build_query_concepts(), _cached_attrs_for_entity(), _canonical_action_key(), _catalog_sort_key() (+63 more)

### Community 20 - "PiperTTSWorker"
Cohesion: 0.14
Nodes (4): _concat_wav_chunks(), PiperTTSWorker, _split_tts_sentences(), test_tts_sentence_splitting_and_wav_concat()

### Community 21 - "web_search.py"
Cohesion: 0.19
Nodes (11): _detect_ddg_captcha(), _fetch_url(), _get_news(), _is_allowed_content_type(), _normalize_news_topic(), _parse_rss_items(), _safe_get(), _SafeRedirectHandler (+3 more)

### Community 23 - "test_server_security.py"
Cohesion: 0.13
Nodes (9): _http_call(), live_mock_server(), test_background_tasks_limit_recursion_and_cancel(), test_gaming_mode_blocks_vram_reload_in_run_chat_turn(), test_http_audio_transcriptions_and_sse_streaming(), test_http_csrf_bearer_auth_and_content_length_413(), test_runtime_tool_enforcement_blocks_out_of_schema_and_flags(), dummy_exec() (+1 more)

### Community 25 - "test_pc_rag_web.py"
Cohesion: 0.13
Nodes (6): test_documents_rag_persistent_index_and_full_pdf_no_12k_truncation(), test_get_news_rss_parser(), test_pc_files_restricts_write_paths_to_project(), test_pc_media_power_coreaudio_and_sleep_confirm(), test_plugin_security_flags_graphify_skill_builder_skills_md(), test_web_search_ssrf_blocked_and_ddg_parser()

### Community 26 - ".run"
Cohesion: 0.13
Nodes (4): JarvisVoiceDaemon, _sig_handler(), _worker(), _worker()

### Community 27 - "test_voice_daemon.py"
Cohesion: 0.19
Nodes (4): load_voice_config(), test_load_voice_config_defaults_and_overrides(), test_transcribe_redacts_text_when_log_transcripts_false(), test_vad_timeout_records_rms_and_noise_floor_stats()

### Community 28 - "xray_teardown.py"
Cohesion: 0.24
Nodes (7): _detect_stack(), _exec_list_teardowns(), _exec_xray_teardown_site(), _find_browser(), _is_safe_public_url(), _pick_free_port(), test_xray_anti_ssrf_and_stack_detection()

### Community 29 - "test_routes_and_static.py"
Cohesion: 0.18
Nodes (9): detect_dont_hold_back(), detect_route(), _fold_route_phrase(), is_only_dont_hold_back(), _normalize_bare_phrase(), test_detect_route_positives_and_negatives(), test_dont_hold_back_detection(), test_ha_script_route_execution_in_run_chat_turn() (+1 more)

### Community 30 - "select_relevant_tools"
Cohesion: 0.17
Nodes (6): get_openai_tools_schema(), load_all_plugins(), _get_plugin_keywords(), select_relevant_tools(), test_select_relevant_tools_ha_media_stream_and_scripts(), test_select_relevant_tools_custom_routing_keywords()

### Community 31 - "re"
Cohesion: 0.24
Nodes (6): _backup_skill(), _list_skills(), _parse_frontmatter(), _read_skill(), _sanitize_yaml_scalar(), _save_skill()

### Community 32 - "conftest.py"
Cohesion: 0.25
Nodes (3): isolated_env(), jarvis_state(), make_test_config()

### Community 33 - "main"
Cohesion: 0.24
Nodes (4): main(), setup_logging(), SingleInstanceMutex, test_single_instance_mutex_prevents_duplicate()

### Community 34 - "_fetch_pinned"
Cohesion: 0.22
Nodes (3): _fetch_pinned(), _PinnedAddressBackend, _SafeRedirect

### Community 35 - "_configure_win32_api"
Cohesion: 0.25
Nodes (3): _configure_win32_api(), GlobalHotkeyThread, parse_hotkey()

## Knowledge Gaps
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `JarvisVoiceDaemon` connect `.run` to `main`, `test_voice_daemon.py`, `jarvis_voice.py`, `Any`?**
  _High betweenness centrality (0.077) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `run_chat_turn()` (e.g. with `get_ha_compact_catalog()` and `.append_history()`) actually correct?**
  _`run_chat_turn()` has 12 INFERRED edges - model-reasoned connections that need verification._
- **Should `json` be split into smaller, more focused modules?**
  _Cohesion score 0.05328005328005328 - nodes in this community are weakly interconnected._
- **Why does `JarvisState` connect `JarvisState` to `conftest.py`, `hardware_telemetry.py`, `.do_POST`, `Any`, `run_chat_turn`, `server.py`, `test_server_security.py`, `test_routes_and_static.py`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.07188778492109878 - nodes in this community are weakly interconnected._
- **Why does `run_chat_turn()` connect `run_chat_turn` to `JarvisState`, `server.py`, `hardware_telemetry.py`, `.do_POST`, `Any`, `server.py`, `home_assistant.py`, `test_server_security.py`, `test_routes_and_static.py`, `select_relevant_tools`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._
- **Should `server.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09523809523809523 - nodes in this community are weakly interconnected._