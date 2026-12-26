# -*- coding: utf-8 -*-
"""Lautstärke angleichen (12.12.2026): wie laut ist eine Datei, und wie viel
Dezibel fehlen ihr zum gemeinsamen Bezug?

Jede Datei wird EINMAL mit ffmpeg gemessen (EBU R 128: integrierte Lautheit und
True Peak) und das Ergebnis mit Größe und Änderungszeit gemerkt. Beim Abspielen
wird nur noch gerechnet, der Faktor steht also vor dem ersten Ton fest. Die
Musikdateien werden ausschließlich gelesen.

Bezug -14 LUFS, so laut wie Spotify und YouTube (Entscheid des Besitzers,
26.12.2026; bis 1.4.9 waren es -18 wie in SyncFindus). Verstärkt wird nur, bis die Spitze -1 dBTP erreicht.

Reine Logik samt ffmpeg-Aufruf; kennt weder Bibliothek noch Oberfläche und
importiert youtube_app nie."""
import collections
import math
import os
import re
import subprocess
import threading
import time

import json_ablage as ablage

BEZUG_LUFS = -14.0
SPITZE_DBTP = -1.0
MAX_DB = 24.0                       # Grenzen für Verstärkung und Stille wie in SyncFindus
STILLE_LUFS = -60.0                 # leiser ist Stille: nichts zu verstärken
FASSUNG = 1
ZEITLIMIT_S = 1800
SPEICHERN_ALLE_S = 5.0

_HINTERGRUND = getattr(subprocess, "IDLE_PRIORITY_CLASS", 0)
_OHNE_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def angleich_db(lufs, spitze):
    """Dezibel bis zum Bezug; 0.0 ohne Ton, bei Stille und wenn keine Luft nach oben ist."""
    if lufs is None or spitze is None or not math.isfinite(lufs) or lufs <= STILLE_LUFS:
        return 0.0
    db = BEZUG_LUFS - lufs
    if db > 0:
        db = max(0.0, min(db, SPITZE_DBTP - spitze, MAX_DB))
    return round(db, 2)


def _geteilter_lesegriff(pfad):
    """Lesend öffnen, ohne Umbenennen und Löschen zu sperren. Gemessen
    12.12.2026: Öffnet ffmpeg die Datei selbst, scheitern beide mit WinError 32,
    und genau das tut die App direkt nach dem Laden (Namens-Schema)."""
    if os.name == "nt":
        return ablage._json_lesegriff(pfad, os.O_RDONLY | os.O_BINARY)
    return os.open(pfad, os.O_RDONLY)


def messen(ffmpeg, pfad, hintergrund=False):
    """{"lufs", "spitze"} der ersten Tonspur, beide None bei einer Datei ohne
    Ton; None, wenn die Messung scheitert.

    dualmono: Ein Player gibt Mono auf beide Lautsprecher, das klingt 3 LU
    lauter, als ebur128 eine einzelne Spur zählt."""
    try:
        griff = _geteilter_lesegriff(pfad)
    except OSError:
        return None
    try:
        p = subprocess.Popen(
            [ffmpeg, "-hide_banner", "-nostats", "-threads", "1", "-fd", "0", "-i", "fd:",
             "-map", "0:a:0", "-vn", "-sn", "-dn",
             "-af", "ebur128=peak=true:dualmono=true:framelog=verbose", "-f", "null", "-"],
            stdin=griff, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=_OHNE_FENSTER | (_HINTERGRUND if hintergrund else 0))
    except OSError:
        return None
    finally:
        os.close(griff)
    try:
        text = p.communicate(timeout=ZEITLIMIT_S)[1].decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        return None
    if p.returncode:
        return {"lufs": None, "spitze": None} if "matches no streams" in text else None
    # Nur die Zusammenfassung am Ende zählt; davor stehen Angaben je Abschnitt.
    ende = text.rpartition("Summary:")[2]
    i = re.search(r"\bI:\s*(-?[\d.]+|-?inf|nan)\s*LUFS", ende)
    s = re.search(r"\bPeak:\s*(-?[\d.]+|-?inf|nan)\s*dBFS", ende)
    if not (i and s):
        return None
    lufs, spitze = float(i.group(1)), float(s.group(1))
    if not (math.isfinite(lufs) and math.isfinite(spitze)):
        return {"lufs": None, "spitze": None}         # digitale Stille
    return {"lufs": lufs, "spitze": spitze}


def _k(pfad):
    return os.path.normcase(os.path.abspath(pfad))


def _stand(pfad):
    """(Größe, Änderungszeit) oder None, wenn die Datei fehlt."""
    try:
        st = os.stat(pfad)
    except OSError:
        return None
    return st.st_size, st.st_mtime_ns


