# -*- coding: utf-8 -*-
"""Lautstärke in der Datei selbst (26.12.2026).

Der Besitzer: „Die Lieder/Videos sollten direkt nach dem Herunterladen
angeglichen werden, damit beim Rüberziehen direkt alles richtig ankommt.“
lautheit.py regelt nur das Abspielen in der App; auf einem Handy, einem USB-Stick
oder im Auto zählt allein, was in der Datei steht. Es gibt keine zweite Datei:
Der neue Stand entsteht als halbe Datei daneben, wird nachgemessen und ersetzt
erst dann das Original.

MP3: Jeder Tonblock trägt einen Verstärkungswert (global_gain) in Stufen von
rund 1,5 dB. Nur der wird verstellt, der Ton wird nicht neu komprimiert.
Alles andere: Bild, Cover, Untertitel und Kapitel werden kopiert, nur der Ton
wird neu geschrieben, in MP4 als AAC, weil das jedes Handy abspielt.
Leise mit lauten Spitzen: Ein Begrenzer fängt die Spitzen ab, damit auch
solche Titel den gemeinsamen Wert erreichen (Besitzer: „für alles angeglichen“).
Beim Abspielen geht das nicht, dort bleiben sie leiser. Nur dafür wird auch
eine MP3 neu komprimiert.

Der Bezug ist derselbe wie in lautheit.py: -14 LUFS im Mittel über den Titel.
Eine angeglichene Datei hat danach rund 0 dB Abstand, die App regelt beim
Abspielen also nichts doppelt.
Kennt weder Bibliothek noch Oberfläche und importiert youtube_app nie."""
import hashlib
import math
import mmap
import os
import shutil
import subprocess
import time

import lautheit

HALB = ".laut.teil"                 # keine Medienendung: Ein Rest gelangt nie in die Bibliothek
MINDEST_DB = 0.5                    # darunter hört es niemand, dafür wird kein Ton neu geschrieben
STUFE_DB = 20 * math.log10(2) / 4   # eine Stufe global_gain: Faktor 2^(1/4)
ABWEICHUNG_DB = 1.0                 # so weit darf das Ergebnis vom Gewollten abliegen
BEGRENZT_DBFS = -2.0                # hier fängt der Begrenzer; 1 dB Luft für das Komprimieren danach
DURCHGAENGE = 3                     # der Begrenzer nimmt etwas Lautheit weg: nachlegen
# Endung -> (ffmpeg-Format, Angaben für den Ton); was hier fehlt, bleibt unverändert
_AAC = ("-c:a", "aac", "-b:a", "256k")
NEU_SCHREIBEN = {".mp4": ("mp4", (*_AAC, "-movflags", "+faststart")),
                 ".m4a": ("ipod", (*_AAC, "-movflags", "+faststart")),
                 ".mkv": ("matroska", _AAC), ".webm": ("webm", ("-c:a", "libopus", "-b:a", "192k")),
                 ".mp3": ("mp3", ("-c:a", "libmp3lame", "-q:a", "0", "-map", "-0:v", "-id3v2_version", "0"))}

_OHNE_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_RUHIG = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)


class NichtMoeglich(Exception):
    """Die Datei ließ sich nicht angleichen und ist unverändert."""


class Abgebrochen(Exception):
    """Der Nutzer hat angehalten; die Datei ist unverändert."""


# ---------------------------------------------------------------- MP3

_BITRATEN = {3: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),     # MPEG 1
             2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}         # MPEG 2 und 2.5
_ABTASTRATEN = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}
_ANHAENGE = (b"TAG", b"APETAGEX", b"LYRICSBEGIN", b"ID3")


def _crc16(daten):
    """Prüfsumme eines MP3-Rahmens (CRC-16, Polynom 0x8005, Start 0xFFFF)."""
    crc = 0xFFFF
    for b in daten:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x8005 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def _tonbeginn(daten):
    """Wo der Ton anfängt: hinter allen ID3v2-Blöcken (Titel, Cover)."""
    pos = 0
    while daten[pos:pos + 3] == b"ID3" and len(daten) >= pos + 10:
        a, b, c, d = daten[pos + 6:pos + 10]
        pos += 10 + (a << 21 | b << 14 | c << 7 | d) + (10 if daten[pos + 5] & 0x10 else 0)
    return pos


