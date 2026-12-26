# -*- coding: utf-8 -*-
"""Lautstärke in der Datei selbst (26.12.2026).

Der Besitzer: „Die Lieder/Videos sollten direkt nach dem Herunterladen
angeglichen werden, standardmäßig, damit beim Rüberziehen direkt alles richtig
ankommt“, und ohne zweite Datei daneben.

Gerechnet und gemessen wird mit dem beiliegenden ffmpeg an Testtönen, die der
Test selbst erzeugt; kein Netz, keine Bibliothek."""
import json
import os
import subprocess
import sys

import pytest
from mutagen.id3 import ID3, TDRC, TXXX

SYSTEM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (SYSTEM, os.path.join(SYSTEM, "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lautheit  # noqa: E402
import lautheit_datei  # noqa: E402
import youtube_app as app  # noqa: E402
from test_lautheit import FFMPEG, braucht_ffmpeg, ton  # noqa: E402

FFPROBE = os.path.join(SYSTEM, "bin", "ffprobe.exe")
MP3 = ("-c:a", "libmp3lame", "-q:a", "0")
LAUT = 6                            # so erzeugt liegt der Testton rund 5 dB über dem Bezug


def ff(*args):
    return subprocess.run([FFMPEG, "-loglevel", "error", "-y", *map(str, args)], check=True,
                          capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout


def bytes_von(pfad):
    with open(pfad, "rb") as f:
        return f.read()


def probe(pfad):
    return json.loads(subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", "-show_streams", "-show_format",
         "-show_chapters", str(pfad)], check=True, capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW).stdout)


def video(tmp_path, db=LAUT, name="film.mp4", tonart=("-c:a", "libopus")):
    """Kurzer Film wie von yt-dlp: Bild, Ton, Cover, Titel, Quelladresse, Kapitel."""
    klang = ton(tmp_path / "klang.wav", db)
    bild = tmp_path / "bild.jpg"
    ff("-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", bild)
    kapitel = tmp_path / "kapitel.txt"
    kapitel.write_text(";FFMETADATA1\ntitle=Mein Film\ncomment=https://www.youtube.com/watch?v=abcdefghijk\n"
                       "[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=2000\ntitle=Anfang\n"
                       "[CHAPTER]\nTIMEBASE=1/1000\nSTART=2000\nEND=4000\ntitle=Ende\n", encoding="utf-8")
    ziel = tmp_path / name
    ff("-f", "lavfi", "-i", "testsrc=s=128x72:r=10:d=4", "-i", klang, "-i", bild, "-i", kapitel,
       "-map", "0:v", "-map", "1:a", "-map", "2:v", "-map_metadata", "3", "-map_chapters", "3",
       "-c:v:0", "mpeg4", "-c:v:1", "mjpeg", "-disposition:v:1", "attached_pic", *tonart, ziel)
    for rest in (klang, bild, kapitel):
        os.remove(rest)
    return str(ziel)


# ------------------------------------------------------------------- MP3

@braucht_ffmpeg
@pytest.mark.parametrize("db", [LAUT, 3, -9, -14])
def test_mp3_klingt_danach_wie_der_bezug(tmp_path, db):
    pfad = ton(tmp_path / "lied.mp3", db, zusatz=MP3)
    vorher = lautheit.messen(FFMPEG, pfad)
    assert abs(vorher["lufs"] - lautheit.BEZUG_LUFS) > 1.5, "der Testton muss etwas zu tun geben"
    getan = lautheit_datei.angleichen(FFMPEG, pfad)
    nachher = lautheit.messen(FFMPEG, pfad)
    assert nachher["lufs"] == pytest.approx(lautheit.BEZUG_LUFS, abs=0.8), "höchstens eine halbe Stufe daneben"
    assert nachher["lufs"] - vorher["lufs"] == pytest.approx(getan, abs=0.2)
    assert nachher["spitze"] <= max(0, vorher["spitze"])
    assert os.listdir(tmp_path) == ["lied.mp3"], "keine zweite Datei"


@braucht_ffmpeg
@pytest.mark.parametrize("wie", [(), ("-ar", "22050"), ("-ar", "11025"), ("-ac", "1"), ("-b:a", "320k")])
def test_mp3_wird_nicht_neu_komprimiert(tmp_path, wie):
    """Fünf Stufen leiser sind in jeder Bauart 7,5 dB, und zurück ergibt es Byte
    für Byte dieselbe Datei: Es ging nichts verloren."""
    pfad = str(tmp_path / "lied.mp3")            # links und rechts verschieden, sonst bliebe ein Kanal leer
    ff("-f", "lavfi", "-i", "anoisesrc=color=pink:seed=3:duration=4:sample_rate=48000",
       "-f", "lavfi", "-i", "anoisesrc=color=pink:seed=8:duration=4:sample_rate=48000",
       "-filter_complex", "amerge", *MP3, *wie, pfad)
    vorher, laut = bytes_von(pfad), lautheit.messen(FFMPEG, pfad)
    lautheit_datei.mp3_verstellen(pfad, -5)
    leiser = bytes_von(pfad)
    assert len(leiser) == len(vorher)
    assert lautheit.messen(FFMPEG, pfad)["lufs"] - laut["lufs"] == pytest.approx(-7.5, abs=0.15)
    lautheit_datei.mp3_verstellen(pfad, 5)
    assert bytes_von(pfad) == vorher


@braucht_ffmpeg
def test_mp3_cover_und_titel_bleiben_unberuehrt(tmp_path):
    klang = ton(tmp_path / "k.mp3", LAUT, zusatz=MP3)
    ff("-f", "lavfi", "-i", "testsrc=s=300x300", "-frames:v", "1", tmp_path / "c.jpg")
    pfad = str(tmp_path / "lied.mp3")
    ff("-i", klang, "-i", tmp_path / "c.jpg", "-map", "0", "-map", "1", "-c", "copy", "-id3v2_version", "3",
       "-write_id3v1", "1", "-metadata", "title=Mein Lied", pfad)
    kopf = lautheit_datei._tonbeginn(bytes_von(pfad))
    vorher = bytes_von(pfad)
    assert kopf > 1000, "das Cover steht vor dem Ton"
    assert lautheit_datei.angleichen(FFMPEG, pfad) < 0
    nachher = bytes_von(pfad)
    assert nachher[:kopf] == vorher[:kopf] and nachher[-128:] == vorher[-128:]
    assert probe(pfad)["format"]["tags"]["title"] == "Mein Lied"


def test_mp3_mit_pruefsumme_bekommt_eine_neue_und_stille_bloecke_bleiben():
    """Ein Rahmen mit Prüfsumme (kein Werkzeug hier schreibt so einen): MPEG 1,
    128 kbit/s, 44,1 kHz, Stereo. Verstärkungswert ab Bit 21 jedes Abschnitts;
    der zweite Abschnitt (59 Bits weiter) hat keinen Ton."""
    assert lautheit_datei._crc16(b"123456789") == 0xAEE7        # bekannter Prüfwert CRC-16/CMS
    laenge = 144 * 128000 // 44100
    ab = 9 + 3 + 8                                               # Zeiger, frei, Teilung für 2 Kanäle
    bits = 100 << (256 - ab - 12)                                # Länge des Tonteils: nicht still
    bits |= 210 << (256 - ab - 21 - 8)                           # Verstärkung
    bits |= 2 << (256 - ab - 59 - 21 - 8)                        # Verstärkung des stillen Abschnitts
    seite = bits.to_bytes(32, "big")
    kopf = bytes([0xFF, 0xFA, 0x90, 0x00])
    rahmen = kopf + lautheit_datei._crc16(kopf[2:] + seite).to_bytes(2, "big") + seite
    rahmen += bytes(laenge - len(rahmen))
    daten = bytearray(rahmen * 3)
    lautheit_datei._mp3_verstellen(daten, -4)
    for i in range(3):
        r = bytes(daten[i * laenge:(i + 1) * laenge])
        neu = int.from_bytes(r[6:38], "big")
        assert (neu >> (256 - ab - 21 - 8)) & 0xFF == 206
        assert (neu >> (256 - ab - 59 - 21 - 8)) & 0xFF == 2
        assert int.from_bytes(r[4:6], "big") == lautheit_datei._crc16(r[2:4] + r[6:38])


@braucht_ffmpeg
def test_fremde_bytes_mitten_im_ton_lassen_die_datei_in_ruhe(tmp_path):
    pfad = ton(tmp_path / "lied.mp3", LAUT, zusatz=MP3)
    heil = bytes_von(pfad)
    kaputt = heil[:len(heil) // 2] + b"\x00" * 5000 + heil[len(heil) // 2:]
    with open(pfad, "wb") as f:
        f.write(kaputt)
    with pytest.raises(lautheit_datei.NichtMoeglich, match="Fremdes"):
        lautheit_datei.angleichen(FFMPEG, pfad)
    assert bytes_von(pfad) == kaputt and os.listdir(tmp_path) == ["lied.mp3"]


# ----------------------------------------------------------------- Videos

@braucht_ffmpeg
@pytest.mark.parametrize("name,tonart", [("film.mp4", ("-c:a", "libopus")), ("film.mp4", ("-c:a", "aac")),
                                         ("film.mkv", ("-c:a", "libopus"))])
def test_video_nur_der_ton_aendert_sich(tmp_path, name, tonart):
    pfad = video(tmp_path, name=name, tonart=tonart)
    vorher, messung = probe(pfad), lautheit.messen(FFMPEG, pfad)
    bild = ff("-i", pfad, "-map", "0:v", "-c", "copy", "-f", "streamhash", "-")
    assert lautheit_datei.angleichen(FFMPEG, pfad) == pytest.approx(lautheit.BEZUG_LUFS - messung["lufs"], abs=0.02)
    nachher = probe(pfad)
    assert lautheit.messen(FFMPEG, pfad)["lufs"] == pytest.approx(lautheit.BEZUG_LUFS, abs=0.5)
    assert ff("-i", pfad, "-map", "0:v", "-c", "copy", "-f", "streamhash", "-") == bild, "Bild unverändert"
    assert [s["codec_type"] for s in nachher["streams"]] == [s["codec_type"] for s in vorher["streams"]]
    assert [s["disposition"]["attached_pic"] for s in nachher["streams"]] == [
        s["disposition"]["attached_pic"] for s in vorher["streams"]], "das Cover bleibt ein Cover"
    assert [k["tags"]["title"] for k in nachher["chapters"]] == ["Anfang", "Ende"]
    tags = {k.lower(): v for k, v in nachher["format"]["tags"].items()}
    assert tags["title"] == "Mein Film" and tags["comment"].endswith("abcdefghijk")
    assert float(nachher["format"]["duration"]) == pytest.approx(float(vorher["format"]["duration"]), abs=0.1)
    assert os.listdir(tmp_path) == [name], "keine zweite Datei"


@braucht_ffmpeg
def test_mp4_hat_danach_ton_den_jedes_handy_kann(tmp_path):
    pfad = video(tmp_path)
    lautheit_datei.angleichen(FFMPEG, pfad)
    assert [s["codec_name"] for s in probe(pfad)["streams"] if s["codec_type"] == "audio"] == ["aac"]


# -------------------------------------------- leise, aber mit lauten Spitzen

def mit_spitzen(pfad, *zusatz):
    """Leises Rauschen mit einem lauten Knacks je Sekunde: rund 14 dB unter dem
    Bezug, aber ohne Luft nach oben."""
    ff("-f", "lavfi", "-i", "anoisesrc=color=pink:seed=3:duration=6:sample_rate=48000,volume=-14dB",
       "-f", "lavfi", "-i", "aevalsrc='0.9*lt(mod(t,1),0.0004)':s=48000:d=6",
       "-filter_complex", "[0:a][1:a]amix=inputs=2:normalize=0,pan=stereo|c0=c0|c1=c0", *zusatz, pfad)
    return str(pfad)


@braucht_ffmpeg
@pytest.mark.parametrize("name,zusatz", [("leise.mp3", (*MP3, "-metadata", "title=Leises Lied")),
                                         ("leise.m4a", ("-c:a", "aac", "-metadata", "title=Leises Lied"))])
def test_auch_leises_mit_lauten_spitzen_kommt_auf_den_gemeinsamen_wert(tmp_path, name, zusatz):
    """Der Besitzer: „Wir fixieren, dass es für alles angeglichen ist.“ Beim
    Abspielen bremste hier der Schutz vor Übersteuerung; 7 von 151 Titeln blieben leiser."""
    pfad = mit_spitzen(tmp_path / name, *zusatz)
    vorher = lautheit.messen(FFMPEG, pfad)
    assert vorher["lufs"] < lautheit.BEZUG_LUFS - 6 and vorher["spitze"] > -3
    assert lautheit_datei.angleichen(FFMPEG, pfad) > 6
    nachher = lautheit.messen(FFMPEG, pfad)
    assert nachher["lufs"] == pytest.approx(lautheit.BEZUG_LUFS, abs=0.6)
    assert nachher["spitze"] <= 0, "nichts übersteuert"
    p = probe(pfad)
    assert p["format"]["tags"]["title"] == "Leises Lied" and float(p["format"]["duration"]) == pytest.approx(6, abs=0.1)
    assert p["streams"][0]["codec_name"] == ("mp3" if name.endswith("mp3") else "aac")
    assert lautheit_datei.angleichen(FFMPEG, pfad) == 0 and os.listdir(tmp_path) == [name]


@braucht_ffmpeg
def test_mp3_mit_spitzen_behaelt_cover_und_kennung(tmp_path):
    roh = mit_spitzen(tmp_path / "k.mp3", *MP3)
    ff("-f", "lavfi", "-i", "testsrc=s=300x300", "-frames:v", "1", tmp_path / "c.jpg")
    pfad = str(tmp_path / "lied.mp3")
    ff("-i", roh, "-i", tmp_path / "c.jpg", "-map", "0", "-map", "1", "-c", "copy", "-id3v2_version", "3", pfad)
    assert app._id_tag_schreiben(pfad, "abcdefghijk")
    # Wie yt-dlp sie schreibt; ffmpeg kürzte das Datum auf das Jahr und verschob den Link
    tags = ID3(pfad)
    tags.add(TDRC(encoding=3, text="20191208"))
    tags.add(TXXX(encoding=3, desc="comment", text="https://www.youtube.com/watch?v=abcdefghijk"))
    tags.save(pfad, v2_version=3, v1=2)
    kopf, ende = _kennungen(pfad)
    assert ende.startswith(b"TAG")
    assert lautheit_datei.angleichen(FFMPEG, pfad) > 6
    assert _kennungen(pfad) == (kopf, ende), "Kennungen Byte für Byte wie vorher"
    assert [(s["codec_name"], s["disposition"]["attached_pic"]) for s in probe(pfad)["streams"]] == [
        ("mp3", 0), ("mjpeg", 1)]
    assert app._id_tag_lesen(pfad) == "abcdefghijk"


def _kennungen(pfad):
    with open(pfad, "rb") as f:
        daten = f.read()
    return daten[:lautheit_datei._tonbeginn(daten)], daten[-128:]


@braucht_ffmpeg
def test_uebersteuert_das_ergebnis_faengt_der_begrenzer_frueher(tmp_path, monkeypatch):
    """Das Komprimieren danach kann Spitzen wieder anheben: Ein Video des
    Besitzers landete bei +0,4 dBTP. Hier erzwungen durch einen zu späten Begrenzer."""
    monkeypatch.setattr(lautheit_datei, "BEGRENZT_DBFS", 0.0)
    pfad = mit_spitzen(tmp_path / "leise.m4a", "-c:a", "aac")
    assert lautheit_datei.angleichen(FFMPEG, pfad) > 6
    nachher = lautheit.messen(FFMPEG, pfad)
    assert nachher["spitze"] <= 0, "nichts übersteuert"
    assert nachher["lufs"] == pytest.approx(lautheit.BEZUG_LUFS, abs=0.6)


# -------------------------------------------------------------- Vorsicht

@braucht_ffmpeg
@pytest.mark.parametrize("bauen", [lambda t: ton(t / "a.mp3", LAUT, zusatz=MP3), video])
def test_ein_zweites_mal_aendert_nichts(tmp_path, bauen):
    pfad = bauen(tmp_path)
    assert lautheit_datei.angleichen(FFMPEG, pfad) != 0
    einmal = bytes_von(pfad)
    assert lautheit_datei.angleichen(FFMPEG, pfad) == 0
    assert bytes_von(pfad) == einmal


@braucht_ffmpeg
def test_stille_und_datei_ohne_ton_bleiben_wie_sie_sind(tmp_path):
    ff("-f", "lavfi", "-i", "anullsrc", "-t", "2", *MP3, tmp_path / "still.mp3")
    ff("-f", "lavfi", "-i", "color=s=64x64:d=1", tmp_path / "stumm.mp4")
    for name in ("still.mp3", "stumm.mp4"):
        vorher = bytes_von(tmp_path / name)
        assert lautheit_datei.angleichen(FFMPEG, str(tmp_path / name)) == 0
        assert bytes_von(tmp_path / name) == vorher


@braucht_ffmpeg
def test_misslungenes_ergebnis_ersetzt_nie_das_original(tmp_path, monkeypatch):
    """Der neue Stand wird nachgemessen, BEVOR er die Datei ersetzt."""
    pfad = video(tmp_path)
    vorher = bytes_von(pfad)
    echt = lautheit_datei._ton_neu_schreiben
    monkeypatch.setattr(lautheit_datei, "_ton_neu_schreiben",
                        lambda ffmpeg, quelle, ziel, db, *rest: echt(ffmpeg, quelle, ziel, db - 6, *rest))
    with pytest.raises(lautheit_datei.NichtMoeglich):
        lautheit_datei.angleichen(FFMPEG, pfad)
    assert bytes_von(pfad) == vorher and os.listdir(tmp_path) == ["film.mp4"]


@braucht_ffmpeg
def test_kaputte_fehlende_und_fremde_dateien_werden_gemeldet(tmp_path):
    kaputt = tmp_path / "kaputt.mp3"
    kaputt.write_bytes(b"kein Ton" * 500)
    fremd = ton(tmp_path / "fremd.wav", LAUT)
    for pfad in (str(kaputt), str(tmp_path / "fehlt.mp4"), fremd):
        with pytest.raises(lautheit_datei.NichtMoeglich):
            lautheit_datei.angleichen(FFMPEG, pfad)
    assert sorted(os.listdir(tmp_path)) == ["fremd.wav", "kaputt.mp3"]


@braucht_ffmpeg
def test_abbruch_laesst_original_und_keinen_rest(tmp_path):
    pfad = video(tmp_path)
    vorher, fragen = bytes_von(pfad), []

    def abbruch():
        fragen.append(1)
        return len(fragen) > 1                                   # erst beim Umrechnen
    with pytest.raises(lautheit_datei.Abgebrochen):
        lautheit_datei.angleichen(FFMPEG, pfad, abbruch=abbruch)
    assert bytes_von(pfad) == vorher and os.listdir(tmp_path) == ["film.mp4"]


def test_halbe_datei_sieht_nie_wie_ein_lied_aus():
    """Bricht das Programm mittendrin ab, darf der Rest nicht in die Bibliothek wandern."""
    import musik_einstufung
    assert not lautheit_datei.HALB.lower().endswith(musik_einstufung.AUDIO_EXT + musik_einstufung.VIDEO_EXT)


# ------------------------------------------------------------ im Programm

@pytest.fixture
def laden(monkeypatch, tmp_path):
    """`_download_lauf` mit einer yt-dlp-Attrappe, die eine fertige Datei hinlegt."""
    monkeypatch.setattr(app.Q, "speichern", lambda *a, **k: None)
    monkeypatch.setattr(app, "autotag_nach_download", lambda item: None)
    monkeypatch.setattr(app, "DROSSEL", {})
    monkeypatch.setitem(app.CFG, "untertitel", False)
    ordner = tmp_path / "Downloads"
    ordner.mkdir()
    monkeypatch.setattr(app, "ziel_ordner", lambda: str(ordner))
    gesagt = []
    monkeypatch.setattr(app, "_sag", lambda text, *a: gesagt.append(text))

    def lauf(datei, qualitaet="audio"):
        class Ydl:
            def extract_info(self, url, download=True):
                return {"title": "Probe", "duration": 4, "requested_downloads": [{"filepath": datei}]}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        monkeypatch.setattr(app, "_ydl", lambda opts: Ydl())
        item = {"id": "laut1", "qualitaet": qualitaet, "status": "laeuft", "titel": "Probe",
                "url": "https://www.youtube.com/watch?v=ABCdef12345", "prozent": 0.0, "geladen": 0,
                "gesamt": 0, "geschw": 0, "phase": "", "versuche": 0, "fehler": "",
                "naechster_versuch": 0, "datei": ""}
        app._download_lauf(item)
        return item
    lauf.ordner, lauf.gesagt = ordner, gesagt
    return lauf


@braucht_ffmpeg
def test_neues_lied_liegt_angeglichen_da(laden):
    assert app.STANDARD_CONFIG["lautheit_in_datei"] is True, "ab Werk an"
    item = laden(ton(laden.ordner / "Probe [ABCdef12345].mp3", LAUT, zusatz=MP3))
    assert item["status"] == "fertig" and item["phase"] == ""
    assert lautheit.messen(FFMPEG, item["datei"])["lufs"] == pytest.approx(lautheit.BEZUG_LUFS, abs=0.8)
    eintrag = app._geladen["ABCdef12345|audio"]
    assert eintrag["groesse"] == os.path.getsize(item["datei"])
    assert eintrag["fp"] == app._datei_fp(item["datei"]), "der Fingerabdruck gehört zum neuen Stand"
    assert sum(len(d) for _w, _o, d in os.walk(laden.ordner)) == 1, "genau eine Datei"


@braucht_ffmpeg
def test_neues_video_liegt_angeglichen_da(laden, tmp_path):
    pfad = str(laden.ordner / "Probe [ABCdef12345].mp4")
    os.replace(video(tmp_path), pfad)
    item = laden(pfad, "beste")
    assert item["status"] == "fertig" and item["acodec"] == "aac"
    assert lautheit.messen(FFMPEG, item["datei"])["lufs"] == pytest.approx(lautheit.BEZUG_LUFS, abs=0.5)


@braucht_ffmpeg
def test_abgeschaltet_bleibt_die_datei_wie_geladen(laden, monkeypatch):
    monkeypatch.setitem(app.CFG, "lautheit_in_datei", False)
    pfad = ton(laden.ordner / "Probe [ABCdef12345].mp3", LAUT, zusatz=MP3)
    vorher = lautheit.messen(FFMPEG, pfad)
    assert vorher["lufs"] > lautheit.BEZUG_LUFS + 3, "es gäbe etwas zu tun"
    assert lautheit.messen(FFMPEG, laden(pfad)["datei"]) == vorher


@braucht_ffmpeg
def test_scheitert_das_angleichen_ist_der_download_trotzdem_fertig(laden, monkeypatch):
    def kaputt(*a, **k):
        raise lautheit_datei.NichtMoeglich("Probe-Grund")
    monkeypatch.setattr(lautheit_datei, "angleichen", kaputt)
    item = laden(ton(laden.ordner / "Probe [ABCdef12345].mp3", LAUT, zusatz=MP3))
    assert item["status"] == "fertig" and item["fehler"] == ""
    assert any("Probe-Grund" in t for t in laden.gesagt)


@braucht_ffmpeg
def test_pause_waehrend_des_angleichens_wirkt(laden, monkeypatch):
    def gestoppt(*a, abbruch, **k):
        app.Q.abbrueche.add("laut1")
        assert abbruch()
        raise lautheit_datei.Abgebrochen()
    monkeypatch.setattr(lautheit_datei, "angleichen", gestoppt)
    try:
        item = laden(ton(laden.ordner / "Probe [ABCdef12345].mp3", LAUT, zusatz=MP3))
    finally:
        app.Q.abbrueche.discard("laut1")
    assert item["status"] == "pausiert"


def test_einstellung_laesst_sich_an_und_ausschalten():
    from test_zugang_und_vertrauen import _anfrage
    from test_wlan_rechte import PC
    for wert in (False, True):
        assert _anfrage("/api/config", methode="POST", kopf=PC, rumpf={"lautheit_in_datei": wert})[0] == 200
        assert app.CFG["lautheit_in_datei"] is wert
    assert _anfrage("/api/config", methode="POST", kopf=PC, rumpf={"lautheit_in_datei": "nein"})[0] == 200
    assert app.CFG["lautheit_in_datei"] is True, "nur echte Wahrheitswerte zählen"


def test_einstellungsfenster_zeigt_und_speichert_die_wahl():
    ui = os.path.join(SYSTEM, "pc_oberflaeche")

    def text(*teile):
        with open(os.path.join(ui, *teile), encoding="utf-8") as f:
            return f.read()
    assert 'id="cfg_laut"' in text("seite.html")
    assert "getElementById('cfg_laut').value=daten.config.lautheit_in_datei" in text("skript", "03_warteschlange.js")
    assert "lautheit_in_datei:document.getElementById('cfg_laut')" in text("skript", "08_smart_playlists.js")
