# -*- coding: utf-8 -*-
"""Ausgeglichene Kopien (25.12.2026) für Geräte, deren Browser die Lautstärke
nicht setzen lässt: iPhone und iPad. Dort wirkt kein Faktor, also muss die
Datei selbst die richtige Lautstärke haben.

Die Kopie ist eine reine Tonspur (AAC in .m4a, Kopfdaten vorn, damit Spulen ohne
volles Laden geht), um genau die Dezibel verändert, die lautheit.py ausrechnet.
Das Original wird nur gelesen. Gerechnet wird im Hintergrund, eine nach der
anderen; niemand wartet darauf.

Der Name einer Kopie ist ihre Kennung aus Größe, Änderungszeit und Dezibel des
Originals: Ändert sich eins davon, passt die alte Kopie nicht mehr und altert
aus dem Zwischenspeicher. Umbenennen und Verschieben ändern nichts.

Wie lautheit.py: kennt weder Bibliothek noch Oberfläche, importiert
youtube_app nie."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time

import lautheit

OBERGRENZE = 2 * 1024 ** 3          # Bytes; bei 256 kbit/s rund 18 Stunden Musik
PLATZRESERVE = 10 * 1024 ** 3       # Bytes, die auf der Platte frei bleiben
MINDEST_DB = 0.5                    # darunter keine Kopie: zwei Titel liegen dann höchstens 1 LU auseinander
GERADE_BENUTZT_S = 6 * 3600         # so lange weicht eine Kopie nach der letzten Benutzung nicht
WIEDER_NACH_S = 600                 # nach einem Fehlschlag frühestens neu versuchen
WUENSCHE_MAX = 4                    # mehr wartet nicht: Wer schnell weiterschaltet, braucht die alten nicht
FASSUNG = 1                         # erhöhen, wenn anders umgerechnet wird: alle alten Kopien verfallen

_ENDUNG = ".m4a"
_HALB = ".teil"
_KENNUNG = re.compile(r"[0-9a-f]{40}")
_RUHIG = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
_OHNE_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def umrechnen(ffmpeg, pfad, ziel, db):
    """Die erste Tonspur von `pfad` um `db` Dezibel verändert nach `ziel`
    schreiben; True, wenn es geklappt hat.

    Gelesen wird über den geteilten Lesegriff: Umbenennen und Löschen des
    Originals bleiben währenddessen möglich."""
    try:
        griff = lautheit._geteilter_lesegriff(pfad)
    except OSError:
        return False
    try:
        p = subprocess.Popen(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-fd", "0", "-i", "fd:",
             "-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "0", "-map_chapters", "-1",
             "-af", f"volume={db:.2f}dB,aformat=sample_rates=48000|44100",
             "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-f", "ipod", ziel],
            stdin=griff, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=_OHNE_FENSTER | _RUHIG)
    except OSError:
        return False
    finally:
        os.close(griff)
    try:
        return p.wait(timeout=lautheit.ZEITLIMIT_S) == 0
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        return False


def _weg(pfad):
    """Eine eigene Kopie löschen. False, wenn sie gerade ausgeliefert wird."""
    try:
        os.remove(pfad)
        return True
    except OSError:
        return False


class Lautheitskopien:
    """Der Zwischenspeicher und sein Hintergrundlauf. `ordner` und `ffmpeg` sind
    Funktionen wie in lautheit.py, `messwerte` ist deren Lautheit-Objekt,
    `melden(text)` schreibt ins Protokoll."""

    def __init__(self, ordner, ffmpeg, messwerte, melden):
        self._ordner, self._ffmpeg = ordner, ffmpeg
        self._messwerte, self._melden = messwerte, melden
        self._lock = threading.Lock()
        self._wuensche = []                           # das zuletzt Gewünschte steht hinten und kommt zuerst dran
        self._jetzt = None                            # Pfad, an dem gerade gerechnet wird
        self._faden = False
        self._gescheitert = {}                        # (Pfad, Kennung) -> Zeitpunkt

    # ---- Nachsehen
    def kennung(self, pfad):
        """Name der Kopie, die zu diesem Stand der Datei gehört. None ohne Datei,
        ohne Messwert oder wenn sie ohnehin laut genug und leise genug ist."""
        stand, db = lautheit._stand(pfad), self._messwerte.db(pfad)
        if not stand or db is None or abs(db) < MINDEST_DB:
            return None
        return hashlib.sha1(json.dumps([FASSUNG, *stand, db]).encode()).hexdigest()

    def _pfad(self, kennung):
        return os.path.join(self._ordner(), kennung + _ENDUNG)

    def datei(self, kennung):
        """Pfad der fertigen Kopie oder None; sie gilt damit als gerade benutzt."""
        if not _KENNUNG.fullmatch(kennung or ""):
            return None
        pfad = self._pfad(kennung)
        try:
            os.utime(pfad)
        except OSError:
            if not os.path.isfile(pfad):
                return None
        return pfad

    def fertige(self, titel):
        """{Schlüssel: Kennung} für alle (Schlüssel, Pfad), deren Kopie bereitliegt."""
        da = {name[:-len(_ENDUNG)] for name, *_ in self._bestand()}
        if not da:
            return {}
        paare = ((key, self.kennung(pfad)) for key, pfad in titel)
        return {key: k for key, k in paare if k in da}

    # ---- Bestellen
    def bitten(self, pfad):
        """(Kennung der fertigen Kopie oder None, wird sie noch gerechnet?).
        Wartet nie: Was fehlt, entsteht im Hintergrund."""
        k = self.kennung(pfad)
        if k and os.path.isfile(self._pfad(k)):
            return k, False
        if not self._lohnt(pfad, k):
            return None, False
        with self._lock:
            if pfad != self._jetzt:
                if pfad in self._wuensche:
                    self._wuensche.remove(pfad)
                self._wuensche.append(pfad)
                del self._wuensche[:-WUENSCHE_MAX]
            if not self._faden:
                self._faden = True
                threading.Thread(target=self._lauf, name="lautheitskopien", daemon=True).start()
        return None, True

    def _lohnt(self, pfad, k):
        if not os.path.isfile(pfad) or not self._ffmpeg():
            return False
        if k is None and self._messwerte.db(pfad) is not None:
            return False                              # gemessen, und der Unterschied ist zu klein
        seit = self._gescheitert.get((pfad, k))
        return seit is None or time.monotonic() - seit >= WIEDER_NACH_S

    def laeuft(self):
        with self._lock:
            return self._faden

    # ---- Rechnen
    def _lauf(self):
        self._reste_weg()
        while True:
            with self._lock:
                if not self._wuensche:
                    self._faden, self._jetzt = False, None
                    return
                self._jetzt = pfad = self._wuensche.pop()
            vorher = self.kennung(pfad)
            try:
                grund = self._eine(pfad)
            except Exception as e:                    # noqa: BLE001 — ein Titel hält die anderen nie auf
                grund = f"{type(e).__name__}: {e}"
            if grund:
                self._gescheitert[(pfad, vorher)] = time.monotonic()
                self._melden(f"Ausgeglichene Kopie von „{os.path.basename(pfad)}“ nicht angelegt: {grund}")

    def _eine(self, pfad):
        """Eine Kopie anlegen. Rückgabe: Grund des Scheiterns oder None."""
        self._messwerte.holen(pfad, lautheit.ZEITLIMIT_S)
        k = self.kennung(pfad)
        if k is None:
            return "keine Messung möglich" if self._messwerte.db(pfad) is None else None
        ziel = self._pfad(k)
        if os.path.isfile(ziel):
            return None
        if not self._platz(0):
            return "zu wenig Platz auf der Platte"
        halb = ziel + _HALB
        try:
            if not umrechnen(self._ffmpeg(), pfad, halb, self._messwerte.db(pfad)):
                return "ffmpeg konnte die Datei nicht umrechnen"
            if self.kennung(pfad) != k:
                return None                           # währenddessen ersetzt: Der nächste Wunsch rechnet neu
            if not self._platz(os.path.getsize(halb)):
                return "zu wenig Platz im Zwischenspeicher"
            os.replace(halb, ziel)
            return None
        finally:
            _weg(halb)

    # ---- Platz halten
    def _bestand(self):
        """[(Name, Pfad, Größe, zuletzt benutzt)] der eigenen fertigen Kopien;
        Fremdes im Ordner bleibt außen vor und damit unberührt."""
        aus = []
        try:
            with os.scandir(self._ordner()) as eintraege:
                for e in eintraege:
                    if e.name.endswith(_ENDUNG) and _KENNUNG.fullmatch(e.name[:-len(_ENDUNG)]):
                        st = e.stat()
                        aus.append((e.name, e.path, st.st_size, st.st_mtime))
        except OSError:
            pass
        return aus

    def _platz(self, neu):
        """Platz für `neu` weitere Bytes schaffen, das am längsten Unbenutzte
        zuerst. False, wenn es nicht reicht."""
        ordner = self._ordner()
        os.makedirs(ordner, exist_ok=True)
        bestand = sorted(self._bestand(), key=lambda b: b[3])
        summe = sum(b[2] for b in bestand)

        def reicht():
            # `neu` liegt beim zweiten Aufruf schon als halbe Datei auf der Platte
            return summe + neu <= OBERGRENZE and shutil.disk_usage(ordner).free >= PLATZRESERVE
        grenze = time.time() - GERADE_BENUTZT_S
        for _name, pfad, groesse, benutzt in bestand:
            if reicht() or benutzt > grenze:
                break
            if _weg(pfad):
                summe -= groesse
        return reicht()

    def _reste_weg(self):
        """Halbe Dateien eines Laufs, den ein Programmende unterbrochen hat."""
        try:
            namen = os.listdir(self._ordner())
        except OSError:
            return
        for name in namen:
            if name.endswith(_ENDUNG + _HALB) and _KENNUNG.fullmatch(name[:-len(_ENDUNG + _HALB)]):
                _weg(os.path.join(self._ordner(), name))
