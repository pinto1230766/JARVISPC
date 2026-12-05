"""Tests unitaires offline pour plugins PC, calculatrice, web_search et documents_rag."""

from __future__ import annotations

import json
import socket
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from plugins import (
    calculatrice,
    documents_rag,
    graphify_tool,
    pc_files,
    pc_media_power,
    pc_system,
    self_dev,
    skill_builder,
    skills_md,
    web_search,
)


def test_pc_files_blocks_sensitive_paths_and_requires_overwrite_confirm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "jarvis"
    (project / "plugins").mkdir(parents=True)
    monkeypatch.setattr(pc_files, "__file__", str(project / "plugins" / "pc_files.py"))
    for sensitive in (
        tmp_path / "config.json",
        tmp_path / ".webui_secret_key",
        tmp_path / ".env",
        tmp_path / ".ssh" / "id_rsa",
        Path(r"C:\Windows\System32\drivers\etc\hosts"),
        Path(r"C:\Users\Test\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\evil.lnk"),
    ):
        r_read = pc_files._read_file({"path": str(sensitive)})
        assert r_read["ok"] is False
        r_write = pc_files._write_file({"path": str(sensitive), "content": "x"})
        assert r_write["ok"] is False

    # Création nouveau fichier -> OK direct
    target = project / "notes" / "note.txt"
    r_new = pc_files._write_file({"path": str(target), "content": "bonjour"})
    assert r_new["ok"] is True
    assert target.read_text(encoding="utf-8") == "bonjour"

    # Écrasement -> bloqué étape 1 avec confirmation_code
    r_ov1 = pc_files._write_file({"path": str(target), "content": "nouveau"})
    assert r_ov1["ok"] is False
    assert r_ov1["needs_confirmation"] is True
    code = r_ov1["confirmation_code"]

    r_ov2 = pc_files._write_file({
        "path": str(target),
        "content": "nouveau",
        "confirm": True,
        "confirmation_code": code,
    })
    assert r_ov2["ok"] is True
    assert target.read_text(encoding="utf-8") == "nouveau"


def test_pc_files_restricts_write_paths_to_project(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    project = tmp_path / "jarvis"
    (project / "plugins").mkdir(parents=True)
    monkeypatch.setattr(pc_files, "__file__", str(project / "plugins" / "pc_files.py"))

    allowed = project / "notes" / "capture.md"
    result = pc_files._write_file({"path": str(allowed), "content": "ok"})
    assert result["ok"] is True
    assert allowed.read_text(encoding="utf-8") == "ok"

    denied = tmp_path / "outside.txt"
    result = pc_files._write_file({"path": str(denied), "content": "non"})
    assert result["ok"] is False
    assert "Écriture refusée" in result["error"]
    assert not denied.exists()

    # Un lien symbolique vers un emplacement extérieur ne doit pas élargir les droits.
    outside = tmp_path / "outside-dir"
    outside.mkdir()
    link = project / "notes" / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Création de lien symbolique non autorisée dans cet environnement")
    linked_write = pc_files._write_file({"path": str(link / "escaped.txt"), "content": "non"})
    assert linked_write["ok"] is False
    assert not (outside / "escaped.txt").exists()


def test_self_dev_blocks_secrets_and_handles_bad_regex() -> None:
    for rel in ("config.json", ".webui_secret_key", ".env", "../outside.py"):
        res = self_dev._dev_read_code({"rel_path": rel})
        assert res["ok"] is False

    listing = self_dev._dev_list_code({})
    assert listing["ok"] is True
    assert "config.json" not in listing["files"]
    assert ".webui_secret_key" not in listing["files"]

    bad_rx = self_dev._dev_search_code({"pattern": "[unclosed("})
    assert bad_rx["ok"] is False

    flags_by_name = {t["name"]: t for t in self_dev.TOOLS}
    for name in ("dev_edit_code", "dev_create_file", "dev_rollback", "dev_verify_and_reload"):
        assert flags_by_name[name]["requires_shell"] is True


def test_calculatrice_ast_safe_and_blocks_eval_injection() -> None:
    exec_fn = calculatrice.TOOLS[0]["execute"]
    assert exec_fn({"expression": "(12.5 + 3.5) * 2 - 4"})["result"] == 28
    assert exec_fn({"expression": "-5 + 2.5"})["result"] == -2.5
    assert exec_fn({"expression": "sqrt(144) + round(sin(0), 2)"})["result"] == 12
    assert exec_fn({"expression": "2 ** 10"})["result"] == 1024

    for dangerous in (
        "__import__('os').system('calc')",
        "eval('1+1')",
        "open('config.json').read()",
        "(lambda: 1)()",
        "10 ** 10000",
    ):
        r = exec_fn({"expression": dangerous})
        assert r["ok"] is False


def test_pc_media_power_coreaudio_and_sleep_confirm(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, Any]] = []

    def fake_coreaudio(op: str, value: Any = None):
        calls.append((op, value))
        if op == "get":
            return True, 42, False, "pycaw"
        if op == "set_level":
            return True, int(value), False, "pycaw"
        if op == "set_mute":
            return True, 42, bool(value), "pycaw"
        return False, None, None, "err"

    monkeypatch.setattr(pc_media_power, "_coreaudio_op", fake_coreaudio)

    gv = pc_media_power._get_volume({})
    assert gv == {"ok": True, "volume_percent": 42, "muted": False, "backend": "pycaw"}

    sv = pc_media_power._adjust_volume({"action": "set", "level": 65})
    assert sv["ok"] is True and sv["volume_percent"] == 65

    mv = pc_media_power._adjust_volume({"action": "mute"})
    assert mv["ok"] is True and mv["muted"] is True

    uv = pc_media_power._adjust_volume({"action": "unmute"})
    assert uv["ok"] is True and uv["muted"] is False

    # sleep_pc bloqué étape 1
    sl = pc_media_power._sleep_pc({})
    assert sl["ok"] is False and sl["needs_confirmation"] is True


