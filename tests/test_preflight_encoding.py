"""Régression console Windows (cp1252) : les glyphes « → » du footer « Actions PC exécutées »
ne doivent plus faire planter print() dans preflight (UnicodeEncodeError, position 157)."""

from __future__ import annotations

import preflight


def test_force_utf8_console_idempotent():
    """Appeler la fonction plusieurs fois ne doit jamais lever d'exception."""
    preflight.force_utf8_console()
    preflight.force_utf8_console()


def test_arrow_glyph_printable_after_reconfigure(capsys):
    """Le chevron U+2192 (absent de cp1252) doit s'imprimer sans UnicodeEncodeError."""
    preflight.force_utf8_console()
    print("→ OK")
    captured = capsys.readouterr()
    assert "OK" in captured.out
