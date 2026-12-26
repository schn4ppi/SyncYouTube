# -*- coding: utf-8 -*-
"""SyncYouTube aus der Firefox-Erweiterung starten (26.12.2026).

Firefox startet nur Programme, die sich bei ihm angemeldet haben („Native
Messaging“). Das sind zwei Teile:

* einrichten(): Das Programm trägt sich bei jedem Start ein. Ein Eintrag in der
  Registry des Nutzers (ohne Adminrechte) zeigt auf firefox_start.json; die nennt
  das Programm und die EINE Erweiterung, die es starten darf. Webseiten und andere
  Erweiterungen dürfen es nicht.
* nur_starten(): der Aufruf durch Firefox. Startet SyncYouTube im Hintergrund,
  wartet, bis es antwortet, meldet {"ok": true|false} und endet. Was die
  Erweiterung schickt, wird nicht gelesen: Es gibt nur diesen einen Auftrag.

Firefox beendet danach alles, was der Aufruf nachgezogen hat; nur ein ausdrücklich
losgelöster Prozess bleibt (CREATE_BREAKAWAY_FROM_JOB).

Steht in der exe vor dem Laden des Programms (start_exe.py) und importiert darum
nichts daraus außer windows_kennung.
"""
import json
import os
import re
import socket
import struct
import subprocess
import sys
import time

import windows_kennung as wk

HOST = "syncyoutube"                                  # Name bei Firefox, auch in background.js
ADDON = "youtube-downloader@jbk.local"                # Kennung der Erweiterung (browser-addon/build.py)
PORT = 8776                                           # der Port, den die Erweiterung anspricht
WARTEN = 60.0                                         # s; die exe entpackt sich, ein Virenscanner liest mit
AUSGABE = 1                                           # die Leitung zu Firefox (Standardausgabe)
SKRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SCHLUESSEL = r"Software\Mozilla\NativeMessagingHosts" + "\\" + HOST
_LOSGELOEST = 0x01000000 | 0x00000008                 # CREATE_BREAKAWAY_FROM_JOB, DETACHED_PROCESS


# ---------------------------------------------------------------- Anmelden

def einrichten(ordner, log=None):
    """Das laufende Programm bei Firefox anmelden. Ergebnis: "eingetragen",
    "unveraendert", "behalten" oder "fehler", nie eine Ausnahme.

    Regel wie beim Startmenü-Eintrag (windows_kennung): Ein Eintrag, der ein anderes,
    noch vorhandenes Programm startet, bleibt. Sonst stellte ein einziger Start der
    exe oder eines anderen Python um, was Firefox startet."""
    try:
        frozen = getattr(sys, "frozen", False)
        programm = wk.startziel(frozen, sys.executable, SKRIPT_DIR)["ziel"]
        soll, startdatei = [programm], None
        if not frozen:                               # Python braucht das Skript als Argument
            skript = os.path.join(SKRIPT_DIR, "browser_start.py")
            startdatei = os.path.join(ordner, "firefox_start.bat")
            soll = [startdatei, programm, skript]
        ist_pfad = _eintrag_lesen()
        ist = _startet(ist_pfad)
        if ist and [_norm(p) for p in ist] != [_norm(p) for p in soll] and all(map(os.path.isfile, ist)):
            return "behalten"
        pfad = os.path.join(ordner, "firefox_start.json")
        neu = _schreiben(pfad, json.dumps(
            {"name": HOST, "description": "Startet SyncYouTube", "path": soll[0], "type": "stdio",
             "allowed_extensions": [ADDON]}, ensure_ascii=False, indent=2).encode("utf-8"))
        if startdatei:
            neu |= _schreiben(startdatei, _startdatei(programm, skript))
        if not ist_pfad or _norm(ist_pfad) != _norm(pfad):
            _eintrag_schreiben(pfad)
            neu = True
        return "eingetragen" if neu else "unveraendert"
    except Exception as e:                            # noqa: BLE001 — nie den Programmstart reißen
        if log:
            log(f"Start aus Firefox nicht eingerichtet: {e}")
        return "fehler"


