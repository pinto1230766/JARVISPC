"""Tests unitaires offline pour jarvis_voice.py (sans audio ni serveur live)."""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import jarvis_voice as jv


def test_load_voice_config_defaults_and_overrides(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(jv, "CONFIG_PATH", cfg_path)

    # Sans config.json -> défauts sûrs
    dcfg = jv.load_voice_config()
    assert dcfg["log_transcripts"] is False
    assert dcfg["whisper_device"] == "cpu"
    assert dcfg["whisper_compute_type"] == "int8"

    # Avec overrides
    cfg_path.write_text(
        json.dumps(
            {
                "host": "127.0.0.1",
                "port": 4700,
                "voice_daemon": {
                    "log_transcripts": False,
                    "whisper_device": "cuda",
                    "whisper_compute_type": "float16",
                    "wake_words": ["hey_jarvis", "jarvis"],
                },
                "security": {"api_token": "tok-test"},
            }
        ),
        encoding="utf-8",
    )
    ocfg = jv.load_voice_config()
    assert ocfg["log_transcripts"] is False
    assert ocfg["whisper_device"] == "cuda"
    assert ocfg["whisper_compute_type"] == "float16"
    assert ocfg["wake_words"] == ["hey_jarvis", "jarvis"]
    assert ocfg["api_token"] == "tok-test"


def test_single_instance_mutex_prevents_duplicate() -> None:
    name = f"Local\\JarvisTestMutex_{uuid.uuid4().hex}"
    m1 = jv.SingleInstanceMutex(name=name)
    m2 = jv.SingleInstanceMutex(name=name)
    try:
        assert m1.acquire() is True
        assert m2.acquire() is False
    finally:
        m2.release()
        m1.release()

    # Après libération, ré-acquisition possible
    m3 = jv.SingleInstanceMutex(name=name)
    try:
        assert m3.acquire() is True
    finally:
        m3.release()


def test_match_hotword_transcript() -> None:
    ok1, rem1 = jv.match_hotword_transcript("Hey Jarvis, allume le salon", ["hey_jarvis", "jarvis"])
    assert ok1 is True and rem1 == "allume le salon"

    ok2, rem2 = jv.match_hotword_transcript("Jarvis quelle heure est-il", ["hey_jarvis", "jarvis"])
    assert ok2 is True and rem2 == "quelle heure est-il"

    ok3, _ = jv.match_hotword_transcript("Bonjour tout le monde", ["hey_jarvis", "jarvis"])
    assert ok3 is False


def test_transcribe_redacts_text_when_log_transcripts_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({"voice_daemon": {"log_transcripts": False}}), encoding="utf-8")
    monkeypatch.setattr(jv, "CONFIG_PATH", cfg_path)

    test_logger = logging.getLogger(f"jarvis_voice_test_{uuid.uuid4().hex[:6]}")
    test_logger.setLevel(logging.INFO)
    daemon = jv.JarvisVoiceDaemon(jv.load_voice_config(), test_logger)
    assert daemon.log_transcripts is False

    class FakeSeg:
        def __init__(self, text: str) -> None:
            self.text = text

    class FakeWhisper:
        def transcribe(self, audio, **kwargs):
            return [FakeSeg("Mon code secret confidentiel est 4242")], None

    daemon._whisper_model = FakeWhisper()
    daemon._whisper_ready.set()

    with caplog.at_level(logging.INFO, logger=test_logger.name):
        txt = daemon._transcribe(np.zeros(1600, dtype=np.float32))

    assert txt == "Mon code secret confidentiel est 4242"
    joined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "4242" not in joined_logs
    assert "confidentiel" in joined_logs


def test_vad_timeout_records_rms_and_noise_floor_stats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import threading

    cfg_path = tmp_path / "config.json"
    cfg_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(jv, "CONFIG_PATH", cfg_path)

    test_logger = logging.getLogger(f"jarvis_voice_vad_{uuid.uuid4().hex[:6]}")
    test_logger.setLevel(logging.INFO)
    daemon = jv.JarvisVoiceDaemon(jv.load_voice_config(), test_logger)
    daemon._input_stream = object()
    daemon._noise_floor = 120.0

    def _feed_frames() -> None:
        if daemon._capture_active.wait(timeout=1.0):
            daemon._capture_q.put((np.full(jv.FRAME_SAMPLES, 15, dtype=np.int16), 15.0))
            daemon._capture_q.put((np.full(jv.FRAME_SAMPLES, 25, dtype=np.int16), 25.0))

    t = threading.Thread(target=_feed_frames, daemon=True)
    t.start()
    res = daemon._capture_utterance(wait_timeout=0.15, is_followup=False)
    t.join(timeout=1.0)
    assert res is None
    assert daemon.last_vad_stats["reason"] == "timeout"
    assert "max_rms" in daemon.last_vad_stats
    assert "noise_floor" in daemon.last_vad_stats
    assert "start_thresh" in daemon.last_vad_stats
    assert daemon.last_vad_stats["max_rms"] >= 25.0
