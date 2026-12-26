# -*- coding: utf-8 -*-
"""SyncYouTube aus der Firefox-Erweiterung starten, die Seite des Programms.

Vorgabe 26.12.2026: „ich würde gerne syncyoutube über die firefox app auch am pc
starten können.“ Firefox startet nur Programme, die sich angemeldet haben (Native
Messaging: ein Registry-Eintrag, eine JSON-Datei), und beendet danach alles, was das
Hilfsprogramm nachgezogen hat, außer es löst sich ausdrücklich (nachgelesen in
Firefox 162, subprocess_win.worker.js: TerminateJobObject).

Die echte Registry fasst kein Test an (Wache in conftest.py).
"""
import json
import os
import socket
import struct
import subprocess
import sys
import threading

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
MODUL_DIR = os.path.dirname(HIER)
if MODUL_DIR not in sys.path:
    sys.path.insert(0, MODUL_DIR)

import browser_start as bs  # noqa: E402

FIREFOX_AUFRUF = [r"C:\Programme\SyncYouTube.exe", r"C:\Programme\firefox_start.json", bs.ADDON]


# ------------------------------------------------------------------ Anmelden

@pytest.fixture
def registry(monkeypatch):
    """Die eine Registry-Stelle als Attrappe: {"pfad": …}."""
    stand = {"pfad": None, "geschrieben": 0}

    def schreiben(pfad):
        stand.update(pfad=pfad, geschrieben=stand["geschrieben"] + 1)
    monkeypatch.setattr(bs, "_eintrag_lesen", lambda: stand["pfad"])
    monkeypatch.setattr(bs, "_eintrag_schreiben", schreiben)
    return stand


@pytest.fixture
def quellstart(tmp_path, monkeypatch):
    """Ein Quellstart in tmp_path: Python und System-Ordner mit youtube_app.py."""
    system = tmp_path / "Jürgen & Söhne 100%" / "System"
    system.mkdir(parents=True)
    (system / "youtube_app.py").write_text("", encoding="utf-8")
    (system / "browser_start.py").write_text("", encoding="utf-8")
    python = tmp_path / "py" / "pythonw.exe"
    python.parent.mkdir()
    python.write_bytes(b"MZ")
    monkeypatch.setattr(sys, "executable", str(python))
    monkeypatch.setattr(bs, "SKRIPT_DIR", str(system))
    return system


def _json(pfad):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def test_quellstart_meldet_sich_bei_firefox_an(registry, quellstart):
    assert bs.einrichten(str(quellstart)) == "eingetragen"
    d = _json(registry["pfad"])
    assert (d["name"], d["type"], d["allowed_extensions"]) == (bs.HOST, "stdio", [bs.ADDON])
    # Python braucht ein Skript als Argument, die JSON-Datei kennt aber nur einen Pfad:
    # darum eine kleine Startdatei. Immer CRLF, sonst zerhackt cmd die Zeilen.
    roh = open(d["path"], "rb").read()
    assert d["path"].endswith(".bat") and roh.count(b"\n") == roh.count(b"\r\n") == 3
    assert not roh.startswith(b"\xef\xbb\xbf"), "eine BOM stünde vor dem ersten Befehl"


def test_die_exe_traegt_sich_selbst_ein(registry, tmp_path, monkeypatch):
    exe = tmp_path / "SyncYouTube.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert bs.einrichten(str(tmp_path)) == "eingetragen"
    assert _json(registry["pfad"])["path"] == str(exe)
    assert not list(tmp_path.glob("*.bat")), "die exe braucht keine Startdatei"


def test_beim_zweiten_start_wird_nichts_mehr_geschrieben(registry, quellstart):
    bs.einrichten(str(quellstart))
    zeiten = {p.name: p.stat().st_mtime_ns for p in quellstart.iterdir()}
    assert bs.einrichten(str(quellstart)) == "unveraendert"
    assert registry["geschrieben"] == 1
    assert {p.name: p.stat().st_mtime_ns for p in quellstart.iterdir()} == zeiten


