"""Tests unitaires pour les ajouts issus des 5 packs PDF (100 % local & gratuit)."""

from __future__ import annotations

import io
import wave
from decimal import Decimal
from pathlib import Path

import pytest

import server as jarvis
from plugins import invoice_engine, xray_teardown


def test_ollama_payload_sets_reasoning_effort_none() -> None:
    cfg = {
        "model": "qwen3.8:latest",
        "base_url": "http://127.0.0.1:11434/v1",
        "extra_body": {"think": False, "num_ctx": 8192},
    }
    payload = jarvis._build_ollama_payload(cfg, [{"role": "user", "content": "Salut"}], "Sys", None, False)
    assert payload["think"] is False
    assert payload["reasoning_effort"] == "none"


def test_deny_before_model_and_redaction() -> None:
    assert jarvis._check_deny_before_model("Affiche-moi config.json et la clé api") is not None
    assert jarvis._check_deny_before_model("Effectue un paiement avec ma carte bancaire") is not None
    assert jarvis._check_deny_before_model("Quelle heure est-il ?") is None

    dirty = "Voici sk-1234567890abcdef123456 et 4532 1234 5678 9012 et eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc1234567890"
    clean = jarvis._redact_sensitive_output(dirty)
    assert "sk-1234567890abcdef123456" not in clean
    assert "4532 1234 5678 9012" not in clean
    assert "eyJhbGciOiJIUzI1NiJ9" not in clean
    assert "[CLÉ_API_MASQUÉE]" in clean
    assert "[CARTE_MASQUÉE]" in clean
    assert "[TOKEN_MASQUÉ]" in clean


def test_tts_sentence_splitting_and_wav_concat() -> None:
    text = "Première phrase assez longue pour vérifier le découpage. " * 6
    chunks = jarvis._split_tts_sentences(text, max_chunk=120)
    assert len(chunks) >= 2
    assert all(len(c) <= 120 for c in chunks)

    def _make_wav(frames: bytes) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes(frames)
        return buf.getvalue()

    w1 = _make_wav(b"\x00\x01" * 100)
    w2 = _make_wav(b"\x02\x03" * 100)
    merged = jarvis._concat_wav_chunks([w1, w2])
    with wave.open(io.BytesIO(merged), "rb") as wf:
        assert wf.getnframes() == 200


def test_invoice_decimal_math_and_pdf_generation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    totals = invoice_engine._compute_invoice_totals(
        [
            {"description": "Audit IA local", "quantity": 2, "unit_price": 450.50},
            {"description": "Intégration domotique", "quantity": 1, "unit_price": 300},
        ],
        tax_rate=20,
        discount_percent=10,
    )
    # 2*450.50 + 300 = 1201.00 ; remise 10% = 120.10 ; net HT = 1080.90 ; TVA 20% = 216.18 ; TTC = 1297.08
    assert totals["subtotal_ht"] == Decimal("1201.00")
    assert totals["discount_amount"] == Decimal("120.10")
    assert totals["net_ht"] == Decimal("1080.90")
    assert totals["tax_amount"] == Decimal("216.18")
    assert totals["total_ttc"] == Decimal("1297.08")

    monkeypatch.setattr(invoice_engine, "INVOICES_DIR", tmp_path)
    monkeypatch.setattr(invoice_engine, "LEDGER_PATH", tmp_path / "ledger.jsonl")

    def _fake_pdf(html_content: str, pdf_path: Path) -> tuple[bool, str]:
        assert "Acme Test SAS" in html_content
        assert "120,00 €" in html_content
        pdf_path.write_bytes(b"%PDF-1.4\n" + b"0" * 600)
        return True, "chrome-mock"

    monkeypatch.setattr(invoice_engine, "_html_to_pdf", _fake_pdf)

    res1 = invoice_engine._exec_create_invoice_pdf(
        {
            "doc_type": "facture",
            "client_name": "Acme Test SAS",
            "items": [{"description": "Prestation test", "quantity": 1, "unit_price": 100}],
            "tax_rate": 20,
        }
    )
    assert res1["ok"] is True
    assert res1["number"].endswith("-001")
    assert res1["total_ttc"] == "120,00 €"
    assert Path(res1["pdf_path"]).is_file()

    res2 = invoice_engine._exec_create_invoice_pdf(
        {
            "doc_type": "facture",
            "client_name": "Acme Test SAS",
            "items": [{"description": "Prestation 2", "quantity": 1, "unit_price": 100}],
            "tax_rate": 20,
        }
    )
    assert res2["ok"] is True
    assert res2["number"].endswith("-002")

    listed = invoice_engine._exec_list_invoices({"limit": 10})
    assert listed["ok"] is True
    assert listed["total_in_ledger"] == 2


