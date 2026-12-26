# -*- coding: utf-8 -*-
"""Lautstärke angleichen (12.12.2026): Messung, Merken und Faktor.

Gemessen wird mit dem beiliegenden ffmpeg an Testtönen, die der Test selbst
erzeugt; nichts davon geht in die Bibliothek. Die Anwendung in der Oberfläche
prüft test_lautheit_oberflaeche.py."""
import json
import math
import os
import subprocess
import sys
import threading
import time

import pytest

SYSTEM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SYSTEM not in sys.path:
    sys.path.insert(0, SYSTEM)

import lautheit  # noqa: E402
import youtube_app  # noqa: E402

FFMPEG = os.path.join(SYSTEM, "bin", "ffmpeg.exe")
braucht_ffmpeg = pytest.mark.skipif(not os.path.exists(FFMPEG), reason="System/bin ohne ffmpeg")


def ton(pfad, db=0.0, sekunden=4, kanaele=2, zusatz=()):
    """Rosa Rauschen mit festem Startwert; `db` verschiebt den Pegel genau."""
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"anoisesrc=color=pink:seed=3:duration={sekunden}:sample_rate=48000,"
                    f"pan=mono|c0=c0,volume={db}dB", "-ac", str(kanaele), *zusatz, str(pfad)],
                   check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return str(pfad)


def speicher(tmp_path, ffmpeg=FFMPEG):
    return lautheit.Lautheit(lambda: str(tmp_path / "lautheit.json"), lambda: ffmpeg)


def warten(bedingung, sekunden=20):
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.02)
    return False


# ------------------------------------------------------------------ Faktor

@pytest.mark.parametrize("lufs, spitze, db", [
    (-6.2, 0.5, -7.8),           # laut: volle Absenkung, die Spitze spielt keine Rolle
    (-14.0, -3.0, 0.0),          # schon auf dem Bezug: so laut wie Spotify und YouTube
    (-26.0, -20.0, 12.0),        # leise mit Luft: ganz auf den Bezug
    (-26.0, -5.0, 4.0),          # leise mit wenig Luft: nur bis -1 dBTP
    (-26.0, -0.5, 0.0),          # Spitze schon über -1: nie verstärken, aber auch nicht leiser machen
    (-55.0, -40.0, 24.0),        # höchstens +24 dB
    (-60.0, -30.0, 0.0),         # so leise ist Stille
    (float("-inf"), float("-inf"), 0.0),   # Stille
    (-70.0, -70.0, 0.0),         # Stille nach ebur128
    (None, None, 0.0),           # Datei ohne Ton
])
def test_faktor_bezug_und_spitze(lufs, spitze, db):
    assert lautheit.angleich_db(lufs, spitze) == pytest.approx(db, abs=0.01)


# ----------------------------------------------------------------- Messung

@braucht_ffmpeg
def test_messung_trifft_den_abstand_zweier_dateien(tmp_path):
    laut = lautheit.messen(FFMPEG, ton(tmp_path / "laut.wav", -3))
    leise = lautheit.messen(FFMPEG, ton(tmp_path / "leise.wav", -18))
    assert laut["lufs"] - leise["lufs"] == pytest.approx(15, abs=0.2)
    assert laut["spitze"] - leise["spitze"] == pytest.approx(15, abs=0.2)


@braucht_ffmpeg
def test_mono_zaehlt_wie_es_klingt(tmp_path):
    """Ein Player gibt Mono auf beide Lautsprecher: gleich laut wie dasselbe in Stereo."""
    mono = lautheit.messen(FFMPEG, ton(tmp_path / "m.wav", -10, kanaele=1))
    stereo = ton(tmp_path / "s.wav", -10, kanaele=1)
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", stereo, "-af", "pan=stereo|c0=c0|c1=c0",
                    str(tmp_path / "s2.wav")], check=True)
    assert mono["lufs"] == pytest.approx(lautheit.messen(FFMPEG, str(tmp_path / "s2.wav"))["lufs"], abs=0.2)


@braucht_ffmpeg
def test_datei_ohne_ton_und_kaputte_datei(tmp_path):
    stumm = tmp_path / "bild.mp4"
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=s=64x64:d=1",
                    str(stumm)], check=True)
    assert lautheit.messen(FFMPEG, str(stumm)) == {"lufs": None, "spitze": None}
    kaputt = tmp_path / "kaputt.mp3"
    kaputt.write_bytes(b"kein Ton" * 500)
    assert lautheit.messen(FFMPEG, str(kaputt)) is None
    assert lautheit.messen(FFMPEG, str(tmp_path / "fehlt.mp3")) is None