def test_ein_anderer_noch_startbarer_eintrag_bleibt(registry, quellstart, tmp_path, monkeypatch):
    """Wie beim Startmenü-Eintrag: Ein einzelner Start der exe oder eines anderen
    Python stellt nicht um, was Firefox startet."""
    bs.einrichten(str(quellstart))
    vorher = open(_json(registry["pfad"])["path"], "rb").read()
    anderes = tmp_path / "anderes" / "pythonw.exe"
    anderes.parent.mkdir()
    anderes.write_bytes(b"MZ")
    erstes = sys.executable
    monkeypatch.setattr(sys, "executable", str(anderes))
    assert bs.einrichten(str(quellstart)) == "behalten"
    assert open(_json(registry["pfad"])["path"], "rb").read() == vorher
    os.remove(erstes)                                 # das erste Python ist weg: jetzt gilt das neue
    assert bs.einrichten(str(quellstart)) == "eingetragen"
    assert str(anderes) in open(_json(registry["pfad"])["path"], encoding="utf-8").read()


def test_nach_einem_umzug_zeigt_der_eintrag_auf_den_neuen_ort(registry, quellstart, tmp_path):
    registry["pfad"] = str(tmp_path / "weg" / "firefox_start.json")
    assert bs.einrichten(str(quellstart)) == "eingetragen"
    assert registry["pfad"] == str(quellstart / "firefox_start.json")


@pytest.mark.parametrize("inhalt", ["", "{", "[]", '{"path": 5}', "{}"])
def test_eine_kaputte_datei_wird_ersetzt(registry, quellstart, inhalt):
    kaputt = quellstart / "firefox_start.json"
    kaputt.write_text(inhalt, encoding="utf-8")
    registry["pfad"] = str(kaputt)
    assert bs.einrichten(str(quellstart)) == "eingetragen"
    assert _json(kaputt)["name"] == bs.HOST


def test_ein_fehler_reisst_den_programmstart_nicht(quellstart, monkeypatch):
    def verboten(*_a):
        raise PermissionError("Zugriff verweigert")
    monkeypatch.setattr(bs, "_eintrag_lesen", lambda: None)
    monkeypatch.setattr(bs, "_eintrag_schreiben", verboten)
    gemeldet = []
    assert bs.einrichten(str(quellstart), log=gemeldet.append) == "fehler"
    assert len(gemeldet) == 1 and "Zugriff verweigert" in gemeldet[0]


def test_die_startdatei_laeuft_auch_mit_umlaut_und_prozent_im_pfad(tmp_path):
    """Echter Lauf über cmd, so wie Firefox .bat-Dateien aufruft: Argumente und
    Ausgabe kommen Byte für Byte durch."""
    ordner = tmp_path / "Jürgen & Söhne 100%"
    ordner.mkdir()
    skript = ordner / "probe.py"
    skript.write_text("import os, sys\n"
                      "os.write(1, repr([ascii(a) for a in sys.argv[1:]]).encode())\n", encoding="utf-8")
    bat = ordner / "firefox_start.bat"
    bat.write_bytes(bs._startdatei(sys.executable, str(skript)))
    befehl = f'cmd.exe /s/c ""{bat}" "{ordner / "firefox_start.json"}" {bs.ADDON}"'
    lauf = subprocess.run(befehl, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    assert lauf.stdout.decode() == repr([ascii(str(ordner / "firefox_start.json")), ascii(bs.ADDON)]), lauf


# ------------------------------------------------------------------- Starten

@pytest.fixture
def port():
    """Ein freier Port; `lauschen()` öffnet ihn wie das gestartete Programm."""
    halter = {}
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    nummer = probe.getsockname()[1]
    probe.close()

    def lauschen():
        s = halter["s"] = socket.socket()
        s.bind(("127.0.0.1", nummer))
        s.listen()
    yield nummer, lauschen
    if "s" in halter:
        halter["s"].close()


def test_startet_losgeloest_von_firefox_und_wartet_auf_die_seite(port, monkeypatch):
    nummer, lauschen = port
    aufrufe = []

    def popen(befehl, **kw):
        aufrufe.append((befehl, kw))
        threading.Timer(0.4, lauschen).start()
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setenv("MOZ_CRASHREPORTER_PING_DIRECTORY", "x")
    monkeypatch.setenv("XRE_PROFILE_PATH", "x")
    assert bs.starten(["prog.exe", "--no-browser"], port=nummer, warten=10) is True
    ((befehl, kw),) = aufrufe
    assert befehl == ["prog.exe", "--no-browser"]
    # Ohne dieses Kennzeichen beendet Firefox das Programm gleich wieder.
    assert kw["creationflags"] & 0x01000000
    # Erbte das Programm die Leitung zu Firefox, wartete Firefox auf ihr Ende.
    assert kw["stdin"] == kw["stdout"] == kw["stderr"] == subprocess.DEVNULL and kw["close_fds"] is True
    # Die exe entpackt sich neu (wie in neustart.py), und Firefox' eigene Angaben
    # gehen nicht auf einen Browser über, den das Programm später öffnet.
    assert kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert not [k for k in kw["env"] if k.startswith(("MOZ_", "XRE_"))]


def test_laeuft_es_schon_wird_nichts_gestartet(port, monkeypatch):
    nummer, lauschen = port
    lauschen()
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("zweiter Start"))
    assert bs.starten(["prog.exe"], port=nummer, warten=1) is True


