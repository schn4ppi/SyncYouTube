# -*- coding: utf-8 -*-
"""Neustart des Programms: die exe entpackt sich dabei immer neu.

Befund 25.12.2026, gemessen an der veröffentlichten 1.4.7: Die laufende exe gibt
einer von ihr gestarteten exe ihren Entpackordner weiter (PyInstaller hält sie für
einen Hilfsprozess), und beim Ende der alten wird der Ordner gelöscht. Nach einem
Selbst-Update antwortete darum die Hauptseite nicht mehr, bis jemand das Programm
von Hand neu startete. `PYINSTALLER_RESET_ENVIRONMENT=1` ist der vorgesehene Weg.

Den Tausch auf 1.4.8 macht noch der alte Code: Darum prüft die Startdatei der exe
zusätzlich, ob der Entpackordner ihr eigener ist, und startet sonst einmal neu.
"""
import os
import subprocess
import sys

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HIER) not in sys.path:
    sys.path.insert(0, os.path.dirname(HIER))

import neustart  # noqa: E402


class Ende(Exception):
    pass


@pytest.fixture
def gestartet(monkeypatch):
    liste = []
    monkeypatch.setattr(subprocess, "Popen", lambda befehl, **kw: liste.append((list(befehl), kw)))

    def ende(code):
        raise Ende(code)
    monkeypatch.setattr(neustart.os, "_exit", ende)
    return liste


def test_die_neue_exe_entpackt_sich_selbst(gestartet, monkeypatch):
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", r"C:\Temp\_MEI1")
    with pytest.raises(Ende):
        neustart.neu_starten([r"C:\Max Mustermann\SyncYouTube.exe", "--no-tray"])
    ((befehl, kw),) = gestartet
    assert befehl == [r"C:\Max Mustermann\SyncYouTube.exe", "--no-tray"], "Leerzeichen im Pfad bleiben heil"
    assert kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1" and kw["close_fds"] is True
    assert "PYINSTALLER_RESET_ENVIRONMENT" not in os.environ, "die eigene Umgebung bleibt, wie sie ist"


@pytest.fixture
def exe(tmp_path, monkeypatch):
    """Eine laufende exe mit Entpackordner; der Rückgabewert stellt das Alter der exe."""
    ordner, datei = tmp_path / "_MEI1", tmp_path / "SyncYouTube.exe"
    ordner.mkdir()
    datei.write_bytes(b"MZ")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(ordner), raising=False)
    monkeypatch.setattr(sys, "executable", str(datei))
    monkeypatch.setattr(sys, "argv", [str(datei), "--no-browser"])
    monkeypatch.delenv(neustart.MARKE, raising=False)

    def alter(sekunden):
        zeit = os.path.getctime(ordner) + sekunden
        os.utime(datei, (zeit, zeit))
    return alter


def test_exe_im_ordner_der_vorgaengerin_startet_einmal_neu(gestartet, exe):
    exe(+60)                                         # erst entpackt, dann kam die neue exe
    with pytest.raises(Ende):
        neustart.eigener_entpackordner()
    ((befehl, kw),) = gestartet
    assert befehl == [sys.executable, "--no-browser"]
    assert kw["env"][neustart.MARKE] == "1" and kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_gewoehnlicher_start_laeuft_durch(gestartet, exe):
    exe(-60)
    neustart.eigener_entpackordner()
    assert gestartet == []


def test_hoechstens_ein_neustart(gestartet, exe, monkeypatch):
    """Eine exe mit Datum in der Zukunft darf sich nicht endlos neu starten."""
    exe(+60)
    monkeypatch.setenv(neustart.MARKE, "1")
    neustart.eigener_entpackordner()
    assert gestartet == [] and neustart.MARKE not in os.environ


def test_quellstart_und_unlesbarer_ordner_laufen_durch(gestartet, exe, monkeypatch):
    exe(+60)
    monkeypatch.setattr(sys, "_MEIPASS", r"C:\gibt\es\nicht")
    neustart.eigener_entpackordner()
    monkeypatch.setattr(sys, "frozen", False)
    neustart.eigener_entpackordner()
    assert gestartet == []


def test_das_modul_braucht_nichts_aus_dem_entpackordner():
    """Der Ordner wird gerade gelöscht: Was hier geladen wird, darf keine eigene
    Bibliotheksdatei haben (sonst scheitert genau der Fall, den es heilt)."""
    code = ("import sys; vor=set(sys.modules); import neustart, subprocess; "
            "print([n for n in set(sys.modules)-vor if (getattr(sys.modules[n],'__file__',None) or '').endswith('.pyd')])")
    aus = subprocess.run([sys.executable, "-c", code], cwd=os.path.dirname(HIER), capture_output=True, text=True)
    assert aus.stdout.strip() == "[]", aus.stdout + aus.stderr