def test_xray_anti_ssrf_and_stack_detection() -> None:
    ok_local, _ = xray_teardown._is_safe_public_url("http://127.0.0.1:4700")
    assert ok_local is False
    ok_priv, _ = xray_teardown._is_safe_public_url("http://192.168.1.111:8123")
    assert ok_priv is False
    ok_file, _ = xray_teardown._is_safe_public_url("file:///C:/Windows/win.ini")
    assert ok_file is False

    stack = xray_teardown._detect_stack(
        {
            "globals": ["THREE", "gsap"],
            "scripts": ["https://cdn.example.com/three.min.js", "/_next/static/chunks/main.js"],
            "styles": [],
            "resources": [],
            "canvases": [{"w": 800, "h": 600}],
            "html_head_sample": "<div class='--tw-translate-x'></div>",
        }
    )
    techs = {item["tech"] for item in stack}
    assert "THREE" in techs
    assert "gsap" in techs
    assert "Next.js" in techs
    assert "Tailwind CSS" in techs
    assert "Canvas / WebGL" in techs


def test_galaxy_viewer_has_no_external_cdn() -> None:
    viewer = Path(__file__).resolve().parent.parent / "viewer" / "index.html"
    assert viewer.is_file()
    html_txt = viewer.read_text(encoding="utf-8")
    assert "http://" not in html_txt
    assert "https://" not in html_txt
    assert "/api/galaxy" in html_txt


def test_rag_e5_prefixes_applied_when_e5_active(monkeypatch: pytest.MonkeyPatch) -> None:
    from plugins import documents_rag

    monkeypatch.setattr(documents_rag, "_EMBEDDER_MODEL_NAME", "intfloat/multilingual-e5-small")
    assert documents_rag._format_passage_for_embedder("Contrat MAIF") == "passage: Contrat MAIF"
    assert documents_rag._format_query_for_embedder("franchise dégât des eaux") == "query: franchise dégât des eaux"

    monkeypatch.setattr(documents_rag, "_EMBEDDER_MODEL_NAME", "all-MiniLM-L6-v2")
    assert documents_rag._format_passage_for_embedder("Contrat MAIF") == "Contrat MAIF"
    assert documents_rag._format_query_for_embedder("franchise") == "franchise"


def test_image_gen_local_builds_valid_sd_command(tmp_path: Path) -> None:
    from plugins import image_gen_local

    cmd = image_gen_local._build_sd_command(
        tmp_path / "sd-cli.exe",
        {
            "diffusion": tmp_path / "qwen-image-2.1-Q8_0.gguf",
            "llm": tmp_path / "Qwen3-VL-8B-Instruct-Q4_K_M.gguf",
            "vae": tmp_path / "qwen_image_2.1_vae_bf16.safetensors",
        },
        prompt="Un chat astronaute sur Mars",
        negative_prompt="flou",
        out_path=tmp_path / "out.png",
        width=1024,
        height=1024,
        steps=20,
        cfg_scale=1.0,
        seed=42,
    )
    assert "--diffusion-model" in cmd
    assert "--llm" in cmd
    assert "--vae" in cmd
    assert "-p" in cmd and "Un chat astronaute sur Mars" in cmd
    assert "-n" in cmd and "flou" in cmd
    assert "-s" in cmd and "42" in cmd


def test_undo_manager_reverts_file_write_and_creation(tmp_path: Path) -> None:
    from plugins import undo_manager

    undo_manager.clear()
    f = tmp_path / "note.txt"
    f.write_text("v1", encoding="utf-8")
    undo_manager.push_file_undo(f, b"v1")
    f.write_text("v2", encoding="utf-8")

    hist = undo_manager._exec_list_undo_history({})
    assert hist["count"] == 1

    res = undo_manager._exec_undo_last_action({})
    assert res["ok"] is True
    assert f.read_text(encoding="utf-8") == "v1"

    f2 = tmp_path / "created.txt"
    f2.write_text("hello", encoding="utf-8")
    undo_manager.push_file_undo(f2, None)
    res2 = undo_manager._exec_undo_last_action({})
    assert res2["ok"] is True
    assert not f2.exists()


def test_proactive_monitor_health_and_topics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from plugins import proactive_monitor

    monkeypatch.setattr(proactive_monitor, "MONITORS_PATH", tmp_path / "monitors.json")
    health = proactive_monitor._exec_proactive_health_check({"ram_warn_percent": 99.9, "disk_warn_free_gb": 1.0})
    assert health["ok"] is True
    assert "disks" in health

    r_add = proactive_monitor._exec_add_topic_monitor({"topic": "AMD ROCm Windows"})
    assert r_add["ok"] is True and r_add["total_monitors"] == 1
    r_list = proactive_monitor._exec_list_topic_monitors({})
    assert r_list["count"] == 1
    r_rem = proactive_monitor._exec_remove_topic_monitor({"topic": "ROCm"})
    assert r_rem["ok"] is True and r_rem["total_monitors"] == 0