@braucht_ffmpeg
def test_messung_haelt_umbenennen_und_loeschen_nicht_auf(tmp_path):
    """Nach dem Laden wird automatisch umbenannt: die Messung darf die Datei nicht sperren."""
    datei = ton(tmp_path / "a.m4a", sekunden=900, zusatz=("-c:a", "aac"))
    erg = []
    f = threading.Thread(target=lambda: erg.append(lautheit.messen(FFMPEG, datei)))
    f.start()
    time.sleep(0.4)
    assert f.is_alive(), "die Messung war schon fertig, der Test prüft so nichts"
    os.rename(datei, str(tmp_path / "b.m4a"))
    os.remove(str(tmp_path / "b.m4a"))
    f.join(30)
    assert erg[0]["lufs"] is not None


# ------------------------------------------------------------------ Merken

@braucht_ffmpeg
def test_hintergrund_misst_jede_datei_einmal_und_merkt_es(tmp_path, monkeypatch):
    dateien = [ton(tmp_path / f"{i}.wav", -3 * i) for i in range(1, 4)]
    gemessen = []
    echt = lautheit.messen
    monkeypatch.setattr(lautheit, "messen", lambda ff, p, *a, **k: gemessen.append(p) or echt(ff, p, *a, **k))
    s = speicher(tmp_path)
    s.anstossen(dateien)
    s.anstossen(dateien)                              # doppelt angestoßen: trotzdem einmal
    assert warten(lambda: not s.laeuft())
    assert sorted(gemessen) == sorted(dateien)
    werte = [s.db(p) for p in dateien]
    assert werte[1] - werte[0] == pytest.approx(3, abs=0.2)

    neu = speicher(tmp_path)                          # Neustart: aus der Datei, ohne Messung
    neu.anstossen(dateien)
    assert warten(lambda: not neu.laeuft())
    assert [neu.db(p) for p in dateien] == werte and len(gemessen) == 3


@braucht_ffmpeg
def test_geaenderte_datei_wird_neu_gemessen(tmp_path):
    p = ton(tmp_path / "x.wav", -3)
    s = speicher(tmp_path)
    s.anstossen([p])
    assert warten(lambda: not s.laeuft())
    alt = s.db(p)
    ton(p, -13, sekunden=5)
    assert not s.frisch(p)
    assert s.db(p) == alt, "bis zur neuen Messung gilt der alte Wert (meist wurden nur Tags geschrieben)"
    s.anstossen([p])
    assert warten(lambda: not s.laeuft())
    assert s.frisch(p) and s.db(p) - alt == pytest.approx(10, abs=0.3)


@braucht_ffmpeg
def test_umbenannte_datei_behaelt_ihren_wert(tmp_path):
    p = ton(tmp_path / "Titel [abc].wav", -3)
    s = speicher(tmp_path)
    s.anstossen([p])
    assert warten(lambda: not s.laeuft())
    neu = str(tmp_path / "Titel.wav")
    os.rename(p, neu)
    assert s.frisch(neu) and s.db(neu) == s.db(p)


@braucht_ffmpeg
def test_holen_misst_sofort_statt_hinter_der_schlange(tmp_path, monkeypatch):
    """Der Titel, der jetzt spielen soll, wartet nicht auf den Hintergrundlauf."""
    p = ton(tmp_path / "jetzt.wav", -3)
    lang = str(tmp_path / "lang.wav")
    (tmp_path / "lang.wav").write_bytes(b"x")
    tor = threading.Event()
    echt = lautheit.messen
    monkeypatch.setattr(lautheit, "messen",
                        lambda ff, q, *a, **k: (tor.wait(20), None)[1] if q == lang else echt(ff, q, *a, **k))
    s = speicher(tmp_path)
    s.anstossen([lang, p])
    try:
        db, laeuft = s.holen(p, 15)
        assert db is not None and not laeuft
        assert s.holen(lang, 0.1) == (None, True), "dauert länger als die Wartezeit: kein Wert, aber unterwegs"
    finally:
        tor.set()
    assert warten(lambda: not s.laeuft())
    assert s.holen(lang, 5) == (None, False), "nicht messbar: nicht in jedem Aufruf erneut versuchen"