def _rahmen(kopf):
    """(Länge, Fassung, Abtastrate, einkanalig, mit Prüfsumme) oder None, wenn
    dort kein MP3-Rahmen beginnt."""
    if len(kopf) < 4 or kopf[0] != 0xFF or kopf[1] & 0xE0 != 0xE0:
        return None
    fassung, schicht = kopf[1] >> 3 & 3, kopf[1] >> 1 & 3
    rate, takt = kopf[2] >> 4, kopf[2] >> 2 & 3
    if fassung == 1 or schicht != 1 or rate in (0, 15) or takt == 3:
        return None
    hz = _ABTASTRATEN[fassung][takt]
    kbit = _BITRATEN[3 if fassung == 3 else 2][rate]
    laenge = (144 if fassung == 3 else 72) * kbit * 1000 // hz + (kopf[2] >> 1 & 1)
    return laenge, fassung, hz, kopf[3] >> 6 == 3, not kopf[1] & 1


def _mp3_verstellen(daten, stufen):
    """global_gain aller Tonblöcke in `daten` (veränderbar) um `stufen` ändern."""
    pos, ende, erster, art = _tonbeginn(daten), len(daten), True, None
    while pos < ende:
        r = _rahmen(daten[pos:pos + 4])
        if r is None or (art and r[1:4] != art):
            rest = daten[pos:] if ende - pos < 1 << 20 else b"zu lang"
            if art and (rest.startswith(_ANHAENGE) or not any(rest)):
                return                                # Anhang oder Nullen hinter dem letzten Ton
            raise NichtMoeglich("die MP3 enthält Fremdes zwischen den Tonblöcken")
        laenge, fassung, _hz, mono, crc = r
        art = r[1:4]
        neu = fassung == 3
        kanaele, breite = 1 if mono else 2, 59 if neu else 63
        groesse = (17 if mono else 32) if neu else (9 if mono else 17)
        ab = pos + 4 + (2 if crc else 0)
        if ab + groesse > ende:
            return                                    # abgeschnittener letzter Rahmen
        # Der erste Rahmen kann statt Ton das Inhaltsverzeichnis tragen
        if not (erster and (daten[ab + groesse:ab + groesse + 4] in (b"Xing", b"Info")
                            or daten[pos + 36:pos + 40] == b"VBRI")):
            seite = daten[ab:ab + groesse]
            bits = int.from_bytes(seite, "big")
            vorn = (9 + (5 if mono else 3) + 4 * kanaele) if neu else (8 + kanaele)
            for i in range((2 if neu else 1) * kanaele):
                hinten = groesse * 8 - vorn - i * breite - 29    # Bits hinter dem Verstärkungswert
                wert = bits >> hinten & 0xFF
                if bits >> hinten + 17 & 0xFFF:                  # 0 = Block ohne Ton
                    bits += max(0, min(255, wert + stufen)) - wert << hinten
            frisch = bits.to_bytes(groesse, "big")
            if frisch != seite:
                daten[ab:ab + groesse] = frisch
                if crc:
                    daten[ab - 2:ab] = _crc16(daten[pos + 2:pos + 4] + frisch).to_bytes(2, "big")
        erster = False
        pos += laenge


def mp3_verstellen(pfad, stufen):
    """Die MP3 an Ort und Stelle um `stufen` mal 1,5 dB lauter oder leiser stellen."""
    with open(pfad, "r+b") as f, mmap.mmap(f.fileno(), 0) as daten:
        _mp3_verstellen(daten, stufen)


# -------------------------------------------------------- alles andere

def _kennungen_uebernehmen(quelle, ziel):
    """Titel, Cover, Kapitel und Links einer MP3 Byte für Byte vor den neuen Ton:
    ffmpeg schriebe sie um (Datum nur noch als Jahr, Link in einem anderen Feld)."""
    with os.fdopen(lautheit._geteilter_lesegriff(quelle), "rb") as f:
        alt = f.read()
    with open(ziel, "rb") as f:
        neu = f.read()
    with open(ziel, "wb") as f:
        f.write(alt[:_tonbeginn(alt)])
        f.write(neu[_tonbeginn(neu):])
        if alt[-128:].startswith(b"TAG"):             # ID3v1 steht am Ende
            f.write(alt[-128:])


