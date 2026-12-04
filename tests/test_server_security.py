"""Tests unitaires et HTTP isolés pour la sécurité et la stabilité de server.py."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

import plugins
import server as jarvis


def _http_call(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw) if raw.strip() else {}
        except Exception:
            return exc.code, {"raw": raw}


@pytest.fixture()
def live_mock_server(jarvis_state: jarvis.JarvisState, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(jarvis, "STATE", jarvis_state)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), jarvis.JarvisHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{port}", jarvis_state
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_runtime_tool_enforcement_blocks_out_of_schema_and_flags(
    jarvis_state: jarvis.JarvisState, monkeypatch: pytest.MonkeyPatch
) -> None:
    executed: list[str] = []

    def dummy_exec(name: str):
        def _fn(args: dict[str, Any]) -> dict[str, Any]:
            executed.append(name)
            return {"ok": True}
        return _fn

    jarvis_state.tools_registry = {
        "run_powershell": {
            "name": "run_powershell",
            "plugin": "pc_system",
            "description": "PS",
            "parameters": {"type": "object", "properties": {}},
            "requires_shell": True,
            "requires_write": False,
            "requires_web": False,
            "execute": dummy_exec("run_powershell"),
        },
        "write_file": {
            "name": "write_file",
            "plugin": "pc_files",
            "description": "WF",
            "parameters": {"type": "object", "properties": {}},
            "requires_shell": False,
            "requires_write": True,
            "requires_web": False,
            "execute": dummy_exec("write_file"),
        },
        "web_search": {
            "name": "web_search",
            "plugin": "web_search",
            "description": "WS",
            "parameters": {"type": "object", "properties": {}},
            "requires_shell": False,
            "requires_write": False,
            "requires_web": True,
            "execute": dummy_exec("web_search"),
        },
    }

    # 1. Outil hors schéma (le LLM tente run_powershell sur un simple "Bonjour") -> BLOQUÉ
    step = {"n": 0}

    def fake_brain_out_of_schema(brain_cfg, messages, system_prompt, tools_schema=None, client_params=None):
        step["n"] += 1
        if step["n"] == 1:
            return {
                "content": "",
                "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "run_powershell", "arguments": "{}"}}],
                "model": "qwen3.8:latest",
            }
        return {"content": "Bonjour Monsieur.", "tool_calls": [], "model": "qwen3.8:latest"}

    monkeypatch.setattr(jarvis, "call_brain_once", fake_brain_out_of_schema)
    r_oos = jarvis.run_chat_turn(jarvis_state, "Bonjour", use_history=False, log_trace=False)
    assert executed == []
    assert "Bonjour" in r_oos["answer"]

    # 2. allow_shell=False -> même si le prompt contient "powershell", run_powershell est bloqué
    jarvis_state.config["pc_access"]["allow_shell"] = False
    assert plugins.get_openai_tools_schema(jarvis_state.tools_registry, jarvis_state.config["pc_access"]) == [
        {"type": "function", "function": {"name": "write_file", "description": "WF", "parameters": {"type": "object", "properties": {}}}},
        {"type": "function", "function": {"name": "web_search", "description": "WS", "parameters": {"type": "object", "properties": {}}}},
    ]
    ok_sh, _, _ = jarvis._check_tool_execution_allowed(
        jarvis_state, "run_powershell", {"run_powershell"}, True, False, jarvis_state.tools_registry
    )
    assert ok_sh is False

    # 3. allow_file_write=False -> write_file bloqué
    jarvis_state.config["pc_access"]["allow_file_write"] = False
    ok_wr, _, _ = jarvis._check_tool_execution_allowed(
        jarvis_state, "write_file", {"write_file"}, True, False, jarvis_state.tools_registry
    )
    assert ok_wr is False

    # 4. allow_web=False -> web_search bloqué
    jarvis_state.config["pc_access"]["allow_web"] = False
    ok_web, _, _ = jarvis._check_tool_execution_allowed(
        jarvis_state, "web_search", {"web_search"}, True, False, jarvis_state.tools_registry
    )
    assert ok_web is False

    # 5. allow_uncensored_tools=False -> tout outil bloqué sur cerveau uncensored
    jarvis_state.config["pc_access"].update({"allow_shell": True, "allow_file_write": True, "allow_web": True, "allow_uncensored_tools": False})
    ok_unc, _, _ = jarvis._check_tool_execution_allowed(
        jarvis_state, "run_powershell", {"run_powershell"}, True, True, jarvis_state.tools_registry
    )
    assert ok_unc is False

    # 6. pc_access.enabled=False -> get_openai_tools_schema retourne [] et _check_tool_execution_allowed False
    jarvis_state.config["pc_access"]["enabled"] = False
    assert plugins.get_openai_tools_schema(jarvis_state.tools_registry, jarvis_state.config["pc_access"]) == []
    ok_dis, _, _ = jarvis._check_tool_execution_allowed(
        jarvis_state, "run_powershell", {"run_powershell"}, True, False, jarvis_state.tools_registry
    )
    assert ok_dis is False


def test_http_csrf_bearer_auth_and_content_length_413(
    live_mock_server, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_url, state = live_mock_server
    # Force no proxy for localhost test
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")

    # 1. Origin externe -> 403 CSRF
    c_evil, _ = _http_call(
        f"{base_url}/api/tasks",
        method="POST",
        body=b"{}",
        headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
    )
    assert c_evil == 403

    # 2. Origin: null -> 403 CSRF
    c_null, _ = _http_call(
        f"{base_url}/api/tasks",
        method="POST",
        body=b"{}",
        headers={"Content-Type": "application/json", "Origin": "null"},
    )
    assert c_null == 403

    # 3. Host invalide -> 403
    c_host, _ = _http_call(f"{base_url}/api/status", headers={"Host": "evil.example"})
    assert c_host == 403

    # 4. Content-Type non JSON sur POST JSON -> 415
    c_ct, _ = _http_call(
        f"{base_url}/remember",
        method="POST",
        body=b"text=hello",
        headers={"Content-Type": "text/plain"},
    )
    assert c_ct == 415

    # 5. Bearer auth : mauvais token -> 401 ; JARVIS_REQUIRE_AUTH=1 sans header -> 401 ; bon token -> 200
    c_bad_tok, _ = _http_call(f"{base_url}/api/status", headers={"Authorization": "Bearer wrong"})
    assert c_bad_tok == 401

    monkeypatch.setenv("JARVIS_REQUIRE_AUTH", "1")
    c_no_tok, _ = _http_call(f"{base_url}/api/status")
    assert c_no_tok == 401

    c_good_tok, d_ok = _http_call(
        f"{base_url}/api/status",
        headers={"Authorization": "Bearer test-secret-token"},
    )
    assert c_good_tok == 200 and d_ok.get("ok") is True
    monkeypatch.delenv("JARVIS_REQUIRE_AUTH", raising=False)

    # 6. Plafond Content-Length -> 413
    monkeypatch.setattr(jarvis.JarvisHandler, "_max_body_bytes", lambda self: 64)
    c_413, _ = _http_call(
        f"{base_url}/remember",
        method="POST",
        body=json.dumps({"text": "x" * 200}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert c_413 == 413


def test_gaming_mode_blocks_vram_reload_in_run_chat_turn(
    jarvis_state: jarvis.JarvisState, monkeypatch: pytest.MonkeyPatch
) -> None:
    called = {"n": 0}

    def fail_if_called(*args, **kwargs):
        called["n"] += 1
        raise AssertionError("call_brain_once ne doit PAS être appelé en mode gaming!")

    monkeypatch.setattr(jarvis, "call_brain_once", fail_if_called)
    jarvis_state.gaming_mode = True

    res = jarvis.run_chat_turn(jarvis_state, "Raconte-moi une blague", use_history=False, log_trace=False)
    assert called["n"] == 0
    assert res.get("blocked_by_gaming_mode") is True
    assert "Mode gaming actif" in res["answer"]


def test_trace_redaction_and_rotation_max_lines(
    jarvis_state: jarvis.JarvisState, isolated_env: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(jarvis, "MAX_TRACE_LINES", 5)

    jwt_sample = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTYifQ.signature123456"
    for i in range(8):
        jarvis_state.log_trace(
            {
                "trace_id": f"tid_{i}",
                "user": f"Bearer monSecretToken999 token=abcde12345 code pin: 4321 {jwt_sample}",
                "answer": f"Réponse {i}",
            }
        )

    traces_path = isolated_env["traces_file"]
    lines = traces_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 5
    content = traces_path.read_text(encoding="utf-8")
    assert "monSecretToken999" not in content
    assert "abcde12345" not in content
    assert "4321" not in content
    assert "signature123456" not in content


def test_background_tasks_limit_recursion_and_cancel(
    jarvis_state: jarvis.JarvisState, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = threading.Event()

    def slow_turn(state, prompt, **kwargs):
        gate.wait(timeout=3.0)
        return {"answer": "fini", "model": "qwen3.8:latest", "tool_receipts": []}

    monkeypatch.setattr(jarvis, "run_chat_turn", slow_turn)

    t1 = jarvis_state.start_background_task("T1", "p1")
    t2 = jarvis_state.start_background_task("T2", "p2")
    t3 = jarvis_state.start_background_task("T3", "p3")
    assert t1["status"] == "running" and t2["status"] == "running" and t3["status"] == "running"

    # 4e tâche concurrente -> refusée (max 3)
    t4 = jarvis_state.start_background_task("T4", "p4")
    assert t4.get("ok") is False

    # Récursion depuis une tâche de fond -> refusée
    jarvis._set_bg_task_context(True)
    try:
        t_rec = jarvis_state.start_background_task("Rec", "p")
        assert t_rec.get("ok") is False
    finally:
        jarvis._set_bg_task_context(False)

    # Annulation propre
    c_res = jarvis_state.cancel_background_task(t1["id"])
    assert c_res["ok"] is True
    gate.set()


def test_http_audio_transcriptions_and_sse_streaming(
    live_mock_server, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_url, state = live_mock_server
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")

    # 1. /v1/audio/transcriptions : non-multipart -> 415 ; multipart sans fichier -> 400
    c415, _ = _http_call(
        f"{base_url}/v1/audio/transcriptions",
        method="POST",
        body=b"{}",
        headers={"Content-Type": "application/json"},
    )
    assert c415 == 415

    boundary = "----JarvisTestBoundary"
    mp_empty = f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nwhisper-1\r\n--{boundary}--\r\n".encode("utf-8")
    c400, d400 = _http_call(
        f"{base_url}/v1/audio/transcriptions",
        method="POST",
        body=mp_empty,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert c400 == 400 and "error" in d400

    # Multipart avec WAV simulé + mock transcribe_audio_bytes -> 200
    monkeypatch.setattr(
        jarvis,
        "transcribe_audio_bytes",
        lambda st, audio_bytes, filename, **kw: {"text": "bonjour jarvis", "language": "fr", "duration": 1.0},
    )
    mp_wav = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"test.wav\"\r\n"
        f"Content-Type: audio/wav\r\n\r\nRIFFfakeWAVEdata\r\n--{boundary}--\r\n"
    ).encode("utf-8")
    c200, d200 = _http_call(
        f"{base_url}/v1/audio/transcriptions",
        method="POST",
        body=mp_wav,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert c200 == 200 and d200.get("text") == "bonjour jarvis"

    # 2. Streaming SSE sur /v1/chat/completions
    def fake_stream(brain_cfg, messages, system_prompt, tools_schema=None, on_token=None, client_params=None):
        if on_token:
            on_token("Bonjour ")
            on_token("Monsieur.")
        return {"content": "Bonjour Monsieur.", "tool_calls": [], "model": "qwen3.8:latest", "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}

    monkeypatch.setattr(jarvis, "call_brain_stream", fake_stream)
    req = urllib.request.Request(
        f"{base_url}/v1/chat/completions",
        data=json.dumps({"model": "jarvis", "stream": True, "messages": [{"role": "user", "content": "Salut"}]}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status == 200
        assert "text/event-stream" in str(resp.headers.get("Content-Type"))
        sse_body = resp.read().decode("utf-8")
    assert "Bonjour " in sse_body
    assert "Monsieur." in sse_body
    assert "data: [DONE]" in sse_body


def test_select_relevant_tools_custom_routing_keywords() -> None:
    reg = {
        "custom_ping": {
            "name": "custom_ping",
            "plugin": "custom_net",
            "description": "Ping test",
            "parameters": {"type": "object", "properties": {}},
            "requires_shell": False,
            "requires_write": False,
            "requires_web": False,
            "routing_keywords": ["pingpong", "latence_custom"],
            "execute": lambda a: {"ok": True},
        }
    }
    schema = jarvis.select_relevant_tools(reg, "Vérifie la latence_custom maintenant", {"enabled": True})
    names = [s["function"]["name"] for s in schema]
    assert "custom_ping" in names