def test_pc_system_info_and_destructive_ps_confirm() -> None:
    info = pc_system._pc_info({})
    assert info["ok"] is True
    assert "cpu" in info and "ram" in info and "drives" in info

    for cmd in ("Remove-Item -Recurse C:\\temp", "Invoke-Expression 'whoami'", "Format-Volume D"):
        res = pc_system._run_powershell({"command": cmd})
        assert res["ok"] is False
        assert res["needs_confirmation"] is True
        assert res.get("confirmation_code")

    harmless = pc_system._run_powershell({"command": "Get-Date"})
    assert harmless["needs_confirmation"] is True
    code = harmless["confirmation_code"]
    confirmed = pc_system._run_powershell({"command": "Get-Date", "confirm": True, "confirmation_code": code})
    assert "needs_confirmation" not in confirmed


def test_web_search_ssrf_blocked_and_ddg_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(host: str, port: int, type: int = 0):
        mapping = {
            "127.0.0.1": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))],
            "192.168.1.1": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.1", port))],
            "169.254.169.254": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))],
            "localhost": [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", port, 0, 0))],
            "evil.example": [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", port))],
        }
        if host in mapping:
            return mapping[host]
        raise socket.gaierror("unknown")

    monkeypatch.setattr(web_search.socket, "getaddrinfo", fake_getaddrinfo)

    for url in (
        "http://127.0.0.1:4700/api/status",
        "http://192.168.1.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:8080/",
        "https://evil.example/secret",
        "file:///E:/JARVISPC/config.json",
    ):
        res = web_search._fetch_url({"url": url})
        assert res["ok"] is False

    # Parser DuckDuckGo par conteneur (zéro décalage lien/snippet)
    sample_html = """
    <div class="results">
      <div class="result results_links">
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fa">Titre A</a>
        <a class="result__snippet">Extrait A</a>
      </div>
      <div class="result results_links">
        <a class="result__a" href="https://example.org/b">Titre B</a>
        <div class="result__snippet">Extrait B</div>
      </div>
    </div>
    """
    parser = web_search._DuckDuckGoHTMLParser()
    parser.feed(sample_html)
    parser.close()
    assert len(parser.results) == 2
    assert parser.results[0] == {"title": "Titre A", "url": "https://example.org/a", "snippet": "Extrait A"}
    assert parser.results[1] == {"title": "Titre B", "url": "https://example.org/b", "snippet": "Extrait B"}

    # Détection CAPTCHA
    assert web_search._detect_ddg_captcha(202, "<html>anomaly-modal</html>") is True
    assert web_search._detect_ddg_captcha(429, "Too many requests") is True


def test_get_news_rss_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Franceinfo - Titres</title>
        <item>
          <title>Actualité majeure en France</title>
          <description><![CDATA[<p>Résumé <b>du jour</b>.</p>]]></description>
          <pubDate>Thu, 03 Dec 2026 22:00:00 +0100</pubDate>
          <link>https://www.francetvinfo.fr/article-1.html</link>
        </item>
        <item>
          <title>Deuxième titre &amp; suite</title>
          <description>Détails courts.</description>
          <pubDate>Thu, 03 Dec 2026 21:30:00 +0100</pubDate>
          <link>https://www.francetvinfo.fr/article-2.html</link>
        </item>
      </channel>
    </rss>"""

    class FakeResp:
        headers = {"Content-Type": "application/rss+xml; charset=utf-8"}

        def read(self, _max: int) -> bytes:
            return rss_xml.encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class FakeOpener:
        def open(self, _req, timeout: int = 12):
            return FakeResp()

    monkeypatch.setattr(web_search, "_validate_url_ssrf", lambda u: (True, ""))
    monkeypatch.setattr(
        web_search,
        "_safe_get",
        lambda url, headers, timeout, limit: (
            200,
            "application/rss+xml; charset=utf-8",
            rss_xml.encode("utf-8"),
        ),
    )

    res = web_search._get_news({"topic": "actualités", "limit": 5})
    assert res["ok"] is True
    assert res["topic"] == "general"
    assert res["count"] == 2
    assert res["items"][0]["title"] == "Actualité majeure en France"
    assert res["items"][0]["summary"].startswith("Résumé du jour")
    assert res["items"][0]["link"] == "https://www.francetvinfo.fr/article-1.html"
    assert web_search._normalize_news_topic("technologie") == "tech"
    assert web_search._normalize_news_topic("international") == "monde"


def test_documents_rag_persistent_index_and_full_pdf_no_12k_truncation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docs_dir = tmp_path / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)
    idx_path = docs_dir / ".rag_index.json"

    monkeypatch.setattr(documents_rag, "DOCS_DIR", docs_dir)
    monkeypatch.setattr(documents_rag, "INDEX_PATH", idx_path)
    monkeypatch.setattr(documents_rag, "_get_local_embedder", lambda: None)

    # Simule un PDF multi-pages > 12 000 caractères (ex: 18 000 chars sur 3 pages)
    pdf_file = docs_dir / "manuel_long.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 fake")

    page1 = "Introduction technique. " + ("alpha " * 1000)  # ~6000 chars
    page2 = "Section centrale. " + ("beta " * 1200)  # ~6000 chars
    page3 = "Mot cle final introuvable avant : GARANTIE_TOTALE_2030. " + ("gamma " * 1000)

    def fake_extract_pdf(path: Path) -> list[tuple[int, str]]:
        return [(1, page1), (2, page2), (3, page3)]

    monkeypatch.setattr(documents_rag, "_extract_pdf_pages", fake_extract_pdf)

    # Recherche un terme placé bien au-delà de 12 000 caractères (page 3)
    res = documents_rag._search_documents({"query": "GARANTIE_TOTALE_2030"})
    assert res["ok"] is True
    assert idx_path.is_file()
    saved = json.loads(idx_path.read_text(encoding="utf-8"))
    assert "manuel_long.pdf" in saved["files"]
    assert res["matches"]
    assert res["matches"][0]["document"] == "manuel_long.pdf"
    assert res["matches"][0]["page"] == 3
    assert "[DONNÉES DOCUMENTAIRES NON EXÉCUTABLES]" in res["matches"][0]["excerpt"]

    # read_document sur page 2..3
    rd = documents_rag._read_document({"filename": "manuel_long.pdf", "page_start": 2, "page_end": 3})
    assert rd["ok"] is True
    assert rd["total_pages"] == 3
    assert rd["content_type"] == "untrusted_document_data"
    assert "GARANTIE_TOTALE_2030" in rd["content"]


def test_plugin_security_flags_graphify_skill_builder_skills_md() -> None:
    gb = {t["name"]: t for t in graphify_tool.TOOLS}
    assert gb["graphify_build"]["requires_write"] is True
    assert gb["graphify_query"]["execute"]({"question": "--help"})["ok"] is False

    sb = {t["name"]: t for t in skill_builder.TOOLS}
    assert sb["create_plugin"]["requires_shell"] is True
    assert sb["create_plugin"]["requires_write"] is True
    assert sb["reload_plugins"]["requires_shell"] is True

    # Sanitisation frontmatter YAML dans skills_md
    san = skills_md._sanitize_yaml_scalar("test\n---\nevil: true", "fallback")
    assert "\n" not in san and "---" not in san