def _ton_neu_schreiben(ffmpeg, quelle, ziel, db, grenze, abbruch):
    """`quelle` nach `ziel`: Ton um `db` verändert, alles übrige kopiert. Mit
    `grenze` (dBFS) fängt ein Begrenzer die Spitzen dort ab."""
    form, ton = NEU_SCHREIBEN[os.path.splitext(quelle)[1].lower()]
    filter_ = f"volume={db:.2f}dB"
    if grenze is not None:
        filter_ += f",alimiter=limit={10 ** (grenze / 20):.4f}:level=false:latency=true"
    griff = lautheit._geteilter_lesegriff(quelle)
    try:
        p = subprocess.Popen(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-xerror", "-y", "-fd", "0", "-i", "fd:",
             # Kapitel schreibt ffmpeg selbst neu; als Datenspur kopiert, scheitert MP4 daran
             "-map", "0", "-map", "-0:d", "-map_metadata", "0", "-map_chapters", "0",
             "-c", "copy", *ton, "-filter:a", filter_, "-f", form, ziel],
            stdin=griff, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=_OHNE_FENSTER | _RUHIG)
    finally:
        os.close(griff)
    schluss = time.monotonic() + lautheit.ZEITLIMIT_S
    while True:
        try:
            fehler = p.communicate(timeout=0.3)[1]
            break
        except subprocess.TimeoutExpired:
            if abbruch() or time.monotonic() > schluss:
                p.kill()
                p.communicate()
                if time.monotonic() > schluss:
                    raise NichtMoeglich("das Umrechnen dauert zu lange") from None
                raise Abgebrochen() from None
    if p.returncode:
        zeilen = fehler.decode("utf-8", "replace").strip().splitlines()
        raise NichtMoeglich("ffmpeg: " + (zeilen[-1] if zeilen else f"Fehler {p.returncode}"))
    if form == "mp3":
        _kennungen_uebernehmen(quelle, ziel)


# ------------------------------------------------------------ der Ablauf

def angleichen(ffmpeg, pfad, ersetzen=os.replace, abbruch=lambda: False):
    """Die Datei auf den gemeinsamen Bezug bringen. Rückgabe: geänderte Dezibel,
    0.0, wenn nichts zu tun war. Scheitert etwas, ist die Datei unverändert
    (NichtMoeglich, Abgebrochen)."""
    try:
        return _angleichen(ffmpeg, pfad, ersetzen, abbruch)
    except OSError as e:
        raise NichtMoeglich(f"{type(e).__name__}: {e.strerror or e}") from e


def _angleichen(ffmpeg, pfad, ersetzen, abbruch):
    mp3 = pfad.lower().endswith(".mp3")
    if not mp3 and os.path.splitext(pfad)[1].lower() not in NEU_SCHREIBEN:
        raise NichtMoeglich("dieses Dateiformat wird nicht angeglichen")
    vorher = lautheit.messen(ffmpeg, pfad)
    if vorher is None:
        raise NichtMoeglich("keine Messung möglich")
    if vorher["lufs"] is None or vorher["lufs"] <= lautheit.STILLE_LUFS:
        return 0.0                                    # ohne Ton oder Stille
    db = min(lautheit.BEZUG_LUFS - vorher["lufs"], lautheit.MAX_DB)
    if abs(db) < (STUFE_DB / 2 if mp3 else MINDEST_DB):
        return 0.0
    # Eine halbe Stufe über dem Grenzwert übersteuert noch nichts und erspart
    # der MP3 das neue Komprimieren.
    begrenzen = db > 0 and vorher["spitze"] + db > lautheit.SPITZE_DBTP + (STUFE_DB / 2 if mp3 else 0)
    if abbruch():
        raise Abgebrochen()
    # Kurzer Name: Der Pfad wird nie länger als der eines üblichen Titels
    halb = os.path.join(os.path.dirname(pfad),
                        hashlib.sha1(os.path.basename(pfad).encode("utf-8")).hexdigest()[:16] + HALB)
    try:
        if mp3 and not begrenzen:
            stufen = round(db / STUFE_DB)
            db = stufen * STUFE_DB
            with os.fdopen(lautheit._geteilter_lesegriff(pfad), "rb") as von, open(halb, "wb") as nach:
                shutil.copyfileobj(von, nach, 1 << 20)
            mp3_verstellen(halb, stufen)
            nachher = lautheit.messen(ffmpeg, halb)
        else:
            mehr, grenze = 0.0, BEGRENZT_DBFS if begrenzen else None
            for _ in range(DURCHGAENGE):
                _ton_neu_schreiben(ffmpeg, pfad, halb, db + mehr, grenze, abbruch)
                nachher = lautheit.messen(ffmpeg, halb)
                if not begrenzen or not nachher or nachher["lufs"] is None:
                    break
                fehlt = vorher["lufs"] + db - nachher["lufs"]
                zu_hoch = nachher["spitze"] > 0       # das Komprimieren hob die Spitzen wieder an
                if abs(fehlt) < MINDEST_DB / 2 and not zu_hoch:
                    break
                mehr += fehlt
                if zu_hoch:
                    grenze -= nachher["spitze"] - lautheit.SPITZE_DBTP
        if not nachher or nachher["lufs"] is None or (
                abs(nachher["lufs"] - vorher["lufs"] - db) > ABWEICHUNG_DB):
            raise NichtMoeglich("das Ergebnis klang nicht wie gewollt")
        if abbruch():
            raise Abgebrochen()
        ersetzen(halb, pfad)
        return round(db, 2)
    finally:
        try:
            os.remove(halb)
        except OSError:
            pass
