"""Tests unitaires pour le plugin pc_control (presse-papiers, fenêtres, clavier)."""

import json
from unittest.mock import patch, MagicMock

import pytest


def _mock_run_ps(return_ok: bool, return_out: str = "", return_err: str = "") -> MagicMock:
    """Crée un mock de subprocess.run pour simuler PowerShell."""
    proc = MagicMock()
    proc.returncode = 0 if return_ok else 1
    proc.stdout = return_out + "\n"
    proc.stderr = return_err + "\n"
    mock_run = MagicMock(return_value=proc)
    return mock_run


class TestClipboard:
    """Tests pour get_clipboard et set_clipboard."""

    @patch("plugins.pc_control.subprocess.run")
    def test_get_clipboard_success(self, mock_run):
        """get_clipboard retourne le texte du presse-papiers."""
        mock_run.side_effect = _mock_run_ps(True, "Hello World!")
        from plugins import pc_control

        result = pc_control.TOOLS[0]["execute"]({})
        assert result["ok"] is True
        assert result["text"] == "Hello World!"

    @patch("plugins.pc_control.subprocess.run")
    def test_get_clipboard_empty(self, mock_run):
        """get_clipboard gère un presse-papiers vide."""
        mock_run.side_effect = _mock_run_ps(True, "")
        from plugins import pc_control

        result = pc_control.TOOLS[0]["execute"]({})
        assert result["ok"] is True
        assert result["text"] == ""

    @patch("plugins.pc_control.subprocess.run")
    def test_get_clipboard_error(self, mock_run):
        """get_clipboard signale une erreur PowerShell."""
        mock_run.side_effect = _mock_run_ps(False, "", "Get-Clipboard failed")
        from plugins import pc_control

        result = pc_control.TOOLS[0]["execute"]({})
        assert result["ok"] is False
        assert "error" in result

    @patch("plugins.pc_control.subprocess.run")
    def test_set_clipboard_success(self, mock_run):
        """set_clipboard écrit dans le presse-papiers."""
        mock_run.side_effect = _mock_run_ps(True)
        from plugins import pc_control

        result = pc_control.TOOLS[1]["execute"]({"text": "Test text"})
        assert result["ok"] is True
        assert result["chars"] == 9

    @patch("plugins.pc_control.subprocess.run")
    def test_set_clipboard_with_quotes(self, mock_run):
        """set_clipboard échappe les apostrophes."""
        mock_run.side_effect = _mock_run_ps(True)
        from plugins import pc_control

        result = pc_control.TOOLS[1]["execute"]({"text": "It's working"})
        assert result["ok"] is True
        # Vérifie que l'appel PowerShell contient les apostrophes échappées
        call_args = mock_run.call_args[0][0]
        assert "''" in call_args[-1]

    @patch("plugins.pc_control.subprocess.run")
    def test_set_clipboard_error(self, mock_run):
        """set_clipboard signale une erreur."""
        mock_run.side_effect = _mock_run_ps(False, "", "Set-Clipboard failed")
        from plugins import pc_control

        result = pc_control.TOOLS[1]["execute"]({"text": "Test"})
        assert result["ok"] is False


class TestWindows:
    """Tests pour list_windows et focus_window."""

    @patch("plugins.pc_control.subprocess.run")
    def test_list_windows_success(self, mock_run):
        """list_windows retourne la liste des fenêtres."""
        windows = [
            {"Id": 1234, "ProcessName": "chrome", "MainWindowTitle": "Google - Chrome"},
            {"Id": 5678, "ProcessName": "code", "MainWindowTitle": "VS Code"},
        ]
        mock_run.side_effect = _mock_run_ps(True, json.dumps(windows))
        from plugins import pc_control

        result = pc_control.TOOLS[2]["execute"]({})
        assert result["ok"] is True
        assert result["count"] == 2
        assert len(result["windows"]) == 2

    @patch("plugins.pc_control.subprocess.run")
    def test_list_windows_empty(self, mock_run):
        """list_windows gère le cas sans fenêtres."""
        mock_run.side_effect = _mock_run_ps(True, "")
        from plugins import pc_control

        result = pc_control.TOOLS[2]["execute"]({})
        assert result["ok"] is True
        assert result["windows"] == []

    @patch("plugins.pc_control.subprocess.run")
    def test_list_windows_single_object(self, mock_run):
        """list_windows gère un objet JSON unique (pas un tableau)."""
        window = {"Id": 1234, "ProcessName": "notepad", "MainWindowTitle": "Notepad"}
        mock_run.side_effect = _mock_run_ps(True, json.dumps(window))
        from plugins import pc_control

        result = pc_control.TOOLS[2]["execute"]({})
        assert result["ok"] is True
        assert result["count"] == 1

    @patch("plugins.pc_control.subprocess.run")
    def test_focus_window_success(self, mock_run):
        """focus_window active une fenêtre existante."""
        mock_run.side_effect = _mock_run_ps(True, "FOCUSED:chrome - Google - Chrome")
        from plugins import pc_control

        result = pc_control.TOOLS[3]["execute"]({"title_or_process": "Chrome"})
        assert result["ok"] is True
        assert "chrome" in result["window"].lower()

    @patch("plugins.pc_control.subprocess.run")
    def test_focus_window_not_found(self, mock_run):
        """focus_window signale une fenêtre introuvable."""
        mock_run.side_effect = _mock_run_ps(False, "NOT_FOUND", "")
        from plugins import pc_control

        result = pc_control.TOOLS[3]["execute"]({"title_or_process": "NonExistent"})
        assert result["ok"] is False

    @patch("plugins.pc_control.subprocess.run")
    def test_focus_window_missing_param(self, mock_run):
        """focus_window exige le paramètre title_or_process."""
        from plugins import pc_control

        result = pc_control.TOOLS[3]["execute"]({})
        assert result["ok"] is False
        assert "requis" in result["error"].lower()


