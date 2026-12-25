# -*- coding: utf-8 -*-
"""Ausgeglichene Kopien für Geräte, deren Browser die Lautstärke nicht setzen
lässt (iPhone, iPad; 25.12.2026).

Gerechnet und gemessen wird mit dem beiliegenden ffmpeg an Testtönen, die der
Test selbst erzeugt; nichts davon geht in die Bibliothek. Wo es nur um das
Verwalten der Kopien geht, ist das Umrechnen eine Attrappe. Die Handy-Seite
prüft test_lautheit_oberflaeche.py, im echten WebKit tools/handy_webkit_probe.py."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from urllib.parse import quote

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
for _p in (HIER, os.path.dirname(HIER)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lautheit  # noqa: E402
import lautheitskopien as kopien  # noqa: E402
import youtube_app  # noqa: E402
from test_lautheit import FFMPEG, _eintrag, braucht_ffmpeg, ton, warten  # noqa: E402
from test_zugang_und_vertrauen import CODE, LAN, PC_IM_LAN, _anfrage, _fernsteuerung  # noqa: E402


def stand(pfad):
    st = os.stat(pfad)
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest(), st.st_size, st.st_mtime_ns


def echt(tmp_path):
    """Verwaltung mit echter Messung und echtem Umrechnen."""
    mess = lautheit.Lautheit(lambda: str(tmp_path / "lautheit.json"), lambda: FFMPEG)
    return kopien.Lautheitskopien(lambda: str(tmp_path / "kopien"), lambda: FFMPEG, mess, lambda t: None)


def geholt(verwaltung, pfad, sekunden=40):
    """Bitten, bis die Kopie da ist; ihr Pfad."""
    assert warten(lambda: verwaltung.bitten(pfad)[0], sekunden), "die Kopie wurde nicht fertig"
    return verwaltung.datei(verwaltung.bitten(pfad)[0])


# ------------------------------------------------------------------ gleich laut

@braucht_ffmpeg
def test_leiser_und_lauter_titel_klingen_als_kopie_gleich_laut(tmp_path):
    laut = ton(tmp_path / "laut.mp3", 2, sekunden=8, zusatz=("-b:a", "192k"))
    leise = ton(tmp_path / "leise.m4a", -16, sekunden=8, zusatz=("-c:a", "aac", "-b:a", "192k"))
    vorher = {p: stand(p) for p in (laut, leise)}
    roh = [lautheit.messen(FFMPEG, p)["lufs"] for p in (laut, leise)]
    assert roh[0] - roh[1] > 15, "die Vorlage muss deutlich verschieden laut sein"

    v = echt(tmp_path)
    werte = [lautheit.messen(FFMPEG, geholt(v, p)) for p in (laut, leise)]
    assert abs(werte[0]["lufs"] - werte[1]["lufs"]) < 1
    for w in werte:
        assert w["lufs"] == pytest.approx(lautheit.BEZUG_LUFS, abs=0.5)
        assert w["spitze"] < 0, "nichts übersteuert"
    assert {p: stand(p) for p in (laut, leise)} == vorher, "die Originale bleiben byteweise gleich"


@braucht_ffmpeg
def test_von_einem_video_bleibt_nur_der_ton(tmp_path):
    """Die Handy-Seite spielt alles über <audio>: Das Bild kostete nur Platz."""
    film = str(tmp_path / "film.webm")
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=10:d=6",
                    "-f", "lavfi", "-i", "anoisesrc=color=pink:seed=3:duration=6:sample_rate=48000",
                    "-c:v", "libvpx", "-c:a", "libopus", film], check=True)
    kopie = geholt(echt(tmp_path), film)
    aus = subprocess.run([os.path.join(os.path.dirname(FFMPEG), "ffprobe.exe"), "-v", "error", "-show_entries",
                          "stream=codec_name,codec_type:format=duration", "-of", "json", kopie],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(aus)
    assert [(s["codec_type"], s["codec_name"]) for s in d["streams"]] == [("audio", "aac")]
    assert float(d["format"]["duration"]) == pytest.approx(6, abs=0.2)


@braucht_ffmpeg
def test_kopfdaten_stehen_vorn_damit_spulen_ohne_volles_laden_geht(tmp_path):
    kopie = geholt(echt(tmp_path), ton(tmp_path / "a.wav", 2))
    with open(kopie, "rb") as f:
        roh = f.read()
    assert 0 < roh.index(b"moov") < roh.index(b"mdat")


@braucht_ffmpeg
def test_umrechnen_haelt_umbenennen_und_loeschen_nicht_auf(tmp_path):
    datei = ton(tmp_path / "a.m4a", sekunden=900, zusatz=("-c:a", "aac"))
    erg = []
    f = threading.Thread(target=lambda: erg.append(kopien.umrechnen(FFMPEG, datei, str(tmp_path / "k.teil"), -3)))
    f.start()
    time.sleep(0.4)
    assert f.is_alive(), "schon fertig, der Test prüft so nichts"
    os.rename(datei, str(tmp_path / "b.m4a"))
    os.remove(str(tmp_path / "b.m4a"))
    f.join(60)
    assert erg == [True]


# ------------------------------------------------------------------ Verwaltung

@pytest.fixture
def welt(tmp_path, monkeypatch):
    lied = tmp_path / "lied.mp3"
    lied.write_bytes(b"original")
    w = SimpleNamespace(lied=str(lied), ordner=tmp_path / "kopien", frei=10**12, db=-8.0, gerechnet=[],
                        beim_rechnen=lambda: None, klappt=True, ffmpeg="ffmpeg", gemeldet=[], tmp=tmp_path)

    def umrechnen(_ffmpeg, pfad, ziel, db):
        w.gerechnet.append((os.path.basename(pfad), db))
        with open(ziel, "wb") as f:
            f.write(b"k" * 1000)
        w.beim_rechnen()
        return w.klappt
    monkeypatch.setattr(kopien, "umrechnen", umrechnen)
    monkeypatch.setattr(kopien.shutil, "disk_usage", lambda p: SimpleNamespace(free=w.frei))
    mess = SimpleNamespace(db=lambda p: w.db, holen=lambda p, warten: (w.db, False))
    w.v = kopien.Lautheitskopien(lambda: str(w.ordner), lambda: w.ffmpeg, mess, w.gemeldet.append)
    w.namen = lambda: sorted(p.name for p in w.ordner.iterdir()) if w.ordner.is_dir() else []
    w.ruhe = lambda: warten(lambda: not w.v.laeuft())
    return w


def test_erst_fehlt_die_kopie_dann_ist_sie_da(welt):
    assert welt.v.bitten(welt.lied) == (None, True)
    assert welt.ruhe()
    kennung, laeuft = welt.v.bitten(welt.lied)
    assert kennung and not laeuft and len(welt.gerechnet) == 1
    assert os.path.dirname(welt.v.datei(kennung)) == str(welt.ordner)
    assert welt.v.fertige([("k", welt.lied), ("weg", str(welt.tmp / "fehlt.mp3"))]) == {"k": kennung}


@pytest.mark.parametrize("aenderung", ["datei", "messwert"])
def test_geaenderte_datei_oder_neuer_messwert_macht_die_kopie_ungueltig(welt, aenderung):
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    alt = welt.v.bitten(welt.lied)[0]
    if aenderung == "datei":
        with open(welt.lied, "wb") as f:
            f.write(b"neuer Inhalt")
    else:
        welt.db = -6.0
    assert welt.v.fertige([("k", welt.lied)]) == {}
    assert welt.v.bitten(welt.lied) == (None, True)
    assert welt.ruhe()
    assert welt.v.bitten(welt.lied)[0] not in (None, alt)
    assert welt.v.datei(alt), "ein Titel, der gerade aus der alten Kopie spielt, behält seine Quelle"


def test_umbenannte_datei_behaelt_ihre_kopie(welt):
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    neu = str(welt.tmp / "Neuer Name.mp3")
    os.rename(welt.lied, neu)
    assert welt.v.bitten(neu)[0] and len(welt.gerechnet) == 1


@pytest.mark.parametrize("db", [0.0, 0.4, -0.4])
def test_ohne_hoerbaren_unterschied_keine_kopie(welt, db):
    welt.db = db
    assert welt.v.bitten(welt.lied) == (None, False)
    assert welt.gerechnet == []


def test_ohne_ffmpeg_und_ohne_datei_keine_kopie(welt):
    assert welt.v.bitten(str(welt.tmp / "fehlt.mp3")) == (None, False)
    welt.ffmpeg = None
    assert welt.v.bitten(welt.lied) == (None, False)


def test_titel_ohne_messwert_wird_erst_gemessen(welt):
    welt.db = None
    welt.v._messwerte.holen = lambda p, warten: setattr(welt, "db", -5.0)
    assert welt.v.bitten(welt.lied) == (None, True)
    assert welt.ruhe()
    assert welt.gerechnet == [("lied.mp3", -5.0)] and welt.v.bitten(welt.lied)[0]


def test_gescheitertes_wird_gemeldet_und_nicht_in_jedem_aufruf_wiederholt(welt, monkeypatch):
    welt.klappt = False
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    assert welt.namen() == [], "kein halbes Ergebnis"
    assert welt.v.bitten(welt.lied) == (None, False)
    assert len(welt.gerechnet) == 1 and len(welt.gemeldet) == 1 and "lied.mp3" in welt.gemeldet[0]
    monkeypatch.setattr(kopien, "WIEDER_NACH_S", 0)
    assert welt.v.bitten(welt.lied) == (None, True), "später ein neuer Versuch"
    assert welt.ruhe()


def test_waehrend_des_rechnens_ersetzte_datei_ergibt_keine_falsche_kopie(welt):
    def ersetzen():
        with open(welt.lied, "wb") as f:
            f.write(b"inzwischen ersetzt")
        welt.beim_rechnen = lambda: None
    welt.beim_rechnen = ersetzen
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    assert welt.namen() == []
    assert welt.v.bitten(welt.lied) == (None, True), "der nächste Wunsch rechnet die neue Datei"
    assert welt.ruhe() and welt.v.bitten(welt.lied)[0]


def test_zuletzt_gewuenschtes_kommt_zuerst_und_die_schlange_bleibt_kurz(welt):
    tor, da = threading.Event(), threading.Event()
    welt.beim_rechnen = lambda: (da.set(), tor.wait(20))
    welt.v.bitten(welt.lied)
    assert da.wait(10)
    namen = [f"{i}.mp3" for i in range(kopien.WUENSCHE_MAX + 3)]
    for i, n in enumerate(namen):
        (welt.tmp / n).write_bytes(b"x" * (i + 1))
        assert welt.v.bitten(str(welt.tmp / n)) == (None, True)
    tor.set()
    assert welt.ruhe()
    assert [n for n, _ in welt.gerechnet[1:]] == namen[::-1][:kopien.WUENSCHE_MAX]


# ------------------------------------------------------------------ Platz

def _alte_kopie(welt, zeichen, stunden, groesse=1000):
    welt.ordner.mkdir(exist_ok=True)
    p = welt.ordner / (zeichen * 40 + ".m4a")
    p.write_bytes(b"x" * groesse)
    os.utime(p, (time.time() - stunden * 3600,) * 2)
    return p


def test_ueber_der_obergrenze_weicht_das_am_laengsten_unbenutzte(welt, monkeypatch):
    alt, mittel, neu = (_alte_kopie(welt, z, h) for z, h in (("a", 90), ("b", 50), ("c", 20)))
    fremd = welt.ordner / "notiz.txt"
    fremd.write_text("bleibt")
    assert welt.v.datei("a" * 40) == str(alt), "abgespielt: gilt wieder als benutzt"
    monkeypatch.setattr(kopien, "OBERGRENZE", 3000)
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    assert not mittel.exists() and alt.exists() and neu.exists() and fremd.exists()
    assert welt.v.bitten(welt.lied)[0]


def test_gerade_benutztes_weicht_nie(welt, monkeypatch):
    frisch = _alte_kopie(welt, "a", 1)
    monkeypatch.setattr(kopien, "OBERGRENZE", 1500)
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    assert frisch.exists() and welt.v.bitten(welt.lied) == (None, False)
    assert welt.namen() == [frisch.name], "auch kein halbes Ergebnis"


def test_unter_der_platzreserve_wird_nicht_gerechnet_und_altes_gibt_platz_frei(welt):
    alt = _alte_kopie(welt, "a", 90)
    welt.frei = kopien.PLATZRESERVE - 10**6
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    assert welt.gerechnet == [] and not alt.exists()
    assert "Platz" in welt.gemeldet[0]


def test_offene_alte_kopie_haelt_nichts_auf(welt, monkeypatch):
    """Windows löscht keine Datei, die gerade ausgeliefert wird: dann weicht die nächste."""
    offen, frei = _alte_kopie(welt, "a", 90), _alte_kopie(welt, "b", 50)
    monkeypatch.setattr(kopien, "OBERGRENZE", 2000)
    with open(offen, "rb"):
        welt.v.bitten(welt.lied)
        assert welt.ruhe()
    assert offen.exists() and not frei.exists() and welt.v.bitten(welt.lied)[0]


def test_reste_eines_abgebrochenen_laufs_verschwinden(welt):
    welt.ordner.mkdir()
    (welt.ordner / ("d" * 40 + ".m4a.teil")).write_bytes(b"halb")
    welt.v.bitten(welt.lied)
    assert welt.ruhe()
    assert [n for n in welt.namen() if n.endswith(".teil")] == []


@pytest.mark.parametrize("kennung", ["", "../lied", "0" * 40, "A" * 40, "..\\..\\lied.mp3", "a" * 40 + "\n"])
def test_unbekannte_oder_verbogene_kennung_liefert_nichts(welt, kennung):
    assert welt.v.datei(kennung) is None


# ------------------------------------------------------------------ im Programm

@pytest.fixture
def titel(tmp_path):
    return _eintrag(ton(tmp_path / "a.wav", 2))


def _json(pfad, **wie):
    st, _, koerper = _anfrage(pfad, **{"kopf": {"Host": "127.0.0.1:8776"}, **wie})
    assert st == 200, koerper
    return json.loads(koerper)


@braucht_ffmpeg
def test_server_bereitet_die_kopie_vor_und_nennt_sie(titel):
    weg = "/api/lautheit?kopie=1&id=" + quote(titel)
    d = _json(weg)
    assert d["id"] == titel and d["kopie"] is None and d["laeuft"] is True, "antwortet sofort, gerechnet wird daneben"
    assert warten(lambda: _json(weg)["kopie"])
    d = _json(weg)
    assert d["laeuft"] is False and d["db"] < 0
    alle = _json("/api/lautheit")
    assert alle["werte"] == {titel: d["db"]} and alle["kopien"] == {titel: d["kopie"]}
    assert _json("/api/lautheit?kopie=1&id=gibtsnicht") == {"id": "gibtsnicht", "db": None, "kopie": None, "laeuft": False}


@braucht_ffmpeg
def test_media_liefert_genau_die_verlangte_quelle(titel, monkeypatch):
    k = os.path.basename(geholt(youtube_app._lautheitskopien, youtube_app._pfad_zu_key(titel)))[:40]
    with open(youtube_app._lautheitskopien.datei(k), "rb") as f:
        kopie = f.read()
    with open(youtube_app._pfad_zu_key(titel), "rb") as f:
        original = f.read()
    weg, host = "/media?id=" + quote(titel), {"Host": "127.0.0.1:8776"}

    st, koepfe, koerper = _anfrage(f"{weg}&kopie={k}", kopf=host)
    assert st == 200 and koerper == kopie and koepfe["content-type"] == ["audio/mp4"]
    st, koepfe, koerper = _anfrage(f"{weg}&kopie={k}", kopf={**host, "Range": "bytes=100-199"})
    assert st == 206 and koerper == kopie[100:200] and koepfe["content-range"] == [f"bytes 100-199/{len(kopie)}"]
    assert _anfrage(weg, kopf=host)[2] == original

    st, _, koerper = _anfrage(f"{weg}&kopie={'0' * 40}", kopf=host)
    assert st == 404, "nie still das Original: sonst wechselte die Quelle mitten im Titel"

    _fernsteuerung(monkeypatch)
    lan = {"ip": LAN, "kopf": {"Host": PC_IM_LAN}}
    assert _anfrage(f"{weg}&kopie={k}", **lan)[0] == 403
    lan["kopf"]["X-Code"] = CODE
    assert _anfrage(f"{weg}&kopie={k}", **lan)[2] == kopie


def test_kopien_liegen_im_datenordner_und_nie_im_repo():
    assert os.path.dirname(youtube_app.LAUTHEITSKOPIEN_DIR) == os.path.dirname(youtube_app.LAUTHEIT_PFAD)
    git = subprocess.run(["git", "check-ignore", "-q", "System/lautheitskopien/x.m4a"],
                         cwd=os.path.dirname(os.path.dirname(HIER)), capture_output=True)
    assert git.returncode in (0, 128), "128: Quellstart-Paket ohne git"