class Lautheit:
    """Gemerkte Messwerte und der Hintergrundlauf. `datei` und `ffmpeg` sind
    Funktionen: der Ort steht erst zur Laufzeit fest, und ffmpeg kann fehlen.

    Der Lauf ist ein einzelner Faden, der nur lebt, solange etwas zu messen ist
    (kein Dauerprozess). Was jetzt spielen soll, misst `holen` daneben."""

    def __init__(self, datei, ffmpeg):
        self._datei, self._ffmpeg = datei, ffmpeg
        self._lock = threading.Condition(threading.RLock())
        self._werte = None                            # normierter Pfad -> Eintrag
        self._nach_stand = {}                         # (Größe, Zeit) -> Eintrag: übersteht Umbenennen
        self._schlange = collections.deque()
        self._messen = set()                          # normierte Pfade, die gerade gemessen werden
        self._gleich = set()                          # von `holen` gestartet, noch nicht in _messen
        self._gescheitert = {}                        # normierter Pfad -> Stand, nur bis zum Neustart
        self._faden = False
        self._offen = False                           # ungespeicherte Werte
        self._gespeichert = 0.0
        self._schreib_lock = threading.Lock()

    # ---- Lesen
    def _laden(self):
        if self._werte is not None:
            return
        self._werte = {}
        roh = ablage.json_laden(self._datei(), {})
        werte = roh.get("werte") if isinstance(roh, dict) and roh.get("fassung") == FASSUNG else None
        for k, e in (werte.items() if isinstance(werte, dict) else ()):
            if isinstance(e, dict) and {"groesse", "mtime", "lufs", "spitze"} <= set(e):
                self._eintragen(k, e)

    def _eintragen(self, k, e):
        self._werte[k] = e
        self._nach_stand[(e["groesse"], e["mtime"])] = e

    def _eintrag(self, pfad):
        """(Eintrag, gilt er für genau diesen Stand der Datei?)"""
        stand = _stand(pfad)
        with self._lock:
            self._laden()
            e = self._nach_stand.get(stand)
            return (e, True) if e else (self._werte.get(_k(pfad)), False)

    def frisch(self, pfad):
        return self._eintrag(pfad)[1]

    def db(self, pfad):
        """Dezibel für diese Datei oder None. Ein Wert von vor einer Änderung
        gilt weiter, bis neu gemessen ist: Meist wurden nur Tags geschrieben."""
        e = self._eintrag(pfad)[0]
        return angleich_db(e["lufs"], e["spitze"]) if e else None

    # ---- Messen
    def _offen_ist(self, pfad):
        """Fehlt zu diesem Stand der Datei ein Ergebnis, und ist ein Versuch sinnvoll?"""
        stand = _stand(pfad)
        return bool(stand and not self.frisch(pfad) and self._gescheitert.get(_k(pfad)) != stand
                    and self._ffmpeg())

    def _eine(self, pfad, hintergrund):
        """Eine Datei messen und merken. Misst sie schon jemand, auf ihn warten."""
        k = _k(pfad)
        with self._lock:
            self._gleich.discard(k)
            self._lock.notify_all()
            if k in self._messen:
                while k in self._messen:
                    self._lock.wait()
                return
            if not self._offen_ist(pfad):
                return
            self._messen.add(k)
        stand = _stand(pfad)                          # VOR dem Messen: wird währenddessen ersetzt, gilt er nicht
        erg = None
        try:
            erg = messen(self._ffmpeg(), pfad, hintergrund)
        finally:
            with self._lock:
                self._messen.discard(k)
                if erg and stand:
                    self._eintragen(k, {"groesse": stand[0], "mtime": stand[1], **erg})
                    self._offen = True
                elif stand:
                    self._gescheitert[k] = stand
                self._lock.notify_all()

    def anstossen(self, pfade):
        """Fehlende Messungen im Hintergrund nachholen, eine nach der anderen."""
        with self._lock:
            wartend = {_k(p) for p in self._schlange}
            for p in pfade:
                if _k(p) not in wartend and self._offen_ist(p):
                    self._schlange.append(p)
                    wartend.add(_k(p))
            if not self._schlange or self._faden:
                return
            self._faden = True
        threading.Thread(target=self._lauf, name="lautheit", daemon=True).start()

    def _lauf(self):
        while True:
            with self._lock:
                pfad = self._schlange.popleft() if self._schlange else None
            try:
                if pfad:
                    self._eine(pfad, hintergrund=True)
                self._speichern(sofort=not pfad)
            except Exception:                         # noqa: BLE001 — eine Datei hält die anderen nie auf
                pass
            with self._lock:
                if not pfad and not self._schlange:   # erst gespeichert, dann fertig
                    self._faden = False
                    return

    def holen(self, pfad, warten):
        """(Dezibel oder None, wird noch gemessen?) für den Titel, der jetzt
        spielen soll: misst sofort, neben dem Hintergrundlauf her, und wartet
        höchstens `warten` Sekunden."""
        if self.db(pfad) is not None:
            self.anstossen([pfad])                    # nach einer Änderung in Ruhe nachmessen
            return self.db(pfad), False
        if not self._offen_ist(pfad):
            return None, False

        k = _k(pfad)

        def lauf():
            self._eine(pfad, hintergrund=False)
            self._speichern(sofort=True)
        with self._lock:
            if k not in self._messen and k not in self._gleich:
                self._gleich.add(k)
                threading.Thread(target=lauf, name="lautheit-jetzt", daemon=True).start()
            unterwegs = lambda: k in self._messen or k in self._gleich  # noqa: E731
            self._lock.wait_for(lambda: not unterwegs(), warten)
            return self.db(pfad), unterwegs()

    def laeuft(self):
        with self._lock:
            return self._faden or bool(self._messen)

    # ---- Merken
    def _speichern(self, sofort=False):
        """Gesammelt schreiben: bei vielen Dateien nicht nach jeder einzelnen."""
        with self._schreib_lock:
            with self._lock:
                if not self._offen or not (sofort or time.monotonic() - self._gespeichert > SPEICHERN_ALLE_S):
                    return
                daten = {"fassung": FASSUNG, "werte": dict(self._werte)}
                self._offen = False
                self._gespeichert = time.monotonic()
            if not ablage.json_schreiben(self._datei(), daten):
                with self._lock:
                    self._offen = True                # beim nächsten Mal wieder versuchen