def _norm(pfad):
    return os.path.normcase(os.path.normpath(pfad))


def _startdatei(python, skript):
    """firefox_start.bat. CRLF, sonst zerhackt cmd die Zeilen; chcp vor dem Pfad,
    damit Umlaute darin gelten; ein % im Pfad steht in einer .bat doppelt."""
    zeile = f'"{python}" "{skript}"'.replace("%", "%%") + " %*"
    return "\r\n".join(("@echo off", "chcp 65001 >nul", zeile, "")).encode("utf-8")


def _startet(json_pfad):
    """Alle Dateien, die der vorhandene Eintrag zum Starten braucht, oder None."""
    try:
        with open(json_pfad, encoding="utf-8") as f:
            programm = json.load(f)["path"]
        if not programm.lower().endswith(".bat"):
            return [programm]
        with open(programm, encoding="utf-8") as f:
            return [programm] + [p.replace("%%", "%") for p in re.findall(r'"([^"]+)"', f.read())]
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        return None                                   # fehlt oder kaputt: neu schreiben


def _schreiben(pfad, inhalt):
    """Nur bei Änderung und nie halb. True, wenn geschrieben wurde."""
    try:
        with open(pfad, "rb") as f:
            if f.read() == inhalt:
                return False
    except OSError:
        pass
    with open(pfad + ".neu", "wb") as f:
        f.write(inhalt)
    os.replace(pfad + ".neu", pfad)
    return True


def _eintrag_lesen():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SCHLUESSEL) as k:
            return winreg.QueryValueEx(k, "")[0]
    except FileNotFoundError:
        return None


def _eintrag_schreiben(pfad):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _SCHLUESSEL) as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, pfad)


# ----------------------------------------------------------------- Starten

def nur_starten():
    """Hat Firefox aufgerufen (letztes Argument ist unsere Erweiterung): starten,
    antworten, enden. Bei jedem anderen Start passiert hier nichts."""
    if sys.argv[-1] != ADDON:
        return
    _antworten({"ok": starten(_befehl())})
    raise SystemExit(0)


def _befehl():
    """Derselbe Start wie sonst, nur ohne Browserfenster: Die Seite öffnet bei Bedarf
    die Erweiterung."""
    frozen = getattr(sys, "frozen", False)
    programm = wk.startziel(frozen, sys.executable, SKRIPT_DIR)["ziel"]
    return [programm] + ([] if frozen else [os.path.join(SKRIPT_DIR, "youtube_app.py")]) + ["--no-browser"]


def starten(befehl, port=PORT, warten=WARTEN):
    """Läuft das Programm am Ende? Startet es, falls nicht, und wartet auf seinen Port."""
    if _antwortet(port):
        return True
    # Firefox' eigene Angaben (Profil, Absturzmelder) sollen nicht auf einen Browser
    # übergehen, den das Programm später öffnet. Zur PyInstaller-Angabe: neustart.py.
    umgebung = {k: v for k, v in os.environ.items() if not k.upper().startswith(("MOZ_", "XRE_"))}
    umgebung["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        # Ohne eigene Ein- und Ausgabe: Erbte das Programm die Leitung zu Firefox,
        # wartete Firefox auf ihr Ende.
        subprocess.Popen(befehl, close_fds=True, env=umgebung, creationflags=_LOSGELOEST,
                         cwd=os.path.dirname(befehl[0]) or None, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    ende = time.monotonic() + warten
    while time.monotonic() < ende:
        if _antwortet(port):
            return True
        time.sleep(0.2)
    return False


def _antwortet(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def _antworten(daten):
    """Firefox' Format: vier Bytes Länge, dann JSON."""
    text = json.dumps(daten, separators=(",", ":")).encode("utf-8")
    os.write(AUSGABE, struct.pack("=I", len(text)) + text)


if __name__ == "__main__":
    nur_starten()