def test_kommt_das_programm_nicht_hoch_ist_die_antwort_ehrlich(port, monkeypatch):
    nummer, _ = port
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: None)
    assert bs.starten(["prog.exe"], port=nummer, warten=0.5) is False

    def fehlt(*_a, **_k):
        raise FileNotFoundError("prog.exe")
    monkeypatch.setattr(subprocess, "Popen", fehlt)
    assert bs.starten(["prog.exe"], port=nummer, warten=30) is False


def test_befehl_startet_dasselbe_wie_sonst_ohne_browserfenster(quellstart, monkeypatch):
    assert bs._befehl() == [sys.executable, str(quellstart / "youtube_app.py"), "--no-browser"]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert bs._befehl() == [sys.executable, "--no-browser"]


# --------------------------------------------------------- Aufruf durch Firefox

@pytest.mark.parametrize("ok", [True, False])
def test_antwortet_firefox_in_seinem_format(ok, monkeypatch):
    lesen, schreiben = os.pipe()
    monkeypatch.setattr(sys, "argv", FIREFOX_AUFRUF)
    monkeypatch.setattr(bs, "starten", lambda befehl: ok)
    monkeypatch.setattr(bs, "AUSGABE", schreiben)
    with pytest.raises(SystemExit) as ende:
        bs.nur_starten()
    os.close(schreiben)
    roh = os.read(lesen, 1000)
    os.close(lesen)
    assert ende.value.code == 0
    assert struct.unpack("=I", roh[:4])[0] == len(roh) - 4 and json.loads(roh[4:]) == {"ok": ok}
    # Im Textmodus machte Windows aus einem Byte 10 zwei, auch in der Längenangabe.
    assert b"\n" not in roh


@pytest.mark.parametrize("argv", [["SyncYouTube.exe"], ["SyncYouTube.exe", "--no-browser"],
                                  ["SyncYouTube.exe", "firefox_start.json", "andere@erweiterung"]])
def test_ein_gewoehnlicher_start_geht_einfach_weiter(argv, monkeypatch):
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(bs, "starten", lambda *_a: pytest.fail("gestartet"))
    assert bs.nur_starten() is None


def test_das_programm_meldet_sich_beim_start_an_eine_probe_nie():
    """Als eigene Anweisung in main(), hinter dem Einzel-Instanz-Riegel und nur
    außerhalb des Testmodus: Eine Probe trägt sich nie bei Firefox ein."""
    import ast
    with open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8") as f:
        baum = ast.parse(f.read())
    haupt = next(k for k in baum.body if isinstance(k, ast.FunctionDef) and k.name == "main")
    zweige = [k for k in haupt.body if isinstance(k, ast.If) and ast.unparse(k.test) == "not TESTMODUS"]
    aufrufe = [ast.unparse(b) for z in zweige for b in z.body]
    assert any(a.startswith("browser_start.einrichten(DATEN_DIR") for a in aufrufe), aufrufe
    text = ast.unparse(haupt)
    assert text.index("ThreadingHTTPServer(") < text.index("browser_start.einrichten(")
