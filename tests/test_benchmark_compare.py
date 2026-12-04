"""Tests unitaires pour benchmark.py et compare.py."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import benchmark
import compare


def test_compute_speed_metrics_real_ollama() -> None:
    # 100 tokens générés en 2.0 secondes (2_000_000_000 ns) => 50.0 tok/s exact
    spd = benchmark.compute_speed_metrics(
        "réponse courte",
        elapsed_sec=2.5,
        metrics={"eval_count": 100, "eval_duration": 2_000_000_000},
    )
    assert spd["exact"] is True
    assert spd["tps"] == 50.0
    assert spd["tokens"] == 100.0


def test_compute_speed_metrics_fallback_estimate() -> None:
    spd = benchmark.compute_speed_metrics("un deux trois quatre", elapsed_sec=1.0, metrics=None)
    assert spd["exact"] is False
    assert spd["tps"] > 0


def test_benchmark_passes_log_trace_false_and_writes_html(tmp_path: Path, monkeypatch) -> None:
    calls: list[dict] = []

    def fake_run_chat_turn(state, q, **kwargs):
        calls.append({"q": q, **kwargs})
        return {
            "answer": "Réponse de test.",
            "metrics": {"eval_count": 40, "eval_duration": 1_000_000_000},
        }

    report = tmp_path / "benchmark.html"
    monkeypatch.setattr(benchmark, "REPORT_PATH", report)
    monkeypatch.setattr(benchmark, "collect_telemetry", lambda: {})
    monkeypatch.setattr(benchmark.jarvis, "JarvisState", lambda: type("S", (), {
        "config": {
            "brains": {
                "normal": {"model": "qwen3.8:latest", "source": "ollama", "base_url": "http://127.0.0.1:11434/v1"}
            }
        }
    })())
    monkeypatch.setattr(benchmark.jarvis, "run_chat_turn", fake_run_chat_turn)

    with patch.object(sys, "argv", ["benchmark.py", "qwen3.8:latest"]):
        benchmark.main()

    assert len(calls) == len(benchmark.DEFAULT_PROMPTS)
    assert all(c.get("log_trace") is False for c in calls)
    assert all(c.get("use_history") is False for c in calls)
    assert all(c.get("allow_tools_override") is False for c in calls)
    html_text = report.read_text(encoding="utf-8")
    assert "40.0 tok/s" in html_text
    assert "~40.0 tok/s" not in html_text


def test_compare_missing_questions_uses_default_and_log_trace_false(tmp_path: Path, monkeypatch) -> None:
    missing = tmp_path / "absent_questions.txt"
    qs = compare.load_questions(missing)
    assert qs == compare.DEFAULT_QUESTIONS

    calls: list[dict] = []

    def fake_run_chat_turn(state, q, **kwargs):
        calls.append({"q": q, **kwargs})
        return {
            "answer": "OK test",
            "metrics": {"eval_count": 20, "eval_duration": 500_000_000},
        }

    report = tmp_path / "compare.html"
    monkeypatch.setattr(compare, "QUESTIONS_PATH", missing)
    monkeypatch.setattr(compare, "REPORT_PATH", report)
    monkeypatch.setattr(compare.jarvis, "JarvisState", lambda: type("S", (), {
        "config": {
            "brains": {
                "normal": {"model": "m-normal"},
                "uncensored": {"model": "m-uncensored"},
            }
        }
    })())
    monkeypatch.setattr(compare.jarvis, "run_chat_turn", fake_run_chat_turn)

    with patch.object(sys, "argv", ["compare.py"]):
        compare.main()

    assert len(calls) == len(compare.DEFAULT_QUESTIONS) * 2
    assert all(c.get("log_trace") is False for c in calls)
    assert report.is_file()
    assert "40.0 tok/s" in report.read_text(encoding="utf-8")
