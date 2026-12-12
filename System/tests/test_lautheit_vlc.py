# -*- coding: utf-8 -*-
"""Lautstärke angleichen am Gerät VLC (12.12.2026).

VLC bekommt den Faktor als Vorverstärkung seines Equalizers, VOR play(). Die
Lautstärke (audio_set_volume) bleibt allein der Regler des Nutzers: Sie wirkt
erst, wenn der Tonausgang steht, also nach dem ersten Ton. Der echte VLC ist am
Ende mit gemessen (Ausgabe in eine Datei, kein Ton)."""
import os
import subprocess
import sys
import time

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import lautheit  # noqa: E402
import test_medien_smtc  # noqa: E402
import youtube_app as app  # noqa: E402
from test_lautheit import FFMPEG, braucht_ffmpeg, ton  # noqa: E402

vlc_attrappe = test_medien_smtc.vlc_attrappe          # Fixture


class FakeEq:
    def __init__(self):
        self.preamp = None
        self.frei = False

    def set_preamp(self, db):
        self.preamp = db

    def release(self):
        self.frei = True


@pytest.fixture
def vlc(vlc_attrappe, monkeypatch):
    """Attrappe mit Equalizer; `rufe` hält die Reihenfolge fest (None = kein Equalizer)."""
    vlc_attrappe.AudioEqualizer = FakeEq
    monkeypatch.setattr(vlc_attrappe.Spieler, "set_equalizer",
                        lambda self, e: self.rufe.append(("eq", e and round(e.preamp, 2))) or 0, raising=False)
    return vlc_attrappe


@pytest.fixture
def werte(monkeypatch):
    """Messwerte je Schlüssel, ohne ffmpeg."""
    db = {"abc|mp3": -9.0, "xyz|mp3": 4.0}
    monkeypatch.setattr(app, "lautheit_holen", lambda key, warten=3: {"id": key, "db": db.get(key), "laeuft": False})
    return db


def eq(sp):
    return [r for r in sp.rufe if r[0] == "eq"]


def test_faktor_steht_vor_dem_ersten_ton(vlc, werte):
    app.vlc_kommando({"cmd": "play", "key": "abc|mp3", "vol": 40})
    sp = app._vlc["spieler"]
    namen = [r[0] for r in sp.rufe]
    assert namen.index("eq") < namen.index("play")
    assert eq(sp) == [("eq", round(-9 + app.VLC_EQ_DB, 2))]
    assert sp.vol == 40, "der Lautstärkeregler bleibt der Wert des Nutzers"


def test_jeder_titel_hat_seinen_eigenen_faktor(vlc, werte):
    app.vlc_kommando({"cmd": "play", "key": "abc|mp3"})
    app.vlc_kommando({"cmd": "play", "key": "xyz|mp3"})
    sp = app._vlc["spieler"]
    assert [round(p - app.VLC_EQ_DB, 1) for _, p in eq(sp)] == [-9.0, 4.0]
    app.vlc_kommando({"cmd": "status"})
    app.vlc_kommando({"cmd": "toggle"})
    assert len(eq(sp)) == 2, "im laufenden Titel wird nichts nachgeregelt"


def test_schalter_aus_und_filme_bleiben_unveraendert(vlc, werte):
    app.vlc_kommando({"cmd": "play", "key": "abc|mp3", "norm": False})
    sp = app._vlc["spieler"]
    assert eq(sp) == []
    app.vlc_kommando({"cmd": "norm", "wert": True})
    app.vlc_kommando({"cmd": "norm", "wert": False})
    assert [p for _, p in eq(sp)] == [round(-9 + app.VLC_EQ_DB, 2), None]
    app.vlc_kommando({"cmd": "norm", "wert": True})
    app.vlc_kommando({"cmd": "play", "key": "film:1", "url": "http://127.0.0.1/x"})
    assert eq(sp)[-1] == ("eq", None), "ein Film bekommt keinen Faktor eines Liedes"


def test_wert_kommt_nach_wenn_die_messung_laenger_dauert(vlc, werte, monkeypatch):
    werte.pop("abc|mp3")
    monkeypatch.setattr(app, "lautheit_holen", lambda key, warten=3: {
        "id": key, "db": werte.get(key), "laeuft": key not in werte})
    app.vlc_kommando({"cmd": "play", "key": "abc|mp3"})
    sp = app._vlc["spieler"]
    assert eq(sp) == []
    werte["abc|mp3"] = -5.0
    app.vlc_kommando({"cmd": "status"})
    assert eq(sp) == [("eq", round(-5 + app.VLC_EQ_DB, 2))]


def test_ohne_equalizer_in_vlc_spielt_der_titel_trotzdem(vlc_attrappe, werte):
    d = app.vlc_kommando({"cmd": "play", "key": "abc|mp3"})
    assert d["zustand"] == "spielt" and not d.get("fehler")


@braucht_ffmpeg
def test_echter_vlc_gleicht_15_lu_aus(tmp_path):
    """Zwei Dateien mit 15 LU Abstand, direkt hintereinander im selben Spieler."""
    try:
        import vlc as echt
        instanz = echt.Instance("--intf", "dummy", "--quiet", "--aout=afile",
                                "--audiofile-file=" + str(tmp_path / "aus.wav"))
        spieler = instanz.media_player_new()
    except Exception:                                 # noqa: BLE001
        pytest.skip("VLC nicht installiert")
    # VLC hebt höchstens um 20 - 12,04 = 7,96 dB an; das Paar bleibt darunter.
    f32 = ("-c:a", "pcm_f32le")
    laut, leise = ton(tmp_path / "laut.wav", 4, zusatz=f32), ton(tmp_path / "leise.wav", -11, zusatz=f32)
    roh, aus = [], []
    for datei in (leise, laut):
        m = lautheit.messen(FFMPEG, datei)
        roh.append(m["lufs"])
        spieler.set_media(instanz.media_new(datei))
        app._vlc_verstaerkung(spieler, lautheit.angleich_db(**m))
        spieler.play()
        ende = time.monotonic() + 30
        while spieler.get_state() not in (echt.State.Ended, echt.State.Error) and time.monotonic() < ende:
            time.sleep(0.05)
        spieler.stop()
        kopie = tmp_path / f"aus{len(aus)}.wav"
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-i", str(tmp_path / "aus.wav"), str(kopie)], check=True)
        aus.append(lautheit.messen(FFMPEG, str(kopie))["lufs"])
    spieler.release()
    instanz.release()
    assert abs(roh[0] - roh[1]) > 14
    assert abs(aus[0] - aus[1]) < 1, (roh, aus)
    assert all(abs(x - lautheit.BEZUG_LUFS) < 1 for x in aus), (roh, aus)