class TestSendKeys:
    """Tests pour send_keys."""

    @patch("plugins.pc_control.subprocess.run")
    def test_send_keys_success(self, mock_run):
        """send_keys envoie des touches."""
        mock_run.side_effect = _mock_run_ps(True, "OK")
        from plugins import pc_control

        result = pc_control.TOOLS[4]["execute"]({"keys": "^c"})
        assert result["ok"] is True
        assert result["sent"] == "^c"

    @patch("plugins.pc_control.subprocess.run")
    def test_send_keys_text(self, mock_run):
        """send_keys envoie du texte."""
        mock_run.side_effect = _mock_run_ps(True, "OK")
        from plugins import pc_control

        result = pc_control.TOOLS[4]["execute"]({"keys": "Hello World"})
        assert result["ok"] is True
        assert result["sent"] == "Hello World"

    @patch("plugins.pc_control.subprocess.run")
    def test_send_keys_missing_param(self, mock_run):
        """send_keys exige le paramètre keys."""
        from plugins import pc_control

        result = pc_control.TOOLS[4]["execute"]({})
        assert result["ok"] is False
        assert "requis" in result["error"].lower()


class TestEscapePsWildcard:
    """Tests pour la fonction d'échappement PowerShell."""

    def test_escape_basic(self):
        """Les caractères normaux ne sont pas modifiés."""
        from plugins import pc_control

        result = pc_control._escape_ps_wildcard("hello world")
        assert result == "hello world"

    def test_escape_asterisk(self):
        """L'astérisque est échappé."""
        from plugins import pc_control

        result = pc_control._escape_ps_wildcard("test*file")
        assert "`*" in result

    def test_escape_question_mark(self):
        """Le point d'interrogation est échappé."""
        from plugins import pc_control

        result = pc_control._escape_ps_wildcard("test?file")
        assert "`?" in result

    def test_escape_brackets(self):
        """Les crochets sont échappés."""
        from plugins import pc_control

        result = pc_control._escape_ps_wildcard("test[file]")
        assert "`[" in result and "`]" in result

    def test_escape_backtick(self):
        """La backtick est échappée."""
        from plugins import pc_control

        result = pc_control._escape_ps_wildcard("test`file")
        assert "``" in result

    def test_escape_quotes(self):
        """Les apostrophes sont doublées."""
        from plugins import pc_control

        result = pc_control._escape_ps_wildcard("it's a test")
        assert "''" in result


class TestToolsMetadata:
    """Tests de la structure des outils."""

    def test_tools_count(self):
        """Le plugin expose 5 outils."""
        from plugins import pc_control

        assert len(pc_control.TOOLS) == 5

    def test_tool_names(self):
        """Les noms d'outils sont corrects."""
        from plugins import pc_control

        names = [t["name"] for t in pc_control.TOOLS]
        expected = ["get_clipboard", "set_clipboard", "list_windows", "focus_window", "send_keys"]
        assert names == expected

    def test_set_clipboard_requires_write(self):
        """set_clipboard est marqué comme opération d'écriture."""
        from plugins import pc_control

        tool = next(t for t in pc_control.TOOLS if t["name"] == "set_clipboard")
        assert tool.get("requires_write") is True

    def test_focus_window_requires_shell(self):
        """focus_window est marqué comme nécessitant le shell."""
        from plugins import pc_control

        tool = next(t for t in pc_control.TOOLS if t["name"] == "focus_window")
        assert tool.get("requires_shell") is True