def test_ohne_ffmpeg_keine_messung_und_kein_fehler(tmp_path):
    p = tmp_path / "x.mp3"
    p.write_bytes(b"x")
    s = speicher(tmp_path, ffmpeg=None)
    s.anstossen([str(p)])
    assert warten(lambda: not s.laeuft())
    assert s.holen(str(p), 1) == (None, False)
    assert not (tmp_path / "lautheit.json").exists()


def test_kaputte_merkdatei_heisst_neu_messen(tmp_path):
    (tmp_path / "lautheit.json").write_text("{kaputt", encoding="utf-8")
    assert speicher(tmp_path).db(str(tmp_path / "x.mp3")) is None
    (tmp_path / "lautheit.json").write_text('{"fassung":1,"werte":{"x":5}}', encoding="utf-8")
    assert speicher(tmp_path).db(str(tmp_path / "x.mp3")) is None


@braucht_ffmpeg
def test_tags_schreiben_ersetzt_die_datei_auch_waehrend_der_messung(tmp_path):
    """Auto-Tagging ersetzt die Datei kurz nach dem Laden; os.replace scheitert an einer laufenden Messung."""
    p = ton(tmp_path / "a.m4a", sekunden=900, zusatz=("-c:a", "aac"))
    neu = ton(tmp_path / "neu.m4a", -20, zusatz=("-c:a", "aac"))
    groesse = os.path.getsize(neu)
    s = speicher(tmp_path)
    s.anstossen([p])
    time.sleep(0.4)
    assert s.laeuft(), "die Messung war schon fertig, der Test prüft so nichts"
    youtube_app._medien_ersetzen(neu, p)
    assert os.path.getsize(p) == groesse and not os.path.exists(neu)
    assert warten(lambda: not s.laeuft())
    assert not s.frisch(p), "gemessen wurde die alte Fassung"
    s.anstossen([p])
    assert warten(lambda: not s.laeuft())
    assert s.frisch(p) and s.db(p) > 0


def test_alle_die_mediendateien_ersetzen_nehmen_diesen_weg():
    import inspect
    for f in (youtube_app._tags_in_datei, youtube_app._cover_in_datei, youtube_app.metadaten_backfill):
        quelle = inspect.getsource(f)
        assert "_medien_ersetzen(tmp, pfad)" in quelle and "os.replace(tmp" not in quelle, f.__name__


# ----------------------------------------------------------- im Programm

def _eintrag(pfad, key="abcdefghijk|audio"):
    youtube_app._geladen[key] = {"pfad": pfad, "name": os.path.basename(pfad), "titel": "T"}
    return key


@braucht_ffmpeg
def test_server_nennt_den_wert_je_titel(tmp_path):
    key = _eintrag(ton(tmp_path / "a.wav", 3))
    d = youtube_app.lautheit_holen(key, 15)
    assert d["id"] == key and d["db"] < 0 and d["laeuft"] is False
    assert youtube_app.lautheit_werte() == {key: d["db"]}
    assert youtube_app.lautheit_holen("gibtesnicht|audio", 1) == {
        "id": "gibtesnicht|audio", "db": None, "laeuft": False}
    assert warten(lambda: os.path.exists(youtube_app.LAUTHEIT_PFAD))
    with open(youtube_app.LAUTHEIT_PFAD, encoding="utf-8") as f:
        assert len(json.load(f)["werte"]) == 1


@braucht_ffmpeg
def test_werte_stossen_fehlende_messungen_an(tmp_path):
    key = _eintrag(ton(tmp_path / "a.wav", -3))
    assert youtube_app.lautheit_werte() == {}
    assert warten(lambda: key in youtube_app.lautheit_werte())


@braucht_ffmpeg
def test_neue_datei_wird_direkt_nach_dem_laden_gemessen(tmp_path):
    pfad = ton(tmp_path / "neu.wav", -3)
    item = {"url": "https://www.youtube.com/watch?v=abcdefghijk", "qualitaet": "audio", "datei": pfad}
    youtube_app.geladen_merken(item)
    youtube_app.lautheit_nach_download(item)
    assert warten(lambda: youtube_app._lautheit.frisch(pfad))


def test_download_ruft_die_messung_auf():
    import inspect
    assert "lautheit_nach_download(item)" in inspect.getsource(youtube_app._download_lauf)


def test_faktor_und_dezibel_passen_zusammen():
    assert 10 ** (lautheit.angleich_db(-8, -1) / 20) == pytest.approx(math.sqrt(0.2512), abs=0.001)
