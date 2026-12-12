# -*- coding: utf-8 -*-
"""Verhaltens-Sicherheitsnetz für den YouTube-Downloader.

Nagelt das aktuelle Verhalten der reinen (seiteneffektfreien) Funktionen fest,
BEVOR wir aufräumen/umbauen — genau wie in CLAUDE.md gefordert. Diese Tests
gehen NIE ins Netz und schreiben NICHTS auf die Platte; sie prüfen nur Logik.

Zwei Wege, es auszuführen:
    python tests/test_youtube.py      (ohne Zusatzpakete, druckt PASS/FAIL)
    pytest tests/                     (falls pytest installiert ist)
"""
import os
import re
import sys
import time

# Modul-Ordner (YouTube/) auf den Pfad, damit geo/vpn/youtube_app importierbar sind.
MODUL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if MODUL_DIR not in sys.path:
    sys.path.insert(0, MODUL_DIR)

import geo          # noqa: E402
import vpn          # noqa: E402
import musik_einstufung  # noqa: E402  (Musik-Einstufung, seit Gesamtprüfung Y3 dort)
import youtube_app as app   # noqa: E402  (Import liest nur Besitzer-JSONs, startet keinen Server)
import update       # noqa: E402  (Auto-Updater: reine Funktionen, kein Netz)


# ---------------------------------------------------------------- geo.py

def test_geo_fehler_erkennen():
    ja = ("The uploader has not made this video available in your country.")
    nein = "HTTP Error 403: Forbidden"
    assert geo.ist_geo_fehler(ja) is True
    assert geo.ist_geo_fehler(nein) is False
    assert geo.ist_geo_fehler("") is False
    assert geo.ist_geo_fehler(None) is False


def test_geo_laender_parsen():
    txt = ("This video is available in United Kingdom, Ireland, Guernsey and Jersey.")
    assert geo.laender_aus_fehler(txt) == ["United Kingdom", "Ireland", "Guernsey", "Jersey"]
    assert geo.laender_aus_fehler("kein Land hier") == []


def test_iso_codes():
    assert geo.iso("United Kingdom") == "GB"
    assert geo.iso("Germany") == "DE"
    assert geo.iso("Fantasialand") is None


def test_kandidaten_reihenfolge():
    # 0-Aufwand-Fall: keine eigenen/Gratis-Proxys, kein VPN eingerichtet ->
    # der Header-Trick fürs erste erlaubte Land muss der erste Versuch sein.
    cfg = {"geo_gratis_proxy": False, "geo_proxies": [], "geo_wireguard_ordner": ""}
    liste = geo.kandidaten(["United Kingdom", "Ireland"], cfg)
    assert liste, "mindestens der Header-Trick sollte entstehen"
    assert liste[0].opts.get("geo_bypass_country") == "GB"


# ---------------------------------------------------------------- vpn.py

def test_land_waehlen_bevorzugt_reihenfolge():
    # land_waehlen nimmt das erste passende Land in vpn.LAENDER-Reihenfolge.
    assert vpn.land_waehlen(["Ireland", "United Kingdom"]) == "United Kingdom"
    assert vpn.land_waehlen(["Fantasia"]) is None


# ---------------------------------------------------------------- youtube_app.py

def test_video_id():
    assert app._video_id("https://www.youtube.com/watch?v=jNQXAC9IVRw") == "jNQXAC9IVRw"
    assert app._video_id("https://youtu.be/jNQXAC9IVRw") == "jNQXAC9IVRw"
    assert app._video_id("https://www.youtube.com/watch?v=abc123&list=PL9") == "abc123"


def test_geladen_key():
    assert app._geladen_key("https://youtu.be/abcdef", "audio") == "abcdef|audio"


def test_ist_einzelvideo():
    # watch?v=…&list=… -> DIESES Video (True); reine /playlist -> ganze Liste (False)
    assert app.ist_einzelvideo("https://www.youtube.com/watch?v=abc&list=PL1") is True
    assert app.ist_einzelvideo("https://www.youtube.com/playlist?list=PL1") is False


def test_kanal_url_normalisieren():
    # bloße Kanal-Formen bekommen /videos angehängt (sonst nur Reiter statt Videos)
    assert app._kanal_url("https://www.youtube.com/@MrBeast") == "https://www.youtube.com/@MrBeast/videos"
    assert app._kanal_url("https://www.youtube.com/channel/UC123") == "https://www.youtube.com/channel/UC123/videos"
    assert app._kanal_url("https://www.youtube.com/c/Name/") == "https://www.youtube.com/c/Name/videos"
    assert app._kanal_url("https://www.youtube.com/user/Name") == "https://www.youtube.com/user/Name/videos"
    # bereits /videos, Playlists, Watch-Links und Fremd-Hosts bleiben unveraendert
    assert app._kanal_url("https://www.youtube.com/@MrBeast/videos") == "https://www.youtube.com/@MrBeast/videos"
    assert app._kanal_url("https://www.youtube.com/playlist?list=PL1") == "https://www.youtube.com/playlist?list=PL1"
    assert app._kanal_url("https://www.youtube.com/watch?v=abc") == "https://www.youtube.com/watch?v=abc"
    assert app._kanal_url("https://example.com/@foo") == "https://example.com/@foo"


def test_kategorie():
    assert app._kategorie("audio", 0) == "MP3"
    assert app._kategorie("beste", 2160) == "4K+"
    assert app._kategorie("beste", 1080) == "Video"


def test_titel_und_kategorie_aus_name():
    assert app._titel_aus_name("Me at the zoo [jNQXAC9IVRw].mp4") == "Me at the zoo"
    assert app._kat_aus_name("song.mp3") == "MP3"
    assert app._kat_aus_name("clip.mp4") == "Video"


def test_plausible_id():
    assert app._plausible_id("jNQXAC9IVRw") is True
    assert app._plausible_id("x") is False


def test_sponsorblock_kategorien():
    assert app.sponsorblock_kategorien("") == []
    assert app.sponsorblock_kategorien("sponsor") == ["sponsor"]
    assert "sponsor" in app.sponsorblock_kategorien("alle")
    assert "intro" in app.sponsorblock_kategorien("alle")


def test_zeit_sekunden():
    assert app._zeit_sekunden("83") == 83
    assert app._zeit_sekunden("1:23") == 83
    assert app._zeit_sekunden("1:02:03") == 3723
    assert app._zeit_sekunden("") is None
    assert app._zeit_sekunden("quatsch") is None


def test_tag_kandidat():
    # 'Künstler - Titel [Müll]' -> sauber getrennt, Müll-Klammern weg
    e = {"titel": "Green Day - Boulevard Of Broken Dreams [Official Music Video] [4K Upgrade]",
         "uploader": "GreenDayVEVO"}
    ku, ti = app._tag_kandidat(e)
    assert ku == "Green Day"
    assert ti == "Boulevard Of Broken Dreams"
    # kein ' - ' im Titel -> Kanalname (ohne '- Topic'-Zusatz) als Künstler
    e2 = {"titel": "Some Song (Lyrics)", "uploader": "Artist - Topic"}
    ku2, ti2 = app._tag_kandidat(e2)
    assert ku2 == "Artist"
    assert ti2 == "Some Song"


def test_romaji():
    vtt = ("WEBVTT\nKind: captions\n\n00:00:01.000 --> 00:00:03.000\n"
           "残酷な天使のテーゼ\n\n00:00:03.000 --> 00:00:05.000\nHello World")
    out = app._romaji(vtt)
    assert "zankoku" in out and "tenshi" in out       # Kanji/Kana -> Hepburn
    assert "-->" in out and "WEBVTT" in out           # Zeitstempel/Kopf unangetastet
    assert "Hello World" in out                       # Latein bleibt


def test_vtt_sprache():
    assert app._vtt_sprache("C:/x/Song [abc123].ja-orig.vtt") == "ja-orig"
    assert app._vtt_sprache("C:/x/Song [abc123].de.vtt") == "de"
    assert app._vtt_sprache("C:/x/Song [abc123].mp3") == ""


def test_artist_passt():
    rec_abba = {"artist-credit": [{"name": "ABBA"}]}
    rec_esque = {"artist-credit": [{"name": "ABBA-Esque"}]}
    assert app._artist_passt(rec_abba, "ABBA") is True
    assert app._artist_passt(rec_esque, "ABBA") is False      # Coverband abgelehnt
    assert app._artist_passt(rec_abba, "") is True            # kein Kandidat = kein Wächter


def test_ist_musik():
    assert app._ist_musik({"kategorie": "MP3", "name": "a.mp3"}) is True
    assert app._ist_musik({"kategorie": "Video", "name": "a.m4a"}) is True
    assert app._ist_musik({"kategorie": "Video", "name": "a.mp4"}) is False


def test_zugriff_erlaubt():
    # localhost darf IMMER (egal ob Fernsteuerung an/aus)
    assert app.zugriff_erlaubt("127.0.0.1", False, "", "") is True
    assert app.zugriff_erlaubt("::1", False, "ABC123", "") is True
    # LAN: aus -> nie
    assert app.zugriff_erlaubt("192.168.0.5", False, "ABC123", "ABC123") is False
    # LAN: an, aber Code falsch/fehlt -> nein
    assert app.zugriff_erlaubt("192.168.0.5", True, "ABC123", "") is False
    assert app.zugriff_erlaubt("192.168.0.5", True, "ABC123", "XXX") is False
    # LAN: an + richtiger Code -> ja
    assert app.zugriff_erlaubt("192.168.0.5", True, "ABC123", "ABC123") is True
    # an, aber gar kein Code gesetzt -> nein (kein Blank-Zugriff)
    assert app.zugriff_erlaubt("192.168.0.5", True, "", "") is False


def test_update_versionen():
    # Besitzer-Tag-Stil v.x.y.z MIT Punkt muss immer richtig gelesen werden
    assert update.parse_version("v.1.0.1") == (1, 0, 1)
    assert update.parse_version("v1.2.3") == (1, 2, 3)
    assert update.parse_version("1.2") == (1, 2)
    assert update.is_newer("v.1.1.0", "1.0.1") is True
    assert update.is_newer("v.1.0.1", "1.0.1") is False
    assert update.is_newer("1.0.0", "1.0.1") is False


def test_update_assets_repo_pin():
    # Nur Assets aus dem EIGENEN Repo zaehlen — fremde URLs werden ignoriert
    gut = {"name": "SyncYouTube.exe",
           "browser_download_url": "https://github.com/schn4ppi/SyncYouTube/releases/download/v.1.1.0/SyncYouTube.exe"}
    sha = {"name": "SyncYouTube.exe.sha256",
           "browser_download_url": "https://github.com/schn4ppi/SyncYouTube/releases/download/v.1.1.0/SyncYouTube.exe.sha256"}
    boese = {"name": "SyncYouTube.exe", "browser_download_url": "https://evil.example/SyncYouTube.exe"}
    exe, sh = update.pick_assets([boese, gut, sha])
    assert exe is gut and sh is sha
    exe2, _ = update.pick_assets([boese])
    assert exe2 is None


def test_update_verify():
    import hashlib
    daten = b"x" * update.MIN_EXE_SIZE
    assert update.verify_exe(b"kurz")[0] is False                      # zu klein
    assert update.verify_exe(daten, expected_size=1)[0] is False       # Groesse falsch
    assert update.verify_exe(daten, expected_sha="0" * 64)[0] is False # SHA falsch
    ok, _ = update.verify_exe(daten, len(daten), hashlib.sha256(daten).hexdigest())
    assert ok is True
    assert update.parse_sha256("abc " + "f" * 64 + "  SyncYouTube.exe") == "f" * 64


def test_update_check_release():
    rel = {"tag_name": "v.9.9.9", "assets": [
        {"name": "SyncYouTube.exe",
         "browser_download_url": "https://github.com/schn4ppi/SyncYouTube/releases/download/v.9.9.9/SyncYouTube.exe",
         "size": 123}]}
    info = update.check_release("1.1.0", fetch_json=lambda: rel)
    assert info["available"] is True and info["version"] == "9.9.9" and info["size"] == 123
    info2 = update.check_release("9.9.9", fetch_json=lambda: rel)
    assert info2["available"] is False
    info3 = update.check_release("1.0.0", fetch_json=lambda: (_ for _ in ()).throw(OSError("offline")))
    assert info3["available"] is False                                 # offline = kein Fehler


def test_datei_aus():
    # |beste-Key darf NIE die MP3 bekommen (Bild blieb schwarz), |audio nie das Video
    beide = [r"C:\x\MP3\Song [id123456].mp3", r"C:\x\Video\Song [id123456].mp4"]
    assert app._datei_aus(beide, "beste").endswith(".mp4")
    assert app._datei_aus(beide, "audio").endswith(".mp3")
    assert app._datei_aus([beide[0]], "beste").endswith(".mp3")   # nur Audio da -> besser als nichts
    assert app._datei_aus([], "beste") is None
    assert app._datei_aus(None, "audio") is None


def test_soll_kategorie():
    # Einsortier-Selbstheilung (14.07.): Audio-Endung reicht für MP3;
    # Nicht-Medien werden NIE angefasst ('' = tabu); unbekanntes Video ohne
    # DB-Treffer/ffprobe-Datei bleibt unklar (None -> Ordner "Sonstiges").
    assert app._soll_kategorie(r"C:\x\Song [abc123def45].mp3") == "MP3"
    assert app._soll_kategorie("egal.opus") == "MP3"
    assert app._soll_kategorie("notizen.txt") == ""
    assert app._soll_kategorie("_worklist.md") == ""
    assert app._soll_kategorie("unbekanntes-video-ohne-id.mp4") is None
    # Höhe aus der geladen-DB: 2160p -> 4K+, darunter -> Video
    app._geladen["testvid9999|beste"] = {"name": "T [testvid9999].mp4", "hoehe": 2160}
    try:
        assert app._soll_kategorie("T [testvid9999].mp4") == "4K+"
        app._geladen["testvid9999|beste"]["hoehe"] = 1080
        assert app._soll_kategorie("T [testvid9999].mp4") == "Video"
    finally:
        del app._geladen["testvid9999|beste"]      # echte DB nicht anfassen


def test_abo_feed_url():
    # RSS-Puls (Pinchflat-Muster): Feed-URL aus Kanal-/Playlist-Info ableiten
    assert app._abo_feed_url({"channel_id": "UCabc123"}).endswith("channel_id=UCabc123")
    assert app._abo_feed_url({"id": "PLxyz"}).endswith("playlist_id=PLxyz")
    assert app._abo_feed_url({"id": "@handle"}) == ""
    assert app._abo_feed_url({}) == ""


def test_abo_rss_ids():
    # IDs aus dem Feed-XML; Netzfehler -> None (dann übernimmt der Voll-Weg)
    xml = ("<feed><entry><yt:videoId>abc123XYZ_-</yt:videoId></entry>"
           "<entry><yt:videoId>def456ghi78</yt:videoId></entry></feed>")

    class _Antwort:
        def read(self):
            return xml.encode()

    echt = app.urllib.request.urlopen
    try:
        app.urllib.request.urlopen = lambda *a, **k: _Antwort()
        assert app._abo_rss_ids("https://x") == ["abc123XYZ_-", "def456ghi78"]

        def kaputt(*a, **k):
            raise OSError("Netz weg")
        app.urllib.request.urlopen = kaputt
        assert app._abo_rss_ids("https://x") is None
    finally:
        app.urllib.request.urlopen = echt


def test_vtt_cues_und_suche(tmp_path=None):
    # Transkript-Volltextsuche (21.07.): VTT parsen (Tags/Entities raus,
    # rollende Dubletten zusammen), Begriff case-insensitiv finden.
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "clip.en.vtt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n"
                "Hello <c>there</c> &amp; welcome\n\n"
                "00:00:03.000 --> 00:00:05.000\nHello there &amp; welcome\n\n"
                "00:00:07.500 --> 00:00:09.000\nThe SECRET word is banana\n")
    cues = app._vtt_cues(p)
    assert cues[0] == (1.0, "Hello there & welcome")           # Tags weg, &amp; -> &
    assert len(cues) == 2                                       # rollende Dublette zusammengefasst
    assert cues[1][0] == 7.5 and "banana" in cues[1][1]

    echt = app.untertitel_datei
    app.untertitel_datei = lambda k: (p, "en") if k == "clipKEY" else (None, "")
    app._geladen["clipKEY"] = {"titel": "Clip"}
    try:
        tr = app.transkript_suche("BANANA")                    # case-insensitiv
        assert tr and tr[0]["key"] == "clipKEY"
        assert tr[0]["treffer"][0]["zeit"] == 7.5
        assert app.transkript_suche("x") == []                 # <2 Zeichen
        assert app.transkript_suche("gibtsnicht") == []
    finally:
        app.untertitel_datei = echt
        app._geladen.pop("clipKEY", None)


def test_lrc_cues():
    # LRCLIB-Text -> (zeit, text) für die Transkript-Suche (Build 68).
    cues = app._lrc_cues("[ar:X]\n[00:01.50] erste Zeile\n[00:04.00] zweite Zeile\n\n[00:06.00]")
    assert cues[0] == (1.5, "erste Zeile")
    assert cues[1] == (4.0, "zweite Zeile")
    assert len(cues) == 2                              # Meta-Zeile + leere Marke fallen weg


def test_lyrics_holen():
    # LRCLIB-Lyrics (21.07.): Künstler+Titel -> synced LRC, gecacht; ohne
    # Künstler/Titel gar keine Abfrage. Netz wird gemockt, Cache stillgelegt.
    echt_get, echt_json = app._lrclib_get, app._json_speichern
    app._json_speichern = lambda *a, **k: None
    app._lyrics.clear()
    app._geladen["lyrTEST|audio"] = {"kuenstler": "Michael Jackson", "titel": "Rockin' Robin", "dauer": 165}
    app._geladen["lyrLEER|audio"] = {"titel": "Ohne Kuenstler"}
    rufe = []
    try:
        app._lrclib_get = lambda a, t, al, d: rufe.append((a, t)) or "[00:01.00] la la"
        assert app.lyrics_holen("lyrTEST|audio") == "[00:01.00] la la"
        assert app.lyrics_holen("lyrTEST|audio") == "[00:01.00] la la"   # 2. Mal: Cache
        assert len(rufe) == 1                                            # nur EINMAL wirklich gefragt
        assert app.lyrics_holen("lyrLEER|audio") == ""                   # kein Künstler -> keine Abfrage
        assert len(rufe) == 1
    finally:
        app._lrclib_get, app._json_speichern = echt_get, echt_json
        app._lyrics.clear()
        app._geladen.pop("lyrTEST|audio", None)
        app._geladen.pop("lyrLEER|audio", None)


def test_abo_nr():
    # CD-Muster (21.07.): Folgen-Liste ist neueste-zuerst -> älteste = 1,
    # neueste = Gesamtzahl. Nicht im Cache -> 0.
    import json
    import tempfile
    d = tempfile.mkdtemp()
    alt = app.ABO_INDEX_ORDNER
    app.ABO_INDEX_ORDNER = d
    try:
        folgen = [{"id": "vNEU"}, {"id": "vMITTE"}, {"id": "vALT"}]
        with open(os.path.join(d, "abo1.json"), "w", encoding="utf-8") as f:
            json.dump({"folgen": folgen}, f)
        assert app._abo_nr("abo1", "vNEU") == 3
        assert app._abo_nr("abo1", "vMITTE") == 2
        assert app._abo_nr("abo1", "vALT") == 1
        assert app._abo_nr("abo1", "xxx") == 0
        assert app._abo_nr("fehlt", "vNEU") == 0
    finally:
        app.ABO_INDEX_ORDNER = alt


def test_abo_regel_ok():
    # Opt-in-Regeln je Abo: Shorts/Streams/Stichtag/Titel-Filter; fehlt ein
    # Datenfeld, greift die Regel NICHT (lieber laden als still verlieren).
    abo = {"filter_titel": "", "ohne_shorts": True, "ohne_streams": True, "ab_datum": "2026-01-01"}
    assert app._abo_regel_ok(abo, {"title": "x", "duration": 30}) is False
    assert app._abo_regel_ok(abo, {"title": "x", "live_status": "is_live"}) is False
    assert app._abo_regel_ok(abo, {"title": "x", "upload_date": "20250101"}) is False
    assert app._abo_regel_ok(abo, {"title": "x", "duration": 600, "upload_date": "20260315"}) is True
    assert app._abo_regel_ok(abo, {"title": "x", "duration": 600}) is True
    assert app._abo_regel_ok({"filter_titel": "Folge"}, {"title": "Podcast Folge 12"}) is True
    assert app._abo_regel_ok({"filter_titel": "Folge"}, {"title": "Trailer"}) is False


def test_abo_playlist_zuordnen():
    # Fertiger Abo-Download -> eigene Abo-Playlist (anlegen, nie doppelt).
    # Speichern wird stillgelegt, damit echte JSON-Dateien unberührt bleiben.
    def still(*a, **k):
        return None
    echt_json, echt_pl = app._json_speichern, app._playlists_speichern
    app._json_speichern, app._playlists_speichern = still, still
    app._abos.append({"id": "aboTEST", "name": "TestKanal", "qualitaet": "audio"})
    app._geladen["vidTEST9999|audio"] = {"name": "t.mp3"}
    try:
        app._abo_playlist_zuordnen("aboTEST", "vidTEST9999|audio")
        pl = next(p for p in app._playlists if p.get("name") == "TestKanal")
        assert pl["items"] == ["vidTEST9999|audio"]
        app._abo_playlist_zuordnen("aboTEST", "vidTEST9999|audio")
        assert pl["items"] == ["vidTEST9999|audio"]      # nicht doppelt
        assert next(a for a in app._abos if a["id"] == "aboTEST")["playlist_id"] == pl["id"]
    finally:
        app._json_speichern, app._playlists_speichern = echt_json, echt_pl
        app._playlists[:] = [p for p in app._playlists if p.get("name") != "TestKanal"]
        app._abos[:] = [a for a in app._abos if a.get("id") != "aboTEST"]
        app._geladen.pop("vidTEST9999|audio", None)


def test_abo_create_normalisiert_kanal_url():
    # Build 91 (Fund): Abo auf blossen Kanal-Link (/@name, /channel/UC…)
    # muss auf /videos normalisiert werden — sonst merkt sich die Baseline
    # nur die Kanal-REITER („#1 Shorts / #2 Videos" statt Folgen).
    rufe = []

    def fake_flach(url, limit=60, mit_cookies=True):
        rufe.append(url)
        return {"title": "TestKanal - Videos", "channel_id": "UCtest",
                "entries": [{"id": "vid00000001"}, {"id": "vid00000002"}]}

    echt_flach, echt_json = app._abo_flach, app._json_speichern
    app._abo_flach, app._json_speichern = fake_flach, lambda *a, **k: None
    try:
        r = app.abo_aktion({"art": "create", "url": "https://www.youtube.com/@TestKanal"})
        assert r.get("ok") and r["basis"] == 2
        assert rufe == ["https://www.youtube.com/@TestKanal/videos"]
        abo = next(a for a in app._abos if a["id"] == r["id"])
        assert abo["url"] == "https://www.youtube.com/@TestKanal/videos"
        assert abo["name"] == "TestKanal"              # Tab-Suffix „ - Videos" weg
        assert abo["bekannt"] == ["vid00000001", "vid00000002"]
    finally:
        app._abo_flach, app._json_speichern = echt_flach, echt_json
        app._abos[:] = [a for a in app._abos if a.get("name") != "TestKanal"]


def test_mix_erkennen_und_limit():
    # Build 98 (der Besitzer): YouTube-Mixe (Radio, list=RD…) sind endlos + nicht-
    # deterministisch (mass 1877 vs 563 Titel fuer denselben Mix) —
    # die Anzahl ist ab jetzt WAEHLBAR (1..500, Default 50), nie „alle".
    assert app._ist_mix("https://www.youtube.com/watch?v=a&list=RDa") is True
    assert app._ist_mix("https://www.youtube.com/watch?v=a&list=RDCLAK5uy_x") is True
    assert app._ist_mix("https://www.youtube.com/watch?v=a&list=PLnormal") is False
    assert app._ist_mix("https://www.youtube.com/playlist?list=PL1") is False
    assert app._mix_limit(None) == 50                  # Default wie bisher
    assert app._mix_limit(25) == 25
    assert app._mix_limit("100") == 100
    assert app._mix_limit(0) == 50                     # Unsinn -> Default
    assert app._mix_limit(9999) == 500                 # Deckel gegen Endlos-Radio
    assert app._mix_limit("quatsch") == 50


def test_kanal_info_mix_mit_limit():
    # Build 98: kanal_info loest Mixe nur bis zum Wunsch-Limit auf (schnell,
    # keine 20-s-Sanduhr fuer 1800 Titel) und meldet mix:true fuers Frontend.
    rufe = []

    def fake_flach(url, limit=60, mit_cookies=True):
        rufe.append(limit)
        return {"title": "Mix - Test", "id": "RDabc",
                "entries": [{"id": f"v{i:010d}"} for i in range(min(limit, 25))]}

    echt = app._abo_flach
    app._abo_flach = fake_flach
    try:
        d = app.kanal_info("https://www.youtube.com/watch?v=abc&list=RDabc", limit=25)
        assert d.get("ok") and d.get("mix") is True and d["anzahl"] == 25
        assert rufe == [25]
        d2 = app.kanal_info("https://www.youtube.com/playlist?list=PL1")
        assert d2.get("mix") is False and rufe[-1] == 5000   # Nicht-Mix wie bisher
    finally:
        app._abo_flach = echt


def test_addon_hab():
    # Build 98 (der Besitzer): das Addon fragt, ob ein Video schon in der Bibliothek
    # ist (Hover-Knopf wird gruen). Reine Key-Suche, kein Netz.
    app._geladen["vidHAB00001|audio"] = {"name": "t.mp3"}
    app._geladen["vidHAB00001|beste"] = {"name": "t.mp4"}
    try:
        d = app.addon_hab("vidHAB00001")
        assert d["da"] is True and sorted(d["formate"]) == ["audio", "beste"]
        assert app.addon_hab("gibtsnich123") == {"da": False, "formate": []}
        assert app.addon_hab("") == {"da": False, "formate": []}
    finally:
        app._geladen.pop("vidHAB00001|audio", None)
        app._geladen.pop("vidHAB00001|beste", None)


def test_playlist_einreihen():
    # Build 100 (der Besitzer): Entdecker-Downloads sammeln sich automatisch in einer
    # benannten Playlist („✨ Entdeckt 23.07.") — anlegen falls neu, nie doppelt.
    still = lambda *a, **k: None                       # noqa: E731
    echt_pl, echt_json = app._playlists_speichern, app._json_speichern
    app._playlists_speichern, app._json_speichern = still, still
    app._geladen["vidENT00001|audio"] = {"name": "e.mp3"}
    try:
        app._playlist_einreihen("✨ Entdeckt 23.07.", "vidENT00001|audio")
        pl = next(p for p in app._playlists if p.get("name") == "✨ Entdeckt 23.07.")
        assert pl["items"] == ["vidENT00001|audio"]
        app._playlist_einreihen("✨ Entdeckt 23.07.", "vidENT00001|audio")
        assert pl["items"] == ["vidENT00001|audio"]    # nicht doppelt
        app._playlist_einreihen("", "vidENT00001|audio")           # kein Name -> no-op
        app._playlist_einreihen("✨ Entdeckt 23.07.", "fremd|audio")  # nicht geladen -> no-op
        assert pl["items"] == ["vidENT00001|audio"]
    finally:
        app._playlists_speichern, app._json_speichern = echt_pl, echt_json
        app._playlists[:] = [p for p in app._playlists if p.get("name") != "✨ Entdeckt 23.07."]
        app._geladen.pop("vidENT00001|audio", None)


def test_entdecken_bibliothek():
    # Build 106 (der Besitzer): ✨ ohne gewählte Playlist = die GANZE Bibliothek als
    # Quelle. Seeds gewichtet nach plays (was der Besitzer wirklich hört), max 1 Seed
    # je Künstler (Vielfalt); Import-Dateien ohne echte YouTube-Id fallen raus.
    def fake_flach(url, limit=60, mit_cookies=True):
        return {"entries": [{"id": "neuFund0001", "title": "Neu", "duration": 100}]}

    echt = app._abo_flach
    app._abo_flach = fake_flach
    app._geladen["vielGSPLT01|audio"] = {"name": "a.mp3", "plays": 50, "kuenstler": "Kate Bush"}
    app._geladen["vielGSPLT02|audio"] = {"name": "b.mp3", "plays": 40, "kuenstler": "Kate Bush"}
    app._geladen["andereBand1|audio"] = {"name": "c.mp3", "plays": 30, "kuenstler": "Survivor"}
    app._geladen["lokal-abcdef12345|lokal"] = {"name": "fremd.mp4", "importiert": True}
    try:
        d = app.entdecken("", seeds=2, je_seed=5)      # leer = Bibliothek
        assert d.get("ok") and d["seeds"] == 2
        assert [f["id"] for f in d["funde"]] == ["neuFund0001"]
        # Künstler-Dedupe: die 2 Seeds dürfen nicht beide Kate Bush sein
        assert d.get("quelle") == "bibliothek"
    finally:
        app._abo_flach = echt
        for k in ("vielGSPLT01|audio", "vielGSPLT02|audio", "andereBand1|audio",
                  "lokal-abcdef12345|lokal"):
            app._geladen.pop(k, None)


def test_datei_fp():
    # Bibliothek 2.0, Etappe 1 (Freigabe): Content-Fingerabdruck (Besitzer-„Magnet"-
    # Idee) — sha1 ueber erste + letzte 64 KB + Groesse (OpenSubtitles-Stil).
    # Erkennt eine Datei am INHALT: Umbenennen aendert nichts, Inhalt schon.
    import tempfile
    d = tempfile.mkdtemp()
    p1 = os.path.join(d, "Song [abc123def45].mp3")
    with open(p1, "wb") as f:
        f.write(b"A" * 200000)                         # 200 KB
    fp1 = app._datei_fp(p1)
    assert fp1 and len(fp1) == 40                      # sha1-Hex
    p2 = os.path.join(d, "Song ohne Klammern.mp3")     # UMBENANNT -> gleicher fp
    os.rename(p1, p2)
    assert app._datei_fp(p2) == fp1
    with open(p2, "ab") as f:                          # Inhalt geaendert -> anderer fp
        f.write(b"B")
    assert app._datei_fp(p2) != fp1
    klein = os.path.join(d, "mini.mp3")                # kleiner als 128 KB
    with open(klein, "wb") as f:
        f.write(b"x" * 1000)
    assert len(app._datei_fp(klein)) == 40
    assert app._datei_fp(os.path.join(d, "fehlt.mp3")) == ""   # weg -> leer, kein Crash


def test_mb_pro_min(monkeypatch):
    # Build 105 („wie viel lade ich ungefähr?"): Groessen-Schaetzung
    # (Median MB/min je Qualitaet); zu wenig Datenpunkte -> ehrliche
    # Erfahrungs-Fallbacks.
    # ISOLIERT von echter DB (Vorfall 25.07.: der Test rechnete ueber die
    # ECHTEN Eintraege mit — als der Besitzer sechs kleine Ausschnitte erzeugte, kippte
    # der Median von ~10 auf 2,1 und der Test wurde rot, ohne dass Code falsch
    # war. Tests fassen nie echte Daten an — auch nicht lesend, wenn das
    # Ergebnis davon abhaengt.)
    fixtures = {f"mbtest{i:05d}|audio": {"groesse": g, "dauer": d, "qualitaet": "audio"}
                for i, (g, d) in enumerate([(30e6, 180), (40e6, 240), (35e6, 200),
                                            (50e6, 300), (28e6, 170)])}
    # Ein Ausschnitt in den Daten darf die Schaetzung NICHT verzerren
    # (Build 144q): er ist kein Download, erbt aber die Qualitaet.
    fixtures["mbtest99999|clipabc"] = {"groesse": 1.4e6, "dauer": 42, "qualitaet": "audio"}
    monkeypatch.setattr(app, "_geladen", fixtures)
    f = app._mb_pro_min("audio")
    assert 8 <= f <= 12                            # ~10 MB/min, Clip ignoriert
    assert app._mb_pro_min("2160p") == 60          # keine Daten -> Fallback
    assert app._mb_pro_min("unbekannt") == 25      # unbekannte Qualitaet -> beste-Fallback


def test_entdecken():
    # Build 99 (der Besitzer): „📻 Neues entdecken" — Radio-Mixe zu Playlist-Titeln
    # aufloesen, ALLES Bekannte (Bibliothek + Seeds) rausfiltern; Titel, die
    # in MEHREREN Seed-Mixen auftauchen, zuerst (staerkstes Signal).
    rufe = []

    def fake_flach(url, limit=60, mit_cookies=True):
        rufe.append(url)
        sid = url.split("v=")[1].split("&")[0]
        gemeinsam = {"id": "neuBEIDE001", "title": "Ueberall", "duration": 200}
        if sid == "seedA000001":
            return {"entries": [gemeinsam,
                                {"id": "seedA000001", "title": "der Seed selbst"},
                                {"id": "altGELADEN1", "title": "kenn ich schon"},
                                {"id": "neuNURA0001", "title": "Nur in A", "duration": 100}]}
        return {"entries": [gemeinsam,
                            {"id": "neuNURB0001", "title": "Nur in B", "duration": 150}]}

    echt_flach = app._abo_flach
    app._abo_flach = fake_flach
    app._playlists.append({"id": "plENT", "name": "Entdecker-Test",
                           "items": ["seedA000001|audio", "seedB000001|audio"]})
    app._geladen["seedA000001|audio"] = {"name": "a.mp3"}
    app._geladen["seedB000001|audio"] = {"name": "b.mp3"}
    app._geladen["altGELADEN1|beste"] = {"name": "alt.mp4"}
    try:
        d = app.entdecken("plENT", seeds=2, je_seed=25)
        assert d.get("ok") and d["seeds"] == 2 and len(rufe) == 2
        ids = [f["id"] for f in d["funde"]]
        assert ids[0] == "neuBEIDE001"                 # Score 2 zuerst
        assert d["funde"][0]["score"] == 2
        assert set(ids) == {"neuBEIDE001", "neuNURA0001", "neuNURB0001"}
        assert "altGELADEN1" not in ids                # Bibliothek gefiltert
        assert "seedA000001" not in ids                # Seeds gefiltert
        leer = app.entdecken("gibtsnicht")
        assert leer.get("fehler")
    finally:
        app._abo_flach = echt_flach
        app._playlists[:] = [p for p in app._playlists if p.get("id") != "plENT"]
        for k in ("seedA000001|audio", "seedB000001|audio", "altGELADEN1|beste"):
            app._geladen.pop(k, None)


def test_abo_baseline_shorts_fallback():
    # Build 91 (Simulations-Fund): Shorts-only-Kanaele (@YouTubeShorts) haben
    # KEINEN /videos-Tab — yt-dlp liefert 404/leer. Dann den /shorts-Tab
    # probieren, statt das Abo mit „ohne Videos" abzulehnen. Tab-Titel wie
    # „Kanal - Videos" verlieren ihr Suffix (sonst wird es der Abo-Name).
    def fake_flach(url, limit=60, mit_cookies=True):
        if url.endswith("/shorts"):
            return {"title": "ShortsKanal - Shorts", "channel_id": "UCshorts",
                    "entries": [{"id": "shrt0000001"}]}
        return {}                                      # /videos-Tab existiert nicht

    echt_flach = app._abo_flach
    app._abo_flach = fake_flach
    try:
        url, ids, titel, info = app._abo_baseline("https://www.youtube.com/@S/videos")
        assert url == "https://www.youtube.com/@S/shorts"
        assert ids == ["shrt0000001"]
        assert titel == "ShortsKanal"                  # Suffix „ - Shorts" weg
        assert info.get("channel_id") == "UCshorts"
        # Playlist-URL ohne /videos-Ende: KEIN Shorts-Umweg, leer bleibt leer
        url2, ids2, _, _ = app._abo_baseline("https://www.youtube.com/playlist?list=PLx")
        assert url2.endswith("list=PLx") and ids2 == []
    finally:
        app._abo_flach = echt_flach


def test_abo_baseline_topic_uploads():
    # Build 91 (Simulations-Fund): Kuenstler-Topic-Kanaele (auto-generiert,
    # „Kate Bush - Topic") haben WEDER videos- noch shorts-Tab — erst die
    # Uploads-Playlist UU<Kanal-Suffix> traegt die Songs. Namens-Praefix
    # „Uploads from " gehoert nicht in den Abo-Namen.
    def fake_flach(url, limit=60, mit_cookies=True):
        if "list=UUtopicsuffix" in url:
            return {"title": "Uploads from X - Topic", "channel_id": "UCtopicsuffix",
                    "entries": [{"id": "song0000001"}, {"id": "song0000002"}]}
        return {}                                      # beide Tabs fehlen

    echt_flach = app._abo_flach
    app._abo_flach = fake_flach
    try:
        url, ids, titel, info = app._abo_baseline(
            "https://www.youtube.com/channel/UCtopicsuffix/videos")
        assert url == "https://www.youtube.com/playlist?list=UUtopicsuffix"
        assert ids == ["song0000001", "song0000002"]
        assert titel == "X - Topic"                    # „Uploads from " weg
        assert info.get("channel_id") == "UCtopicsuffix"
        # /@handle ohne Kanal-ID: kein UU-Ausweg ableitbar -> ehrlich leer
        url2, ids2, _, _ = app._abo_baseline("https://www.youtube.com/@X/videos")
        assert ids2 == []
    finally:
        app._abo_flach = echt_flach


def test_abo_delete_mit_videos():
    # Build 95 (der Besitzer): Abo entfernen optional MIT den über das Abo geladenen
    # Videos — NUR Inhalte der eigenen Abo-Playlist (wie abo_aufraeumen),
    # Papierkorb statt hart, manuell Geladenes bleibt unberührt.
    import tempfile
    d = tempfile.mkdtemp()
    alt_ordner = app.ABO_INDEX_ORDNER
    app.ABO_INDEX_ORDNER = d
    still = lambda *a, **k: None                       # noqa: E731
    echt_json, echt_pl = app._json_speichern, app._playlists_speichern
    echt_del = app._datei_loeschen
    app._json_speichern, app._playlists_speichern = still, still
    weg = []
    app._datei_loeschen = lambda key: weg.append(key)
    app._abos.append({"id": "aboWEG", "name": "K", "qualitaet": "audio", "playlist_id": "plWEG"})
    app._playlists.append({"id": "plWEG", "name": "K", "items": ["vidA0000001|audio", "vidB0000001|audio"]})
    app._geladen["vidA0000001|audio"] = {"name": "a.mp3"}
    app._geladen["vidB0000001|audio"] = {"name": "b.mp3"}
    app._geladen["fremd0000001|audio"] = {"name": "f.mp3"}   # NICHT vom Abo — muss bleiben
    try:
        r = app.abo_aktion({"art": "delete", "id": "aboWEG", "mit_videos": True})
        assert r.get("ok") and r.get("geloescht") == 2
        assert sorted(weg) == ["vidA0000001|audio", "vidB0000001|audio"]
        assert "vidA0000001|audio" not in app._geladen
        assert "vidB0000001|audio" not in app._geladen
        assert "fremd0000001|audio" in app._geladen            # unberührt
        assert not any(a.get("id") == "aboWEG" for a in app._abos)
        assert not any(p.get("id") == "plWEG" for p in app._playlists)
        # OHNE mit_videos: nur das Abo geht (Bestandsverhalten)
        app._abos.append({"id": "aboBLEIBT", "name": "B", "qualitaet": "audio"})
        r2 = app.abo_aktion({"art": "delete", "id": "aboBLEIBT"})
        assert r2.get("ok") and r2.get("geloescht", 0) == 0
        assert "fremd0000001|audio" in app._geladen
    finally:
        app.ABO_INDEX_ORDNER = alt_ordner
        app._json_speichern, app._playlists_speichern = echt_json, echt_pl
        app._datei_loeschen = echt_del
        app._abos[:] = [a for a in app._abos if a.get("id") not in ("aboWEG", "aboBLEIBT")]
        app._playlists[:] = [p for p in app._playlists if p.get("id") != "plWEG"]
        for k in ("vidA0000001|audio", "vidB0000001|audio", "fremd0000001|audio"):
            app._geladen.pop(k, None)


def test_abo_heilen():
    # Build 91: Bestands-Abos aus der Build-88-Zeit tragen den blossen
    # Kanal-Link + Reiter-IDs als Baseline (Besitzer-KateBush-Abo). Heilen =
    # URL normalisieren, Baseline NEU holen (ohne Downloads), Folgen-Cache
    # verwerfen. Netz weg ⇒ alles bleibt unveraendert (nicht-destruktiv).
    import json
    import tempfile
    d = tempfile.mkdtemp()
    alt_ordner = app.ABO_INDEX_ORDNER
    app.ABO_INDEX_ORDNER = d
    echt_flach, echt_json = app._abo_flach, app._json_speichern
    app._json_speichern = lambda *a, **k: None
    abo = {"id": "aboHEIL", "url": "https://www.youtube.com/channel/UCkaputt",
           "name": "Kanal", "qualitaet": "beste",
           "bekannt": ["UCkaputt", "UCkaputt"], "feed": ""}
    cache = os.path.join(d, "aboHEIL.json")
    with open(cache, "w", encoding="utf-8") as f:
        json.dump({"folgen": [{"id": "UCkaputt", "titel": "Kanal - Videos"}]}, f)
    try:
        app._abo_flach = lambda url, limit=60, mit_cookies=True: {}          # Netz/Kanal weg
        assert app._abo_heilen(abo) == (False, False)
        assert abo["url"] == "https://www.youtube.com/channel/UCkaputt"
        assert abo["bekannt"] == ["UCkaputt", "UCkaputt"]  # unveraendert
        assert os.path.exists(cache)

        app._abo_flach = lambda url, limit=60, mit_cookies=True: {
            "title": "Kanal", "channel_id": "UCkaputt",
            "entries": [{"id": "vidA0000001"}, {"id": "vidB0000001"}]}
        assert app._abo_heilen(abo) == (True, True)
        assert abo["url"] == "https://www.youtube.com/channel/UCkaputt/videos"
        assert abo["bekannt"] == ["vidA0000001", "vidB0000001"]
        assert abo["feed"].endswith("channel_id=UCkaputt")
        assert not os.path.exists(cache)                   # Reiter-Cache verworfen

        assert app._abo_heilen(abo) == (True, False)       # schon sauber
    finally:
        app.ABO_INDEX_ORDNER = alt_ordner
        app._abo_flach, app._json_speichern = echt_flach, echt_json


def test_abos_pruefen_heilt_ohne_lawine():
    # Build 91, Lawinen-Schutz: Die Heilung erneuert die Baseline — die
    # aktuellen Videos des Kanals duerfen danach NICHT als „neu" in die
    # Warteschlange rauschen. Kein einziger Download-Thread darf starten.
    starts = []

    class FakeThread:
        def __init__(self, *a, **k):
            starts.append(k)

        def start(self):
            pass

    echt_thread, echt_rss = app.threading.Thread, app._abo_rss_ids
    echt_flach, echt_json = app._abo_flach, app._json_speichern
    alt_abos = app._abos[:]
    app.threading.Thread = FakeThread
    app._abo_rss_ids = lambda feed: None                   # kein Netz im Test
    app._json_speichern = lambda *a, **k: None
    app._abo_flach = lambda url, limit=60, mit_cookies=True: {
        "title": "Kanal", "channel_id": "UCheil",
        "entries": [{"id": "vidN0000001"}, {"id": "vidN0000002"}]}
    abo = {"id": "aboLAWINE", "url": "https://www.youtube.com/@Kanal",
           "name": "Kanal", "qualitaet": "beste",
           "bekannt": ["UCheil", "UCheil"], "feed": "", "neu": 0}
    app._abos[:] = [abo]
    try:
        app.abos_pruefen()
        assert starts == []                                # KEINE Download-Lawine
        assert abo["url"] == "https://www.youtube.com/@Kanal/videos"
        assert abo["bekannt"] == ["vidN0000001", "vidN0000002"]
    finally:
        app.threading.Thread, app._abo_rss_ids = echt_thread, echt_rss
        app._abo_flach, app._json_speichern = echt_flach, echt_json
        app._abos[:] = alt_abos


def test_dubletten_score():
    # Dubletten-Heilung (14.07.): bei mehreren Einträgen auf dieselbe Datei
    # gewinnt der echte Download vor dem Ordner-Import, benannte Qualität vor
    # 'lokal', Kanal-Info gibt den Ausschlag.
    echt = {"qualitaet": "audio", "uploader": "Kanal"}
    import_lokal = {"qualitaet": "lokal", "importiert": True}
    import_audio = {"qualitaet": "audio", "importiert": True}
    assert app._dubletten_score(echt) > app._dubletten_score(import_audio)
    assert app._dubletten_score(import_audio) > app._dubletten_score(import_lokal)
    assert app._dubletten_score({"qualitaet": "beste"}) > app._dubletten_score({"qualitaet": "lokal"})


def test_vtt_verwaist():
    # Selbstheilung 14.07.: verwaiste .vtt erkennen — gehörige Untertitel
    # (<stamm>.<sprache>.vtt neben existierendem Medium) bleiben, Doppelungen
    # aus dem Alt-Index-Bug (.de.de.vtt) und Reste ohne Medium fliegen raus.
    stems = {r"c:\d\mp3\song [abc12345678]".lower(),
             r"c:\d\mp3\mr. blue sky [xyz98765432]".lower()}
    assert app._vtt_verwaist(r"C:\d\mp3\Song [abc12345678].de.vtt", stems) is False
    assert app._vtt_verwaist(r"C:\d\mp3\Song [abc12345678].ja-orig.vtt", stems) is False
    assert app._vtt_verwaist(r"C:\d\mp3\Song [abc12345678].vtt", stems) is False
    assert app._vtt_verwaist(r"C:\d\mp3\Mr. Blue Sky [xyz98765432].en.vtt", stems) is False
    assert app._vtt_verwaist(r"C:\d\mp3\Song [abc12345678].de.de.vtt", stems) is True
    assert app._vtt_verwaist(r"C:\d\mp3\Geloescht [ttt11111111].de.vtt", stems) is True


def test_ist_untertitel_fehler():
    # Vorfall 11.07.: YouTube drosselte die Untertitel (429) und der ganze
    # Download hing stundenlang bei 0% — solche Fehler müssen als "heilbar
    # ohne Untertitel" erkannt werden.
    ja = "Unable to download video subtitles for 'de': HTTP Error 429: Too Many Requests"
    assert app._ist_untertitel_fehler(ja) is True
    assert app._ist_untertitel_fehler("ERROR: Unable to download video subtitles") is True
    # KEINE Untertitel-Heilung bei anderen Fehlern (Video-429, Geo, Formate):
    assert app._ist_untertitel_fehler("HTTP Error 429: Too Many Requests") is False
    assert app._ist_untertitel_fehler("Requested format is not available") is False
    assert app._ist_untertitel_fehler("") is False


def test_datei_videoid_kette():
    # Bibliothek 2.0 (Build 110): DIE zentrale Auflösung Datei -> Video-Id.
    # Stufe 1 Name, Stufe 2 bekannter DB-Pfad, Stufe 3 Content-Fingerabdruck —
    # Grundlage dafür, dass Dateinamen ihre [Id]-Klammern verlieren dürfen.
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    mit_id = os.path.join(d, "Song [abcdef12345].mp3")
    ohne = os.path.join(d, "Sauberer Name.mp3")
    kopie = os.path.join(d, "Verschoben und umbenannt.mp3")
    with open(ohne, "wb") as f:
        f.write(b"INHALT-A" * 500)
    shutil.copy(ohne, kopie)
    alt_geladen = app._geladen
    app._geladen = {"vidPfad0001|audio": {"pfad": ohne},
                    "vidFpxx0001|audio": {"fp": app._datei_fp(kopie)}}
    try:
        assert app._datei_videoid(mit_id) == "abcdef12345"      # Name (Datei muss nicht existieren)
        assert app._datei_videoid(ohne) == "vidPfad0001"        # bekannter Pfad
        assert app._datei_videoid(kopie) == "vidFpxx0001"       # Fingerabdruck
        assert app._datei_videoid(os.path.join(d, "gibtsnicht.mp3")) == ""
    finally:
        app._geladen = alt_geladen


def test_fp_von_cache():
    # Build 110: Cache liefert stabil, erkennt aber Inhalts-Änderungen (mtime).
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "x.mp3")
    with open(p, "wb") as f:
        f.write(b"ALT" * 100)
    fp1 = app._fp_von(p)
    assert fp1 and app._fp_von(p) == fp1              # zweiter Aufruf: aus dem Cache
    with open(p, "wb") as f:
        f.write(b"NEU-INHALT" * 100)
    t = time.time() + 5
    os.utime(p, (t, t))                               # mtime sicher verschieben
    fp2 = app._fp_von(p)
    assert fp2 and fp2 != fp1


def test_technik_backfill_fp():
    # Build 110: der Start-Backfill trägt fp für Bestands-Einträge nach — auch
    # wenn acodec längst da ist (kein ffprobe-Aufruf nötig); Einträge ohne
    # Datei bleiben unangetastet, nichts crasht.
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "Bestand [bestand0001].mp3")
    with open(p, "wb") as f:
        f.write(b"BESTAND" * 300)
    alt_ziel, alt_json, alt_geladen = app.ziel_ordner, app._json_speichern, app._geladen
    app.ziel_ordner = lambda: d
    app._json_speichern = lambda *a, **k: None
    app._geladen = {"bestand0001|audio": {"acodec": "mp3", "pfad": p},
                    "wegdatei001|audio": {"acodec": "mp3"}}     # keine Datei -> bleibt ohne fp
    try:
        app.technik_backfill()
        assert app._geladen["bestand0001|audio"].get("fp") == app._datei_fp(p)
        assert "fp" not in app._geladen["wegdatei001|audio"]
    finally:
        app.ziel_ordner, app._json_speichern = alt_ziel, alt_json
        app._geladen = alt_geladen


def test_id_tag_rundlauf_und_kette():
    # Build 111 (Bibliothek 2.0 Schicht 2): Video-Id als Tag IN der mp3.
    # Schreiben -> Lesen liefert die Id zurück; das fp ÄNDERT sich durchs Tag
    # (deshalb gilt: erst Tag, dann fp speichern); die Kette erkennt eine
    # getaggte Datei auch OHNE jeden DB-Eintrag (Nutzer-Kopie-Szenario).
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "Vom Nutzer kopiert.mp3")
    with open(p, "wb") as f:
        f.write(b"\xff\xfbAUDIO" * 400)
    fp_vorher = app._datei_fp(p)
    assert app._id_tag_schreiben(p, "tagvid00001") is True
    assert app._id_tag_lesen(p) == "tagvid00001"
    assert app._datei_fp(p) != fp_vorher              # Tag verschiebt den Inhalt
    assert app._datei_videoid(p) == "tagvid00001"     # Stufe 4, ganz ohne DB
    # Grenzen: Video-Container werden NIE beschrieben (GB-Rewrite-Gefahr),
    # leere Id auch nicht.
    assert app._id_tag_schreiben(os.path.join(d, "film.mp4"), "tagvid00001") is False
    assert app._id_tag_schreiben(p, "") is False


def test_technik_backfill_idtag():
    # Build 111: der Backfill taggt EIGENE Bestands-Downloads (und erneuert
    # danach fp+Größe); importierte Fremd-Dateien bleiben unangetastet.
    import tempfile
    d = tempfile.mkdtemp()
    eigen = os.path.join(d, "Eigener Download [eigenvid001].mp3")
    fremd = os.path.join(d, "Besitzer-CD-Rip.mp3")
    for pf in (eigen, fremd):
        with open(pf, "wb") as f:
            f.write(b"\xff\xfbBESTAND" * 300)
    fp_fremd = app._datei_fp(fremd)
    alt_ziel, alt_json, alt_geladen = app.ziel_ordner, app._json_speichern, app._geladen
    app.ziel_ordner = lambda: d
    app._json_speichern = lambda *a, **k: None
    app._geladen = {"eigenvid001|audio": {"acodec": "mp3", "pfad": eigen,
                                          "fp": app._datei_fp(eigen)},
                    "fremdvid001|audio": {"acodec": "mp3", "pfad": fremd,
                                          "fp": fp_fremd, "importiert": True}}
    try:
        app.technik_backfill()
        e = app._geladen["eigenvid001|audio"]
        assert e.get("idtag") is True
        assert app._id_tag_lesen(eigen) == "eigenvid001"
        assert e.get("fp") == app._datei_fp(eigen)     # fp NACH dem Tag erneuert
        f2 = app._geladen["fremdvid001|audio"]
        assert f2.get("idtag") is False                # nur markiert …
        assert app._datei_fp(fremd) == fp_fremd        # … Datei unverändert
    finally:
        app.ziel_ordner, app._json_speichern = alt_ziel, alt_json
        app._geladen = alt_geladen


def test_dateiname_bauen_schema():
    # Build 113 (der Besitzer): Bausteine wählbar UND in der Reihenfolge schiebbar.
    e = {"titel": "Prince - Purple Rain (Official Music Video) [HD]",
         "kuenstler": "Prince", "track": "Purple Rain", "album": "Purple Rain",
         "jahr": "1984", "track_nr": 7}
    bau = app._dateiname_bauen
    assert bau(e, schema=["kuenstler", "titel"]) == "Prince - Purple Rain"
    assert bau(e, schema=["titel", "kuenstler"]) == "Purple Rain - Prince"
    assert bau(e, schema=["nr", "kuenstler", "titel"]) == "07 Prince - Purple Rain"
    assert bau(e, schema=["kuenstler", "titel", "album", "jahr"]) == \
        "Prince - Purple Rain (Purple Rain) (1984)"
    # „Zusatz" trägt nur, was die AUFNAHME beschreibt — Werbe-Klammern fliegen raus.
    live = {"titel": "Fleetwood Mac - Landslide (Live) (Official Video) [HD]"}
    assert bau(live, schema=["kuenstler", "titel", "zusatz"]) == \
        "Fleetwood Mac - Landslide (Live)"
    # Video-Id nur, wenn ausdrücklich gewählt
    mit_id = dict(e, _vid="uW1UIDYmYyI")
    assert bau(mit_id, schema=["kuenstler", "titel", "id"]) == \
        "Prince - Purple Rain [uW1UIDYmYyI]"
    # Windows-verbotene Zeichen verschwinden, nichts bleibt am Ende hängen
    boese = {"titel": "AC/DC - T.N.T. ?", "kuenstler": "AC/DC", "track": "T.N.T. ?"}
    gebaut = bau(boese, schema=["kuenstler", "titel"])
    assert not set(gebaut) & set('<>:"/\\|?*') and not gebaut.endswith((".", " "))


def test_orig_tag_und_undo():
    # Build 113: der ursprüngliche Name wird IN der Datei vermerkt (der Besitzer) und
    # „↩ Rückgängig" nimmt den letzten Lauf zurück — auch die .vtt.
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "Prince - Purple Rain (Official Video) [vidorig0001].mp3")
    v = os.path.join(d, "Prince - Purple Rain (Official Video) [vidorig0001].de.vtt")
    for pf in (p, v):
        with open(pf, "wb") as f:
            f.write(b"\xff\xfbTON" * 300)
    alt_json, alt_sag, alt_geladen = app._json_speichern, app._sag, app._geladen
    alt_prot = app.PROTOKOLL_PFAD
    app.PROTOKOLL_PFAD = os.path.join(d, "protokoll.json")
    app._sag = lambda *a, **k: None
    app._json_speichern = alt_json          # echtes Speichern nur für die Protokoll-Datei
    gespeichert = {}

    def faelschung(pfad, daten):
        if pfad == app.PROTOKOLL_PFAD:
            return alt_json(pfad, daten)
        gespeichert["db"] = True
    app._json_speichern = faelschung
    app._geladen = {"vidorig0001|audio": {"pfad": p, "fp": "fpO", "titel": "Prince - Purple Rain (Official Video)",
                                          "kuenstler": "Prince", "track": "Purple Rain"}}
    try:
        r = app.migration_anwenden(go=True, schema=["kuenstler", "titel"])
        assert r["umbenannt"] == 1
        neu = os.path.join(d, "Prince - Purple Rain.mp3")
        assert os.path.isfile(neu) and os.path.isfile(os.path.join(d, "Prince - Purple Rain.de.vtt"))
        assert app._orig_tag(neu) == os.path.basename(p)      # Original steht IN der Datei
        assert app._geladen["vidorig0001|audio"]["pfad"] == neu
        z = app.migration_rueckgaengig()
        assert z == {"ok": True, "zurueck": 2, "blockiert": 0}
        assert os.path.isfile(p) and os.path.isfile(v) and not os.path.exists(neu)
        assert app._geladen["vidorig0001|audio"]["pfad"] == p
        assert app.migration_rueckgaengig()["ok"] is False     # Protokoll ist leer
    finally:
        app._json_speichern, app._sag = alt_json, alt_sag
        app._geladen, app.PROTOKOLL_PFAD = alt_geladen, alt_prot


def test_migration_probelauf_und_anwenden():
    # Build 112 (Klammern-Projekt): Probelauf listet nur, Anwenden benennt
    # NUR Konfliktfreies um — additiv, .vtt wandert mit, DB zieht nach.
    import tempfile
    d = tempfile.mkdtemp()
    a = os.path.join(d, "Song A [aaaavid0001].mp3")
    av = os.path.join(d, "Song A [aaaavid0001].de.vtt")
    b = os.path.join(d, "Song B [bbbbvid0001].mp3")          # ohne fp/Tag -> gesperrt
    c = os.path.join(d, "Song C [ccccvid0001].mp3")          # Ziel existiert schon
    czal = os.path.join(d, "Song C.mp3")
    for pf in (a, av, b, c, czal):
        with open(pf, "wb") as f:
            f.write(b"\xff\xfbX" * 200)
    # LEHRE aus dem 23.07.-Vorfall: _geladen KOMPLETT ersetzen, nie in des Besitzers
    # echte DB einfügen — migration_anwenden(go=True) hätte sonst (und HAT
    # einmal!) die echte Bibliothek umbenannt. Rollback war nur dank
    # fp/DB-Pfaden trivial; der Test läuft seitdem vollisoliert.
    alt_json, alt_sag, alt_geladen = app._json_speichern, app._sag, app._geladen
    app._json_speichern = lambda *ar, **k: None
    app._sag = lambda *ar, **k: None
    app._geladen = {
        "aaaavid0001|audio": {"pfad": a, "fp": "fpA"},
        "bbbbvid0001|audio": {"pfad": b},
        "ccccvid0001|audio": {"pfad": c, "fp": "fpC"},
    }
    try:
        plan = {x["key"]: x for x in app.migration_probelauf()}
        assert plan["aaaavid0001|audio"]["konflikt"] == ""
        assert plan["aaaavid0001|audio"]["neu"] == os.path.join(d, "Song A.mp3")
        assert plan["aaaavid0001|audio"]["vtt"] == [av]
        assert "Sicherheitsnetz" in plan["bbbbvid0001|audio"]["konflikt"]
        assert "existiert" in plan["ccccvid0001|audio"]["konflikt"]
        assert os.path.isfile(a)                              # Probelauf fasst NICHTS an
        r0 = app.migration_anwenden()                         # ohne go: verweigert
        assert r0.get("ok") is False and os.path.isfile(a)
        r = app.migration_anwenden(go=True)
        assert r == {"ok": True, "umbenannt": 1, "uebersprungen": 2}
        assert os.path.isfile(os.path.join(d, "Song A.mp3"))
        assert os.path.isfile(os.path.join(d, "Song A.de.vtt"))
        assert not os.path.exists(a) and not os.path.exists(av)
        assert os.path.isfile(b) and os.path.isfile(c)        # Konflikte unangetastet
        e = app._geladen["aaaavid0001|audio"]
        assert e["pfad"].endswith("Song A.mp3") and e["name"] == "Song A.mp3"
    finally:
        app._json_speichern, app._sag = alt_json, alt_sag
        app._geladen = alt_geladen


def test_pfad_da():
    # Build 109 (Failsafe): das Sync-Fenster graut tote Pfade nur aus und
    # fragt live nach — die Antwort muss die Wirklichkeit JETZT spiegeln.
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        assert app.pfad_da(d)["da"] is True
    assert app.pfad_da(d)["da"] is False            # nach dem with wieder weg
    assert app.pfad_da("")["da"] is False
    assert app.pfad_da(r"C:\gibt\es\nicht\xyz123")["da"] is False
    assert app.pfad_da("kein\x00pfad")["da"] is False   # kaputte Zeichen crashen nicht


# ---------------------------------------------------------------- Oberflaechen-Waechter (Build 125)

def _oberflaeche_html():
    """Der HTML-Rumpf der Oberflaeche (ohne <style>/<script>) als Baum-Parser-Futter."""
    import oberflaeche
    return oberflaeche.HTML


def _offene_js_strings(text):
    """Zeilen, die MITTEN in einem einzeiligen JS-String enden.

    Die Falle (Vorfall 07.08.): `oberflaeche.py` ist ein Python-Triple-
    String — ein `\\n` im JS-Text wird von Python zum ECHTEN Zeilenumbruch
    und zerreisst das String-Literal. Der Browser bricht dann das GANZE
    Skript ab: die Seite zeigt nur noch ihr statisches Grundgeruest (
    „jetzt seh ich den player und die bibliothek nicht mehr"). Python
    bleibt dabei fehlerfrei, kein bestehender Test merkt es.

    Zeichen-Scanner mit Zustaenden (String ' " `, Zeilen-/Blockkommentar).
    Template-Literale duerfen ueber Zeilen gehen, ' und " nicht.
    """
    zustand = None            # None | "'" | '"' | '`' | '//' | '/*' | 're'
    offen = []
    zeile = 1
    vorher = ""               # letztes bedeutendes Zeichen (fuer Regex-Erkennung)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if zustand == "re":                   # Regex-Literal /…/flags
            if c == "\\":
                i += 2
                continue
            if c == "/":
                zustand = None
                vorher = "/"
            elif c == "\n":
                zustand = None                # unbeendet ⇒ war doch Division
                zeile += 1
            i += 1
            continue
        if c == "\n":
            if zustand in ("'", '"'):
                offen.append(zeile)
                zustand = None            # nicht ewig weiterschleppen
            elif zustand == "//":
                zustand = None
            zeile += 1
            i += 1
            continue
        if zustand in ("'", '"', "`"):
            if c == "\\":
                i += 2
                continue
            if c == zustand:
                zustand = None
            i += 1
            continue
        if zustand == "//":
            i += 1
            continue
        if zustand == "/*":
            if text.startswith("*/", i):
                zustand = None
                i += 2
                continue
            i += 1
            continue
        if text.startswith("//", i):
            zustand = "//"
            i += 2
            continue
        if text.startswith("/*", i):
            zustand = "/*"
            i += 2
            continue
        if c == "/" and vorher in "(,=:[!&|?{};+~^*%<>" + "":
            zustand = "re"                    # Regex-Literal, kein Division-/
            i += 1
            continue
        if c in "'\"`":
            zustand = c
            i += 1
            continue
        if not c.isspace():
            vorher = c
        i += 1
    return offen


def _js_teile(html):
    """Nur die <script>-Inhalte (mit Start-Zeilennummer) — HTML-Kommentare
    und mehrzeilige Attribute sind KEIN JavaScript."""
    import re as _re
    aus = []
    for m in _re.finditer(r"<script\b[^>]*>(.*?)</script>", html, _re.S | _re.I):
        aus.append((html[:m.start(1)].count("\n") + 1, m.group(1)))
    return aus


def _html_literale():
    """ALLE ausgelieferten HTML-Strings von SyncYouTube — per Auto-Discovery.

    Handliste waere hier der Fehler (SCHEMA-Regel): eine neue Oberflaeche
    faende niemand. Darum ueber den Syntaxbaum JEDER System-.py-Datei —
    `ast` liefert den String NACH Pythons Escape-Verarbeitung, also genau
    das, was der Browser bekommt. Kein Import noetig (keine Nebenwirkungen).
    """
    import ast
    import glob
    aus = []
    muster = os.path.join(MODUL_DIR, "*.py")
    for pfad in sorted(glob.glob(muster)):
        try:
            baum = ast.parse(open(pfad, encoding="utf-8").read())
        except (OSError, SyntaxError):
            continue
        for knoten in ast.walk(baum):
            if (isinstance(knoten, ast.Constant) and isinstance(knoten.value, str)
                    and "<script" in knoten.value):
                aus.append((os.path.basename(pfad), knoten.lineno, knoten.value))
    return aus


def test_fake_fernbedienung():
    """Wunsch 07.08.: „ein kleines Browserfenster das wie die
    fernbedienung funktioniert" — und der Clip startet erst nach ein paar
    Sekunden Verweilen, nicht sofort."""
    import fernbedienung
    html = fernbedienung.HTML
    for taste in ("ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
                  "Enter", "Escape", "Backspace"):
        assert f'data-taste="{taste}"' in html, f"Fernbedienung ohne Taste {taste}"
    assert "BroadcastChannel" in html and "syncyoutube-fb" in html
    assert "window.opener" in html, "Rueckweg ohne BroadcastChannel fehlt"
    # Die Oberflaeche empfaengt und wirft ECHTE Tasten-Ereignisse (ein Pfad!)
    quelle = _oberflaeche_html()
    i = quelle.index("function fbEmpfangVerkabeln")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "syncyoutube-fb" in b and "KeyboardEvent" in b and "keydown" in b, \
        "Empfaenger muss die bestehende Tastatur-Behandlung nutzen"
    assert "function fernbedienungOeffnen" in quelle and "/fernbedienung" in quelle
    # Nachschlag 07.08.: EIN Weg pro Taste (doppelt = zwei Felder Sprung),
    # EIN Knopf fuer TV an/aus, Zurueck beendet den TV NIE, Maus-Modus,
    # Pause-Symbol folgt dem Zustand, Wiederholung beschleunigt.
    assert "else {" in html and "window.opener" in html, \
        "Fernbedienung darf NUR EINEN Sendeweg nutzen (sonst Doppelsprung)"
    assert "data-maus" in html and "art: 'maus'" in html.replace('"', "'"), \
        "Maus-Modus fehlt"
    assert "zustandAnzeigen" in html and "TV aus" in html, \
        "TV-Knopf muss an UND aus koennen; Pause-Symbol folgt dem Zustand"
    i = quelle.index("function fbEmpfangVerkabeln")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "tvAn)tvZu(); else fernsehModus()" in b.replace(" ", "").replace(
        "tvAn)tvZu();elsefernsehModus()", "tvAn)tvZu(); else fernsehModus()") \
        or ("tvZu()" in b and "fernsehModus()" in b), "TV-Umschalter fehlt"
    assert "fbMausBewegen" in quelle and "fbMausKlick" in quelle
    # Der Besitzer 07.08.: der Maus-Punkt geht mit dem Mauspad (im TV steuert das D-Pad)
    assert "function fbZeigerWeg" in quelle
    i = quelle.index("function fernsehModus")
    assert "fbZeigerWeg()" in quelle[i:_funktionsende(quelle, i)], \
        "Fernsehmodus muss den Maus-Punkt entfernen"
    i = quelle.index("function fbMausBewegen")
    assert "style.display!=='none')return" in quelle[i:_funktionsende(quelle, i)].replace(" ", ""), \
        "im Fernsehmodus darf kein Zeiger wandern"
    # Wiederholung: zeitbasiert (ev.repeat allein traegt nicht) + Spul-Stufen
    i = quelle.index("function tvWiederholungBremst")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "420" in b and "240" in b and "_wdhZahl" in b, \
        "Wiederholung muss zeitbasiert beschleunigen"
    assert "function tvSpulWeite" in quelle and "120" in quelle
    i = quelle.index("function tvKey")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "tvpRel(-tvSpulWeite())" in b and "tvpRel(tvSpulWeite())" in b, \
        "Pfeile im Player muessen mit Beschleunigung spulen"
    # Senkrecht = geometrisch („die direkt darunter liegende kachel")
    assert "function tvNachbarSenkrecht" in quelle
    i = quelle.index("function tvNachbarSenkrecht")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "getBoundingClientRect" in b and "Math.abs" in b, \
        "senkrechte Navigation muss die naechste Kachel GEOMETRISCH suchen"
    i = quelle.index("function tvKey")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "tvWiederholungBremst(ev)" in b, "tvKey muss die Bremse nutzen"
    assert "if(tvFokus.r>=0)tvFokus={r:-1" in b.replace(" ", "").replace(
        "if(tvFokus.r>=0)tvFokus={r:-1", "if(tvFokus.r>=0)tvFokus={r:-1"), \
        "Backspace darf NUR eine Ebene hoch, nie schliessen"
    # Fokus muss sichtbar sein („Ich sehe bei Weiterschauen nicht …")
    assert "box-shadow:0 0 0 2px #fff" in quelle, "Fokus-Rahmen zu unauffaellig"
    # Der Empfang laeuft AB SEITENSTART (Fund am lebenden Objekt 07.08.:
    # nur im Fernsehmodus zu lauschen machte den „TV an"-Knopf der
    # Fernbedienung tot — der soll den Modus ja gerade erst oeffnen).
    init = quelle[quelle.rindex("cmdNowRender();"):]
    assert "fbEmpfangVerkabeln();" in init, \
        "Empfang muss beim Seitenstart verkabelt werden, nicht erst im TV-Modus"
    # Clip-Verzoegerung (der Besitzer): Karte sofort, Video erst spaeter.
    i = quelle.index("function snippetAn")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "_clip=setTimeout" in b.replace(" ", "") and "2200" in b, \
        "der Clip muss verzoegert starten (ein paar Sekunden)"
    assert "autoplay" not in b.split("tv-snip")[1][:200], \
        "das Snippet-Video darf nicht sofort autoplayen"
    i = quelle.index("function snippetAus")
    assert "_clip" in quelle[i:_funktionsende(quelle, i)], \
        "Clip-Timer muss beim Schliessen aufgeraeumt werden"
    # Ausgeliefert unter /fernbedienung, pro Anfrage frisch geladen (die Route
    # selbst prüft tests/test_doppelungen.py am echten Router).
    assert app._seite_frisch("fernbedienung") == fernbedienung.HTML


def test_auslieferung_ohne_nutzerdaten():
    """Dauerregel (07.08.): „die jellyfin datenbank darf nicht dabei sein".

    Zwei Auslieferungswege, zwei Riegel:
    1. Die exe-Bauvorschrift (.spec) darf NUR Programm-Bestandteile buendeln
       (bin/, Bibliotheken) — niemals Daten neben dem Code (Renes Katalog,
       Bilder-Cache, Profile mit Geraete-Token, eigene Playlists/Log).
    2. Das Quellstart-Paket kopiert ausschliesslich VERSIONIERTE Dateien
       (git ls-files) — die Daten sind per .gitignore draussen, also kann
       nichts Privates hineinrutschen, auch kuenftig nicht.
    """
    spec = open(os.path.join(MODUL_DIR, "SyncYouTube.spec"), encoding="utf-8").read()
    verboten = ("filme_katalog", "filme_meta_cache", "filme_bilder", "filme_snippets",
                "filme_merkliste", "profile.json", "playlists.json", "geladen_log",
                "config.json", "token", "abos.json", "wiedergabe")
    drin = [w for w in verboten if w in spec]
    assert not drin, f"Nutzerdaten in der exe-Bauvorschrift: {drin}"
    # datas kommt NUR aus collect_all(<bibliothek>) und den Teilen der Oberfläche
    # (Strukturumbau 25.11.2026: pc_oberflaeche/ und layout_kern.js, beide Code,
    # versioniert) — keine weiteren eigenen Datei-Paare.
    assert "datas = [('pc_oberflaeche', 'pc_oberflaeche'), ('layout_kern.js', '.')]" in spec, \
        "datas darf nur mit den Teilen der Oberfläche starten (keine Daten neben dem Code)"
    teile = os.path.join(MODUL_DIR, "pc_oberflaeche")
    fremd = [os.path.join(o, n) for o, _u, namen in os.walk(teile) for n in namen
             if not n.endswith((".html", ".css", ".js"))]
    assert not fremd, f"in pc_oberflaeche/ liegt etwas anderes als Oberflächen-Code: {fremd}"
    for zeile in spec.splitlines():
        if zeile.strip().startswith("datas +="):
            assert "tmp_ret[0]" in zeile, f"eigene Daten in der exe: {zeile.strip()}"

    quell = open(os.path.join(MODUL_DIR, "tools", "quellstart_paket.py"),
                 encoding="utf-8").read()
    assert '"git", "ls-files"' in quell.replace("'", '"'), \
        "Quellstart-Paket muss NUR versionierte Dateien kopieren (git ls-files)"
    for w in ("filme_katalog", "filme_bilder", "profile.json"):
        assert w not in quell, f"Quellstart-Paket fasst Nutzerdaten an: {w}"


def test_oberflaeche_js_bleibt_ausfuehrbar():
    """Vorfall 07.08.: EIN zerrissener String legte die ganze Oberflaeche
    lahm (nur Kopfzeile blieb). Geprueft wird JEDE ausgelieferte Oberflaeche
    (oberflaeche.py, handy.py, PAIRING_HTML …) per Auto-Discovery."""
    html = _oberflaeche_html()
    teile = _js_teile(html)
    assert teile, "kein <script> in der Oberflaeche gefunden — Waechter waere blind"
    offen = [ab + z - 1 for ab, js in teile for z in _offene_js_strings(js)]
    # Alle WEITEREN Oberflaechen desselben Programms mitpruefen.
    literale = _html_literale()
    assert len(literale) >= 2, (
        "Auto-Discovery findet weniger als 2 HTML-Literale — sie greift nicht "
        "(erwartet mindestens oberflaeche.py und handy.py)")
    weitere = []
    for datei, zeile, text in literale:
        for ab, js in _js_teile(text):
            for z in _offene_js_strings(js):
                weitere.append(f"{datei}:~{zeile + ab + z - 2}")
    assert not weitere, f"Zerrissene JS-Strings in weiteren Oberflaechen: {weitere[:5]}"
    assert not offen, (
        "Zerrissenes String-Literal in der Oberflaeche (Zeilen "
        f"{offen[:5]}) — im Python-Triple-String muss \\n verdoppelt werden "
        "(\\\\n), sonst bricht der Browser das GANZE Skript ab.")
    # GEGENPROBE (SCHEMA-Regel „gruen beweist nichts"): der echte Fehler von
    # 07.08. — ein Python-\n mitten im JS-String — muss auffliegen.
    kaputt = "const t='Titel entfernen?\n\n'+'Rest';"
    assert _offene_js_strings(kaputt), "Waechter erkennt den echten Fehler nicht"
    assert not _offene_js_strings("const s='a\\\\nb'; // Der Besitzer's Kommentar\nlet x=`\nmehrzeilig\n`;"), \
        "Waechter darf Escapes, Apostrophe in Kommentaren und Templates nicht melden"


def _funktionsende(quelle, start):
    """Ende der JS-Funktion, die bei `start` beginnt (Anfang der naechsten).

    Feste Zeichenfenster (`quelle[i:i+1800]`) sind truegerisch: waechst die
    Funktion, rutscht der gepruefte Inhalt lautlos aus dem Fenster und der
    Waechter wird gruen, ohne etwas zu pruefen - oder rot, obwohl alles
    stimmt (beides am 23.07. passiert).
    """
    naechste = quelle.find("\nfunction ", start + 1)
    return naechste if naechste > 0 else len(quelle)


def _kaefig_klassen(quelle):
    """Klassen/Ids, die im CSS Containment setzen.

    `container-type` und `contain:` erzeugen Layout-Containment. Das macht das
    Element zum Stapel-Kontext UND zum Bezugsrahmen fuer absolut/fixed
    positionierte Kinder — ein Menue darin kann per z-index NIE hoeher steigen
    als sein Kaefig (live gemessen 23.07.: Ansicht-Menue mit z-index 6100 lag
    unter einem Panel mit z-index 14).
    """
    import re
    css = re.search(r"<style>(.*?)</style>", quelle, re.S)
    assert css, "Kein <style>-Block gefunden"
    raus = set()
    for regel in re.finditer(r"([^{}]+)\{([^{}]*)\}", css.group(1)):
        sel, koerper = regel.group(1), regel.group(2)
        if "container-type" in koerper or re.search(r"\bcontain\s*:", koerper):
            for s in sel.split(","):
                for name in re.findall(r"[.#]([A-Za-z0-9_-]+)", s):
                    raus.add(name)
    return raus


def _baum_verstoesse(quelle, schwebend, kaefige):
    """Findet schwebende Flaechen, die im HTML unter einem Kaefig haengen."""
    from html.parser import HTMLParser

    leer = {"br", "img", "input", "meta", "link", "hr", "source", "path", "circle", "rect"}

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stapel = []
            self.treffer = []

        def handle_starttag(self, tag, attrs):
            d = dict(attrs)
            namen = set(d.get("class", "").split())
            if d.get("id"):
                namen.add(d["id"])
            if namen & schwebend:
                kaefig = [k for eb in self.stapel for k in (eb & kaefige)]
                if kaefig:
                    self.treffer.append((sorted(namen & schwebend)[0], kaefig[-1]))
            if tag not in leer:
                self.stapel.append(namen)

        def handle_endtag(self, tag):
            if tag not in leer and self.stapel:
                self.stapel.pop()

    p = P()
    p.feed(quelle)
    return p.treffer


def test_schwebende_flaechen_nicht_im_kaefig():
    # Fund (mehrere Runden): „Ansicht-Menue liegt hinter den Panels".
    # Wurzel: das Menue haengt statisch in .libbar, und .libbar traegt
    # container-type:inline-size (seit Build 122, fuer die schmalen Leisten).
    # Regel ab jetzt: schwebende Flaechen gehoeren an den <body> — nie in ein
    # Element mit Containment. Dieser Waechter gilt automatisch fuer JEDE
    # kuenftige Flaeche und jeden kuenftigen Kaefig.
    quelle = _oberflaeche_html()
    schwebend = {"abo-flyout", "panelmenu", "itemmenu", "colmenu", "popover", "modal-box"}
    kaefige = _kaefig_klassen(quelle)
    assert "libbar" in kaefige, "Erwartet: .libbar traegt Containment (sonst Test veraltet)"
    verstoesse = _baum_verstoesse(quelle, schwebend, kaefige)
    assert not verstoesse, (
        "Schwebende Flaeche sitzt im Containment-Kaefig (z-index wirkt dort nicht): "
        + ", ".join(f"{f} in .{k}" for f, k in verstoesse)
    )


def test_kopfleiste_symbolspalte_bleibt_senkrecht():
    # Bild: Abo/Tag-Nacht/Hilfe/Einstellungen sind eine SENKRECHTE Leiste.
    # Gemessen bei 476 px: eine @media-Regel drehte sie auf flex-direction:row
    # (4 Knoepfe nebeneinander, 121 px statt 28 px breit).
    import re
    quelle = _oberflaeche_html()
    css = re.search(r"<style>(.*?)</style>", quelle, re.S).group(1)
    for regel in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        sel, koerper = regel.group(1), regel.group(2)
        if re.search(r"\.cmd-side\b", sel) and re.search(r"flex-direction\s*:\s*row", koerper):
            raise AssertionError(f"Symbol-Spalte wird waagerecht gedreht: {sel.strip()}")


def test_kopfleiste_player_hat_mindestmass():
    # Fund: „Statistik-Spalte ueberlappt den Player". Gemessen bei 360 px:
    # Statistik (126) + Symbole (121) sind flex:0 0 auto und geben nie nach,
    # also schrumpfte NUR der Player — auf 69 px, sein Inhalt lief 135 px
    # heraus, mitten unter die Statistik. Der Player braucht ein Mindestmass,
    # damit bei Platzmangel etwas ANDERES ausweicht.
    import re
    quelle = _oberflaeche_html()
    css = re.search(r"<style>(.*?)</style>", quelle, re.S).group(1)
    masse = [
        int(m2.group(1))
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css)
        if re.search(r"[.#]cmd-now\b", m.group(1))
        for m2 in re.finditer(r"min-width\s*:\s*(\d+)px", m.group(2))
    ]
    assert masse and max(masse) >= 200, (
        "#cmd-now braucht ein echtes Mindestmass (>=200px). Gefunden: "
        + (str(masse) if masse else "keins")
        + " — min-width:0 erlaubt das Schrumpfen bis zum Ueberlauf."
    )


def test_abbruch_greift_auch_beim_zusammenfuegen(tmp_path, monkeypatch):
    # Fund: „Laufende Downloads lassen sich nicht abbrechen."
    # Wurzel: die Optionen trugen nur progress_hooks. Der feuert waehrend des
    # Ladens — danach uebernimmt ffmpeg (Bild+Ton zusammenfuegen, MP3 wandeln,
    # Cover einbetten), und genau in dieser laengsten Phase (Anzeige
    # „Zusammenfuegen") sah niemand mehr nach, ob der Besitzer abgebrochen hat.
    # yt-dlp bietet dafuer postprocessor_hooks — die muessen denselben
    # Abbruch pruefen wie der Fortschritts-Hook.
    import types
    # Der Fehlerkanal muss hier in den Wegwerf-Ordner zeigen, sonst schreibt
    # dieser Test in den Produktiv-Ordner (Leitplanke P7: messen, ohne den
    # Gegenstand zu veraendern).
    monkeypatch.setattr(app, "FEHLER_LOG", str(tmp_path / "yt_fehler.jsonl"))
    gefangen = {}

    class FakeYDL:
        def __init__(self, opts):
            gefangen["opts"] = opts

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=True):
            return {"id": "abbruchtest", "title": "Probe", "ext": "mp4"}

    fake = types.ModuleType("yt_dlp")
    fake.YoutubeDL = FakeYDL
    alt = sys.modules.get("yt_dlp")
    sys.modules["yt_dlp"] = fake
    item = {"id": "abbr1", "qualitaet": "720p", "status": "laeuft", "titel": "Probe",
            "url": "https://example.invalid/v", "prozent": 0.0, "geladen": 0, "gesamt": 0,
            "geschw": 0, "phase": "", "versuche": 0, "fehler": "", "naechster_versuch": 0}
    try:
        try:
            app._download_lauf(item)
        except Exception:                             # noqa: BLE001 — nur die opts zaehlen
            pass
        opts = gefangen.get("opts") or {}
        assert opts.get("progress_hooks"), "progress_hooks fehlen"
        pp = opts.get("postprocessor_hooks")
        assert pp, ("postprocessor_hooks fehlen — waehrend „Zusammenfuegen\" "
                    "greift kein Abbruch")
        # Der Nachbearbeitungs-Hook muss den Abbruch genauso beachten.
        app.Q.abbrueche.add("abbr1")
        try:
            fehler = None
            try:
                pp[0]({"status": "started", "postprocessor": "Merger"})
            except app.AbbruchError:
                fehler = "abbruch"
            assert fehler == "abbruch", (
                "postprocessor_hook stoppt nicht bei gesetztem Abbruch")
        finally:
            app.Q.abbrueche.discard("abbr1")
    finally:
        if alt is not None:
            sys.modules["yt_dlp"] = alt
        else:
            sys.modules.pop("yt_dlp", None)


# ---------------------------------------------------------------- Ein Feld fuer alles (Build 126)

def test_link_deuten_eindeutige_faelle():
    # Ziel: EIN Feld, Enter genuegt, die App erkennt den Typ am Link.
    # Gefragt wird NUR bei echter Mehrdeutigkeit — alles hier ist eindeutig
    # und darf niemals eine Rueckfrage ausloesen.
    d = app.link_deuten
    for url, typ in [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "video"),
        ("https://youtu.be/dQw4w9WgXcQ", "video"),
        ("https://m.youtube.com/watch?v=dQw4w9WgXcQ", "video"),
        ("https://www.youtube.com/shorts/abcdefghijk", "video"),
        ("https://www.youtube.com/playlist?list=PLabcdefgh", "playlist"),
        ("https://www.youtube.com/@MrBeast/videos", "kanal"),
        ("https://www.youtube.com/@MrBeast/streams", "kanal"),
    ]:
        r = d(url)
        assert r["typ"] == typ, f"{url} -> {r['typ']}, erwartet {typ}"
        assert r["eindeutig"] is True, f"{url} loest unnoetig eine Rueckfrage aus"
        assert not r.get("frage"), f"{url} traegt eine Frage, obwohl eindeutig"


def test_link_deuten_die_zwei_echten_mehrdeutigkeiten():
    # Genau zwei Faelle sind wirklich mehrdeutig (hat sie benannt):
    # Kanal = laden oder abonnieren? Video-in-Playlist = eines oder alle?
    kanal = app.link_deuten("https://www.youtube.com/@MrBeast")
    assert kanal["typ"] == "kanal" and kanal["eindeutig"] is False
    assert {o["id"] for o in kanal["optionen"]} == {"laden", "abo"}

    inpl = app.link_deuten("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLabc")
    assert inpl["typ"] == "video_in_playlist" and inpl["eindeutig"] is False
    assert {o["id"] for o in inpl["optionen"]} == {"eines", "alle"}

    # Jede Option muss einen Klartext fuer den Menschen tragen.
    for r in (kanal, inpl):
        assert r.get("frage"), "Rueckfrage ohne Fragetext"
        for o in r["optionen"]:
            assert o.get("text"), "Option ohne Beschriftung"


def test_link_deuten_mix_bleibt_beim_bestehenden_weg():
    # Mixe (list=RD…) sind endlos und haben schon ihre eigene Anzahl-Frage
    # (Build 98). Die Deutung meldet sie als Mix und erfindet keine zweite.
    r = app.link_deuten("https://www.youtube.com/watch?v=abc&list=RDabc")
    assert r["typ"] == "mix"
    assert r["eindeutig"] is True          # Anzahl-Frage kommt aus dem Mix-Weg


def test_link_deuten_kein_link():
    for text in ("", "   ", "einfach nur text", "ftp://example.invalid/x"):
        r = app.link_deuten(text)
        assert r["typ"] == "unbekannt", f"{text!r} -> {r['typ']}"
        assert r["eindeutig"] is False


def test_link_deuten_fremde_seite_ist_kein_youtube():
    # yt-dlp kann viele Seiten; ein fremder Link ist ein normaler Download
    # und darf keine YouTube-Rueckfrage ausloesen.
    r = app.link_deuten("https://vimeo.com/123456")
    assert r["typ"] == "video" and r["eindeutig"] is True


def test_link_rueckfrage_wird_immer_gestellt():
    # Der Besitzer 23.07.: "Das Feld immer so muss nicht sein, diese Abfrage ist meiner
    # Meinung nach immer relevant." Ob man einen Kanal abonniert oder laedt,
    # haengt am Kanal - eine gemerkte Antwort waere hier eine Falle. Es darf
    # also KEINE Config geben, die die Rueckfrage ueberspringt.
    for weg in ("link_antwort_kanal", "link_antwort_playlist"):
        assert weg not in app.CFG, f"{weg} lebt noch - die Rueckfrage waere abschaltbar"
    for url in ("https://www.youtube.com/@MrBeast",
                "https://www.youtube.com/watch?v=abc&list=PLx"):
        r = app.link_deuten(url)
        assert r["eindeutig"] is False
        assert "gemerkt" not in r, "Die Deutung traegt noch eine gemerkte Antwort"
        assert sum(1 for o in r["optionen"] if o.get("standard")) == 1


def test_liste_zuschneiden_menge_und_richtung():
    # Der Besitzer 23.07.: "ich wuerde gerne einen Regler haben bei alle Videos jetzt
    # laden ... die Option aelteste/neueste zuerst ist relevant."
    # yt-dlp liefert Kanaele NEUESTE ZUERST. Der Zuschnitt muss deshalb
    # wissen, von welchem Ende er nimmt - und die Downloads sollen danach
    # chronologisch laufen (aelteste zuerst), so wie es der Abo-Backkatalog
    # schon macht.
    neu_zuerst = [{"id": f"v{i}", "title": f"Folge {10-i}"} for i in range(10)]
    z = app._liste_zuschneiden

    # Keine Menge = alles bleibt, Reihenfolge unangetastet.
    assert z(neu_zuerst, None, "neu") == neu_zuerst
    assert z(neu_zuerst, 0, "neu") == neu_zuerst

    # Die 3 NEUESTEN: das sind die ersten drei der Quelle.
    ids = [e["id"] for e in z(neu_zuerst, 3, "neu")]
    assert ids == ["v0", "v1", "v2"]

    # Die 3 AELTESTEN: das andere Ende - und chronologisch geladen,
    # also aelteste zuerst.
    ids = [e["id"] for e in z(neu_zuerst, 3, "alt")]
    assert ids == ["v9", "v8", "v7"]

    # Mehr gewuenscht als vorhanden: einfach alles, kein Fehler.
    assert len(z(neu_zuerst, 999, "neu")) == 10
    # Leere/kaputte Eintraege fliegen raus, ohne zu crashen.
    assert z([None, {"id": "a"}, None], 5, "neu") == [{"id": "a"}]
    assert z([], 3, "neu") == []


def test_menuschliesser_schliesst_das_uebergebene_menue():
    # Fund 23.07.: "das Fenster ging eben nicht weg, auch wenn ich nichts
    # angewaehlt habe. Wenn ich woanders hinklicke, dann sollte es
    # verschwinden."
    # Wurzel: menuSchliesser(m) nahm das Menue entgegen, benutzte es aber
    # NICHT - es raeumte hartkodiert nur .itemmenu weg. Aufrufer mit einer
    # anderen Klasse (die Link-Rueckfrage und der Mengen-Regler sind
    # .panelmenu) bekamen stillschweigend gar kein Schliessen.
    # Der Waechter haelt fest, dass der Parameter wirklich verwendet wird -
    # sonst faellt der naechste Aufrufer mit neuer Klasse genauso durch.
    import re
    quelle = _oberflaeche_html()
    m = re.search(r"function menuSchliesser\(m\)\{(.*?)\n\}", quelle, re.S)
    assert m, "menuSchliesser nicht gefunden"
    koerper = m.group(1)
    assert re.search(r"\bm\.remove\(\)", koerper), (
        "menuSchliesser entfernt sein eigenes Argument nicht - Menues mit "
        "anderer Klasse als .itemmenu bleiben offen stehen")
    assert re.search(r"\bm\.contains\(", koerper), (
        "menuSchliesser prueft nicht, ob der Klick INS uebergebene Menue "
        "ging - ein Klick auf den eigenen Inhalt wuerde es zuklappen")


def test_schwebende_flaechen_werden_alle_geschlossen():
    # Jede Flaeche, die per menuSchliesser aufgeraeumt wird, muss auch am
    # <body> haengen (sonst greift popoverBei/das Schliessen ins Leere) -
    # und umgekehrt darf keine neue schwebende Flaeche ohne Schliesser
    # gebaut werden. Geprueft an den beiden Build-126/127-Flaechen.
    quelle = _oberflaeche_html()
    for funktion, flaeche in (("linkFrage", "linkfrage"),
                              ("mengenRegler", "mengenregler")):
        i = quelle.index("function " + funktion)
        block = quelle[i:_funktionsende(quelle, i)]     # ganze Funktion statt fester 3000 Zeichen
        assert "document.body.appendChild(m)" in block, (
            f"{funktion}: Flaeche haengt nicht am <body>")
        assert "menuSchliesser(m)" in block, (
            f"{funktion}: kein Aussenklick-Schliesser - {flaeche} bliebe stehen")


def test_tooltips_sind_standardmaessig_verborgen():
    # Fund 23.07. ("Formatierung wieder gekippt"): Die Aufschluesselung im
    # Zaehler stand dauerhaft in der Statistik-Spalte und blaehte sie auf.
    # Wurzel: die Regeln hingen an der KLASSE `.counter`, das Element traegt
    # aber `class="cmd-count"` (nur die id heisst counter). Ein toter
    # Selektor versteckt nichts - und faellt niemandem auf, weil CSS still
    # scheitert.
    # Dieser Waechter prueft die EIGENSCHAFT statt des Namens: fuer jedes
    # .tip im HTML muss es eine Regel geben, die es verbirgt und die ueber
    # eine Klasse laeuft, die das Eltern-Element wirklich traegt.
    import re
    quelle = _oberflaeche_html()
    css = re.search(r"<style>(.*?)</style>", quelle, re.S).group(1)

    # Welche Selektoren verbergen ein .tip?
    verstecker = set()
    for regel in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        sel, koerper = regel.group(1), regel.group(2)
        if re.search(r"\.tip\b", sel) and re.search(r"display\s*:\s*none", koerper):
            for teil in sel.split(","):
                m = re.search(r"\.([A-Za-z][\w-]*)\s+\.tip\b", teil)
                if m:
                    verstecker.add(m.group(1))
    assert verstecker, "Keine Regel verbirgt .tip — die Aufschluesselung stuende immer offen"

    # Jedes .tip im HTML muss einen Vorfahren mit einer dieser Klassen haben.
    for treffer in re.finditer(r'<span[^>]*class="[^"]*\btip\b[^"]*"', quelle):
        davor = quelle[max(0, treffer.start() - 400):treffer.start()]
        eltern_klassen = set()
        for m in re.finditer(r'class="([^"]*)"', davor):
            eltern_klassen.update(m.group(1).split())
        assert eltern_klassen & verstecker, (
            "Ein .tip haengt unter keinem Element, das von der Versteck-Regel "
            f"getroffen wird. Versteckt wird unter: {sorted(verstecker)}; "
            f"vorhanden sind: {sorted(eltern_klassen)}")


def test_vollbild_overlay_hat_das_wichtigste():
    # Der Besitzer Punkt 3: Vollbild-Overlay wie Netflix/Disney - "nur das Wichtigste:
    # Play/Pause, +/-10 s, Zeitleiste, Untertitel, naechster Titel, Beenden".
    # Der Grund, warum diese Knoepfe NUR im Vollbild noetig sind: Zufall/Vor/
    # Zurueck wohnen seit Build 121 oben in der Steuerzentrale - die ist im
    # Vollbild aber nicht sichtbar. Ohne sie kaeme man dort nicht weiter.
    import re
    quelle = _oberflaeche_html()
    css = re.search(r"<style>(.*?)</style>", quelle, re.S).group(1)

    # Die Zusatz-Knoepfe existieren und sind als „nur im Vollbild" markiert.
    for kennung in ("plb-back10", "plb-fwd10", "plb-next", "plb-exitfs"):
        assert kennung in quelle, f"Vollbild-Knopf {kennung} fehlt"

    # Ausserhalb des Vollbilds verborgen, im Vollbild sichtbar.
    assert re.search(r"\.nur-vollbild\{[^}]*display\s*:\s*none", css), \
        "Die Vollbild-Knoepfe waeren auch ausserhalb des Vollbilds sichtbar"
    assert re.search(r":fullscreen[^{]*\.nur-vollbild\{[^}]*display\s*:", css), \
        "Im Vollbild werden die Zusatz-Knoepfe nicht eingeblendet"
    # Und im Vollbild raeumt es die Nebensachen weg (nur das Wichtigste).
    assert re.search(r":fullscreen[^{]*\.weg-im-vollbild\{[^}]*display\s*:\s*none", css), \
        "Im Vollbild bleibt alles stehen - das ist kein Netflix-Muster"


def test_player_bild_springt_nicht():
    # Der Besitzer ausdruecklich: "16:9 FEST - echtes Mass je Video = Nogo, das Bild
    # darf nicht springen." Das Bildfeld haengt deshalb an einem festen
    # Seitenverhaeltnis (Standard 16:9) und NICHT an den Maszen des Videos;
    # object-fit:contain legt das Bild mit Balken hinein, statt den Rahmen
    # zu verformen.
    import re
    quelle = _oberflaeche_html()
    css = re.search(r"<style>(.*?)</style>", quelle, re.S).group(1)
    regeln = [m.group(2) for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css)
              if re.search(r"\.pl-media\s+video\b", m.group(1))]
    zusammen = " ".join(regeln)
    assert "aspect-ratio" in zusammen, \
        "Das Bildfeld hat kein festes Seitenverhaeltnis - es springt je Video"
    assert "object-fit:contain" in zusammen.replace(" ", ""), \
        "Ohne object-fit:contain wuerde das Bild verzerrt statt eingepasst"
    # Andere Verhaeltnisse als Option ("zusaetzlich als Layout-Option").
    assert re.search(r"seitenverhaeltnis|--pl-ar", css + quelle), \
        "Es gibt keine Umschaltung auf ein anderes Seitenverhaeltnis"


def test_addon_knopf_braucht_gueltigen_anker():
    # Fund 23.07.: "das firefox plugin ist bei einem beendeten video ganz
    # oben links. nicht mehr im video, sondern ausserhalb."
    # Wurzel: getBoundingClientRect() liefert bei einem Element OHNE Masse
    # (beendetes Video, ausgeblendeter Player, gerade ausgetauschter DOM)
    # lauter Nullen. zeigen() rechnete blind weiter, und Math.max(4, 0+6)
    # klemmte den Knopf in die linke obere Bildschirmecke - sichtbar, aber
    # ohne jeden Bezug zum Video.
    # Regel: ohne brauchbaren Anker wird der Knopf VERSTECKT, nicht geparkt.
    import io
    import os
    quelle = io.open(os.path.join(os.path.dirname(__file__), "..",
                                  "browser-addon", "shared", "content.js"),
                     encoding="utf-8").read()
    assert "ankerBrauchbar" in quelle, "Keine Pruefung des Ankers vorhanden"
    # zeigen() muss die Pruefung wirklich anwenden und bei Unbrauchbarkeit raus.
    i = quelle.index("function zeigen(")
    block = quelle[i:i + 900]
    assert "ankerBrauchbar" in block, "zeigen() prueft den Anker nicht"
    assert "verstecken()" in block, "zeigen() versteckt den Knopf nicht bei unbrauchbarem Anker"
    # Und die Position darf nicht mehr an den Bildschirmrand geklemmt werden,
    # sondern an den Anker (Dauerregel: Masse an die POSITION koppeln).
    assert "Math.max(4," not in block, (
        "Der Knopf wird weiter an den Bildschirmrand geklemmt statt an das Video")


def _addon_content_js():
    import io
    return io.open(os.path.join(os.path.dirname(__file__), "..",
                                "browser-addon", "shared", "content.js"),
                   encoding="utf-8").read()


def test_addon_knopf_ankert_am_vorschaubild():
    # Der Besitzer 25.07. (zwei Bilder): "wenn ich neben den track in der Playlist gehe
    # erscheint ein pfeil, wenn ich auf den track gehe, ist der pfeil woanders."
    # Wurzel: je nach Treffer (Zeilen-Link mit Text vs. Thumbnail-Link) war der
    # ANKER ein anderes Element - der Knopf sprang. Jetzt ankert er IMMER am
    # Vorschaubild IM Link (das gibt es laut videoAnker garantiert), egal wo
    # in der Zeile die Maus steht.
    quelle = _addon_content_js()
    # Kein Zeichenfenster (die Falle von heute frueh): die NEUE, eindeutige
    # Anker-Zeile muss existieren — img-Rect, wenn brauchbar, sonst Link-Rect.
    assert 'a.querySelector("img") || a.querySelector("yt-image")' in quelle, (
        "Der Knopf holt sich das Vorschaubild nicht als Anker")
    assert "ankerBrauchbar(ir) ? ir : a.getBoundingClientRect()" in quelle, (
        "Der Knopf ankert am Link statt am Vorschaubild - er springt je nach "
        "Maus-Position (Text vs. Bild)")


def test_addon_bibliothek_titel_zeigt_haken():
    # Der Besitzer 25.07.: "er sollte schon vorher gruen sein wenn ich den titel in der
    # Bibliothek habe mit einem haken und wenn ich ihn anklicke wird er rot
    # mit x." Vorher: gold mit ⬇, Klick blitzte nur rot (ohne x).
    quelle = _addon_content_js()
    # 1) Der hab-Zustand traegt den Haken (nicht den Download-Pfeil).
    # v1.1.1: aus classList.add wurde habAnwenden (setzt Klasse + Zeichen
    # gemeinsam, gespeist aus dem lokalen Hab-Speicher).
    i = quelle.index("const habAnwenden")
    assert '"✓"' in quelle[i:i + 400] and 'toggle("hab"' in quelle[i:i + 400], (
        "Ein Bibliothek-Titel zeigt keinen Haken")
    # 2) Der Klick auf einen hab-Knopf zeigt das X (nicht nur rote Farbe).
    j = quelle.index('btn.classList.contains("hab")')
    block = quelle[j:j + 500]
    assert '"✗"' in block or '"\\u2717"' in block, (
        "Der Klick auf einen Bibliothek-Titel zeigt kein X")
    # 3) und kehrt zum Haken zurueck (nicht zum Pfeil).
    assert block.count('"✓"') + block.count('"\\u2713"') >= 1, (
        "Nach dem X kehrt der Knopf nicht zum Haken zurueck")
    # 4) CSS: hab ist GRUEN (wie ok), nicht mehr gold.
    import io
    css = io.open(os.path.join(os.path.dirname(__file__), "..",
                               "browser-addon", "shared", "content.css"),
                  encoding="utf-8").read()
    k = css.index(".ytdl-hoverbtn.hab")
    assert "63, 122, 72" in css[k:k + 200], "hab ist nicht gruen"


def _addon_datei(name):
    import io
    return io.open(os.path.join(os.path.dirname(__file__), "..",
                                "browser-addon", "shared", name),
                   encoding="utf-8").read()


def test_addon_playlist_pfeil_fragt_von_bis():
    # Der Besitzer (04.08.): "ja, sollte fragen wie viel runtergeladen werden soll,
    # bzw von was bis was" + "Ich seh auch keinen pfeil um eine playlist
    # herunterzuladen." Der Pfeil erscheint an Playlist-Links UND am
    # Playlist-Panel; Klick oeffnet einen kleinen Von-bis-Dialog (kein
    # window.prompt - das waere von derselben Firefox-Sperre betroffen wie
    # confirm beim Ausschnitt-Loeschen).
    js = _addon_content_js()
    assert "listenAnker" in js, "Kein Anker fuer Playlists/Panel"
    assert 'playlist?list=' in js, "Playlist-Links werden nicht erkannt"
    assert "ytd-playlist-panel-renderer" in js, "Das Playlist-Panel wird nicht erkannt"
    assert "listeDialog" in js, "Kein Von-bis-Dialog"
    d = js[js.index("function listeDialog"):]
    d = d[:d.index("\n  function ") if "\n  function " in d else 2600]
    assert "Von" in d and "Bis" in d, "Der Dialog fragt nicht von-bis"
    assert "prompt(" not in d, "window.prompt waere von der Dialog-Sperre betroffen"
    # Mixe (list=RD...) sind endlos -> der Dialog sagt es ehrlich.
    assert "RD" in js, "Mix/Radio wird nicht erkannt"


def test_addon_background_reicht_liste_durch():
    # Der Listen-Auftrag traegt ganze_liste + von/bis bis zur App.
    bg = _addon_datei("background.js")
    assert '"add_liste"' in bg or "'add_liste'" in bg, "Kein Listen-Auftrag im Hintergrund"
    i = bg.index("add_liste")
    block = bg[i:i + 900]
    assert "ganze_liste" in block and "von" in block and "bis" in block, (
        "Der Listen-Auftrag verliert ganze_liste/von/bis auf dem Weg zur App")


def test_app_add_kann_von_bis():
    # App-Seite: /api/add nimmt von/bis an und uebersetzt sie in die
    # yt-dlp-Bereichs-Optionen (playliststart/playlistend).
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    i = quelle.index("def aufloesen")
    block = quelle[i:quelle.index("\ndef ", i + 1)]
    assert "playliststart" in block and "playlistend" in block, (
        "aufloesen kennt keinen von-bis-Bereich")
    j = quelle.index("def _add(self")
    addblock = quelle[j:quelle.index("\n    def ", j + 1)]
    assert '"von"' in addblock and '"bis"' in addblock, (
        "/api/add nimmt von/bis nicht an")


def test_addon_update_info_gecacht(monkeypatch):
    # Popup-Versionsanzeige (04.08.): die App holt die Kanal-updates.json
    # (Addon braucht so KEINE neue Host-Berechtigung) - gecacht, damit kein
    # Dauerfeuer auf GitHub entsteht.
    antworten = []
    def fake_urlopen(url, timeout=0):
        antworten.append(str(url))
        class R:
            def read(self):
                return (b'{"addons":{"x":{"updates":[{"version":"9.9.9",'
                        b'"update_link":"https://example/x.xpi"}]}}}')
            def __enter__(self): return self
            def __exit__(self, *a): return False
        return R()
    monkeypatch.setattr(app.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(app, "_addon_update_cache", {"ts": 0.0, "info": {}})
    d1 = app.addon_update_info()
    d2 = app.addon_update_info()                      # aus dem Cache
    assert d1.get("version") == "9.9.9" and "example" in d1.get("link", "")
    assert d2 == d1
    assert len(antworten) == 1, "Kein Cache - jede Abfrage geht ins Netz"


def test_addon_hab_cache_gegen_flackern():
    # Der Besitzer (04.08.): "wenn ich auf den gruenen pfeil gehe und mich entferne,
    # kommt ganz kurz das download symbol." Wurzel: zeigen() setzte bei JEDER
    # Mausbewegung erst ⬇ und wartete auf die Hab-Antwort. Jetzt merkt sich
    # das Content-Skript die Antwort je Video und setzt den Zustand SOFORT.
    js = _addon_content_js()
    i = js.index("function zeigen(")
    block = js[i:js.index("\n  function ", i + 1)]
    assert "habWert" in block, "Kein lokaler Hab-Speicher - der Knopf flackert"
    # Review-Finding 8: nie fuer immer merken - sonst bleibt ein per
    # Rechtsklick/App geladenes Video die ganze Sitzung lang ⬇ und der
    # Doppel-Lade-Schutz faellt aus.
    assert "habVeraltet" in block, "Der Hab-Speicher altert nicht (Doppel-Lade-Schutz faellt aus)"


def test_addon_popup_zeigt_version_und_update():
    # Der Besitzer (04.08.): Im Popup unten die AKTIVE Version zeigen und ob es ein
    # Update gibt - mit 1-Klick-Installation (xpi-Link oeffnen, Firefox
    # fragt dann selbst).
    pj = _addon_datei("popup.js")
    ph = _addon_datei("popup.html")
    assert "getManifest().version" in pj, "Popup zeigt die aktive Version nicht"
    assert "addon_update" in pj, "Popup prueft nicht auf Updates"
    assert "tabs.create" in pj, "Kein 1-Klick-Weg zur Installation"
    assert 'id="version"' in ph, "Kein Versions-Element im Popup"


def test_mb_suche_liefert_release_und_genre(monkeypatch):
    # Spec Punkt 5 / Etappe A: echtes Album-Cover (Cover Art Archive braucht
    # die Release-Id) + Genre (fuer die TV-Bibliothek) - beides kommt im
    # SELBEN MusicBrainz-Lookup mit, kein zweiter Abruf.
    # Album-zentrierte Wahl (Freigabe 05.08.): die SUCHE liefert je Recording
    # seine Releases samt Release-Group mit - daraus faellt die Album-Wahl,
    # der Lookup holt nur noch Kuenstler-Schreibweise + Genres. Das zweite
    # Recording stellt ein Compilation-Duplikat nach (frueher gewann so ein
    # obskures Album); das dritte den Sonderzeichen-Fall ("Heroes"-Falle).
    such_antwort = {"recordings": [
        {"id": "rec-dupl", "score": 100, "title": "Africa",
         "artist-credit": [{"name": "Toto"}], "first-release-date": "1992",
         "releases": [{"id": "rel-comp", "title": "Rock Anthems",
                       "status": "Official", "date": "1992",
                       "release-group": {"id": "rg-comp", "primary-type": "Album",
                                         "secondary-types": ["Compilation"],
                                         "first-release-date": "1992"}}]},
        {"id": "rec1", "score": 100, "title": "„Africa“",
         "artist-credit": [{"name": "Toto"}], "first-release-date": "1982-04-08",
         "releases": [{"id": "rel-42", "title": "Toto IV", "status": "Official",
                       "date": "1982-04-08",
                       "release-group": {"id": "rg-7", "primary-type": "Album",
                                         "first-release-date": "1982-04-08"}}]}]}
    # Live gemessen (Toto/Africa): das RECORDING traegt keine Genres - sie
    # leben an der RELEASE-GROUP (pop rock 10, rock 9). Darum der Nachschlag;
    # er laeuft nur, wenn ein Album gefunden wurde.
    lookup_antwort = {"title": "Africa", "artist-credit": [{"name": "Toto"}],
                      "genres": []}
    rg_antwort = {"genres": [{"name": "pop rock", "count": 10},
                             {"name": "rock", "count": 9}]}
    antworten = [such_antwort, lookup_antwort, rg_antwort]
    urls = []
    def fake_get(url, timeout=10):
        urls.append(url)
        return antworten.pop(0)
    monkeypatch.setattr(app, "_mb_get", fake_get)
    monkeypatch.setattr(app.time, "sleep", lambda s: None)
    fund = app._mb_suche("Toto", "Africa")
    assert fund["album"] == "Toto IV" and fund["jahr"] == "1982"
    assert fund["release_id"] == "rel-42", "Ohne Release-Id kein Album-Cover"
    assert fund["rg_id"] == "rg-7", "Ohne Release-Group-Id kein Cover-Rueckfall"
    assert fund["genre"] == "Pop Rock", "Genre (aus der Release-Group) fehlt"
    assert fund["album"] != "Rock Anthems", "Compilation-Duplikat darf nicht gewinnen"
    # Sonderzeichen-Normalisierung (die "Heroes"-Falle): typografische
    # Anfuehrungszeichen/Striche duerfen den Exakt-Treffer nicht kosten.
    assert app._mb_norm_titel("“Heroes”") == app._mb_norm_titel("Heroes")
    assert app._mb_norm_titel("Rock’n–Roll") == app._mb_norm_titel("Rockn-Roll")
    assert "release-group/rg-7" in urls[-1], "Genre kommt nicht aus der Release-Group"


def test_cover_und_genre_wandern_in_datei_und_bibliothek():
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    # Cover: eigener Einbett-Schritt (nicht-destruktiv: tmp + replace wie die Tags).
    assert "def _cover_in_datei" in quelle, "Kein Cover-Einbett-Schritt"
    i = quelle.index("def _cover_in_datei")
    block = quelle[i:quelle.index("\ndef ", i + 1)]
    assert ".covertmp" in block and "_medien_ersetzen(tmp, pfad)" in block, (
        "Cover-Einbettung ist nicht nicht-destruktiv (tmp + replace fehlt)")
    # Genre: nur belegt schreiben (Leitsatz: falsche Tags wandern beim Kopieren mit).
    j = quelle.index("def _tags_in_datei")
    tblock = quelle[j:quelle.index("\ndef ", j + 1)]
    assert "genre" in tblock, "_tags_in_datei schreibt kein Genre"
    # Auto-Tagging zieht beides nach dem Fund.
    k = quelle.index("def autotag_lauf")
    ablock = quelle[k:quelle.index("\ndef ", k + 1)]
    assert "_cover_holen" in ablock and '"genre"' in ablock, (
        "autotag_lauf holt Cover/Genre nicht")
    # Der Player zeigt das eingebettete Cover (Route + Fallback aufs Thumb).
    assert '"/api/cover"' in quelle or "/api/cover" in quelle, "Keine Cover-Route"
    ui = _oberflaeche_html()
    assert "/api/cover" in ui, "Der Player nutzt das eingebettete Cover nicht"


_PROTOKOLL_KIND = r'''
import email.message, io, json, sys
modul, ziel = sys.argv[1], sys.argv[2]
sys.path.insert(0, modul)
sys.argv = ["youtube_app.py", "--testmodus", ziel]
import youtube_app as app
app.fehler_merken("https://probe.invalid/x", "Probe-Fehler aus dem Testmodus", art="probe")
h = object.__new__(app.Handler)                  # die echte Route, ohne Server und Socket
rumpf = json.dumps({"text": "Probe-JS-Fehler aus dem Testmodus"}).encode()
h.path, h.command, h.request_version = "/api/js_fehler", "POST", "HTTP/1.1"
h.requestline = "POST /api/js_fehler HTTP/1.1"
h.client_address = ("127.0.0.1", 50000)
h.headers = email.message.Message()
h.headers["Content-Length"] = str(len(rumpf))
h.rfile, h.wfile = io.BytesIO(rumpf), io.BytesIO()
h._hat_zugriff = lambda: True
h.do_POST()
print(json.dumps({"daten": app.DATEN_DIR, "antwort": h.wfile.getvalue().split(b" ")[1].decode()}))
'''


def test_testmodus_schreibt_die_protokolle_in_den_probenordner(tmp_path):
    """Prüfung Runde 3 (niedrig): FEHLER_LOG und JS_FEHLER_LOG hängen seit
    Runde 2 am DATEN_DIR — belegt war das nur über einen Quelltext-Regex (eine
    andere Schreibweise bliebe grün). Hier das Verhalten: ein Kindlauf mit
    --testmodus schreibt einen Download-Fehler (fehler_merken) und einen
    JS-Fehler (echte Route /api/js_fehler). Beide landen im Probenordner, und
    Besitzer-Protokolle am System-Ordner bleiben unberührt (nur Größe und Zeitstempel
    gelesen, vorher und nachher)."""
    import json
    import subprocess

    def stand():
        out = {}
        for name in ("yt_fehler.jsonl", "js_fehler.jsonl"):
            p = os.path.join(MODUL_DIR, name)
            out[name] = (os.path.getsize(p), os.stat(p).st_mtime_ns) if os.path.exists(p) else None
        return out
    vorher = stand()
    probe = tmp_path / "probe"
    lauf = subprocess.run([sys.executable, "-c", _PROTOKOLL_KIND, MODUL_DIR, str(probe)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=180, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert lauf.returncode == 0, (lauf.stderr or lauf.stdout)[-2000:]
    ergebnis = json.loads(lauf.stdout.strip().splitlines()[-1])
    assert os.path.normcase(ergebnis["daten"]) == os.path.normcase(str(probe)), ergebnis
    assert ergebnis["antwort"] == "200", ergebnis
    assert "Probe-Fehler aus dem Testmodus" in (probe / "yt_fehler.jsonl").read_text(encoding="utf-8")
    assert "Probe-JS-Fehler aus dem Testmodus" in (probe / "js_fehler.jsonl").read_text(encoding="utf-8")
    assert stand() == vorher, "eine --testmodus-Probe schrieb in Besitzer-Protokolle am System-Ordner"


def test_testmodus_leitet_alle_daten_um(tmp_path):
    # Der Besitzer (alter Plan, "finde ich gut"; go 05.08.): Proben laufen ausserhalb
    # der echten Ordner. Hintergrund-Vorfall: ein Auto-Import-Test legte eine
    # Probedatei in Downloads/; Datei, DB-Eintrag und ein Warteschlangen-
    # Auftrag mit erfundener Adresse blieben der Besitzer sichtbar.
    # 1) Die Weiche: --testmodus [pfad] -> eigener Daten-Ordner.
    d, tm = app._daten_dir(["youtube_app.py"], {})
    assert d == app.SCRIPT_DIR and tm is False          # Normalfall: alles wie immer
    d, tm = app._daten_dir(["x", "--testmodus", str(tmp_path / "probe")], {})
    assert tm is True and str(tmp_path) in d and os.path.isdir(d)
    d2, tm2 = app._daten_dir(["x", "--testmodus"], {"TEMP": str(tmp_path)})
    assert tm2 is True and str(tmp_path) in d2          # ohne Pfad: unter TEMP
    # 2) Testmodus-Config: eigener Port (kein Konflikt mit Besitzer-8776) und
    #    Selbst-Neustart AUS (eine Probe soll sich nicht selbst neu starten).
    cfg = {"port": 8776, "auto_neustart": True, "ziel_ordner": "C:/echte/Downloads"}
    app._testmodus_config(cfg, str(tmp_path / "probe"))
    assert cfg["port"] == app.TESTMODUS_PORT == 8790
    # Gegenprobe 06.09.2026: 8779 war seit 08.08. ein anderes Projekt-Produktion — die
    # Probe darf nie in der Spanne 8776–8781 lauschen.
    assert cfg["port"] not in range(8776, 8782)
    assert cfg["auto_neustart"] is False
    assert str(tmp_path) in cfg["ziel_ordner"]          # Downloads im Probenordner
    # 3) Quell-Waechter: KEINE Zustandsdatei haengt mehr an SCRIPT_DIR —
    #    nur Code (bin/, browser-addon) darf dort wohnen.
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    import re as _re
    zustand = _re.findall(r'os\.path\.join\(SCRIPT_DIR, "([^"]+)"\)', quelle)
    # Prüfung Runde 2: auch die Protokolle (.jsonl) — yt_fehler.jsonl und
    # js_fehler.jsonl hingen am Code-Ort, eine --testmodus-Probe schrieb in
    # Besitzer-Produktiv-Protokolle (der Filter kannte nur .json).
    boese = [z for z in zustand if z.endswith((".json", ".jsonl")) or z in ("abo_index",)]
    assert not boese, f"Zustandsdateien haengen noch an SCRIPT_DIR: {boese}"
    assert "DATEN_DIR" in quelle, "Kein DATEN_DIR - der Testmodus kann nichts umleiten"


def test_untertitel_sprachwahl(monkeypatch):
    # Der Besitzer Punkt 6: "Untertitel: Sprachwahl, wenn automatisches Laden
    # eingeschaltet ist." Vorher waren de/en/Original an zwei Stellen hart
    # verdrahtet. "orig" steht fuer yt-dlps ".*-orig" (die unuebersetzte
    # Auto-Spur - wichtig fuers Karaoke, Romaji).
    monkeypatch.setitem(app.CFG, "untertitel_sprachen", ["ja", "orig"])
    assert app._untertitel_sprachen() == ["ja", ".*-orig"]
    # Ohne eigene Wahl bleibt das Bestandsverhalten exakt erhalten.
    monkeypatch.setitem(app.CFG, "untertitel_sprachen", [])
    assert app._untertitel_sprachen() == ["de", "en", ".*-orig"]
    monkeypatch.delitem(app.CFG, "untertitel_sprachen", raising=False)
    assert app._untertitel_sprachen() == ["de", "en", ".*-orig"]
    # Unsinn wird gefiltert (kommt via /api/config von aussen).
    monkeypatch.setitem(app.CFG, "untertitel_sprachen",
                        ["de", "../boese", "x" * 40, "en-GB", 7, "orig"])
    assert app._untertitel_sprachen() == ["de", "en-GB", ".*-orig"]
    # Beide Lade-Stellen nutzen die Wahl statt der Hartliste.
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert quelle.count('["de", "en", ".*-orig"]') <= 1, (
        "Die Sprachliste ist weiter hart verdrahtet (nur der Standard in "
        "_untertitel_sprachen darf sie tragen)")
    assert quelle.count("_untertitel_sprachen()") >= 2, (
        "Nicht beide Lade-Stellen (Download + Nachladen) nutzen die Wahl")
    # Die Oberflaeche bietet die Wahl an und /api/config nimmt sie an.
    ui = _oberflaeche_html()
    assert "cfg_subs_sprachen" in ui, "Keine Sprachwahl in den Einstellungen"
    assert '"untertitel_sprachen"' in quelle, "/api/config nimmt die Wahl nicht an"


def test_mini_modus_kann_playlist_nicht_eingliedern():
    # Der Besitzer (04.08.): "ich kann wenn ich den mini player gestartet habe die
    # playlist noch mit dem player wieder verbinden, das sollte wenn der
    # miniplayer aktiv ist keine option mehr sein." Im Mini ist die
    # Playlist-Seitenliste bewusst ausgeblendet (body.mini .pl-side:
    # display none) - ein Eingliedern liesse die Playlist ins NICHTS
    # verschwinden (ausgeblendet != unerreichbar waere verletzt).
    quelle = _oberflaeche_html()
    # 1) Der Knopf ist im Mini gar nicht sichtbar (CSS an der Wurzel) ...
    assert 'id="plq-zurueck"' in quelle, "Der Eingliedern-Knopf hat keine Kennung"
    css = quelle[quelle.index("<style"):quelle.index("</style>")]
    assert "body.mini #plq-zurueck{display:none}" in " ".join(css.split()), (
        "Der Eingliedern-Knopf bleibt im Mini-Modus sichtbar")
    # 2) ... und der Weg selbst ist verriegelt (falls ihn etwas anderes ruft).
    i = quelle.index("function plqFenster")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "miniAn" in block, (
        "plqFenster laesst das Eingliedern im Mini-Modus weiter zu")


def test_playlist_haken_wenn_schon_eingereiht(tmp_path, monkeypatch):
    # Der Besitzer (04.08.): "wenn ich eine playlist bereits heruntergeladen habe, dann
    # wird der download playlist button nicht zum haken." Die App merkt sich
    # KOMPLETT eingereihte Listen (ohne von/bis, kein Mix - der ist endlos und
    # nie 'fertig'); das Addon zeigt dann den gruenen Haken.
    monkeypatch.setattr(app, "LISTEN_LOG_PFAD", str(tmp_path / "listen.json"))
    monkeypatch.setattr(app, "_listen_log", {})
    app._liste_vermerken("https://www.youtube.com/playlist?list=PLabc123", True, None, None)
    assert app.addon_hab_liste("PLabc123") == {"da": True}
    # Bereich oder Mix vermerken NICHT (nicht komplett bzw. endlos):
    app._liste_vermerken("https://www.youtube.com/playlist?list=PLbereich1", True, 5, 10)
    app._liste_vermerken("https://www.youtube.com/watch?v=x1&list=RDx1", True, None, None)
    assert app.addon_hab_liste("PLbereich1") == {"da": False}
    assert app.addon_hab_liste("RDx1") == {"da": False}
    assert app.addon_hab_liste("") == {"da": False}
    # Die Route muss VOR /api/addon_hab haengen - startswith("/api/addon_hab")
    # wuerde /api/addon_hab_liste sonst wegfressen. Seit 25.09.2026 am
    # Verhalten der echten Route geprüft statt an der Reihenfolge im Quelltext
    # (die WLAN-Tabellen vor dem Router nennen beide Pfade ebenfalls).
    import email.message
    import io
    import json as _json
    h = object.__new__(app.Handler)
    h.path, h.command, h.request_version = "/api/addon_hab_liste?id=PLabc123", "GET", "HTTP/1.1"
    h.requestline = f"GET {h.path} HTTP/1.1"
    h.client_address = ("127.0.0.1", 50000)
    h.headers = email.message.Message()
    h.rfile, h.wfile = io.BytesIO(), io.BytesIO()
    h.do_GET()
    assert _json.loads(h.wfile.getvalue().partition(b"\r\n\r\n")[2]) == {"da": True}, (
        "addon_hab frisst addon_hab_liste (startswith-Falle)")
    # Addon-Seite: Listen-Zustand lokal gemerkt, Haken am Listen-Pfeil, und der
    # Dialog sagt es ehrlich - der Klick VERWEIGERT nicht (von-bis-Nachladen
    # muss moeglich bleiben, Bekanntes wird eh uebersprungen).
    js = _addon_content_js()
    i = js.index("function listeZeigen")
    block = js[i:js.index("\n  function ", i + 1)]
    assert "listenWert" in block and "listenVeraltet" in block, (
        "Der Listen-Pfeil kennt den Schon-eingereiht-Zustand nicht")
    d = js[js.index("function listeDialog"):]
    assert "schonDa" in d[:2400], "Der Dialog sagt nicht, dass die Liste schon eingereiht ist"
    bg = _addon_datei("background.js")
    assert '"hab_liste"' in bg or "'hab_liste'" in bg, "Kein hab_liste-Weg im Hintergrund"


def test_review_fixes_v111():
    # 9 bestaetigte Findings der adversarialen Pruefrunde (28 Agenten) vor der
    # Signierung - die Kerne als Waechter, damit keiner zurueckrutscht.
    js = _addon_content_js()
    bg = _addon_datei("background.js")
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    # F1/5: Mix vom Panel-Kopf MUSS als watch?v=…&list=RD reisen - die
    # playlist?list=RD-Form ist bei YouTube "unviewable" (live gemessen).
    assert '"https://www.youtube.com/watch?v=" + v + "&list=" + liste' in js, (
        "Mix vom Panel-Kopf wirft das Start-Video weg - yt-dlp kann die URL nicht aufloesen")
    assert "watch\\?\\S*[?&]list=" in bg, (
        "background laesst die watch-Form nicht durch - der Mix-Weg ist tot")
    assert '"keine Playlist-Adresse"' in bg, (
        "Bei fremder URL haengt der Dialog ohne Antwort")
    # F2/9: Klick-Timer pruefen den Anker, bevor sie den Knopf beschreiben.
    i = js.index("const fertig")
    assert "curUrl !== url || curListe" in js[i:i + 1400], (
        "Der 1,8-s-Ruecksetzer uebermalt fremde Anker")
    j = js.index('btn.classList.contains("hab")')
    assert "curUrl !== u || curListe" in js[j:j + 600], (
        "Der 600-ms-Ruecksetzer malt ein ✓ auf fremde Anker")
    # F3: Escape am Dokument (capture) + stopPropagation (YouTubes Vollbild!).
    d = js[js.index("function listeDialog"):]
    assert 'document.addEventListener("keydown", esc, true)' in d, (
        "Escape haengt am nicht fokussierbaren Dialog-div")
    assert "stopPropagation" in d[:d.index("setTimeout")], (
        "Escape blubbert zu YouTubes eigenen Handlern durch")
    # F4: bis geht bei Mixen durch die 1..500-Klemme.
    a = quelle.index("def aufloesen")
    block = quelle[a:quelle.index("\ndef ", a + 1)]
    assert "_mix_limit(bis or ((von + 49) if von else None) or limit)" in block, (
        "bis hebelt den Mix-Deckel aus / von ohne bis ergibt einen leeren Bereich")
    # F6: Mix ohne Bis nimmt 50 Stueck AB von, nicht 1..50.
    assert "bis = (von || 1) + 49" in js, (
        "Von 60 ohne Bis wird zu Bereich 50..60 statt 50 Stueck ab 60")
    # F7: leerer Bereich hinterlaesst einen ehrlichen Fehler-Eintrag.
    assert "Der Bereich von/bis ergab keine Videos" in quelle, (
        "Ein leerer von/bis-Bereich verschwindet stumm")


def test_klickart_zum_abspielen_einstellbar():
    # Der Besitzer Punkt 4: "Einstellung Einfach- vs. Doppelklick zum Abspielen
    # (Doppelklick Standard - ein anderer Nutzer bevorzugt Einfachklick; Vorgabe:
    # Doppelklick fuehlt sich nativer an und stoert die Auswahl nicht)."
    # Der Grund fuer den Standard steckt in Besitzer-Begruendung: bei Einfachklick
    # kollidiert Abspielen mit dem Auswaehlen. Wer ihn trotzdem will, stellt
    # ihn um - deshalb muss die Wahl existieren UND der Standard Doppelklick
    # sein.
    quelle = _oberflaeche_html()
    assert "klickArt" in quelle, "Keine Einstellung fuer die Klick-Art vorhanden"
    assert "ytdl_klickart" in quelle, "Die Wahl wird nicht gemerkt"
    # Standard ist Doppelklick.
    import re
    m = re.search(r"function klickArt\(\)\{[^}]*'(einfach|doppel)'", quelle)
    assert m and m.group(1) == "doppel", "Standard ist nicht Doppelklick"
    # Und die Kacheln/Zeilen muessen den Doppelklick auch auswerten.
    assert "kachelDblClick" in quelle, "Kacheln reagieren nicht auf Doppelklick"


def test_titel_auf_playlist_ziehen():
    # Der Besitzer Punkt 4: "Titel auf Playlists ziehen; auf 'keine Playlist' fallen
    # lassen = neue anlegen; Mehrfachauswahl zusammen ziehen; Rueckgaengig
    # dafuer."
    quelle = _oberflaeche_html()
    assert "plselDrop" in quelle, "Die Playlist-Auswahl ist kein Fallziel"
    assert "ondrop=\"plselDrop(event)\"" in quelle, "Kein ondrop an der Playlist-Auswahl"
    # Fallen lassen auf "keine Playlist" legt eine NEUE an (seit F17 ueber
    # plAnlegen, das die id des Servers nimmt).
    i = quelle.index("function plselDrop")
    block = quelle[i:i + 2200]
    assert "plAnlegen(" in block.replace(" ", ""), \
        "Fallenlassen auf 'keine Playlist' legt keine neue an"
    # Mehrfachauswahl reist mit (die Entscheidung faellt in plZiehKeys).
    j = quelle.index("function plZiehKeys")
    zieh = quelle[j:j + 700]
    assert "libAuswahl" in zieh, "Die Mehrfachauswahl wird beim Ziehen nicht mitgenommen"
    assert "libAuswahl.size>1" in zieh.replace(" ", ""),         "Ein einzeln gezogener Titel darf nicht die ganze Auswahl mitreissen"
    # Und es gibt ein Rueckgaengig.
    assert "plZurueck" in quelle, "Kein Rueckgaengig fuer das Einreihen"


def test_rahmenauswahl_in_der_bibliothek():
    # Der Besitzer Punkt 4: "Rahmen-Auswahl mit der Maus wie in Windows / wie in der
    # Abo-Ansicht." Das Muster gibt es dort bereits (aboBandStart, Build 94) -
    # die Bibliothek bekommt dasselbe, damit sich beides gleich anfuehlt.
    quelle = _oberflaeche_html()
    assert "libBandStart" in quelle, "Keine Rahmen-Auswahl in der Bibliothek"
    i = quelle.index("function libBandStart")
    block = quelle[i:_funktionsende(quelle, i)]
    # Dieselben Eigenschaften wie das Vorbild: erst ab ein paar Pixeln ein
    # Band, Strg additiv, nachlaufender Klick wird geschluckt.
    assert "ctrlKey" in block, "Strg erweitert die Auswahl nicht"
    assert "libBandLief" in block, "Kein Merker fuer einen gelaufenen Band-Zug"
    # Die Eigenschaft zaehlt, nicht der Name: der Klick-Handler muss den
    # Merker abfragen, sonst hebt der nachlaufende Klick die Auswahl auf.
    k = quelle.index("function kachelClick")
    assert "libBandLief" in quelle[k:k + 400],         "kachelClick schluckt den nachlaufenden Klick nicht"
    # Die Elemente brauchen eine Kennung, damit der Rahmen sie treffen kann.
    # Maskiert (Gesamtprüfung S3); dass der Wert unverfälscht ankommt, prüft
    # test_schluessel_im_handler.py an den gerenderten Zeilen.
    assert 'data-id="${esc(x.id)}"' in quelle, "Kacheln/Zeilen tragen keine data-id"


def test_rahmen_in_der_playlist_startet_auch_auf_einer_zeile():
    # Der Besitzer dreimal gemeldet, zuletzt 23.07.: "Ich kann im Player immer noch kein
    # Fenster mit der Maus ziehen." Build 139 hatte das Muster der BIBLIOTHEK
    # uebernommen - dort startet das Band nur auf freier Flaeche, damit die
    # ziehbaren Kacheln ziehbar bleiben. In einer LISTE gibt es diese Flaeche
    # aber nicht. Am echten Fenster gemessen (23.07., Build 144): bei 14 Titeln
    # ist .pl-queue randvoll (Inhalt 362 px in 150 px Sicht), bei 3 Titeln
    # schrumpft sie auf exakt ihre Zeilenhoehe (76 px) - freie Hoehe 0 px in
    # BEIDEN Faellen, weil .pl-queue mit dem Inhalt waechst (flex:0 1 auto +
    # max-height). Jeder Punkt der Liste liegt also auf einer .pl-item, das
    # Band konnte nie starten. Denselben Fund gab es im Abo-Fenster schon
    # (Build 94: "die Zeilen sind vollbreit, freie Flaeche gibt es kaum").
    quelle = _oberflaeche_html()
    i = quelle.index("function plqBandStart")
    block = quelle[i:i + 2800].replace(" ", "")
    assert "closest('.pl-item'))return" not in block, (
        "plqBandStart steigt auf JEDER Zeile aus - in einer Liste ohne freie "
        "Flaeche kann das Band damit nie starten")
    # Die Entscheidung faellt jetzt an der MARKIERUNG statt am blossen
    # Zeilen-Treffer (Explorer-Muster: erst waehlen, dann die Auswahl greifen).
    assert "plqAuswahl.has" in block or "contains('sel')" in block, (
        "Der Zeilen-Fall wird nicht an der Markierung entschieden")


def test_playlist_umsortieren_bleibt_neben_dem_rahmen():
    # Der Zeilen-Ausschluss aus Build 139 hatte einen echten Grund: die Zeilen
    # sind draggable (Umsortieren, und seit Build 141 zieht die Mehrfachauswahl
    # mit). Beides muss nebeneinander bestehen - der Rahmen darf das Ziehen
    # nicht auffressen.
    quelle = _oberflaeche_html()
    i = quelle.index("function plqBandStart")
    block = quelle[i:i + 2800].replace(" ", "")
    # 1) Eine markierte Zeile bleibt ziehbar (dort steigt das Band aus).
    assert "return" in block and "sel" in block,         "Auf einer markierten Zeile hat das Ziehen keinen Vorrang mehr"
    # 2) Wo das Band gilt, muss der native HTML5-Drag abgewuergt werden -
    #    sonst frisst er die pointermove-Ereignisse und das Band bleibt leer.
    j = quelle.index("function plqDragStart")
    drag = quelle[j:j + 700].replace(" ", "")
    assert "preventDefault" in drag, (
        "plqDragStart wuergt den nativen Drag nicht ab - er verschluckt dann "
        "die Bewegung, die das Band braucht")
    # 3) Rueckweg (Punkt 7: "Einstellung zum Umschalten der Rahmen-Auswahl"):
    #    das alte Verhalten muss einstellbar bleiben.
    assert "plqRahmenArt" in quelle, "Keine Einstellung fuer die Rahmen-Auswahl"
    assert "opt_plqrahmen" in quelle, "Die Einstellung steht in keinem Menue"


def test_playlist_markierung_zeigt_die_ganze_auswahl():
    # Live-Fund beim Nachmessen des Rahmens (23.07., Build 144): Das Band
    # waehlte korrekt aus (plqAuswahl = 0..4), doch nach dem Loslassen trug
    # KEINE Zeile mehr die Klasse 'sel' - plqMark() malte nur den Fokus-Eintrag
    # plqSel an und loeschte die eben gezogene Auswahl sofort wieder weg.
    # Denselben Weg nimmt der Strg-Klick. renderPlayerQueue kannte beide
    # Quellen laengst ("i===plqSel||plqAuswahl.has(i)") - plqMark war beim
    # Nachziehen von Build 139 schlicht vergessen worden. Zwei Stellen, eine
    # Wahrheit: wer 'sel' setzt, muss beide Quellen kennen.
    quelle = _oberflaeche_html()
    i = quelle.index("function plqMark")
    block = quelle[i:i + 400].replace(" ", "")
    assert "plqAuswahl" in block, (
        "plqMark malt die Mehrfachauswahl nicht an - eine gezogene Auswahl "
        "verschwindet beim Loslassen wieder")


def test_quell_signatur_reagiert_auf_backend_aenderung(tmp_path, monkeypatch):
    # Selbst-Neustart (Build 144m): erkennt geaenderten Backend-Code an der
    # mtime-Signatur. Die pro Anfrage neu ladenden Module (oberflaeche/handy)
    # zaehlen NICHT mit - die brauchen keinen Neustart.
    (tmp_path / "youtube_app.py").write_text("x=1", encoding="utf-8")
    (tmp_path / "oberflaeche.py").write_text("y=1", encoding="utf-8")
    monkeypatch.setattr(app, "SCRIPT_DIR", str(tmp_path))
    sig1 = app._quell_signatur()
    os.utime(tmp_path / "youtube_app.py", (time.time() + 50, time.time() + 50))
    assert app._quell_signatur() != sig1, "Aenderung am Backend nicht erkannt"
    sig2 = app._quell_signatur()
    os.utime(tmp_path / "oberflaeche.py", (time.time() + 80, time.time() + 80))
    assert app._quell_signatur() == sig2, "oberflaeche loest faelschlich Neustart aus"


def test_leerlauf_haelt_bei_download_und_stream(monkeypatch):
    # Nie mitten im Download oder waehrend des Abspielens neu starten.
    monkeypatch.setattr(app.Q, "items", [{"status": "laeuft"}])
    monkeypatch.setattr(app, "_letzter_stream", 0.0)
    assert app._code_leerlauf() is False, "startet trotz laufendem Download neu"
    monkeypatch.setattr(app.Q, "items", [])
    monkeypatch.setattr(app, "_letzter_stream", time.time())        # gerade gestreamt
    assert app._code_leerlauf() is False, "startet trotz laufender Wiedergabe neu"
    monkeypatch.setattr(app, "_letzter_stream", 0.0)                # lange her
    assert app._code_leerlauf() is True, "startet nicht, obwohl alles ruhig"


def test_neustart_nur_bei_neuem_stabilem_code(monkeypatch):
    # Aenderung -> Beruhigungszeit -> bei Ruhe Neustart. Kein Sofort-Neustart
    # (schuetzt gegen mehrere schnelle Edits).
    gerufen = []
    monkeypatch.setattr(app, "_selbst_neustart", lambda: gerufen.append(1))
    monkeypatch.setattr(app.Q, "items", [])
    monkeypatch.setattr(app, "_letzter_stream", 0.0)
    monkeypatch.setattr(app, "_neustart_geplant", False)
    monkeypatch.setattr(app, "_neu_sig", None)
    monkeypatch.setattr(app, "_START_SIGNATUR", 100.0)
    monkeypatch.setitem(app.CFG, "auto_neustart", True)
    monkeypatch.setattr(app, "_quell_signatur", lambda: 100.0)      # unveraendert
    app._neustart_pruefen()
    assert app._neustart_geplant is False, "Neustart ohne Code-Aenderung"
    monkeypatch.setattr(app, "_quell_signatur", lambda: 200.0)      # geaendert
    app._neustart_pruefen()                                        # nur Uhr stellen
    assert app._neustart_geplant is False, "Sofort-Neustart trotz Beruhigungszeit"
    monkeypatch.setattr(app, "_neu_sig_seit", time.time() - 999)    # Zeit vorbei
    app._neustart_pruefen()
    assert app._neustart_geplant is True, "kein Neustart, obwohl Code stabil neu + Ruhe"


def test_neustart_wartet_bei_last(monkeypatch):
    # Geaenderter, stabiler Code, aber ein Download laeuft -> NICHT neu starten.
    monkeypatch.setattr(app, "_selbst_neustart", lambda: None)
    monkeypatch.setattr(app.Q, "items", [{"status": "laeuft"}])
    monkeypatch.setattr(app, "_neustart_geplant", False)
    monkeypatch.setattr(app, "_neu_sig", 200.0)
    monkeypatch.setattr(app, "_neu_sig_seit", time.time() - 999)
    monkeypatch.setattr(app, "_START_SIGNATUR", 100.0)
    monkeypatch.setattr(app, "_quell_signatur", lambda: 200.0)
    monkeypatch.setitem(app.CFG, "auto_neustart", True)
    app._neustart_pruefen()
    assert app._neustart_geplant is False, "startet mitten im Download neu"


def test_selbstneustart_baut_das_richtige_kommando(monkeypatch):
    # Als Skript: python + Skript + Argumente. Der Prozess wird ersetzt (execv).
    ruf = {}
    monkeypatch.setattr(os, "execv", lambda p, a: ruf.update(pfad=p, argv=list(a)))
    monkeypatch.setattr(app.Q, "speichern", lambda: None)
    monkeypatch.setattr(app.sys, "argv", ["youtube_app.py", "--no-browser"])
    monkeypatch.setattr(app.sys, "frozen", False, raising=False)
    app._selbst_neustart()
    assert ruf["pfad"] == app.sys.executable
    assert ruf["argv"] == [app.sys.executable, "youtube_app.py", "--no-browser"]


def test_selbst_neustart_haengt_in_bestehender_schleife():
    # Kein neuer Timer (Last-Budget): die Pruefung laeuft in ticker_schleife;
    # die Wiedergabe setzt den Ruhe-Zeitstempel in _stream_datei.
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    i = quelle.index("def ticker_schleife")
    tick = quelle[i:quelle.index("\ndef ", i + 1)]
    # Seit 07.08. ruft die Schleife ihre Aufgaben ueber eine Liste von
    # Referenzen auf (jede einzeln gekapselt) — beide Bauformen gelten.
    assert "_neustart_pruefen" in tick, (
        "Neustart-Pruefung haengt nicht in der bestehenden 5-s-Schleife")
    j = quelle.index("def _stream_datei")
    assert "_letzter_stream" in quelle[j:quelle.index("\ndef ", j + 1)], (
        "Wiedergabe wird nicht als Aktivitaet vermerkt")


def test_ausschnitt_loeschen_ohne_nativen_dialog():
    # Der Besitzer (25.07.): Firefox-Dialoge abgeschaltet ("diese Handlung unterbinden")
    # -> confirm() kam nicht mehr, Loeschen ging nicht. Ein app-eigener Dialog
    # laesst sich NICHT vom Browser unterdruecken.
    quelle = _oberflaeche_html()
    assert "function frageModal" in quelle, "Kein app-eigener Bestaetigungs-Dialog"
    i = quelle.index("function gruppeListe")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "frageModal(" in block, "Ausschnitt-Loeschen nutzt keinen app-eigenen Dialog"
    assert "confirm(" not in block, "Ausschnitt-Loeschen haengt noch am nativen confirm()"


def test_clip_erkennung_und_gruppe():
    # Ein Ausschnitt traegt |clip im Schluessel und gehoert zum Song mit
    # derselben Video-Id davor.
    assert app._ist_clip("abc123|clip9f") is True
    assert app._ist_clip("abc123|audio") is False
    assert app._clip_gruppe("abc123|clip9f") == "abc123"
    assert app._clip_gruppe("abc123|audio") == "abc123"


def test_hauptsong_ist_standard_favorit():
    # Neues Modell (25.07.): der Favorit ist der REPRAESENTANT der Gruppe.
    # Ohne eigene Wahl ist der HAUPTSONG (Nicht-Clip) der Favorit - nicht ein
    # Clip. Genau einer je Gruppe.
    app._geladen["v1|audio"] = {"name": "A.mp3", "pfad": "/x", "ts": 50, "kategorie": "MP3"}
    app._geladen["v1|clipAAA"] = {"name": "A (Ausschnitt).mp3", "pfad": "/x", "ts": 200, "kategorie": "MP3"}
    try:
        liste = {x["id"]: x for x in app.bibliothek_liste()}
        assert liste["v1|audio"]["ist_favorit"] is True      # Hauptsong = Standard
        assert liste["v1|clipAAA"]["ist_favorit"] is False
        assert liste["v1|audio"]["hat_geschwister"] is True  # Gruppe hat mehr als einen
    finally:
        app._geladen.pop("v1|audio", None)
        app._geladen.pop("v1|clipAAA", None)


def test_favorit_kann_hauptsong_oder_clip_sein(tmp_path, monkeypatch):
    # Vorgabe: "Ich kann den grundsong nicht als favorit nennen" - jetzt schon.
    # Wahl haelt, und man kann zum Hauptsong ZURUECK.
    monkeypatch.setattr(app, "GELADEN_PFAD", str(tmp_path / "g.json"))
    app._geladen["v2|audio"] = {"name": "B.mp3", "pfad": "/x", "ts": 1, "kategorie": "MP3"}
    app._geladen["v2|clipY"] = {"name": "B (Ausschnitt).mp3", "pfad": "/x", "ts": 2, "kategorie": "MP3"}
    try:
        assert {x["id"]: x for x in app.bibliothek_liste()}["v2|audio"]["ist_favorit"] is True
        assert app._clip_favorit_setzen("v2|clipY").get("ok")          # Clip waehlen
        liste = {x["id"]: x for x in app.bibliothek_liste()}
        assert liste["v2|clipY"]["ist_favorit"] is True
        assert liste["v2|audio"]["ist_favorit"] is False
        assert app._clip_favorit_setzen("v2|audio").get("ok")          # Hauptsong zurueck
        assert {x["id"]: x for x in app.bibliothek_liste()}["v2|audio"]["ist_favorit"] is True
    finally:
        app._geladen.pop("v2|audio", None)
        app._geladen.pop("v2|clipY", None)


def test_neuer_ausschnitt_wird_favorit():
    # Vorgabe: "Der snippet titel sollte direkt der favorit sein." clip_erstellen
    # setzt das Favorit-Flag auf den NEUEN Ausschnitt (nicht auf den Hauptsong).
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    i = quelle.index("def clip_erstellen")
    block = quelle[i:quelle.index("\ndef ", i + 1)]
    assert 'eintrag["favorit"] = True' in block, (
        "clip_erstellen macht den neuen Ausschnitt nicht zum Favoriten")


def test_raster_zeigt_nur_den_favorit():
    # Vorgabe: der Favorit ist die sichtbare Kachel; die uebrigen (Clips + Hauptsong,
    # falls ein Clip Favorit ist) liegen im Rechtsklick.
    quelle = _oberflaeche_html()
    i = quelle.index("function libGefiltert")
    block = quelle[i:_funktionsende(quelle, i)].replace(" ", "")
    assert "x.ist_favorit" in block, "Das Raster zeigt nicht nur den Favoriten"


def test_zufall_nimmt_nur_den_favorit():
    # Vorgabe: "der favorit wird immer abgespielt." Im Zufalls-/Radio-Pool zaehlt
    # nur der Repraesentant der Gruppe.
    quelle = _oberflaeche_html()
    i = quelle.index("function radioKandidaten")
    block = quelle[i:_funktionsende(quelle, i)].replace(" ", "")
    assert "x.ist_favorit" in block, "Der Zufalls-Pool nimmt nicht nur den Favoriten"


def test_clip_kachel_traegt_schere():
    # Vorgabe: "eventuell eine kleine schere oben rechts in den thumbnail" - damit
    # sichtbar ist, dass die Kachel ein Ausschnitt ist (nicht der volle Song).
    quelle = _oberflaeche_html()
    assert "clip-schere" in quelle, "Kein ✂-Abzeichen auf der Ausschnitt-Kachel"


def test_gruppen_menue_und_hauptsong_geschuetzt():
    # Rechtsklick zeigt die Gruppe (Hauptsong + Clips), Favorit waehlbar.
    # Der Hauptsong bleibt erhalten: im Menue KEIN Papierkorb fuer ihn.
    quelle = _oberflaeche_html()
    i = quelle.index("function libItemMenu")
    assert "gruppeListe" in quelle[i:_funktionsende(quelle, i)], (
        "Der Song-Rechtsklick bietet kein Gruppen-Untermenü")
    g = quelle.index("function gruppeListe")
    block = quelle[g:_funktionsende(quelle, g)].replace(" ", "")
    # Der Papierkorb erscheint nur fuer Clips (c.clip?…); der Hauptsong bekommt
    # stattdessen ein Schloss (clip-schutz) statt eines Loesch-Knopfes.
    assert "c.clip?" in block and "clip-schutz" in block, (
        "Der Hauptsong ist im Gruppen-Menü nicht vor dem Löschen geschützt")


def test_standalone_player_zwingt_kein_scrollen():
    # Der Besitzer (25.07., mit Bild 1 vs. 2): im eigenstaendigen Player soll das
    # 16:9-Bild OHNE Scrollen in den Viewport passen (pillarboxed), Titel +
    # Playlist sichtbar bleiben. Vorher nahm das Video (flex:0 0 auto +
    # max-height:100cqb) die volle Kartenhoehe und drueckte die Playlist raus.
    # Jetzt darf es schrumpfen (flex:0 1 auto), das Bild bleibt 16:9 via
    # object-fit. Live gemessen: kein Scroll bei breit/mittel/schmal.
    quelle = _oberflaeche_html()
    css = quelle[quelle.index("<style"):quelle.index("</style>")]
    kurz = " ".join(css.split())
    i = kurz.index("body:not(.mini):not(.embed) #view-player .card .pl-media{")
    regel = kurz[i:i + 200]
    assert "flex:0 1 auto" in regel, (
        "Das Player-Video kann nicht schrumpfen (flex:0 0 auto) - es draengt "
        "die Playlist aus dem Bild und erzwingt Scrollen")
    assert "max-height:100cqb" not in regel, (
        "max-height:100cqb liess das Video die volle Kartenhoehe nehmen")


def test_embed_player_fuellt_die_kachel():
    # Der Besitzer (25.07., mit Bild): "die fläche rechts oben sollte ausgefüllt sein
    # vom player." Im Dashboard-Embed ist die Playlist ausgelagert
    # (body.plq-extern) - dann hatte der Player nur Video/Cover und liess 102 px
    # leer (gemessen). Ohne konkurrierende Playlist darf die Medienflaeche
    # fuellen; das 16:9 haelt das <video>/.pl-cover selbst (object-fit:contain).
    quelle = _oberflaeche_html()
    css = quelle[quelle.index("<style"):quelle.index("</style>")]
    kurz = " ".join(css.split())
    assert "body.embed.plq-extern #view-player .card:not(.pl-horizontal) .pl-media" in kurz, (
        "Keine Fuell-Regel fuer die ausgelagerte Playlist im Embed")
    i = kurz.find("body.embed.plq-extern #view-player .card:not(.pl-horizontal) .pl-media")
    assert "flex:1 1 auto" in kurz[i:i + 120] and "max-height:none" in kurz[i:i + 120], (
        "Die Medienflaeche waechst im Embed nicht mit")
    # Diese Regel steht NACH der 70%-Deckel-Regel (sonst gewinnt der Deckel).
    assert i > kurz.find("body.embed #view-player .card:not(.pl-horizontal) .pl-media{flex:none"), (
        "Die Fuell-Regel steht vor dem 70%-Deckel und verliert gegen ihn")


def test_youtube_rechtsklick_springt_zur_stelle():
    # Der Besitzer (25.07.): "auf youtube öffnen mit rechtsklick geht nicht zum moment
    # wo man gerade ist." Der Werkzeug-Knopf tut es (playerYoutube -> &t=…s),
    # das RECHTSKLICK-Menü im Player öffnete aber die nackte URL.
    quelle = _oberflaeche_html()
    i = quelle.index("function playerKontext")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "playerYoutube" in block, (
        "Der Player-Rechtsklick 'Auf YouTube öffnen' springt nicht zur "
        "aktuellen Stelle")
    # playerYoutube selbst muss den Zeitstempel anhängen (Beleg, nicht Name).
    j = quelle.index("function playerYoutube")
    assert "currentTime" in quelle[j:_funktionsende(quelle, j)], (
        "playerYoutube hängt die aktuelle Position nicht an")


def test_clip_erfolg_wird_nicht_als_fehler_gemeldet():
    # Der Besitzer (25.07.): der Ausschnitt wurde erstellt, trotzdem kam "Ausschnitt
    # fehlgeschlagen (App erreichbar?)". Ursache: schnittSpeichern benutzte
    # eine NIE deklarierte Variable `info` — der Erfolgspfad warf einen
    # ReferenceError, der im catch als Fehler gemeldet wurde.
    quelle = _oberflaeche_html()
    i = quelle.index("function schnittSpeichern")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "if(info)" not in block.replace(" ", ""), (
        "schnittSpeichern greift noch auf die undeklarierte Variable `info` zu")
    assert "plInfo(" in block, (
        "schnittSpeichern meldet den Erfolg nicht über plInfo")


def test_clip_name_ohne_klammern():
    # Der Besitzer (25.07.): der Ausschnitt trug "Leb deinen Traum (Digimon) [0pUlbIcKmeA]
    # (Ausschnitt).mp3" — die [Video-Id]-Klammern wanderten aus dem Quellnamen
    # mit. Ein Ausschnitt soll einen sauberen Namen bekommen.
    basis = app._clip_basisname("C:/x/Leb deinen Traum (Digimon) [0pUlbIcKmeA].mp3")
    assert "[" not in basis and "0pUlbIcKmeA" not in basis
    assert basis == "Leb deinen Traum (Digimon)"
    # Ohne Klammern bleibt der Name, wie er ist.
    assert app._clip_basisname("C:/x/Toto - Africa.mp3") == "Toto - Africa"


def test_download_wird_automatisch_umbenannt(tmp_path, monkeypatch):
    # Der Besitzer (25.07.): "Das sollte direkt automatisch passieren" — die frisch
    # geladene Datei behielt den rohen YouTube-Namen mit [Id]. Kein
    # Download-Pfad hat je umbenannt; jetzt tut es der Fertig-Hook, wenn
    # `auto_umbenennen` an ist (nicht-destruktiv über migration_anwenden).
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert "auto_umbenennen_nach_download" in quelle, "Kein Auto-Umbenenn-Hook"
    # Der Fertig-Weg ruft ihn auch WIRKLICH auf (nicht nur definiert).
    assert quelle.count("auto_umbenennen_nach_download(") >= 2, (
        "Der Hook wird definiert, aber vom Download-Abschluss nicht gerufen")

    # Funktional: eine echte Datei mit [Id] wird sauber benannt.
    datei = tmp_path / "Leb deinen Traum (Digimon) [0pUlbIcKmeA].mp3"
    datei.write_bytes(b"nur-eine-probe")
    key = app._geladen_key("https://youtu.be/0pUlbIcKmeA", "audio")
    monkeypatch.setattr(app, "GELADEN_PFAD", str(tmp_path / "geladen.json"))
    monkeypatch.setattr(app, "PROTOKOLL_PFAD", str(tmp_path / "protokoll.json"))
    monkeypatch.setattr(app, "_orig_tag", lambda *a, **k: False)  # kein mutagen auf der Probe
    monkeypatch.setitem(app.CFG, "auto_umbenennen", True)
    app._geladen[key] = {"name": datei.name, "pfad": str(datei), "kategorie": "MP3",
                         "titel": "Leb deinen Traum (Digimon)", "idtag": True}
    try:
        app.auto_umbenennen_nach_download({"url": "https://youtu.be/0pUlbIcKmeA",
                                           "qualitaet": "audio"})
        neu = app._geladen[key]["pfad"]
        assert "[" not in os.path.basename(neu), "Die [Id]-Klammern sind noch da"
        assert os.path.isfile(neu) and not datei.exists(), "Datei nicht umbenannt"
    finally:
        app._geladen.pop(key, None)


def test_musik_grad_trennt_beleg_von_vermutung():
    # Der Besitzer Punkt 5: der Filter soll "wirklich Lieder nehmen, nicht nur Videos
    # und MP3". Gemessen an Besitzer-86 Titeln waren die Belege duenn: nur 11 haben
    # kuenstler+track aus dem Auto-Tagging, 3 einen VEVO-/"- Topic"-Kanal.
    # Deshalb DREI Stufen statt ja/nein - und die Oberflaeche darf sagen,
    # worauf die Einordnung beruht.
    grad = app._musik_grad
    # 1) Belegt: MusicBrainz-Treffer (kuenstler UND track) - unabhaengig vom Format.
    assert grad({"name": "x.mp4", "kuenstler": "Toto", "track": "Africa"}) == "belegt"
    # ... oder ein Kanal, den YouTube selbst fuer Musik anlegt.
    assert grad({"name": "x.mp4", "uploader": "TotoVEVO"}) == "belegt"
    assert grad({"name": "x.mp4", "uploader": "Toto - Topic"}) == "belegt"
    # 2) Wahrscheinlich: Muster "Kuenstler - Titel" in Lied-Laenge.
    assert grad({"name": "Toto - Africa.mp3", "dauer": 295}) == "wahrscheinlich"
    # 3) Nein - und genau diese drei Faelle waren in einer echten Bibliothek falsch:
    #    ein Animationsfilm mit Bindestrich im Namen ...
    assert grad({"name": "Big Buck Bunny 60fps 4K - Official Blender Foundation "
                         "Short Film.mp4", "dauer": 635}) == "nein"
    #    ... ein Video mit Ausschluss-Wort, auch als Audiodatei ...
    assert grad({"name": "Grim Dawn Top Tips Tutorial.mp3", "dauer": 400}) == "nein"
    #    ... und alles Lange: Podcasts, Hoerbuecher, Mitschnitte.
    assert grad({"name": "Irgendwer - Irgendwas.mp3", "dauer": 3600}) == "nein"
    # Ein belegter Titel bleibt auch lang belegt (Live-Set, Suite).
    assert grad({"name": "x.mp3", "kuenstler": "A", "track": "B", "dauer": 3600}) == "belegt"
    # Bewusste Abwaegung (an einer echten Bibliothek gemessen und danach KORRIGIERT):
    # Eine Audiodatei ohne Ausschlussgrund zaehlt als wahrscheinlich, auch
    # ohne "Kuenstler - Titel"-Muster. Die strengere erste Fassung verlor drei
    # ECHTE Lieder (Elmer Bernstein, Mateus Asato, Shania Twain). Ein Filter
    # ist eine Ansicht - ein Titel zu viel ist billiger als ein fehlendes Lied.
    assert grad({"name": "Bridge Over Troubled Water.mp3", "dauer": 290}) == "wahrscheinlich"


def test_nur_songs_ist_eine_abspielart():
    # Der Besitzer (25.07.): das 🎶-Symbol hiess "nur Musik", filterte aber nach FORMAT
    # (nur Ton/MP3) - Video-Songs wie "Every Breath You Take" fielen raus,
    # Comedy-MP3s blieben drin. Jetzt ist "Nur Songs" eine eigene Wahl der
    # Abspielart, quer zum Format, an EINER Stelle mit Klartext.
    quelle = _oberflaeche_html()
    for wort in ("Alles", "Nur Ton", "Nur Video", "Nur Songs"):
        assert wort in quelle, f"Abspielart-Option fehlt: {wort}"
    # artPasst kennt den Songs-Zustand und stuetzt ihn auf die Musik-Einstufung.
    i = quelle.index("function artPasst")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "songs" in block and "musik" in block, (
        "artPasst filtert 'Nur Songs' nicht nach Inhalt (musik)")
    # ... und faellt nicht ins Leere, solange die Einstufung fehlt (vor dem
    # App-Neustart hat die API noch kein musik-Feld) - Schutz via musikBekannt().
    assert "musikBekannt" in block, "kein Schutz gegen leere Einstufung"
    j = quelle.index("function musikBekannt")
    assert "some(" in quelle[j:_funktionsende(quelle, j)].replace(" ", ""), (
        "musikBekannt prueft nicht, ob ueberhaupt Einstufungen da sind")


def test_abspielart_gilt_ueberall():
    # Der Filter greift in Raster, Radio und Autoplay - alle gehen ueber
    # artPasst, damit "Nur Songs" ueberall gleich wirkt (Fund: im Radio
    # kamen Video-Songs vor, in der 🎶-Ansicht nicht).
    quelle = _oberflaeche_html()
    for fn in ("function libGefiltert", "function radioKandidaten", "function queueIdxPassend"):
        i = quelle.index(fn)
        assert "artPasst" in quelle[i:_funktionsende(quelle, i)], (
            f"{fn} nutzt artPasst nicht - 'Nur Songs' wuerde dort nicht wirken")


def test_alte_nur_lieder_checkbox_ist_weg():
    # Die vergrabene ⚙-Checkbox ist in die Abspielart-Auswahl gewandert - kein
    # zweiter Schalter fuer dieselbe Sache (Knopf-Diaet, ausgeblendet != weg).
    quelle = _oberflaeche_html()
    assert "libnurlieder" not in quelle and "nurLiederSetzen" not in quelle, (
        "Die redundante 'nur Lieder'-Checkbox lebt noch neben der Abspielart")


def test_kanal_nummer_ist_keine_tracknummer():
    # Der Besitzer Punkt 4: "Videonummer je Kanal als eigenes Feld." Mit ausdruecklicher
    # Warnung: NICHT als Track-Nummer - die heisst "Position innerhalb eines
    # Werks", daraus entstuende "500x die 1". Vorbild ist abo_nr.
    eintraege = [
        {"id": "a|b", "uploader": "Kanal X", "upload_date": "20240101"},
        {"id": "b|b", "uploader": "Kanal X", "upload_date": "20240301"},
        {"id": "c|b", "uploader": "kanal x", "upload_date": "20240201"},   # Schreibweise egal
        {"id": "d|b", "uploader": "Anderer", "upload_date": "20240101"},
        {"id": "e|b", "uploader": "", "upload_date": "20240101"},
    ]
    nr, von = app._kanal_nummern(eintraege)
    # Je Kanal durchnummeriert, aeltestes = 1. Genau das verhindert "500x die 1".
    assert (nr["a|b"], nr["c|b"], nr["b|b"]) == (1, 2, 3)
    # Ein anderer Kanal faengt wieder bei 1 an.
    assert nr["d|b"] == 1
    # Ohne Kanal gibt es KEINE Nummer - lieber keine Angabe als eine erfundene.
    assert "e|b" not in nr
    # Und die Gesamtzahl je Kanal, damit "3 / 12" moeglich ist.
    assert von["a|b"] == 3 and von["d|b"] == 1


def test_kanal_nummer_weicht_der_echten_abo_nummer():
    # Wo eine ECHTE Kanal-Nummer bekannt ist (Abo-Backkatalog: aelteste Folge
    # = 1 ueber den ganzen Kanal), hat sie Vorrang vor der abgeleiteten
    # Bibliotheks-Position - sie ist die genauere Wahrheit.
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    # Die Zuweisung steht in der Bibliotheks-Liste: die echte abo_nr hat Vorrang.
    assert 'x["kanal_nr"] = x.get("abo_nr")' in quelle, (
        "Die echte Abo-Nummer hat keinen Vorrang vor der abgeleiteten")
    # Abgeleitet statt gespeichert: eine gespeicherte Nummer wuerde falsch,
    # sobald ein aelteres Video des Kanals dazukommt. Seit Gesamtprüfung Y3
    # steht _kanal_nummern in musik_einstufung.py.
    einstufung = open(os.path.join(MODUL_DIR, "musik_einstufung.py"), encoding="utf-8").read()
    i = einstufung.index("def _kanal_nummern")
    ende = einstufung.index("\ndef ", i + 1)
    assert "upload_date" in einstufung[i:ende], "Die Reihenfolge haengt nicht am Upload-Datum"
    # Die Oberflaeche zeigt es als eigene Spalte.
    ui = _oberflaeche_html()
    assert "kanal_nr" in ui, "Keine Spalte fuer die Kanal-Nummer"
    # Und sie zeigt eine ABGELEITETE Nummer nur, wenn es beim selben Kanal
    # etwas zu ordnen gibt. An echter Bibliothek gemessen: 69 von 84
    # Titeln stuenden sonst auf "#1" - er hat von den meisten Kanaelen genau
    # EIN Video. Das saehe aus wie die befuerchtete "500x die 1".
    k = ui.index("kanalnr:{")
    spalte = ui[k:k + 400]
    assert "kanal_von>1" in spalte.replace(" ", ""), (
        "Eine Kanal-Nummer erscheint auch bei nur einem Video des Kanals")


def test_playlist_fuellt_den_freien_platz():
    # Der Besitzer mit Bild (23.07.): "jetzt ist playlist nur noch ein kleines fenster,
    # das sollte dynamisch bis zum unteren rand von playlist gehen."
    # Gemessen im vertikalen Layout bei 560 px Panel: Karte 489 px, aber die
    # Playlist-SPALTE nahm davon nur 199 px (flex:0 0 auto) und die Liste war
    # zusaetzlich auf max-height:150px gedeckelt - 180 px Inhalt scrollten in
    # 150 px, waehrend darunter Platz ungenutzt blieb.
    # Das Video bleibt an 16:9 gebunden; alles Uebrige gehoert der Liste.
    # ERLEDIGT ist der Teil ohne Video: das herausgeloeste Playlist-FENSTER.
    # Dort war die Karte nur so hoch wie ihr Inhalt (132 px in einem 420 px
    # hohen Panel), weil `#view-plq` selbst keine Hoehe hatte - height:100%
    # von auto ist auto.
    quelle = _oberflaeche_html()
    css = quelle[quelle.index("<style"):quelle.index("</style>")]
    kurz = " ".join(css.split())
    assert "#view-plq{height:100%" in kurz, (
        "Das Playlist-Fenster hat keine eigene Hoehen-Regel - seine Karte "
        "bleibt inhaltshoch, und darunter bleibt totes Schwarz")
    i = kurz.find("#view-plq{height:100%")
    assert "#view-plq>.card{flex:1 1 auto" in kurz[i:i + 200], (
        "Die Karte im Playlist-Fenster fuellt das Panel nicht aus")
    # NICHT erledigt und bewusst nicht geraten: die Playlist IM Player. Dort
    # konkurriert ein 16:9-Video mit fester Hoehe mit der Liste um dieselbe
    # Hoehe; vier CSS-Wege sind daran gescheitert (jeder live gemessen).
    # Der Kommentar im CSS haelt den Stand fest, damit die naechste Session
    # nicht bei null anfaengt - verschwindet er, ist die Warnung weg.
    assert "vier CSS-Wege" in css, (
        "Der offene Stand der Player-Playlist ist im CSS nicht mehr vermerkt")


def test_rahmen_gilt_im_ganzen_fenster():
    # Regel mit Bild (23.07.): "genauso wie oben, sollte man auch von unten
    # ein fenster ziehen koennen ... solange es in dem fenster ist, ist ein
    # feld ziehen gewaehrleistet."
    # Gemessen war das Gegenteil, und zwar bei BEIDEN Listen aus derselben
    # Wurzel: die Karte ist nur so hoch wie ihr INHALT, nicht so hoch wie das
    # Panel. Playlist-Fenster: Panel 420 px, Karte 132 px - die 232 px darunter
    # gehoerten dem `panel-body`, dort hing "KEINER bis zum body". Bibliothek
    # auf einen Treffer gefiltert: 105 px Leerraum, gleicher Befund.
    # Der Zuhoerer gehoert deshalb an den panel-body: das IST das Fenster.
    quelle = _oberflaeche_html()
    r = quelle.index("function renderPlayerQueue")
    assert "panel-body" in quelle[r:_funktionsende(quelle, r)], (
        "Der Playlist-Rahmen deckt den leeren Bereich unter der Liste nicht ab")
    m = quelle.index("function libMalen")
    assert "panel-body" in quelle[m:_funktionsende(quelle, m)], (
        "Der Bibliotheks-Rahmen deckt den leeren Bereich unter den Kacheln nicht ab")
    # Ausgenommen bleibt die Videoflaeche - dort zieht man kein Band, sie hat
    # ihre eigene Steuerung und ist Drop-Ziel.
    b = quelle.index("function plqBandStart")
    assert "pl-media" in quelle[b:_funktionsende(quelle, b)], (
        "Auf dem Video darf kein Rahmen starten")
    # Ein Panel kann mehrere Ansichten tragen (Reiter). Der Zuhoerer am
    # panel-body darf deshalb nur anspringen, wenn SEINE Liste dort sichtbar
    # ist - sonst zieht man in Ansicht A einen Rahmen ueber Ansicht B.
    assert "offsetParent" in quelle[b:_funktionsende(quelle, b)], (
        "Der Rahmen prueft nicht, ob seine Liste in diesem Fenster sichtbar ist")


def test_lieblingssongs_knopf_im_player():
    # Der Besitzer Punkt 3: "Spotify-artiges + im Player oben fuer eine
    # Lieblingssongs-Playlist."
    quelle = _oberflaeche_html()
    assert "pl-lieb" in quelle, "Kein Lieblings-Knopf im Player"
    assert "lieblingToggle" in quelle, "Der Knopf tut nichts"
    t = quelle[quelle.index("function lieblingToggle"):]
    t = t[:_funktionsende(quelle, quelle.index("function lieblingToggle"))
          - quelle.index("function lieblingToggle")].replace('"', "'")
    # Die Playlist entsteht beim ERSTEN Klick - der Besitzer soll sie nicht erst von
    # Hand anlegen muessen, sonst ist der Knopf beim ersten Mal eine Sackgasse.
    assert "'create'" in t, "Die Lieblings-Playlist wird nicht selbst angelegt"
    # Zweiter Klick nimmt wieder heraus (Spotify-Verhalten), und zwar ueber
    # 'ersetzen': 'remove' traefe zwar auch, aber 'ersetzen' setzt die Liste
    # exakt und ist derselbe Weg wie ueberall sonst.
    assert "'ersetzen'" in t, "Der Knopf kann nur hinzufuegen, nicht wieder herausnehmen"
    # Der Knopf ZEIGT den Zustand des laufenden Titels (gefuellt/leer).
    i = quelle.index("function lieblingMalen")
    m = quelle[i:_funktionsende(quelle, i)]
    assert "istLiebling" in m, "Der Knopf zeigt nicht, ob der Titel schon drin ist"
    # Und er wird beim Titelwechsel nachgezogen, sonst zeigt er den Vorgaenger.
    r = quelle.index("function renderPlayerMedia")
    assert "lieblingMalen" in quelle[r:_funktionsende(quelle, r)], (
        "Beim Titelwechsel bleibt der Knopf auf dem alten Stand stehen")


def test_rahmen_darf_oberhalb_der_playlist_beginnen():
    # Der Besitzer nach der Probe mit der echten Maus (23.07.): "wie in bibliothek soll
    # der fenster ziehen modus in player/playlist schon ein/zwei reihen
    # darueber funktionieren koennen" - das Ziehen selbst laeuft seit
    # Build 144 ("ansonsten funktioniert das fenster ziehen jetzt").
    # Dieselbe Bitte gab es fuer die BIBLIOTHEK schon einmal (Build 143:
    # "ich kann immer noch kein Fenster ziehen von einer Reihe ueber der
    # Bibliothek, das ist frustrierend"); dort haengt der Zuhoerer seitdem
    # auch an der Karte. In der Playlist hing er nur an der Liste selbst -
    # wer eine Reihe darueber ansetzte, traf ins Leere.
    quelle = _oberflaeche_html()
    r = quelle[quelle.index("function renderPlayerQueue"):][:2600]
    assert "pl-side" in r, (
        "Der Rahmen haengt nicht am Behaelter oberhalb der Playlist im Player")
    assert "view-plq" in r, (
        "Im herausgeloesten Playlist-Fenster haengt er nicht an der Karte")
    b = quelle[quelle.index("function plqBandStart"):][:1800].replace(" ", "")
    # Getroffen und gescrollt wird trotzdem die LISTE, nicht der Behaelter -
    # sonst schiebt das Rand-Nachschieben am falschen Element.
    assert "'.pl-queue'" in b, (
        "plqBandStart ermittelt die Liste nicht aus dem Behaelter")
    # Zwei Ebenen hoeren mit -> ohne Sperre entstuenden ZWEI Baender uebereinander.
    assert "plqZugLaeuft" in b, (
        "Keine Sperre gegen ein zweites Band, wenn beide Ebenen mithoeren")


def test_playlist_folgt_dem_hineingezogenen_titel():
    # Der Besitzer Punkt 2: "Playlist speichern/aktualisieren, wenn man Titel in eine
    # gerade laufende Playlist zieht" - "ganz dezent irgendwo".
    # Vorher war das gar nicht moeglich: playerPlay bekam nur den NAMEN der
    # Quelle mit (plPlaySel rief playerPlay(ids,start,p.name)), nie ihre Id.
    # Der Player wusste also nicht, WOHIN er zurueckspeichern soll.
    quelle = _oberflaeche_html()
    assert "plid" in quelle, "Der Player merkt sich die Playlist-Id nicht"
    i = quelle.index("function plPlaySel")
    ende = quelle.index("function plExport", i)          # genau diese eine Funktion, nicht mehr
    assert "p.id" in quelle[i:ende], "plPlaySel reicht die Playlist-Id nicht weiter"
    # "Geaendert?" wird VERGLICHEN, nicht gemerkt: ein Merker muesste an jeder
    # kuenftigen Aenderungsstelle gesetzt werden und wird dort vergessen.
    j = quelle.index("function plqGeaendert")
    vgl = quelle[j:j + 900].replace(" ", "")
    assert "plState" in vgl, "Der Aenderungs-Zustand wird nicht gegen die gespeicherte Playlist geprueft"
    # Mischen ist eine Wiedergabe-Entscheidung, keine Playlist-Aenderung -
    # sonst stuende nach jedem Zufalls-Start sofort "geaendert" da und der
    # Hinweis waere wertlos (Calm-Design: nur bei echtem Handlungsbedarf).
    assert "sort" in vgl, "Der Vergleich zaehlt die Reihenfolge mit - Mischen wuerde ihn ausloesen"


def test_playlist_sichern_zerstoert_die_reihenfolge_nicht():
    # Nicht-destruktiv (HARTE REGEL): Wer bei gemischter Wiedergabe einen
    # Titel hineinzieht, darf damit nicht die gespeicherte Reihenfolge
    # ueberschreiben. Deshalb behaelt das Sichern die Reihenfolge der
    # PLAYLIST bei, wirft nur Entferntes raus und haengt Neues hinten an.
    quelle = _oberflaeche_html()
    i = quelle.index("function plqSichern")
    block = quelle[i:i + 1200]
    kurz = block.replace(" ", "").replace('"', "'")
    assert "'ersetzen'" in kurz, (
        "Gesichert wird nicht ueber 'ersetzen' - nur das setzt die Liste exakt")
    assert "p.items" in kurz, (
        "Das Sichern geht nicht von der gespeicherten Reihenfolge aus")
    # Der Hinweis erscheint NUR bei Bedarf und haengt an beiden Playlist-Sichten.
    assert "plq-sichern" in quelle, "Kein Sichern-Hinweis in der Oberflaeche"
    r = quelle.index("function renderPlayerQueue")
    assert "plq-sichern" in quelle[r:_funktionsende(quelle, r)], (
        "renderPlayerQueue blendet den Hinweis nicht nach Bedarf ein/aus")


def test_tag_kandidat_zweiter_versuch_ohne_klammern():
    # Vorgabe: "wieso sind mehrere titel noch nicht korrekt benannt?"
    # Zwei Gruende. Der zweite: der Muell-Filter kennt nur BEKANNTE Zusaetze
    # (official, lyrics, live ...). Alles andere bleibt stehen und laesst die
    # MusicBrainz-Suche ins Leere laufen - z.B. "(Traduzione Italiana)" oder
    # "(from The Wildlife Concert)" aus einer echten Bibliothek.
    # Loesung: ein ZWEITER Versuch ohne jegliche Klammer-Zusaetze. Fuer die
    # Suche ist ein Klammerzusatz fast nie Teil des echten Titels - und wenn
    # doch, findet MusicBrainz ihn auch ohne.
    blank = app._titel_blank
    assert blank("Tears in Heaven - Live 1992 (Traduzione Italiana)")         == "Tears in Heaven - Live 1992"
    # Grenze, bewusst so: Zusaetze nach einem BINDESTRICH bleiben stehen.
    # Sehr viele echte Titel tragen Bindestriche ("Ich will - Rammstein",
    # "Sgt. Pepper's - Reprise"); sie abzuschneiden wuerde mehr kaputt machen
    # als heilen. Klammern dagegen sind fast immer Beiwerk.
    assert blank("Take Me Home, Country Roads (from The Wildlife Concert)") \
        == "Take Me Home, Country Roads"
    assert blank("Rocky Mountain High [Remastered 2015]") == "Rocky Mountain High"
    # Ein sauberer Titel bleibt unangetastet.
    assert blank("The Boxer") == "The Boxer"
    # Und es bleibt IMMER etwas uebrig - ein leerer Suchbegriff waere nutzlos.
    assert blank("(nur Klammern)") == "(nur Klammern)"
    assert blank("") == ""


def test_autotag_laeuft_nach_dem_download():
    # Vorgabe: "auto tagging sollte standartmaessig direkt nach dem download
    # passieren." Bisher musste man es im Ansicht-Menue von Hand anstossen -
    # deshalb trugen frisch geladene Titel noch den rohen YouTube-Namen.
    # Es haengt sich an das BESTEHENDE Fertig-Ereignis (Last-Budget-Regel:
    # kein neuer Dauerprozess, kein neuer Zeitplan).
    import inspect
    quelle = inspect.getsource(app)
    assert "autotag_nach_download" in quelle, "Kein Auto-Tagging nach dem Download"
    i = quelle.index("def autotag_nach_download")
    block = quelle[i:i + 1400]
    # Nur Musik, und nur wenn noch nichts getaggt ist - sonst waeren es
    # sinnlose Anfragen an MusicBrainz bei jedem Video.
    assert "_ist_musik" in block, "Auch Videos wuerden getaggt"
    assert "album" in block, "Schon getaggte Titel wuerden erneut abgefragt"


def test_warteschlange_heilt_tote_auftraege():
    # Der Besitzer Punkt 6: "Warteschlange gegen tote Auftraege selbst heilen."
    # Zwei Loecher gab es:
    #  1. Beim Start wurde nur "laeuft" wieder eingereiht - ein Eintrag, der
    #     beim Absturz gerade AUFGELOEST wurde ("prueft"), blieb fuer immer
    #     liegen: Q.naechster() greift nur "wartend" auf, also ruehrte ihn
    #     nie wieder jemand an.
    #  2. Zur Laufzeit konnte ein Auftrag im Zustand "prueft" haengen, wenn
    #     der Aufloese-Thread starb.
    # Geheilt wird NICHT-DESTRUKTIV: der Eintrag wird wieder eingereiht, die
    # .part-Datei bleibt liegen und der Download setzt fort.
    import inspect
    quelle = inspect.getsource(app)
    assert "def queue_heilen" in quelle, "Keine Selbstheilung der Warteschlange"
    i = quelle.index("def queue_heilen")
    block = quelle[i:i + 1500]
    assert '"prueft"' in block, "Haengende 'prueft'-Auftraege werden nicht geheilt"
    assert '"wartend"' in block, "Der Auftrag wird nicht wieder eingereiht"
    # Nichts wird geloescht - Selbstheilung ist nicht-destruktiv (harte Regel).
    assert "remove" not in block and "del " not in block, \
        "Die Heilung entfernt Eintraege - das waere destruktiv"

    # Und der Start raeumt beide Zustaende ab.
    start = quelle[quelle.index("class Warteschlange"):]
    start = start[:start.index("def speichern")]
    assert '"prueft"' in start, "Beim Start bleibt 'prueft' liegen"


def test_playlist_erlaubt_doppelte_titel():
    # Der Besitzer 23.07.: "Ich will songs auch doppelt in eine playlist ziehen koennen.
    # Ist ja meine Entscheidung."
    # Das Backend hat es bisher STILL verhindert (k not in pl["items"]) - der
    # Titel wurde gezogen, und nichts passierte. Eine Playlist ist eine
    # Reihenfolge, kein Mengenbegriff: derselbe Song darf zweimal vorkommen.
    # Eigene Bibliothek (Gesamtpruefung Y0, 25.09.2026): vorher nahm der Test
    # den ersten Schluessel aus echter Bibliothek und brach bei leerer
    # Bibliothek still ab — auf einem frischen Klon und unter der Daten-Wache
    # (leere Zustaende je Test) pruefte er nichts. Gegenprobe: mit einem
    # `k not in pl["items"]` im add-Zweig blieb der alte Test gruen.
    alt_pl, alt_sp, alt_gel = app._playlists, app._json_speichern, app._geladen
    app._json_speichern = lambda *a, **k: None
    try:
        app._playlists = [{"id": "p1", "name": "Test", "items": [], "ts": 0}]
        schluessel = "vidDOPPEL01|audio"
        app._geladen = {schluessel: {"name": "Doppelt.mp3"}}
        for _ in range(3):
            app.playlist_aktion({"art": "add", "id": "p1", "key": schluessel})
        assert app._playlists[0]["items"] == [schluessel] * 3, \
            "Doppelte Titel werden weiterhin verschluckt"
        # Rueckgaengig braucht eine Aktion, die die Liste EXAKT wiederherstellt -
        # ein 'remove' wuerde alle Vorkommen treffen, nicht nur den letzten Wurf.
        app.playlist_aktion({"art": "ersetzen", "id": "p1", "items": [schluessel]})
        assert app._playlists[0]["items"] == [schluessel]
        # Unbekannte Keys prallen ab (nichts Erfundenes in der Playlist).
        app.playlist_aktion({"art": "ersetzen", "id": "p1", "items": ["gibtsnicht", schluessel]})
        assert app._playlists[0]["items"] == [schluessel]
    finally:
        app._playlists, app._json_speichern, app._geladen = alt_pl, alt_sp, alt_gel


def test_player_rahmen_ist_16zu9():
    # Bild: "jetzt ist der player nicht mehr 16:9, oder? Also Player 16:9
    # obenbuendig ... Der Player ist ja eigentlich nur das 16:9 bild und
    # darunter und darueber grosse freie flaechen."
    # Der Rahmen (nicht nur das <video>) muss das Verhaeltnis tragen - sonst
    # waechst er bei einem Audio-Titel mit quadratischem Cover ueber die
    # ganze Panel-Hoehe, und genau das zeigte Besitzer-Bild.
    import re
    quelle = _oberflaeche_html()
    css = re.search(r"<style>(.*?)</style>", quelle, re.S).group(1)
    treffer = [m.group(2) for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css)
               if re.search(r"#view-player[^,{]*\.pl-media\b(?!\s+\w)", m.group(1))
               and "aspect-ratio" in m.group(2)]
    assert treffer, "Der Player-RAHMEN traegt kein Seitenverhaeltnis"
    zus = " ".join(treffer).replace(" ", "")
    assert "height:auto" in zus, \
        "Mit fester Hoehe schlaegt die Hoehe das Seitenverhaeltnis (gemessen)"


def test_css_kommentare_sind_sauber_geschlossen():
    # Eigener Fehler, ZWEIMAL gemacht (Build 132 und 138): beim Erweitern
    # eines Kommentarblocks blieb ein zweites "*/" stehen. CSS-Kommentare
    # schachteln NICHT - nach dem ersten "*/" lief die weitere Prosa als CSS,
    # und der Parser verwarf die folgende Regel STILLSCHWEIGEND. Beide Male
    # fiel es nur auf, weil eine Live-Messung die Regel vermisste; im
    # Quelltext sieht so etwas voellig harmlos aus.
    # Deshalb dieser Waechter: jeder Kommentar muss genau EIN Ende haben.
    import re
    quelle = _oberflaeche_html()
    css = re.search(r"<style>(.*?)</style>", quelle, re.S).group(1)
    fehler = []
    for m in re.finditer(r"/\*(.*?)\*/", css, re.S):
        if "*/" in m.group(1):
            fehler.append(m.group(1)[:70])
    assert not fehler, ("CSS-Kommentar mit mehreren Enden — die Regel danach "
                        "wird verworfen: " + str(fehler))
    # Und die Zahl der Oeffner muss zur Zahl der Schliesser passen.
    assert css.count("/*") == css.count("*/"), \
        f"Unpaarige CSS-Kommentare: {css.count('/*')} Oeffner, {css.count('*/')} Schliesser"


def test_zuletzt_geoeffnetes_fenster_liegt_oben():
    # Vorgabe: "Wenn ich auf Namensbaukasten gehe, dann ist das geoeffnete Fenster
    # hinter dem Optionen-Fenster. Sollten nicht neu geoeffnete Fenster ueber
    # dem restlichen sein?" - Ja. Wurzel: die Ebenen waren STATISCH und
    # willkuerlich verteilt (.abo-flyout 900, .modal 5000, .panelmenu 6000,
    # .itemmenu 9000). Der Namens-Baukasten ist ein .abo-flyout und lag damit
    # zwangslaeufig unter dem Optionen-Menue - unabhaengig davon, was zuerst
    # geoeffnet wurde.
    # Regel: beim Oeffnen zaehlt eine gemeinsame Funktion die Ebene hoch.
    quelle = _oberflaeche_html()
    assert "function nachVorn" in quelle, "Keine Funktion, die ein Fenster nach vorn holt"
    i = quelle.index("function nachVorn")
    block = quelle[i:i + 400]
    assert "zIndex" in block, "nachVorn setzt keine Ebene"
    # Und sie muss beim Oeffnen der Fenster auch gerufen werden.
    # popoverBei deckt alle Menues ab; die Flyout-Fenster holen sich beim
    # Anhaengen selbst nach vorn (5 Stellen). Beides pruefen.
    j = quelle.index("function popoverBei")
    assert "nachVorn" in quelle[j:j + 700], "popoverBei holt das Menue nicht nach vorn"
    assert quelle.count("appendChild(fly); nachVorn(fly)") >= 4, (
        "Nicht alle Flyout-Fenster holen sich nach vorn")


def test_schwebende_flaechen_werden_nicht_unendlich_gross():
    # Vorgabe: "sie sollten auch eine Standardgroesse haben, nicht unendlich gross
    # werden wenn ich Vollbild auf einem Ultrawide stelle."
    # imBlick koppelt die Hoechstmasse an die Position (Anti-Scroll-Regel) -
    # auf einem 3440-px-Schirm ergibt das ein 3000 px breites Menue. Es
    # braucht zusaetzlich eine absolute Obergrenze.
    import re
    quelle = _oberflaeche_html()
    i = quelle.index("function imBlick")
    block = quelle[i:i + 2200]
    assert "MAX_FLY" in block, "Keine Obergrenze fuer schwebende Flaechen"
    assert "Math.min(" in block, "Die Obergrenze wird nicht mit dem Platz verrechnet"
    m = re.search(r"MAX_FLY\s*=\s*\{\s*b\s*:\s*(\d+)\s*,\s*h\s*:\s*(\d+)", quelle)
    assert m, "MAX_FLY ist nicht als Breite/Hoehe definiert"
    assert 600 <= int(m.group(1)) <= 1400, "Unplausible Hoechstbreite"


def test_plinfo_meldungen_verfallen():
    # Vorgabe: "Man sieht 'Eric Clapton - Tears in' eingereiht (3 Titel) dauerhaft,
    # bei F5 ist es verschwunden, war da etwas stuck?" - Nein: die Meldung
    # wurde gesetzt und NIE zurueckgenommen. Ereignis-Meldungen brauchen ein
    # Verfallsdatum; Fortschritts-Meldungen ("laeuft noch") duerfen bleiben.
    quelle = _oberflaeche_html()
    assert "function plInfo" in quelle, "Keine zentrale Stelle fuer die Info-Zeile"
    i = quelle.index("function plInfo")
    block = quelle[i:i + 700]
    assert "setTimeout" in block, "Ereignis-Meldungen verfallen nicht"
    assert "bleibt" in block, "Fortschritts-Meldungen koennen nicht bestehen bleiben"


def test_umbenennen_zieht_den_titel_nach():
    # Vorgabe: "dateinamen sind jetzt umbenannt, doch in der bibliothek nicht.
    # Warum?" - Weil das Umbenennen nur `pfad` und `name` aktualisierte. Die
    # Bibliothek zeigt aber `titel`, und der blieb der rohe YouTube-Titel.
    # Der Dateiname ist die Wahrheit, die der Besitzer sieht - die Anzeige muss ihm
    # folgen. Der Original-Titel geht dabei NICHT verloren (titel_orig),
    # denn er ist die Grundlage fuer Suche und Tagging.
    import inspect
    quelle = inspect.getsource(app.migration_anwenden)
    assert 'e["titel"]' in quelle, "Der Titel wird beim Umbenennen nicht nachgezogen"
    assert "titel_orig" in quelle, "Der urspruengliche Titel wird nicht gesichert"


def test_musikvideos_gelten_als_musik():
    # Vorgabe: "Es sind zwar Videos, aber es sind Videos von Liedern. Ich finde da
    # sollte es so gelten." Vorher pruefte _ist_musik nur auf Audio-Dateien,
    # also lief das Auto-Tagging fuer Musikvideos (MP4) nie.
    ist = app._ist_musik
    # Audio bleibt Musik.
    assert ist({"name": "lied.mp3"})
    assert ist({"kategorie": "MP3", "name": "x.m4a"})
    # Musikvideos: VEVO/-Topic-Kanaele und das "Kuenstler - Titel"-Muster.
    assert ist({"name": "Gary Moore - Still Got The Blues (Live).mp4",
                "kategorie": "Video"})
    assert ist({"name": "irgendwas.mp4", "uploader": "ElthonJohnVEVO"})
    assert ist({"name": "irgendwas.mp4", "uploader": "Nirvana - Topic"})
    # Ein normales Video ohne diese Merkmale bleibt aussen vor - sonst
    # befragt die App MusicBrainz zu jedem Let's Play.
    assert not ist({"name": "Why WoW Classic Will Be PERFECT.mp4",
                    "kategorie": "Video", "uploader": "Asmongold TV"})
    assert not ist({"name": "urlaub2019.mp4", "kategorie": "Video"})


def test_mehrere_titel_in_den_player_ziehen():
    # Vorgabe: "wenn ich vier markiert habe und die alle in den player ziehe, dann
    # ist nur eins davon in der playlist."
    # Wurzel: plMediaDrop/cmdNowDrop lasen nur EINEN Key aus dem Zug. Die
    # Mehrfachauswahl reiste nicht mit - anders als beim Wurf auf die
    # Playlist-Auswahl, wo plZiehKeys() das laengst richtig macht. Beide
    # Wege muessen dieselbe Funktion benutzen, sonst laufen sie auseinander.
    quelle = _oberflaeche_html()
    for fn in ("plMediaDrop", "cmdNowDrop"):
        i = quelle.index("function " + fn)
        block = quelle[i:i + 900]
        assert "plZiehKeys" in block, f"{fn} nimmt die Mehrfachauswahl nicht mit"
        assert "getData('ytdl/key')" not in block, \
            f"{fn} liest weiterhin nur einen einzelnen Key"


def test_titel_abgleich_holt_umbenannte_nach():
    # Vorgabe: "Was ist jetzt mit z.B. Rocky Mountain High in der Bibliothek, ich
    # seh immer noch nicht die geordneten titel."
    # Der Fix aus Build 140 greift nur beim NAECHSTEN Umbenennen. Was schon
    # umbenannt auf der Platte liegt, trug in der DB weiter den alten Titel.
    # Der Abgleich zieht das einmalig nach - nicht-destruktiv, der
    # Original-Titel wird gesichert.
    import inspect
    quelle = inspect.getsource(app)
    assert "def titel_abgleich" in quelle, "Kein Abgleich fuer bereits umbenannte Dateien"
    i = quelle.index("def titel_abgleich")
    block = quelle[i:i + 1200]
    assert "titel_orig" in block, "Der urspruengliche Titel wird nicht gesichert"
    assert "_titel_aus_name" in block, "Der Titel wird nicht aus dem Dateinamen gebildet"


def test_zieh_anfasser_zeigt_die_anzahl():
    # Vorgabe: "wenn ich die dateien ziehe und ich mehrere angewaehlt habe ... dann
    # sehe ich nur den ersten track ... da sollte dann stattdessen so etwas
    # wie: 8 ausgewaehlte tracks stehen."
    # Windows stapelt die Symbole und legt ein Zaehler-Abzeichen darauf,
    # macOS ebenso mit rotem Abzeichen - gemeinsam ist beiden: die ANZAHL
    # steht dran. Genau das fehlte; der Anfasser zeigte immer nur den Titel,
    # den man zufaellig gegriffen hatte.
    quelle = _oberflaeche_html()
    i = quelle.index("function ziehTooltip")
    block = quelle[i:i + 900]
    assert "libAuswahl" in block, "Der Anfasser kennt die Auswahl nicht"
    assert "ausgewählt" in block or "ausgewaehlt" in block, \
        "Der Anfasser nennt die Anzahl nicht"


def test_klick_ins_leere_hebt_die_auswahl_auf():
    # Vorgabe: "wenn ich linksklick woanders hinsetze, dann hebt sich meine
    # auswahl nicht auf." Im Explorer raeumt ein Klick auf freie Flaeche die
    # Auswahl ab - hier blieb sie samt Bulk-Leiste stehen.
    quelle = _oberflaeche_html()
    i = quelle.index("function libBandStart")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "libAuswahl.clear()" in block, \
        "Ein Klick auf freie Flaeche raeumt die Auswahl nicht ab"


def test_bulk_playlist_fragt_welche():
    # Vorgabe: "Wenn ich + Playlist anklicke, dann sollte die option kommen zu
    # welcher playlist ich die hinzufuegen soll."
    # Vorher verlangte es eine oben vorgewaehlte Liste und brach sonst mit
    # einer Meldung ab - man musste also erst woanders etwas einstellen.
    quelle = _oberflaeche_html()
    i = quelle.index("function bulkPlaylist")
    block = quelle[i:i + 900]
    assert "plOptionen" in block or "kmListe" in block, \
        "bulkPlaylist bietet keine Playlist-Auswahl an"
    assert "Bitte oben eine Playlist" not in block, \
        "bricht weiterhin ab, statt zu fragen"


def test_vlc_motor_spielt_und_meldet_status(monkeypatch, tmp_path):
    # Spec Punkt 5 / Etappe B Stufe 1: Geraet "VLC" - der Browser bleibt das
    # Gehirn (Warteschlange/Weiterschalten), der Ton kommt aus einer
    # ferngesteuerten libvlc-Instanz auf dem PC. Hier ein nachgebauter
    # python-vlc, damit der Test ohne installiertes VLC laeuft.
    import types
    aufrufe = []
    fake_vlc = types.ModuleType("vlc")
    fake_vlc.State = types.SimpleNamespace(Playing="P", Paused="p", Ended="E",
                                           Error="X", Stopped="S")
    fake_vlc.MediaSlaveType = types.SimpleNamespace(subtitle=0)

    class FakeSpieler:
        def __init__(self):
            self.zustand, self.zeit, self.vol = "aus", 0, 100

        def set_media(self, m):
            aufrufe.append(("media", m.pfad))

        def play(self):
            aufrufe.append(("play",))
            self.zustand = "spielt"

        def pause(self):
            aufrufe.append(("toggle",))
            self.zustand = "pause" if self.zustand == "spielt" else "spielt"

        def set_pause(self, x):
            aufrufe.append(("pause", x))
            self.zustand = "pause"

        def stop(self):
            aufrufe.append(("stop",))
            self.zustand = "aus"

        def set_time(self, ms):
            aufrufe.append(("seek", ms))
            self.zeit = ms

        def audio_set_volume(self, v):
            # Live gemessen (05.08.): libvlc verliert set_volume-Rufe, die vor
            # dem asynchronen Aufbau des Audio-Ausgangs ankommen. Der Fake
            # verschluckt darum die ersten zwei Rufe - der Motor muss die
            # Wunsch-Lautstaerke nachziehen, bis sie sitzt.
            self.vol_rufe = getattr(self, "vol_rufe", 0) + 1
            if self.vol_rufe <= 2:
                return
            self.vol = v

        def audio_get_volume(self):
            return self.vol

        def get_time(self):
            return self.zeit

        def get_length(self):
            return 245000

        def set_rate(self, r):
            aufrufe.append(("rate", r))
            self.rate = r

        def get_rate(self):
            return getattr(self, "rate", 1.0)

        def add_slave(self, art, uri, an):
            aufrufe.append(("slave", uri))

        def get_state(self):
            return {"spielt": fake_vlc.State.Playing,
                    "pause": fake_vlc.State.Paused}.get(self.zustand,
                                                        fake_vlc.State.Stopped)

    class FakeInstanz:
        def media_player_new(self):
            return FakeSpieler()

        def media_new(self, pfad):
            return types.SimpleNamespace(pfad=pfad)

    fake_vlc.Instance = lambda *a: FakeInstanz()
    monkeypatch.setitem(sys.modules, "vlc", fake_vlc)
    monkeypatch.setattr(app, "_vlc", {"instanz": None, "spieler": None,
                                      "key": "", "grund": ""})
    mp3 = tmp_path / "lied.mp3"
    mp3.write_bytes(b"x" * 10)
    monkeypatch.setattr(app, "_geladen", {"abc|mp3": {"pfad": str(mp3)}})

    st = app.vlc_kommando({"cmd": "play", "key": "abc|mp3", "vol": 80})
    assert ("media", str(mp3)) in aufrufe and ("play",) in aufrufe
    assert st["verfuegbar"] and st["key"] == "abc|mp3"
    assert st["zustand"] == "spielt" and st["dauer"] == 245.0
    assert st["vol"] == 100, "Fake muss den Lautstaerke-Race nachstellen"
    st = app.vlc_kommando({"cmd": "status"})
    assert st["vol"] == 80, \
        "Wunsch-Lautstaerke wird nicht nachgezogen (libvlc-Race, live gemessen)"

    # VLC-Restpunkte (05.08.): Tempo gilt auch am Geraet VLC - beim Play
    # (Wiedergabe-Regeln, Etappe C) und als eigener Befehl (Hotkeys/Menue).
    st = app.vlc_kommando({"cmd": "play", "key": "abc|mp3", "rate": 1.5})
    assert ("rate", 1.5) in aufrufe and st["rate"] == 1.5
    st = app.vlc_kommando({"cmd": "rate", "wert": 2})
    assert ("rate", 2.0) in aufrufe and st["rate"] == 2.0

    st = app.vlc_kommando({"cmd": "toggle"})
    assert st["zustand"] == "pause", "pause() muss togglen"
    st = app.vlc_kommando({"cmd": "seek", "wert": 12.5})
    assert ("seek", 12500) in aufrufe and st["pos"] == 12.5
    st = app.vlc_kommando({"cmd": "stop"})
    assert ("stop",) in aufrufe and st["key"] == "", \
        "stop muss den gemerkten Titel loslassen"
    st = app.vlc_kommando({"cmd": "play", "key": "gibtsnicht|mp3"})
    assert st.get("fehler"), "Fehlende Datei muss ehrlich gemeldet werden"

    # Untertitel am Geraet VLC: bei Videos wandert die .vtt als Spur mit
    # (add_slave) - MP3s haben kein VLC-Fenster, dort bewusst nicht.
    mp4 = tmp_path / "clip.mp4"
    mp4.write_bytes(b"x" * 10)
    vtt = tmp_path / "clip.en.vtt"
    vtt.write_text("WEBVTT", encoding="utf-8")
    app._geladen["vid|beste"] = {"pfad": str(mp4)}
    monkeypatch.setattr(app, "untertitel_liste", lambda key: [(str(vtt), "en")])
    app.vlc_kommando({"cmd": "play", "key": "vid|beste", "sub": True})
    assert any(a[0] == "slave" and a[1].startswith("file:") for a in aufrufe), \
        "Video + Untertitel an: .vtt muss als VLC-Spur mitgehen"
    aufrufe.clear()
    app.vlc_kommando({"cmd": "play", "key": "abc|mp3", "sub": True})
    assert not any(a[0] == "slave" for a in aufrufe), \
        "MP3 hat kein VLC-Fenster - kein Untertitel-Slave"


def test_vlc_fehlt_ehrlicher_rueckfall(monkeypatch):
    # Kein VLC installiert: klare Ansage statt stummem Nichtstun - und die
    # Oberflaeche faellt auf den Browser-Player zurueck (Spec woertlich:
    # "VLC nicht gefunden => Hinweis + Browser-Player als Rueckfall").
    monkeypatch.setitem(sys.modules, "vlc", None)     # import vlc -> ImportError
    monkeypatch.setattr(app, "_vlc", {"instanz": None, "spieler": None,
                                      "key": "", "grund": ""})
    st = app.vlc_kommando({"cmd": "pruefen"})
    assert st["verfuegbar"] is False
    assert "VLC nicht gefunden" in st["grund"]
    # Der 1-s-Status-Takt laedt libvlc NICHT nach (sonst suchte er einen
    # fehlenden VLC im Sekundentakt): status ohne Spieler bleibt still.
    st = app.vlc_kommando({"cmd": "status"})
    assert st["verfuegbar"] is False

    # Oberflaechen-Seite des Rueckfalls + Verkabelung (Quelle als Waechter):
    quelle = _oberflaeche_html()
    assert 'id="pl-geraet"' in quelle and "geraetWechsel" in quelle, \
        "Geraete-Knopf (Browser/VLC) fehlt im Player"
    i = quelle.index("async function geraetWechsel")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "toast(" in block and "verfuegbar" in block, \
        "Geraete-Wechsel prueft VLC nicht ehrlich (Hinweis + Rueckfall)"
    i = quelle.index("function renderPlayerVlc")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "vlcBefehl('play'" in block and "/api/cover" in block, \
        "VLC-Ansicht spielt nicht ueber /api/vlc bzw. zeigt kein Cover"
    i = quelle.index("async function vlcTick")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "playerAdvance()" in block and "vlcEndeFuer" in block, \
        "Titelende am VLC-Motor schaltet die Warteschlange nicht (genau einmal) weiter"
    i = quelle.index("function plTogglePlay")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "vlcBefehl('toggle')" in block, \
        "Leertaste/Transport togglen am Geraet VLC nicht"

    # Server-Route vorhanden (Quelle als Waechter):
    import inspect
    q = inspect.getsource(app)
    assert '"/api/vlc"' in q and "vlc_kommando(daten)" in q, \
        "POST /api/vlc fehlt im Server"


def test_wiedergabe_drei_ebenen(monkeypatch):
    # Etappe C (Spec Punkt 5, bestaetigt 23.07.): Grundeinstellungen in drei
    # Ebenen - global -> je Playlist -> je Titel; leere Ebene erbt von oben;
    # merge=1 (Auto-Merken am laufenden Titel) laesst fremde Felder stehen.
    monkeypatch.setattr(app, "_geladen", {"k1": {"titel": "A"}, "k2": {"titel": "B"}})
    monkeypatch.setattr(app, "_playlists", [{"id": "p1", "name": "P", "items": []}])
    monkeypatch.setattr(app, "CFG", dict(app.CFG))    # Kopie - config.json bleibt zu
    monkeypatch.setattr(app, "_json_speichern", lambda pfad, d: None)

    app.wiedergabe_setzen({"global": 1, "sub": "zeilen", "speed": 1.5, "ton": "de"})
    assert app.CFG["wiedergabe"] == {"sub": "zeilen", "speed": 1.5, "ton": "de"}
    app.wiedergabe_setzen({"plid": "p1", "speed": 2})
    assert app._playlists[0]["wiedergabe"] == {"speed": 2.0}
    app.wiedergabe_setzen({"keys": ["k1"], "sub": "karaoke"})
    assert app._geladen["k1"]["wiedergabe"] == {"sub": "karaoke"}
    app.wiedergabe_setzen({"keys": ["k1"], "merge": 1, "speed": 1.25})
    assert app._geladen["k1"]["wiedergabe"] == {"sub": "karaoke", "speed": 1.25}, \
        "merge darf das gemerkte sub nicht wegwischen"
    app.wiedergabe_setzen({"keys": ["k1"], "sub": "", "speed": 0})
    assert "wiedergabe" not in app._geladen["k1"], "leeres Replace raeumt die Ebene"
    app.wiedergabe_setzen({"keys": ["k2"], "sub": "quatsch", "speed": 99})
    assert "wiedergabe" not in app._geladen["k2"], "Unsinn darf nicht gespeichert werden"
    app.wiedergabe_setzen({"global": 1, "sub": "", "speed": 0, "ton": ""})
    assert "wiedergabe" not in app.CFG


def test_wiedergabe_ui_verkabelt():
    # Die drei Ebenen muessen im Player auch ANKOMMEN: Aufloesung beim
    # Titelstart, Auto-Merken bei Sub-/Tempo-Wechsel, drei Einstiege
    # (Rechtsklick auch fuer die Mehrfach-Auswahl, Playlist-Werkzeuge,
    # Optionen) und der Server liefert die Ebenen mit.
    quelle = _oberflaeche_html()
    i = quelle.index("function wiedergabeFuer")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "t.sub||p.sub||g.sub" in block, "Aufloesung Titel->Playlist->global fehlt"
    assert "wiedergabeAnwenden(x,el)" in quelle, "renderPlayerMedia wendet die Regeln nicht an"
    # Der Besitzer 05.08. (Verhaltensaenderung): der Sub-Wechsel gilt GLOBAL ("einmal an
    # = fuer alle an") statt als Absolut-Regel je Titel - Details im
    # Blink-Wurzeln-Test.
    i = quelle.index("function subModusSetzen")
    assert "global:1" in quelle[i:_funktionsende(quelle, i)], \
        "Sub-Wechsel wird nicht global gemerkt"
    assert "function speedWaehlen" in quelle and "()=>speedWaehlen(s)" in quelle, \
        "Tempo-Wahl laeuft nicht ueber das Auto-Merken"
    assert "wiedergabeDialog({keys:wgKeys}" in quelle, "Rechtsklick-Einstieg fehlt"
    assert "wiedergabeDialog({plid:p.id}" in quelle, "Playlist-Einstieg fehlt"
    assert "wgGlobalDialog()" in quelle, "Optionen-Einstieg (global) fehlt"
    import inspect
    q = inspect.getsource(app)
    assert '"/api/wiedergabe"' in q, "POST /api/wiedergabe fehlt im Server"
    assert '"wiedergabe": e.get("wiedergabe")' in q, \
        "bibliothek_liste liefert die Titel-Ebene nicht mit"


def test_hotkey_editor():
    # Marschbefehl 05.08.: Hotkey-Editor. Die Player-Tasten sind eine
    # TABELLE (HK_DEF/localStorage) statt hart verdrahteter switch-Faelle -
    # sonst koennte man sie nicht umbelegen, und die Legende wuerde luegen.
    quelle = _oberflaeche_html()
    assert "const HK_DEF=" in quelle and "const HK_NAMEN=" in quelle
    i = quelle.index("const HK_TUN=")
    block = quelle[i:quelle.index("switch(e.code)", i)]   # Dispatcher-Tabelle
    for aktion in ("playpause:", "naechster:", "stumm:", "vollbild:", "langsamer:"):
        assert aktion in block, f"Aktion {aktion} fehlt im Dispatcher"
    assert "hkAktionFuer(hkCode(e))" in quelle, "Dispatcher fragt die Tabelle nicht"
    i = quelle.index("function hkFangen")
    fang = quelle[i:_funktionsende(quelle, i)]
    assert "Schon belegt" in fang, "Kollisions-Wache fehlt (zwei Aktionen, eine Taste)"
    assert "Escape" in fang, "Esc bricht das Fangen nicht ab"
    assert "hotkeyEditor()" in quelle and "hkAlleZurueck" in quelle, \
        "Einstieg in den Optionen bzw. Alle-zuruecksetzen fehlt"
    i = quelle.index("function tastenLegende")
    assert "hkLabel(" in quelle[i:_funktionsende(quelle, i)], \
        "Die Legende liest nicht die echte Belegung"
    assert "case 'KeyJ'" not in quelle and "case 'Space'" not in quelle, \
        "Alte harte Tasten-Faelle leben noch - zwei Wahrheiten"


def test_srt_untertitel_gekoppelt_und_gewandelt(monkeypatch, tmp_path):
    # Fund 05.08.: ein Grim-Dawn-.srt verwaiste beim Verschieben des
    # Videos - die Stamm-Kopplung kannte nur .vtt (yt-dlp liefert je nach
    # Quelle SubRip). Alle Wege muessen .srt mitnehmen, und das Einsortieren
    # wandelt nach WebVTT, weil der Player nur VTT liest.
    import inspect
    q = inspect.getsource(app)
    for fn in ("_vtt_geschwister", "_sidecars_mit"):
        i = q.index(f"def {fn}")
        assert ".srt" in q[i:q.index("\ndef ", i + 1)], f"{fn} kennt .srt nicht"
    assert app._vtt_sprache("x [abc].en.srt") == "en", \
        "Sprache muss auch aus .srt-Namen lesbar sein"

    (tmp_path / "Untertitel").mkdir()
    v = tmp_path / "Video"
    v.mkdir()
    srt = v / "Clip [abcdef12345].en.srt"
    srt.write_text("1\n00:00:01,000 --> 00:00:02,500\nHallo\n", encoding="utf-8")
    monkeypatch.setattr(app, "ziel_ordner", lambda: str(tmp_path))
    korb = []
    monkeypatch.setattr(app, "_in_papierkorb", lambda p: korb.append(p))
    monkeypatch.setattr(app, "_sag", lambda *a, **kw: None)
    n = app.untertitel_einsortieren()
    ziel = tmp_path / "Untertitel" / "abcdef12345.en.vtt"
    assert n == 1 and ziel.is_file(), "SubRip wurde nicht einsortiert"
    t = ziel.read_text(encoding="utf-8")
    assert t.startswith("WEBVTT") and "00:00:01.000 --> 00:00:02.500" in t, \
        "SubRip-Zeiten (Komma) wurden nicht nach WebVTT (Punkt) gewandelt"
    assert korb == [str(srt)], "Original-.srt muss rueckholbar in den Papierkorb"


def test_plq_klick_ins_leere_raeumt_auswahl():
    # Kleinkram 05.08.: wie in der Bibliothek (Build 142) raeumt ein Klick
    # auf freie Flaeche der Player-Playlist die Auswahl ab (Explorer-Muster);
    # mit Strg bleibt sie stehen.
    quelle = _oberflaeche_html()
    i = quelle.index("function plqBandStart")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "plqAuswahl.clear()" in block and "plqSel=null" in block, \
        "Klick ins Leere raeumt die Playlist-Auswahl nicht ab"
    assert "!basis.size" in block, "Strg-Klick muss die Auswahl erhalten"


def test_cover_nachzug_ohne_neue_mb_suche(monkeypatch):
    # Live gemessen (05.08.): der Massen-Lauf bettete 0/35 Cover ein - CAA
    # (archive.org dahinter) drosselt SERIEN-Abrufe; Einzelabrufe kurz danach
    # liefern dieselben Bilder. Der Lauf merkt sich darum mb_release/mb_rg
    # und zieht fehlende Cover beim naechsten Lauf OHNE neue MB-Suche nach -
    # die Tags bleiben dabei unangetastet.
    aufrufe, eingebettet = [], []
    monkeypatch.setattr(app, "_geladen", {
        "a|mp3": {"titel": "A", "album": "X", "mb_release": "rel-1",
                  "kuenstler": "K", "pfad": ""},
        "b|mp3": {"titel": "B", "pfad": ""},
        # Video mit Album+Id: _cover_in_datei bettet nur in MP3s ein - der
        # Zweig darf fuer Videos gar nicht erst beim CAA anfragen.
        "c|beste": {"titel": "C", "album": "Y", "mb_release": "rel-video",
                    "pfad": ""}})
    monkeypatch.setattr(app, "_pfad_zu_key",
                        lambda k: {"a|mp3": "a.mp3", "b|mp3": "b.mp3",
                                   "c|beste": "c.mp4"}.get(k, ""))
    monkeypatch.setattr(musik_einstufung, "_ist_musik", lambda e: True)
    monkeypatch.setattr(app, "_autotag", {"laeuft": False, "gesamt": 0,
                                          "erledigt": 0, "getaggt": 0})
    monkeypatch.setattr(app, "_cover_holen",
                        lambda rid, rg="": aufrufe.append(("cover", rid)) or b"B" * 3000)
    monkeypatch.setattr(app, "_cover_in_datei",
                        lambda k, e, b: (eingebettet.append(k),
                                         e.__setitem__("cover_album", True)))
    monkeypatch.setattr(app, "_mb_suche",
                        lambda ku, ti, timeout=10, live_hinweis=None:
                        aufrufe.append(("mb", ti)) or None)
    monkeypatch.setattr(app, "_itunes_suche",
                        lambda ku, ti, timeout=10: aufrufe.append(("it", ti)) or None)
    monkeypatch.setattr(musik_einstufung, "_titel_blank", lambda t: t)
    monkeypatch.setattr(musik_einstufung, "_titel_kern", lambda t: t)
    monkeypatch.setattr(musik_einstufung, "_tag_kandidat", lambda e: ("K", e.get("titel", "")))
    monkeypatch.setattr(app, "_json_speichern", lambda p, d: None)
    monkeypatch.setattr(app.time, "sleep", lambda s: None)
    app.autotag_lauf()
    assert eingebettet == ["a|mp3", "c|beste"], "Cover-Nachzug hat nicht eingebettet"
    # Der Besitzer 05.08.: "Videos koennen Lieder sein" - die Dateiart ist KEIN
    # Ausschluss; das Video-Cover landet als Sidecar (test_video_cover_sidecar).
    assert ("cover", "rel-video") in aufrufe, \
        "Videos muessen ihr Album-Cover bekommen (Sidecar)"
    assert ("cover", "rel-1") in aufrufe
    assert ("mb", "A") not in aufrufe, "Nachzug darf KEINE neue MB-Suche machen"
    assert ("mb", "B") in aufrufe, "Musik ohne Album braucht weiter die volle Suche"
    assert app._geladen["a|mp3"]["album"] == "X", "Tags muessen unangetastet bleiben"
    assert app._autotag["getaggt"] == 2, \
        "getaggt zaehlt nur EINGEBETTETE Cover (nicht bloss geholte Bilder)"


def test_video_cover_sidecar(monkeypatch, tmp_path):
    # Der Besitzer 05.08.: "Videos koennen Lieder sein, MP3 muessen keine Lieder sein,
    # das darf kein Ausschlusskriterium sein." In die Videodatei remuxen
    # waere GB-teuer - das Cover liegt als Sidecar Cover/<video-id>.jpg
    # (magnetisch ueber die Id wie die Untertitel), /api/cover liefert es.
    mp4 = tmp_path / "clip.mp4"
    mp4.write_bytes(b"v" * 10)
    monkeypatch.setattr(app, "ziel_ordner", lambda: str(tmp_path))
    monkeypatch.setattr(app, "_geladen", {"vid123abc45|beste": {"pfad": str(mp4)}})
    monkeypatch.setattr(app, "_json_speichern", lambda p, d: None)
    e = app._geladen["vid123abc45|beste"]
    app._cover_in_datei("vid123abc45|beste", e, b"B" * 3000)
    sc = tmp_path / "Cover" / "vid123abc45.jpg"
    assert sc.is_file() and sc.read_bytes() == b"B" * 3000, "Sidecar fehlt"
    assert e.get("cover_album") is True
    assert app.cover_aus_datei("vid123abc45|beste") == b"B" * 3000, \
        "/api/cover muss das Video-Cover aus dem Sidecar liefern"
    # Und der Voll-Lauf speichert die Ids, von denen der Nachzug lebt:
    import inspect
    q = inspect.getsource(app.autotag_lauf)
    assert '"mb_release"' in q and '"mb_rg"' in q, \
        "Der Lauf speichert die MB-Ids nicht - der Nachzug haette nie Futter"


def test_eigenschaften_zeigt_musik_metadaten():
    # Der Besitzer 05.08.: "unter Eigenschaften die Metadaten sehen (wie in iTunes)".
    quelle = _oberflaeche_html()
    i = quelle.index("function eigenschaften(key)")
    block = quelle[i:_funktionsende(quelle, i)]
    for feld in ("Künstler", "Album", "Genre", "Musik-Erkennung", "Wiedergabe-Regel"):
        assert feld in block, f"Eigenschaften zeigen '{feld}' nicht"
    assert "/api/cover" in block, "Eigenschaften zeigen nicht das ECHTE Cover zuerst"


def test_untertitel_stil_und_kern_knoepfe():
    # Der Besitzer 05.08. (Amazon/Netflix-Bilder): (a) Untertitel-Groesse + Stil-Presets
    # einstellbar; (b) Kern-Knoepfe (Untertitel, Lautstaerke) ueberleben JEDE
    # Player-Groesse; (c) im Vollbild sind die Knoepfe Sofa-/TV-gross.
    quelle = _oberflaeche_html()
    assert "--sub-skala" in quelle and "--sub-farbe" in quelle, \
        "Untertitel-Look-Variablen fehlen im CSS"
    assert 'onclick="subMenu(event)"' in quelle, \
        "Untertitel-Einstellungen fehlen (Player-Knopf/Optionen)"
    i = quelle.index("function subLookAuf")
    assert "--sub-skala" in quelle[i:_funktionsende(quelle, i)]
    i = quelle.index("function plBarHTML")
    leiste = quelle[i:_funktionsende(quelle, i)]
    import re as _re
    sub_knopf = _re.search(r'<button class="([^"]*)" id="plb-sub"', leiste)
    assert sub_knopf and "bo3" not in sub_knopf.group(1), \
        "Untertitel-Knopf haengt noch in der Ausblende-Kaskade (bo3)"
    vol = _re.search(r'<span class="(pl-bvolwrap[^"]*)">🔊<input type="range" class="pl-bvol"[^>]*oninput="plbVol', leiste)
    assert vol and "bo2" not in vol.group(1), \
        "Lautstaerke haengt noch in der Ausblende-Kaskade (bo2)"
    assert ":fullscreen .pl-barrow .mp-btn{width:46px" in quelle, \
        "Vollbild-Knoepfe sind nicht Sofa-gross"


def test_addon_manifest_besteht_die_amo_pruefung():
    """25.11.2026: Mozilla lehnte 1.2.1 ab — „/description must NOT have more than
    250 characters" (1.2.0 hatte 332 Zeichen, die Grenze kam später). Dazu die
    Mindestfassung, ab der Firefox die Datenschutz-Angabe kennt."""
    import json
    basis = os.path.join(os.path.dirname(app.__file__), "browser-addon")
    with open(os.path.join(basis, "manifest.base.json"), encoding="utf-8") as f:
        mf = json.load(f)
    assert len(mf["description"]) <= 250, len(mf["description"])
    assert len(mf["name"]) <= 50, mf["name"]
    with open(os.path.join(basis, "build.py"), encoding="utf-8") as f:
        bau = f.read()
    assert '"strict_min_version": "140.0"' in bau
    assert '"data_collection_permissions": {"required": ["none"]}' in bau


def test_addon_merkliste_v120():
    # v1.2.0 (der Besitzer): Offline-Warteschlange des Addons - Quelltext-Waechter fuer
    # die Kernzusagen (das Addon laeuft im Browser, nicht unter pytest).
    import io
    basis = os.path.join(os.path.dirname(app.__file__), "browser-addon")
    bg = io.open(os.path.join(basis, "shared", "background.js"), encoding="utf-8").read()
    ct = io.open(os.path.join(basis, "shared", "content.js"), encoding="utf-8").read()
    css = io.open(os.path.join(basis, "shared", "content.css"), encoding="utf-8").read()
    mf = io.open(os.path.join(basis, "manifest.base.json"), encoding="utf-8").read()
    # Persistenz (ueberlebt Firefox-Neustart) + Minuten-Wecker (Event-Page!)
    assert "ytdl_merk" in bg and '"alarms"' in mf
    assert "periodInMinutes" in bg, "Ohne Wecker schlaeft die Event-Page auf dem Rueckstau ein"
    # HTTP-Fehler bei LAUFENDER App darf NICHT vormerken - nur echte Netz-Fehler
    assert "err.http = true" in bg and "(!e.http)" in bg
    assert "/api/addon_nachschub" in bg, "Die App erfaehrt sonst nie von den x Downloads"
    assert "gemerktVideo" in bg and "gemerktListe" in bg and '"unmerken"' in bg
    # Knopf lebt jetzt auch ohne App; gelbes ... mit Klick-Ruecknahme
    assert "if (!appAn) { verstecken(); return; }" not in ct, \
        "Der Knopf versteckt sich noch, wenn die App aus ist - dann kann nichts vorgemerkt werden"
    assert 'classList.contains("merk")' in ct and '"unmerken"' in ct
    assert ".ytdl-hoverbtn.merk" in css, "Gelber Vorgemerkt-Zustand fehlt im CSS"
    # Die Merkliste kam mit 1.2.0; jede spätere Fassung trägt sie weiter.
    fassung = re.search(r'"version": "(\d+)\.(\d+)\.(\d+)"', mf)
    assert fassung and tuple(map(int, fassung.groups())) >= (1, 2, 0), fassung
    # App-Seite: Route + Einmal-Toast (id-Zaehler, Erst-Lauf nur merken)
    import inspect
    q = inspect.getsource(app)
    assert '"/api/addon_nachschub"' in q and "def addon_nachschub" in q
    ui = _oberflaeche_html()
    i = ui.index("function nachschubMelden")
    block = ui[i:_funktionsende(ui, i)]
    assert "_nachschubId===null" in block, "Erst-Lauf wuerde eine alte Meldung nachplappern"


def test_addon_nachschub_zaehlt(monkeypatch):
    monkeypatch.setattr(app, "_addon_nachschub", {"n": 0, "ts": 0, "id": 0})
    app.addon_nachschub({"n": 3})
    assert app._addon_nachschub["n"] == 3 and app._addon_nachschub["id"] == 1
    app.addon_nachschub({"n": 0})
    assert app._addon_nachschub["id"] == 1, "n=0 darf keinen Toast ausloesen"


def test_vlc_selbstheilung_baut_neu(monkeypatch, tmp_path):
    # Der Besitzer 05.08.: "Kann er das selbststaendig resetten?" - wirft libvlc, wird
    # die Instanz EINMAL frisch gebaut und der Befehl wiederholt; erst der
    # zweite Fehlschlag wird gemeldet.
    import types
    fake_vlc = types.ModuleType("vlc")
    fake_vlc.State = types.SimpleNamespace(Playing="P", Paused="p", Ended="E",
                                           Error="X", Stopped="S")
    gebaut = []

    class Kaputt:
        def set_media(self, m): pass
        def play(self): raise RuntimeError("libvlc tot")
        def release(self): pass
        def stop(self): pass

    class Heil:
        def __init__(self): self.lief = False
        def set_media(self, m): pass
        def play(self): self.lief = True
        def get_state(self): return fake_vlc.State.Playing
        def get_time(self): return 0
        def get_length(self): return 1000
        def audio_get_volume(self): return 100
        def get_rate(self): return 1.0
        def release(self): pass

    class Inst:
        def __init__(self):
            gebaut.append(self)
            self.sp = Kaputt() if len(gebaut) == 1 else Heil()
        def media_player_new(self): return self.sp
        def media_new(self, pfad): return types.SimpleNamespace(pfad=pfad)
        def release(self): pass

    fake_vlc.Instance = lambda *a: Inst()
    monkeypatch.setitem(sys.modules, "vlc", fake_vlc)
    monkeypatch.setattr(app, "_vlc", {"instanz": None, "spieler": None,
                                      "key": "", "grund": "", "vol_wunsch": None})
    mp3 = tmp_path / "x.mp3"
    mp3.write_bytes(b"x")
    monkeypatch.setattr(app, "_geladen", {"k|mp3": {"pfad": str(mp3)}})
    st = app.vlc_kommando({"cmd": "play", "key": "k|mp3"})
    assert len(gebaut) == 2, "Selbstheilung hat keine frische Instanz gebaut"
    assert not st.get("fehler") and st["zustand"] == "spielt", \
        "Nach der Heilung muss der wiederholte Befehl gelingen"


def test_live_titel_regel(monkeypatch):
    # Nirvana-Fall (05.08.): sagt der QUELL-Titel "live/unplugged", gewinnt
    # das offizielle LIVE-Album vor dem Studio-Album (die Aufnahme IST die
    # Live-Fassung); ohne Live-Marker bleiben Live-Alben verboten (Bootleg-
    # Schutz). Der Klammer-Zusatz traegt die Info auch in den Blank-Versuch.
    such = {"recordings": [
        {"id": "rec-studio", "score": 100, "title": "Song",
         "artist-credit": [{"name": "K"}], "first-release-date": "1991",
         "releases": [{"id": "rel-studio", "title": "Studio", "status": "Official",
                       "date": "1991",
                       "release-group": {"id": "rg-s", "primary-type": "Album",
                                         "first-release-date": "1991"}}]},
        {"id": "rec-live", "score": 100, "title": "Song",
         "artist-credit": [{"name": "K"}], "first-release-date": "1994",
         "releases": [{"id": "rel-live", "title": "Livealbum", "status": "Official",
                       "date": "1994",
                       "release-group": {"id": "rg-l", "primary-type": "Album",
                                         "secondary-types": ["Live"],
                                         "first-release-date": "1994"}}]}]}
    lookup = {"title": "Song", "artist-credit": [{"name": "K"}],
              "genres": [{"name": "rock", "count": 5}]}
    monkeypatch.setattr(app, "_mb_get",
                        lambda url, timeout=10: lookup if "/ws/2/recording/" in url else such)
    monkeypatch.setattr(app.time, "sleep", lambda s: None)

    fund = app._mb_suche("K", "Song (Live)")
    assert fund["album"] == "Livealbum" and fund["release_id"] == "rel-live", \
        "Live-Titel muss das Live-Album gewinnen lassen"
    fund = app._mb_suche("K", "Song")
    assert fund["album"] == "Studio", "Ohne Live-Marker bleibt das Live-Album verboten"
    fund = app._mb_suche("K", "Song", live_hinweis=True)
    assert fund["album"] == "Livealbum", "Der Blank-Versuch muss den Live-Hinweis tragen"
    assert app._ist_live_titel("X (Live On MTV Unplugged)") is True
    assert app._ist_live_titel("Unplugged Session") is True
    assert app._ist_live_titel("Staying Alive") is False, "Wortgrenze: 'Alive' ist nicht live"


def test_untertitel_versatz(monkeypatch):
    # Der Besitzer 05.08. (House of the Rising Sun): "der karaoke text ist nicht exakt"
    # -> Versatz in 0,5-s-Schritten (Tasten , und .), je Titel ABSOLUT gemerkt
    # ueber die Wiedergabe-Regeln; subTick rechnet ihn auf die Zeit.
    w = app._wiedergabe_saeubern({"sub_offset": 1.5})
    assert w == {"sub_offset": 1.5}
    assert app._wiedergabe_saeubern({"sub_offset": 0}) == {}, "0 = Versatz aus"
    assert app._wiedergabe_saeubern({"sub_offset": 99}) == {}, "Klemme fehlt"
    quelle = _oberflaeche_html()
    i = quelle.index("function subOffsetSchieben")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "wiedergabeMerken({sub_offset:" in block, "Versatz wird nicht je Titel gemerkt"
    i = quelle.index("function subTick")
    assert "subOffset" in quelle[i:quelle.index("let i=subIdx", i)], \
        "subTick rechnet den Versatz nicht ein"
    assert "subfrueher:['Comma']" in quelle and "subspaeter:['Period']" in quelle, \
        "Hotkeys , und . fehlen"
    i = quelle.index("function wiedergabeAnwenden")
    assert "subOffset=w.sub_offset" in quelle[i:_funktionsende(quelle, i)], \
        "Gemerkter Versatz wird beim Titelstart nicht angewendet"


def test_itunes_rueckfall(monkeypatch):
    # Der Besitzer 05.08. ("links und rechts"): iTunes Search als ZWEITE Quelle - offen,
    # ohne Schluessel; nur als Rueckfall und nur bei Titel+Kuenstler-Treffer
    # (exakt oder aussagekraeftiges Praefix). Der Lauf ergaenzt NUR leere
    # Felder und nutzt das Artwork, wenn das Cover Art Archive nichts hat.
    import json
    import urllib.request
    antwort = {"results": [
        {"trackName": "Running Up That Hill (A Deal with God)",
         "artistName": "Kate Bush", "collectionName": "Hounds of Love",
         "releaseDate": "1985-09-16", "primaryGenreName": "Rock",
         "artworkUrl100": "https://x/100x100bb.jpg"},
        {"trackName": "Ganz anderes Lied", "artistName": "Kate Bush",
         "collectionName": "Falsch", "releaseDate": "2000-01-01"}]}

    class FakeResp:
        def read(self): return json.dumps(antwort).encode("utf-8")
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=10: FakeResp())

    f = app._itunes_suche("Kate Bush", "Running Up That Hill")
    assert f and f["album"] == "Hounds of Love" and f["jahr"] == "1985"
    assert f["genre"] == "Rock" and "600x600" in f["cover_url"], \
        "Artwork muss auf 600x600 vergroessert werden"
    assert app._itunes_suche("Kate Bush", "Voellig anderes Stueck") is None, \
        "Ohne Titel-Treffer darf nichts uebernommen werden (nur Belegtes)"
    # Verkabelung im Lauf (Quelle als Waechter):
    import inspect
    q = inspect.getsource(app.autotag_lauf)
    assert "_itunes_suche" in q and "_bild_laden" in q, \
        "iTunes-Rueckfall haengt nicht im Auto-Tagging"
    assert 'e.get("cover_url")' in q, "Artwork-URL wird nicht fuer den Nachzug gespeichert"


def test_titel_kern_und_kandidaten_heilung():
    # Drei Relauf-Fallen vom 05.08. (live gemessen): (1) der Live-Hinweis muss
    # vom ORIGINAL-Dateititel kommen (der Kandidat ist nach dem ersten Taggen
    # schon abgestreift); (2) Anhaengsel wie '- Official Music Video' sind
    # keine Klammern und liessen die Suche leerlaufen; (3) 'Titel - Kuenstler'
    # vertauscht - der strenge iTunes-Abgleich macht den Tausch-Versuch sicher.
    assert app._titel_kern("Running Up That Hill - Official Music Video") == "Running Up That Hill"
    assert app._titel_kern("Africa (Official HD Video)") == "Africa"
    assert app._titel_kern("Golden Brown") == "Golden Brown", "echte Titel bleiben ganz"
    assert app._titel_kern("House Of The Rising Sun (Music Video) [4K HD]") == "House Of The Rising Sun"
    import inspect
    q = inspect.getsource(app.autotag_lauf)
    assert '_ist_live_titel(e.get("titel")' in q, \
        "Live-Hinweis muss vom ORIGINAL-Titel kommen (Relauf-Falle)"
    assert q.count("_itunes_suche") >= 2, "Der vertauschte Zweitversuch fehlt"


def test_vlc_ansicht_identisch_zum_player():
    # Der Besitzer 05.08. (zwei Bilder): "Ich will dass die identisch aussehen und kein
    # Info Text." Die VLC-Ansicht nutzt EXAKT die normale Player-Leiste; die
    # Leisten-Funktionen lesen am Geraet VLC den 1-s-Status statt des
    # <audio>-Elements.
    quelle = _oberflaeche_html()
    i = quelle.index("function renderPlayerVlc")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "plBarHTML(false)" in block, "VLC-Ansicht nutzt nicht die normale Leiste"
    assert "pl-vizwrap" in block, "VLC-Cover nutzt nicht den normalen Wrap"
    assert "spielt über VLC" not in block, "Der Info-Text sollte weg sein (Tooltip reicht)"
    assert "pl-vlcbar" not in quelle, "Die alte Sonder-Leiste lebt noch"
    # F11 (25.09.2026): Stelle und Spulen stehen fuer beide Leisten in
    # spulStand/spulenAuf; das Verhalten am Geraet VLC pruefen die deno-Tests
    # in test_oberflaeche_nebenfehler.py.
    for fn in ("spulStand", "posMerkerMalen", "plbSpringen", "spulenAuf"):
        i = quelle.index("function " + fn)
        assert "vlc" in quelle[i:_funktionsende(quelle, i)].lower(), \
            f"{fn} kennt das Geraet VLC nicht - die Leiste waere dort tot"
    for fn, helfer in (("plbTick", "spulStand()"), ("plbSeekEnd", "spulenAuf(")):
        i = quelle.index("function " + fn)
        assert helfer in quelle[i:_funktionsende(quelle, i)], f"{fn} geht nicht ueber {helfer}"


def test_untertitel_panel_im_player():
    # Der Besitzer 05.08. (Amazon-Bild): Untertitel-Einstellungen DIREKT im Player am
    # 💬-Knopf - Modus, Sprache, Groesse, Stil, Versatz in einem Panel.
    quelle = _oberflaeche_html()
    assert 'onclick="subMenu(event)"' in quelle, "💬 oeffnet nicht das Panel"
    i = quelle.index("function subMenu")
    block = quelle[i:_funktionsende(quelle, i)]
    for teil in ("subModusSetzen", "subSpracheSetzen", "subStilSetzen('groesse'",
                 "subStilSetzen('schrift'", "subStilSetzen('farbe'",
                 "subStilSetzen('deckkraft'", "subStilSetzen('hg'",
                 "subOffsetSchieben", "subStilReset", "So sehen Untertitel aus",
                 "ArrowRight"):
        assert teil in block, f"Panel-Baustein {teil} fehlt (Disney-Muster/Fernbedienung)"


def test_huelle_grundstein():
    # Programm-Huelle (Spec Stufe 2, Freigabe 05.08.): eigenes Fenster laedt die
    # Oberflaeche vom lokalen Server; Server-Start bei Bedarf; CRLF-Startdatei.
    import io
    import inspect
    sys.path.insert(0, os.path.dirname(app.__file__))
    import huelle
    assert callable(huelle.server_laeuft) and callable(huelle.server_starten)
    q = inspect.getsource(huelle)
    assert "webview.create_window" in q and "8776" in q
    assert "--no-browser" in q, "Die Huelle darf keinen Browser-Tab aufreissen"
    bat = io.open(os.path.join(os.path.dirname(os.path.dirname(app.__file__)),
                               "SyncYouTube-Fenster.bat"), "rb").read()
    assert b"\r\n" in bat and b"huelle.py" in bat and b"pythonw.exe" in bat, \
        "Startdatei fehlt/kaputt (CRLF-Regel!)"


def test_vlc_einbettung_hwnd(monkeypatch, tmp_path):
    # Etappe set_hwnd (Freigabe): der Server nimmt das Huellen-Fenster an
    # (cmd 'fenster'), und die Bindung UEBERLEBT die Selbstheilung.
    import types
    fake_vlc = types.ModuleType("vlc")
    fake_vlc.State = types.SimpleNamespace(Playing="P", Paused="p", Ended="E",
                                           Error="X", Stopped="S")
    hwnds = []

    class Sp:
        def set_hwnd(self, h): hwnds.append(h)
        def set_media(self, m): pass
        def play(self): pass
        def stop(self): pass
        def release(self): pass
        def get_state(self): return fake_vlc.State.Playing
        def get_time(self): return 0
        def get_length(self): return 1000
        def audio_get_volume(self): return 100
        def get_rate(self): return 1.0

    class Inst:
        def media_player_new(self): return Sp()
        def media_new(self, p): return types.SimpleNamespace(pfad=p)
        def release(self): pass
    fake_vlc.Instance = lambda *a: Inst()
    monkeypatch.setitem(sys.modules, "vlc", fake_vlc)
    monkeypatch.setattr(app, "_vlc", {"instanz": None, "spieler": None, "key": "",
                                      "grund": "", "vol_wunsch": None, "hwnd": 0})
    # 4242 ist kein echtes Fenster: der Server prueft seit 24.09. vor jedem
    # Einbetten, ob das Huellen-Fenster noch lebt (tote Faelle: test_huelle.py).
    monkeypatch.setattr(app, "_hwnd_lebt", lambda hwnd, pid=0: bool(hwnd))
    st = app.vlc_kommando({"cmd": "fenster", "hwnd": 4242})
    assert hwnds == [4242] and st["eingebettet"] is True
    app._vlc_reset()
    app.vlc_kommando({"cmd": "status"})              # status laedt nicht nach
    mp3 = tmp_path / "x.mp3"
    mp3.write_bytes(b"x")
    monkeypatch.setattr(app, "_geladen", {"k|mp3": {"pfad": str(mp3)}})
    app.vlc_kommando({"cmd": "play", "key": "k|mp3"})
    assert 4242 in hwnds[1:], "Nach der Selbstheilung muss die Einbettung wiederkommen"
    st = app.vlc_kommando({"cmd": "fenster", "hwnd": 0})
    assert st["eingebettet"] is False, "hwnd=0 muss die Bindung loesen (Rueckweg)"
    # Huelle + Oberflaeche verkabelt (Quelltext als Waechter):
    import inspect
    import importlib
    sys.path.insert(0, os.path.dirname(app.__file__))
    import huelle
    importlib.reload(huelle)
    q = inspect.getsource(huelle)
    # WinForms-Panel per Invoke im UI-Thread (live gemessen: ein rohes
    # CreateWindowExW aus dem js_api-Worker stirbt mit seinem Thread)
    assert "form.Invoke" in q and "video_rect" in q and '"cmd": "fenster"' in q
    ui = _oberflaeche_html()
    i = ui.index("function huelleVideoRect")
    block = ui[i:_funktionsende(ui, i)]
    assert "pywebview" in block and "devicePixelRatio" in block
    assert "bar.getBoundingClientRect" in block, "Die Leiste muss frei bleiben (Airspace)"
    assert "huelleVideoRect(s)" in ui, "vlcTick meldet die Flaeche nicht"


def test_kachel_zeigt_album_cover():
    # Der Besitzer 05.08.: "die ganzen Lieder haben in der Bibliothek immer noch das
    # thumbnail von youtube als Bild. Warum nicht das Albumcover stattdessen?"
    # Kacheln laden bei cover_album das echte Cover (/api/cover), das
    # YouTube-Thumbnail ist nur noch der Rueckfall bei Fehler/404.
    quelle = _oberflaeche_html()
    i = quelle.index("function kachel(")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "x.cover_album?`/api/cover?id=" in block, \
        "Kachel fragt das echte Album-Cover nicht an"
    # Seit Gruppe 9 steht das Thumbnail in data-fb, der Handler liest es (S3).
    assert 'data-fb="${esc(x.thumb)}"' in block and "this.src=this.dataset.fb" in block, \
        "Ohne Cover-Rueckfall bliebe die Kachel bei totem Cover leer"
    assert 'class="thumb"' in block


def test_spulen_am_fernseher():
    # Der Besitzer 05.08.: "im videoplayer im fernseher ist vor und zurueckspulen mit
    # hoeherer geschwindigkeit als 10 sec vor und zurueck schon << und >>.
    # Am PC sollte es jedoch naechster und vorheriger Track sein."
    quelle = _oberflaeche_html()
    # PC-Paar verschwindet im Vollbild, Spul-Paar erscheint dort:
    assert 'class="mp-btn bo1 weg-im-vollbild" id="plb-prev"' in quelle
    assert 'class="mp-btn bo1 weg-im-vollbild" id="plb-next"' in quelle
    assert 'class="mp-btn nur-vollbild" id="plb-rew" onclick="spulen(-1)"' in quelle
    assert 'class="mp-btn nur-vollbild" id="plb-ffw" onclick="spulen(1)"' in quelle
    # Spul-Motor: Stufen steigen je Druck, Takt springt ueber plbSpringen
    # (ein Weg fuer <video> UND Geraet VLC), Ende/Anfang stoppt.
    i = quelle.index("const SPUL_FAKTOREN")
    assert "[0,4,8,16,32]" in quelle[i:i + 60], "Spul-Stufen fehlen"
    i = quelle.index("function spulTick")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "plbSpringen(spulWeg*SPUL_FAKTOREN[spulStufe]*0.5, true)" in block
    assert "vlcAktiv()" in block, "Spulen kennt das Geraet VLC nicht"
    # Play/OK beendet NUR das Spulen (Streamer-Muster) ...
    i = quelle.index("function plTogglePlay")
    assert "spulStopp()" in quelle[i:_funktionsende(quelle, i)]
    # ... und Vollbild-Ende sowie Titelwechsel raeumen den Takt ebenfalls weg.
    assert "fullscreenchange" in quelle
    i = quelle.index("function renderPlayerMedia")
    assert "spulStopp()" in quelle[i:_funktionsende(quelle, i)]


def test_filme_bereich_minimum():
    # Spec-Etappe 7 (Doku/SYNC_FILME_SPEC.md): Reihen sichtbar machen als
    # Beweis - das TV-Design selbst bleibt Teilprojekt 2.
    quelle = _oberflaeche_html()
    assert "/api/filme/reihen" in quelle, "Filme-Bereich laedt keine Reihen"
    assert "/api/filme/bild?id=" in quelle
    assert "filmePlay" in quelle and "/api/filme/play" in quelle
    assert "/api/filme/sync" in quelle, "manueller Abzug fehlt"
    assert "Kein Film-Katalog" in quelle, \
        "Ohne Keyring-Zugang muss der Bereich ehrlich sagen warum er leer ist"
    assert "filme:'🎬 Filme'" in quelle or 'filme:"🎬 Filme"' in quelle, \
        "Ansicht ist nicht im Fenster-Register (VIEWS)"


def test_untertitel_blinken_wurzeln():
    # Der Besitzer 05.08.: "Wenn ich untertitel eingestellt habe, dann blinken die
    # untertitel mal an, mal aus." Drei Wurzeln, drei Riegel:
    quelle = _oberflaeche_html()
    # 1) Ohne gueltige Uhr wird NICHT gemalt (subTick(null) traf frueher ein
    #    Browser-Video mit t=0 und wischte die Zeile jede Sekunde leer).
    i = quelle.index("function subTick")
    assert "if(!el&&!vlcAktiv())return" in quelle[i:_funktionsende(quelle, i)]
    # 2) Der Moduswechsel gilt GLOBAL (einmal an = fuer alle an) - die alte
    #    Absolut-Regel je Titel schaltete Untertitel je nach Vergangenheit ab.
    i = quelle.index("function subModusSetzen")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "global:1" in block, "Moduswechsel speichert nicht global"
    assert "wiedergabeMerken({sub" not in block, "Absolut-Regel je Titel lebt noch"
    # 3) VLC-Uhr-Klemme: kleine Rueckspruenge des Status werfen die Zeile
    #    nicht mehr aus ihrem Zeitfenster; Bildtakt fuer ALLE Modi.
    i = quelle.index("async function vlcTick")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "gesch-s.pos<1.5" in block, "Uhr-Klemme fehlt"
    assert "subCues&&vlcAktiv())subTick(null)" in block
    i = quelle.index("function vlcKarLauf")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "subMode==='aus'" in block and "!vlcAktiv()" in block
    # Server-Seite: Altlast-Migration existiert, sichert vor dem Aufraeumen.
    assert hasattr(app, "wiedergabe_sub_altlast_raeumen")


def test_wiedergabe_sub_altlast_migration(tmp_path, monkeypatch):
    # Die Altlast-Regeln (jeder Klick schrieb sub je Titel) kommen EINMALIG
    # raus - mit Rueckweg-Datei, andere Felder bleiben unberuehrt.
    gespeichert = {}
    monkeypatch.setattr(app, "_json_speichern", lambda p, d: gespeichert.__setitem__(os.path.basename(p), d))
    monkeypatch.setattr(app, "_geladen", {
        "a": {"wiedergabe": {"sub": "aus", "speed": 1.5}},
        "b": {"wiedergabe": {"sub": "zeilen"}},
        "c": {"titel": "ohne Regel"}})
    monkeypatch.setattr(app, "CFG", {})
    n = app.wiedergabe_sub_altlast_raeumen()
    assert n == 2
    assert app._geladen["a"]["wiedergabe"] == {"speed": 1.5}, "speed muss bleiben"
    assert "wiedergabe" not in app._geladen["b"], "leere Regel muss ganz weg"
    assert gespeichert["wiedergabe_sub_altlast.json"] == {"a": "aus", "b": "zeilen"}
    assert app.CFG.get("wg_sub_migriert") is True
    assert app.wiedergabe_sub_altlast_raeumen() == 0, "zweiter Lauf muss no-op sein"


def test_ton_spur_wahl():
    # Der Besitzer 05.08.: globale Sprach-Praeferenz (de/en) fuer Mehrspur-Filme.
    # Spurnamen sind uneinheitlich (Bytes, 'deu'/'German'/'Deutsch [Forced]'),
    # id -1 ist 'Disable' und darf NIE gewaehlt werden.
    gesetzt = []

    class Sp:
        def audio_get_track_description(self):
            return [(-1, b"Disable"), (1, b"English"), (2, b"Deutsch [Forced]")]

        def audio_set_track(self, tid):
            gesetzt.append(tid)
    assert app._ton_spur_waehlen(Sp(), "de") is True and gesetzt == [2]
    gesetzt.clear()
    assert app._ton_spur_waehlen(Sp(), "en") is True and gesetzt == [1]
    gesetzt.clear()
    assert app._ton_spur_waehlen(Sp(), "orig") is True and gesetzt == []
    assert app._ton_spur_waehlen(Sp(), "fr") is True and gesetzt == [], \
        "kein Treffer -> Default-Spur behalten, nicht raten"

    class Leer:
        def audio_get_track_description(self):
            return []
    assert app._ton_spur_waehlen(Leer(), "de") is False, \
        "leere Liste = Start laeuft noch -> im naechsten Takt wieder"

    class EineSpur:
        def audio_get_track_description(self):
            return [(-1, b"Disable"), (1, b"Track 1")]

        def audio_set_track(self, tid):
            gesetzt.append(tid)
    assert app._ton_spur_waehlen(EineSpur(), "de") is True and gesetzt == []
    # Verdrahtung: play nimmt ton an, der Status-Takt zieht nach, die
    # Oberflaeche schickt ton an beiden VLC-play-Absendern mit.
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert '_vlc["ton_wunsch"]' in src and "_ton_spur_waehlen(sp, _vlc[" in src
    ui = _oberflaeche_html()
    assert ui.count("ton:w.ton||''") >= 2, "renderPlayerVlc UND vlcNeustart muessen ton mitgeben"


def test_fernsehmodus_im_ansicht_menue():
    # Der Besitzer 05.08.: "Unter ansicht auch den fersehmodus einbauen." Seit
    # Teilprojekt 2 oeffnet er die TV-Bibliothek (Vollbild uebernimmt tvOeffnen).
    quelle = _oberflaeche_html()
    assert "📺 Fernsehmodus" in quelle and 'onclick="fernsehModus()"' in quelle
    i = quelle.index("function fernsehModus")
    assert "tvOeffnen()" in quelle[i:_funktionsende(quelle, i)]
    i = quelle.index("function tvOeffnen")
    assert "requestFullscreen" in quelle[i:_funktionsende(quelle, i)]


def test_herz_lieblingssongs(monkeypatch):
    # Der Besitzer 05.08.: "zu den lieblingssongs sollte ein herz sein."
    gespeichert = []
    monkeypatch.setattr(app, "_json_speichern", lambda p, d: gespeichert.append(p))
    monkeypatch.setattr(app, "_geladen", {"k1": {"titel": "Song"}})
    app.herz_umschalten("k1")
    assert app._geladen["k1"]["herz"] is True and gespeichert
    app.herz_umschalten("k1")
    assert "herz" not in app._geladen["k1"], "zweiter Klick nimmt das Herz weg"
    app.herz_umschalten("gibtsnicht")                # still, kein Crash
    # Feld kommt in der Bibliotheks-Antwort an:
    import inspect
    assert '"herz"' in inspect.getsource(app.bibliothek_liste)
    # UI: Badge auf der Kachel, Toggle-Knopf in Kachel+Liste+Steuerzentrale,
    # Filter in Ansicht:
    quelle = _oberflaeche_html()
    assert "herzbadge" in quelle and "function herzToggle" in quelle
    for fn in ("aktBtnsKachel", "aktBtnsListe"):
        i = quelle.index("function " + fn)
        assert "herzKnopf(x)" in quelle[i:_funktionsende(quelle, i)], fn
    assert 'data-tr="herz"' in quelle, "Steuerzentrale hat kein Herz"
    assert '<option value="herz">' in quelle and "x.herz)" in quelle


def test_menu_toggle_zweiter_klick_schliesst():
    # Der Besitzer 05.08.: "Wenn ich ... Werkzeuge anklicke, dann oeffnet sich das
    # menue, gut, doch wenn ich es nochmal anklicke, dann sollte es sich
    # schliessen." Wurzel: der Aussenklick-Schliesser raeumt beim pointerdown
    # weg, der folgende click oeffnete sofort NEU - das Menue konnte per
    # Knopf nie zugehen. Jetzt: Toggle-Gedaechtnis.
    quelle = _oberflaeche_html()
    i = quelle.index("function menuSchliesser")
    assert "_menuZuKnopf=" in quelle[i:_funktionsende(quelle, i)], \
        "Schliesser merkt sich den Knopf nicht"
    i = quelle.index("function aktionsMenu")
    assert "menuGeradeZu(ev.currentTarget)" in quelle[i:_funktionsende(quelle, i)]
    i = quelle.index("function kontextMenuBauen")
    assert "menuGeradeZu(pos.currentTarget)" in quelle[i:_funktionsende(quelle, i)], \
        "auch die ...-Knoepfe der Kacheln muessen toggeln"
    # Nachschlag 05.08.: "andocken an bibliothek/player/playlist geht nach
    # dem zweiten klick nicht zu" - JEDER eigene Menue-Oeffner braucht den
    # Guard, nicht nur die generischen Bauer.
    for fn in ("plAddMenu", "libItemMenu", "subMenu", "fernFenster"):
        i = quelle.index("function " + fn)
        assert "menuGeradeZu(" in quelle[i:_funktionsende(quelle, i)], \
            f"{fn} kann per Knopf nicht geschlossen werden"
    i = quelle.index("function kmListe")
    assert "if(!m)return" in quelle[i:_funktionsende(quelle, i)], \
        "speedMenu wuerde bei greifendem Toggle auf undefined crashen"


def test_fernsehmodus_auffindbar():
    # Der Besitzer 05.08.: "Ich finde den fernsehmodus nicht." - jetzt an ZWEI Orten:
    # ganz oben im Ansicht-Menue UND in den Player-Optionen.
    quelle = _oberflaeche_html()
    assert quelle.count("fernsehModus()") >= 3, "Eintrag fehlt an einem Ort"
    i = quelle.index('id="libansicht"')
    kopf = quelle[i:i + 1600]
    assert 'onclick="fernsehModus()"' in kopf, "Eintrag muss OBEN im Ansicht-Menue stehen"
    i = quelle.index("function optionenToggle")
    assert "Fernsehmodus" in quelle[i:_funktionsende(quelle, i)]
    # Seit Teilprojekt 2: der Fernsehmodus oeffnet die TV-Bibliothek.
    i = quelle.index("function fernsehModus")
    assert "tvOeffnen()" in quelle[i:_funktionsende(quelle, i)]


def test_tv_bibliothek():
    # Sync Teilprojekt 2 v1 ("erledige alle aufgaben von der roadmap"):
    # 10-Fuss-Vollbild-Ansicht mit Menue-Schnitt A, Poster-Reihen und reiner
    # Pfeil-Navigation (Fernbedienung = Pfeiltasten + Enter + Zurueck).
    quelle = _oberflaeche_html()
    assert 'id="tv"' in quelle and 'id="tv-kopf"' in quelle and 'id="tv-inhalt"' in quelle
    # Menue-Schnitt A: eigene Eintraege fuer YouTube und Musik neben den
    # Streamer-Tabs (bestaetigt).
    for teil in ("'home'", "'filme'", "'serien'", "'neu'", "'herz'", "'yt'", "'musik'", "'suche'"):
        assert teil in quelle[quelle.index("const TV_TABS"):quelle.index("const TV_TABS") + 300], teil
    for fn in ("tvOeffnen", "tvZu", "tvLaden", "tvMalen", "tvKey", "tvWahl"):
        assert "function " + fn in quelle, fn + " fehlt"
    i = quelle.index("function tvKey")
    block = quelle[i:_funktionsende(quelle, i)]
    for taste in ("ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Enter", "Escape"):
        assert taste in block, "D-Pad-Taste " + taste + " fehlt"
    assert "stopPropagation" in block, "TV-Tasten muessen die globalen Hotkeys verdraengen"
    i = quelle.index("function tvWahl")
    block = quelle[i:_funktionsende(quelle, i)]
    # Seit dem Feinschliff: Film-Kachel oeffnet die Info-Seite (dort spielt
    # der ▶-Knopf); Titel spielen weiter sofort.
    assert "tvInfo(e.id)" in block and "playerPlay([" in block
    assert "/api/filme/reihen" in quelle[quelle.index("function tvLaden"):]
    assert "scrollIntoView" in quelle[quelle.index("function tvFokusMalen"):], \
        "Fokus muss in die Sicht rollen (10-Fuss-Regel)"


def test_tv_hero_und_more_info():
    # Freigabe: "weiter mit dem tv feinschliff, hero und more-info seite."
    quelle = _oberflaeche_html()
    # Hero: Billboard auf Home, Backdrop mit Primary-Rueckfall, Play + Info.
    assert 'id="tv-hero"' in quelle and "function tvHeroMalen" in quelle
    i = quelle.index("function tvHeroMalen")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "art=Backdrop" in block and "data-hero=" in block
    assert "filmePlay(" in block and "tvInfo(" in block
    # More-Info: Detail + "Mehr wie das" (neue Route), Cast/Technik, Zurueck.
    assert 'id="tv-info"' in quelle and "function tvInfo" in quelle
    i = quelle.index("async function tvInfo")
    block = quelle[i:_funktionsende(quelle, i)]
    for teil in ("/api/filme/detail", "/api/filme/mehrwie"):
        assert teil in block, f"Info-Datenquelle {teil} fehlt"
    i = quelle.index("function tvInfoMalen")            # Renderer (seit Build 181 getrennt)
    block = quelle[i:_funktionsende(quelle, i)]
    # "Technik:" ging in "Ton:"/"Untertitel:" auf (Netflix-Aufteilung, 184).
    for teil in ("Besetzung:", "Ton:", "Mehr wie das", "tvInfoZu()"):
        assert teil in block, f"Info-Baustein {teil} fehlt"
    # Netflix-Muster: Enter auf Film-Kachel oeffnet die Info-Seite.
    i = quelle.index("function tvWahl")
    assert "tvInfo(e.id)" in quelle[i:_funktionsende(quelle, i)]
    # Fernbedienung: Info-Ebene faengt die Tasten ab, Esc geht nur eine
    # Ebene zurueck; Hero ist eigene Fokus-Ebene zwischen Kopf und Reihen.
    i = quelle.index("function tvKey")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "tvInfoOffen" in block and "tvInfoZu()" in block
    assert "tvHeroDa()" in block, "Hero-Ebene fehlt im D-Pad"
    # Server: mehrwie-Route verkabelt.
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert "/api/filme/mehrwie" in src


def test_tv_serien_und_watchlist():
    # Freigabe: "weiter mit den serien episoden und der film watchlist."
    quelle = _oberflaeche_html()
    i = quelle.index("function tvInfoMalen")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "data-st=" in block and "data-ep=" in block, "Staffeln/Folgen fehlen"
    assert "Meine Liste" in block and "✓ Gemerkt" in block, "Merk-Knopf fehlt"
    assert "tvSerienPlay()" in block, "Serie braucht Weiterschauen-Play"
    i = quelle.index("function tvSerienPlay")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "position_s>0" in block and "gesehen" in block, \
        "Weiterschauen-Logik: angefangene vor ungesehener Folge"
    assert "/api/filme/episoden" in quelle and "function tvStaffel" in quelle
    assert "function tvMerk" in quelle and "/api/filme/merk" in quelle
    assert "🎞 Meine Liste" in quelle, "Merkliste-Reihe fehlt (Home/Favoriten)"
    # Generische Fokus-Zeilen: Knoepfe -> Staffeln -> Folgen -> Mehr-wie.
    i = quelle.index("function tvInfoEbenen")
    block = quelle[i:_funktionsende(quelle, i)]
    for teil in ("data-info", "data-st", "data-ep", "data-mw"):
        assert teil in block, teil
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert "/api/filme/episoden" in src and "/api/filme/merk" in src


def test_tv_profile_und_geraete_ui():
    # Teilprojekt 3 (Freigabe): "Wer schaut?"-Screen, Profil-Chip, Profil an
    # allen Merk-/Reihen-Wegen, Geraete-Dialog mit QR am PC.
    quelle = _oberflaeche_html()
    assert "Wer schaut?" in quelle and "function tvProfilWahl" in quelle
    assert "function tvProfilSetzen" in quelle and "tvProfilNeu" in quelle
    assert "ytdl_profil" in quelle, "Profil-Wahl wird nicht gemerkt"
    assert quelle.count("profil='+encodeURIComponent(tvProfil())") >= 3, \
        "Reihen/Detail/Merk muessen das Profil mitschicken"
    i = quelle.index("function tvKey")
    assert "tvProfilModus" in quelle[i:_funktionsende(quelle, i)], \
        "Wer-schaut braucht die Fernbedienung"
    assert "function geraeteDialog" in quelle and "/api/geraet_qr" in quelle
    assert "geraetFreigeben" in quelle and "geraetTrennen" in quelle
    assert "Fernsteuerung ist AUS" in quelle, \
        "Ohne WLAN-Lauschen muss der Dialog ehrlich warnen"


def test_tv_wuensche_ui():
    # Teilprojekt 4 (Freigabe): Enter im Suchfeld fragt Film-Server-Jellyseerr,
    # Status-Badges sind ehrlich, Enter auf ➕ stellt den Wunsch, der
    # ❤-Tab zeigt "Meine Wuensche".
    quelle = _oberflaeche_html()
    assert "function tvSeerrSuche" in quelle and "/api/filme/wuenschen?q=" in quelle
    assert "function tvAnfrage" in quelle and "/api/filme/anfragen" in quelle
    i = quelle.index("function tvWunschReihe")
    block = quelle[i:_funktionsende(quelle, i)]
    for badge in ("da:'✔ '", "teils:'◐ '", "kommt:'⏳ '", "'':'➕ '"):
        assert badge in block, "Status-Badge fehlt: " + badge
    i = quelle.index("function tvWahl")
    assert "tvAnfrage(e)" in quelle[i:_funktionsende(quelle, i)]
    i = quelle.index("function tvKey")
    assert "tvSeerrSuche()" in quelle[i:_funktionsende(quelle, i)], \
        "Enter im Suchfeld muss die Wunsch-Suche starten"
    assert "⏳ Meine Wünsche" in quelle, "Wunsch-Reihe fehlt im ❤-Tab"
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert "/api/filme/wuenschen" in src and "seerr_anfragen" in src


def test_netflix_detailseite():
    # Der Besitzer 05.08. (Design-Runde): Klick auf einen Film oeffnet die
    # Detailansicht (nie Sofort-Play), mit Fortschrittsbalken + Spot,
    # Weiterschauen/Von vorne, Qualitaet/Ton/Untertitel, Trailer & mehr
    # und dem Netflix-'Ueber'-Block.
    quelle = _oberflaeche_html()
    # PC-🎬-Kachel oeffnet die Info, spielt NICHT direkt:
    i = quelle.index("async function filmeLaden")
    block = quelle[i:_funktionsende(quelle, i)]
    assert 'onclick="tvInfo(' in block and 'onclick="filmePlay(' not in block
    i = quelle.index("function tvInfoMalen")
    block = quelle[i:_funktionsende(quelle, i)]
    for teil in ("info-progress", "von ${d.laufzeit_min} min", "▶ Weiterschauen",
                 "↻ Von vorne", "Meine Liste", "<b>Ton:</b>",
                 "<b>Untertitel:</b>", "Trailer & mehr", "Über ",
                 "<b>Regie:</b>", "<b>Drehbuch:</b>", "Altersfreigabe",
                 "Dieser Film ist",
                 # Netflix-Modal (mit Referenzbildern, Build 186):
                 "info-karte", "info-x", "info-spalten", "info-grid"):
        assert teil in block, f"Detailseiten-Baustein fehlt: {teil}"
    assert "tvQualitaet" in quelle and "function tvTon" in quelle
    # Vollbild + Esc: Filme starten im VLC-Vollbild (nur ohne Huelle),
    # Escape beendet den Film und meldet den Spot.
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert '"vollbild": True' in src
    i = src.index('if daten.get("vollbild")')
    assert '_vlc.get("hwnd")' in src[i:i + 200], "eingebettet darf NICHT fullscreen reissen"
    assert "function filmStopp" in quelle and "filmLaeuft()" in quelle
    i = quelle.index("function filmStopp")
    block = quelle[i:_funktionsende(quelle, i)]
    # Seit 24.09.2026 meldet filmStopp über die EINE Meldestelle (Stelle und
    # „gesehen"); ihr Verhalten prüft tests/test_film_ende.py mit deno.
    assert "filmFortschrittMelden(" in block
    i = quelle.index("function filmFortschrittMelden")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "/api/filme/fortschritt" in block and "position_s" in block
    # Info-Seite funktioniert auch OHNE TV-Modus (Klick im 🎬-Fenster):
    i = quelle.index("function tvKey")
    assert "!tvOffen&&!tvInfoOffen" in quelle[i:_funktionsende(quelle, i)]
    # Resume: filmePlay nimmt eine Position an
    # seit 23.09.2026 mit drittem Parameter (Folgenwechsel-Generation der Medientasten)
    assert "function filmePlay(id,pos" in quelle.replace("async ", "")


def test_fullscreen_umhaengung():
    # Fund 05.08.: "wenn ich im fernsehmodus bin, dann oeffnen sich nicht
    # die infos usw. im fernsehmodus, sondern im browser." Wurzel: die
    # Fullscreen-API rendert NUR das Vollbild-Element samt Kindern - #tv-info
    # und #toast lagen als Geschwister unter <body>. Beide haengen sich jetzt
    # dorthin, wo gerade gerendert wird.
    quelle = _oberflaeche_html()
    i = quelle.index("async function tvInfo(")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "document.fullscreenElement||document.body" in block, \
        "Info-Seite haengt sich nicht ins Vollbild um"
    i = quelle.index("function toast(")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "document.fullscreenElement||document.body" in block, \
        "Toasts waeren im Fernsehmodus unsichtbar"


def test_tv_profil_dialog_statt_prompt():
    # Der Besitzer 05.08.: "der eigene tv-dialog fuers profil anlegen, bau den" - der
    # native prompt() warf den Browser aus dem Vollbild.
    quelle = _oberflaeche_html()
    i = quelle.index("function tvProfilNeu")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "prompt(" not in block, "prompt() wirft den Browser aus dem Vollbild"
    assert "tv-dialog" in block and "fullscreenElement" in block
    assert "function tvDlgAnlegen" in quelle and "TV_EMOJIS" in quelle
    i = quelle.index("function tvKey")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "tvDialogOffen" in block, "Dialog braucht die Fernbedienung"
    assert "tv-dlg-name" in block, "im Namensfeld muss man tippen koennen"


def test_hero_und_modal_layout():
    # Der Besitzer mit Netflix-Referenzbildern: Hero nicht gequetscht (hoch, randlos,
    # Verlauf statt Text-Box), Detail als zentrierte Karte mit Dimmer.
    quelle = _oberflaeche_html()
    i = quelle.index("#tv-hero{")
    block = quelle[i:i + 400]
    assert "56vh" in block, "Hero muss hoch sein (Netflix-Muster)"
    assert "margin:0 -28px" in block, "Hero muss randlos laufen"
    i = quelle.index("#tv-info{")
    block = quelle[i:i + 400]
    assert "justify-content:center" in block, "Modal muss zentriert sein"
    assert "rgba(8,6,5,.74)" in block, "Dimmer hinter der Karte fehlt"


def test_film_player_screen():
    # Der Besitzer 05.08.: "Wenn der Vollbildmodus beginnt ... der Player hat keine
    # controls, kein play, kein exit." Wurzel: das VLC-Vollbild ist ein
    # nacktes Renderfenster - das Overlay #tv-player ist die Fernbedienung.
    quelle = _oberflaeche_html()
    i = quelle.index("async function filmePlay")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "exitFullscreen" in block, "Browser-Vollbild muss dem VLC-Bild weichen"
    assert "tvFilmPlayer(" in block, "nach dem Start muss die Fernbedienung kommen"
    i = quelle.index("function tvFilmPlayer")
    block = quelle[i:_funktionsende(quelle, i)]
    # Netflix-Layout (Build 188, Besitzer-Player-Bilder): <- oben links, Leiste
    # unten, Auto-Hide + Pause-Idle ("Du siehst ... / Pausiert").
    for teil in ("tvp-pp", "tvpSeek", "tvpRel(-10)", "tvp-zurueck", "tvp-unten",
                 "tvp-idle", "Du siehst", "Pausiert", "tvpWach"):
        assert teil in block, f"Fernbedienungs-Baustein fehlt: {teil}"
    assert "function tvpIdleTick" in quelle, "Auto-Hide/Idle-Uhr fehlt"
    i = quelle.index("async function tvpTick")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "(film|live):" in block and "tvpFilmEnde(" in block, \
        "Film-/Live-Ende muss die Fernbedienung selbst abraeumen"
    i = quelle.index("function tvpFilmEnde")
    assert "tvpZu()" in quelle[i:_funktionsende(quelle, i)], "der Ende-Weg raeumt ueber tvpZu ab"
    # Tasten: Space/Enter/Pfeile/Esc am Player, Esc holt das TV-Vollbild zurueck
    i = quelle.index("function tvKey")
    block = quelle[i:_funktionsende(quelle, i)]
    # Seit 07.08. spulen die Pfeile MIT BESCHLEUNIGUNG (Wunsch) — die
    # feste 10-s-Weite steckt jetzt in tvSpulWeite().
    assert "tvpOffen" in block and "tvpRel(tvSpulWeite())" in block
    i = quelle.index("async function filmStopp")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "tvpZu()" in block and "requestFullscreen" in block


def test_live_und_snippet_ui():
    # Freigabe: 📡-Live-Tab (kodinerds, legal) + Hover-Szenen-Snippets.
    quelle = _oberflaeche_html()
    assert "'live','📡 Live'" in quelle.replace('"', "'"), "Live-Tab fehlt"
    assert "function tvLivePlay" in quelle and "/api/live/play" in quelle
    assert "function snippetAn" in quelle and "/api/filme/snippet?id=" in quelle
    i = quelle.index("function tvWahl")
    assert "tvLivePlay(e)" in quelle[i:_funktionsende(quelle, i)]
    i = quelle.index("function tvFokusMalen")
    assert "snippetAn(k)" in quelle[i:_funktionsende(quelle, i)], \
        "D-Pad-Fokus muss das Snippet genauso zeigen wie die Maus"
    # Live-Keys: Fernbedienung/Stopp kennen live: (kein Fortschritts-Post!)
    i = quelle.index("async function filmStopp")
    assert "live:" in quelle[i:_funktionsende(quelle, i)]
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert "/api/live" in src and "live_tv.kanaele" in src and "/api/filme/snippet" in src


def test_film_player_rueckweg():
    # Fund: '<- funktioniert nicht' - vlcKeyLetzter setzte nur der
    # Geraete-VLC-Takt, filmStopp war ein stiller No-op; und '<-' muss
    # IMMER zur Detailansicht zurueckfuehren.
    quelle = _oberflaeche_html()
    i = quelle.index("async function tvpTick")
    assert "vlcKeyLetzter=s.key" in quelle[i:_funktionsende(quelle, i)], \
        "der Film-Takt muss den key selbst pflegen"
    i = quelle.index("async function filmStopp")
    # Seit 24.09.2026 bei Folgen die Info der SERIE (tvInfo(infoId)); das
    # Verhalten prueft tests/test_film_nebenfunde.py mit deno.
    assert "tvInfo(infoId)" in quelle[i:_funktionsende(quelle, i)], \
        "<- muss zur Detailansicht zurueck"
    i = quelle.index("function tvFilmPlayer")
    assert "requestFullscreen" in quelle[i:_funktionsende(quelle, i)], \
        "die Fernbedienung muss selbst ins Vollbild"


def test_reihen_blaettern_und_alle_az():
    # Funde: Klick auf ANGESCHNITTENE Kachel blaettert die Reihe
    # (Netflix-Muster) statt zu oeffnen; und der GANZE Katalog ist als
    # 'Alle von A bis Z'-Raster im Filme-/Serien-Tab erreichbar.
    quelle = _oberflaeche_html()
    i = quelle.index("function tvKachelKlick")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "scrollBy" in block and "getBoundingClientRect" in block
    assert 'onclick="tvKachelKlick(event' in quelle, "Kacheln nutzen den Blaetter-Klick nicht"
    assert "Alle von A bis Z" in quelle and "tvKatalogLaden" in quelle
    assert "tv-band.wrap" in quelle, "A-Z braucht das Raster-CSS"


def test_kachel_zoom_und_monitor_regel():
    # Funde: (1) Vollbild-Fernbedienung verdeckte auf EINEM Monitor das
    # VLC-Bild -> nur bei screen.isExtended selbst fullscreen; (2) Netflix-
    # Zoom: Fokus-Kachel waechst leicht, die HOVER-KARTE (siehe eigener
    # Test) uebernimmt die grosse Ansicht.
    quelle = _oberflaeche_html()
    i = quelle.index("function tvFilmPlayer")
    assert "screen.isExtended" in quelle[i:_funktionsende(quelle, i)], \
        "ein Monitor gehoert dem Film"
    assert "scale(1.08)" in quelle, "Fokus-Zoom fehlt (einheitlich seit 07.08.)"


def test_hover_karte_netflix():
    # Der Besitzer 06.08. („siehst du den unterschied?", 3 Netflix-Referenzbilder):
    # das Snippet klebte als Hochkant-Streifen IN der Kachel — jetzt
    # expandiert eine QUER-Karte: 16:9-Clip (Backdrop-Fallback) oben,
    # Knopfzeile Play/Liste/Info, Fortschritt „X von Y Min." ODER Meta
    # (FSK/HD) und Genre-Tags. Fixed positioniert (das Band clippt
    # vertikal), im Vollbild am fullscreenElement.
    quelle = _oberflaeche_html()
    i = quelle.index("function snippetAn")
    block = quelle[i:_funktionsende(quelle, i)]
    for muss in ("tv-hoverkarte", "art=Backdrop", "/api/filme/snippet?id=",
                 "filmePlay(", "tvMerk(", "tvInfo(", "hk-spur", "hk-tags",
                 "von ${e.dauer} Min.", "fullscreenElement"):
        assert muss in block, f"Hover-Karte unvollstaendig: {muss}"
    # Die Kachel-Daten muessen dafuer FSK/Dauer/Position/Genres tragen.
    i = quelle.index("function tvFilmReihe")
    b2 = quelle[i:_funktionsende(quelle, i)]
    assert "fsk:" in b2 and "dauer:" in b2 and "pos:" in b2 and "genres:" in b2
    # Wandern von der Kachel AUF die Karte darf sie nicht schliessen.
    i = quelle.index("function snippetVerkabeln")
    assert ".tv-hoverkarte" in quelle[i:_funktionsende(quelle, i)]
    assert ".tv-hoverkarte{position:fixed" in quelle, "Karte muss schweben"


def test_kacheln_16zu9_blaettern_und_reihen_je_tab():
    # Der Besitzer 06.08.: (1) "Das ist immer noch nicht 16:9" -> Film-Kacheln QUER
    # mit Backdrop (Poster-Fallback) + Fortschrittsbalken; (2) "der mit
    # gelber umrandung macht nichts" -> Fokus-Zoom-Ueberhang galt als
    # angeschnitten, am Anschlag war der Klick tot; (3) "Mit pfeil nach
    # rechts sollte doch immer mehr erscheinen" -> Blaetter-Pfeile je Reihe;
    # (4) "Filme und Serien sind ihren eigenen tabs eigen zu listen" ->
    # top 30 vom Server, jeder Tab filtert und schneidet auf 10.
    quelle = _oberflaeche_html()
    i = quelle.index("function tvFilmReihe")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "art=Backdrop" in b and "bild2" in b, "Kacheln brauchen Backdrop+Fallback"
    i = quelle.index("function tvMalen")
    b = quelle[i:_funktionsende(quelle, i)]
    for muss in ("f16", "tv-kbalken", "tv-pfeil", "tvBlaettern", "this.src="):
        assert muss in b, f"tvMalen unvollstaendig: {muss}"
    # Der Besitzer 07.08.: Spalten rechnen sich aus dem Viewport (immer GANZE Kacheln
    # in der Bahn, 6/5/4/3 je Breite) - keine fixe Pixelbreite mehr. Und
    # seit dem Nachschlag („Youtube + Musik haben unterschiedliche
    # Groessen") gilt EIN Raster fuer ALLE Kacheln, nicht nur fuer Filme.
    assert quelle.count("#tv .tv-kachel,#tv .tv-kachel.f16,#tv .tv-kachel.quer{width:calc") \
        + quelle.count("#tv .tv-kachel,#tv .tv-kachel.f16,#tv .tv-kachel.quer{width:calc") >= 1, \
        "Kachelbreite muss fuer ALLE Kacheln gelten"
    assert quelle.count("calc((100vw") >= 4 and "aspect-ratio:16/9" in quelle, \
        "16:9-Kacheln muessen responsive Spalten sein (4 Stufen)"
    # Kein Sonderformat mehr, das Reihen uneinheitlich macht:
    assert "#tv .tv-kachel.quer img{height:96px}" not in quelle \
        and "#tv .tv-kachel.quer{width:170px}" not in quelle, \
        "alte Sonderformate machten Musik-/YouTube-Reihen ungleich"
    i = quelle.index("function tvBlaettern")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "proSeite" in b and "Math.round" in b, \
        "Blaettern muss kachelbuendig rasten (07.08.)"
    assert "function tvBlaettern" in quelle
    i = quelle.index("function tvKachelKlick")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "kannRechts" in b and "scrollLeft" in b, \
        "am Anschlag muss der Klick oeffnen statt ins Leere zu blaettern"
    i = quelle.index("function tvReihenFuer")
    b = quelle[i:_funktionsende(quelle, i)]
    assert b.count(".slice(0,10)") >= 3 and "genresAls(filt,99)" in b \
        and "genresAls(a=>a,6)" in b, "Top-10-Schnitt je Tab + Genre-Reihen fehlen"
    # Server: top 30 / Genre 100 je Typ / Kandidaten 120 — am VERHALTEN von
    # filme.reihen() (Gesamtpruefung 25.09.2026). Vorher suchte der Test
    # "[:100]" im Quelltext, und das stand seit 13.08. nur noch in einem
    # Kommentar (der Code deckelt mit GENRE_JE_TYP je Typ): mit halbiertem
    # Deckel blieb er gruen.
    r = _reihen_mit_katalog()
    assert len(r["top"]) == 30, f"Top muss 30 liefern (Tabs schneiden auf 10): {len(r['top'])}"
    reihe = r["genres"]["Drama"]
    assert sum(e["typ"] == "film" for e in reihe) == 100 \
        and sum(e["typ"] == "serie" for e in reihe) == 100, "Genre-Reihe: 100 je Typ"
    assert r["top"][0]["id"] == "f119", "Kandidat Nr. 120 gehoert zu den 120 Kandidaten"
    assert "f125" not in {e["id"] for e in r["top"]}, \
        "Kandidat Nr. 126 liegt ausserhalb der 120 und darf nicht in die Top"


def _reihen_mit_katalog():
    """filme.reihen() gegen einen gedachten Katalog, ohne Netz und Schluesselbund.

    150 Filme (Bewertung 9,90 fallend bis 6,92) und 110 Serien (6,0 fallend),
    alle im Genre Drama. Ohne TMDB-Stimmen ist jeder Score auf 6,8 gedeckelt;
    zwei Filme bekommen viele Stimmen: f119 (Rang 120, noch Kandidat) und f125
    (Rang 126, kein Kandidat mehr). So zeigt die Top, wo der Kandidaten-Deckel
    liegt."""
    import filme

    def eintrag(i, typ, note, tmdb=""):
        return {"id": f"{typ[0]}{i:03d}", "titel": f"T{i:03d}", "typ": typ, "jahr": 2000,
                "genres": ["Drama"], "fsk": "", "rating": note, "laufzeit_min": 90,
                "imdb": "", "tmdb": tmdb, "video_codec": "", "audio_codec": "",
                "bild_tag": "", "hinzugefuegt": "2026-01-01T00:00:00.0000000Z",
                "position_s": 0, "gesehen": False}
    katalog = [eintrag(i, "film", round(9.9 - i * 0.02, 2), {119: "t119", 125: "t125"}.get(i, ""))
               for i in range(150)]
    katalog += [eintrag(j, "serie", round(6.0 - j * 0.001, 3)) for j in range(110)]
    stimmen = {"t119": [100000, 9.9], "t125": [100000, 9.9]}
    alt = (filme.katalog_lesen, filme.merkliste_lesen, filme._meta_cache, filme._meta_keys, filme._http)
    try:
        filme.katalog_lesen = lambda: {"stand": 0, "server_version": "?", "eintraege": katalog}
        filme.merkliste_lesen = lambda profil="standard": []
        filme._meta_cache = lambda: {"tmdb_stimmen": dict(stimmen)}
        filme._meta_keys = lambda: {"tmdb": "", "omdb": ""}     # kein Schluessel: kein Abruf
        filme._http = lambda *a, **k: (_ for _ in ()).throw(AssertionError("kein Netz"))
        return filme.reihen()
    finally:
        (filme.katalog_lesen, filme.merkliste_lesen, filme._meta_cache,
         filme._meta_keys, filme._http) = alt


def test_player_settings_und_huellen_maus():
    # Der Besitzer 06.08.: "es fehlen noch settings im player. Untertitel, playback
    # speed, Vollbild ... Wenn ich mit maus ueber den screen hover, dann
    # sollte auch die bar angezeigt werden." Die Maus-Wurzel: das NATIVE
    # Video-Panel der Huelle liegt ueber der WebView und schluckt jede
    # Bewegung -> die Huelle reicht sie selbst weiter.
    quelle = _oberflaeche_html()
    i = quelle.index("function tvFilmPlayer")
    b = quelle[i:_funktionsende(quelle, i)]
    for muss in ("tvpPanel('spuren')", "tvpPanel('tempo')", "tvpVollbild()", "tvp-panel"):
        assert muss in b, f"Player-Leiste ohne Settings-Knopf: {muss}"
    i = quelle.index("async function tvpPanel")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "tvpBefehl('spuren')" in b and "[0.5,0.75,1,1.25,1.5]" in b
    assert "function tvpSpur" in quelle.replace("async function", "function") \
        and "function tvpRate" in quelle.replace("async function", "function")
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert '"spuren"' in src and "video_get_spu_description" in src \
        and '"spur"' in src and "video_set_spu" in src, "VLC-Spuren-Kommandos fehlen"
    hs = open(os.path.join(MODUL_DIR, "huelle.py"), encoding="utf-8").read()
    assert "MouseMove" in hs and "tvpWach" in hs and "MouseDown" in hs, \
        "die Huelle muss Maus-Bewegung/Klick ans Overlay weiterreichen"
    # Huellen-Haenger 07.08. + 24.09.: pywebview introspektiert die js_api
    # nach JEDEM Seitenaufbau rekursiv - jedes oeffentliche Daten-Attribut
    # (07.08. fenster.native, 24.09. video.panel) fuehrt in .NET-Selbstbezuege
    # (Bounds.Empty.Empty...) bis zum Haenger. Geprueft wird das ERGEBNIS
    # (der alte Waechter pruefte die Schreibweise und uebersah panel); der
    # echte pywebview-Durchlauf mit angelegtem Panel steht in test_huelle.py.
    import huelle
    api = huelle.Bruecke()
    daten = [n for n in dir(api) if not n.startswith("_") and not callable(getattr(api, n))]
    assert daten == [], f"oeffentliche Daten an der js_api (Rekursionsfalle): {daten}"
    # Alte Tabs erneuern sich selbst (testete tagelang mit altem Stand).
    assert '"ui_stand"' in src and "getmtime" in src
    q2 = _oberflaeche_html()
    i = q2.index("function uiNeuLaden")               # F10: das Neuladen selbst steht dort
    b2 = q2[i:_funktionsende(q2, i)]
    assert "location.reload()" in b2 and "tvpOffen" in b2, \
        "Selbst-Erneuerung: nur sanft (nie im Film/Dialog/beim Tippen)"


def test_browser_player_und_bild_kette():
    # Der Besitzer 06.08. frueh: (1) "Ich will wie bei netflix das im Browser oeffnen"
    # -> <video> ueber den Server-Proxy /api/filme/direkt (Token bleibt am
    # PC, Range durchgereicht), Codec-Weiche browserfaehig/VLC, Fallback bei
    # error; (2) "Gibt es keine Coverbilder in der 16:9 ansicht?" ->
    # Bild-Kette Thumb -> Backdrop -> Poster; (3) Reihen loopen am Ende und
    # zeigen Seiten-Striche; (4) Pause-Schirm zeigt den ECHTEN Film-Moment.
    quelle = _oberflaeche_html()
    assert "function filmeBrowserKann" in quelle and "async function filmePlayVlc" in quelle
    i = quelle.index("async function filmePlay(")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "filmeBrowserKann" in b and "tvpModus='browser'" in b
    i = quelle.index("async function tvpBefehl")
    b = quelle[i:_funktionsende(quelle, i)]
    for muss in ("'toggle'", "'seek'", "'rate'", "playbackRate", "v.paused"):
        assert muss in b, f"tvpBefehl unvollstaendig: {muss}"
    i = quelle.index("function tvFilmPlayer")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "tvpDirektSrc" in b and "tvpVideoVerdrahten(v,id,pos)" in b, \
        "Browser-<video> + Verdrahtung (Codec-Fallback) fehlen"
    # Rückfall auf VLC; seit 23.09.2026 reicht er die Meta mit (Folgen-Tasten).
    # Die Listener des Film-Videos stehen seit 24.09.2026 in tvpVideoVerdrahten
    # (auch ein getauschtes Video bekommt sie).
    i = quelle.index("function tvpVideoVerdrahten")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "filmePlayVlc(id,pos" in b, "Codec-Fallback auf VLC fehlt"
    # Transcoding (Freigabe 06.08.): ffmpeg-Strom + Seek-Offset + Heil-Kette.
    i = quelle.index("function tvpDirektSrc")
    assert "tc=1" in quelle[i:_funktionsende(quelle, i)]
    i = quelle.index("async function filmePlay(")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "tvpTc=true" in b and "inHuelle" in b, \
        "Transcode-Weiche (Browser) + Huellen-VLC-Weg fehlen"
    src2 = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert "_tc_starten" in src2 and "libx264" in src2 \
        and "frag_keyframe+empty_moov" in src2, "ffmpeg-Transcode fehlt"
    # Bild-Kette an den Kacheln:
    i = quelle.index("function tvFilmReihe")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "art=Thumb" in b and "art=Backdrop" in b and "bild3" in b
    # Endlos-KREIS NUR VORWAERTS (07.08., praezisiert: 1-2-3-4-5-1-2-...;
    # rueckwaerts hoert es bei der echten Position 1 auf): Klone vorwaerts,
    # SPAETER stiller Kreis-Schluss (wer ueber die Kante kam, kann zurueck),
    # Links-Stopp + verschwindender <-Pfeil am echten Anfang.
    i = quelle.index("function tvKlonSichern")
    assert "cloneNode" in quelle[i:_funktionsende(quelle, i)]
    i = quelle.index("function tvBlaettern")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "tvKlonSichern(band)" in b and "origBreite" in b \
        and "scrollLeft-=W" in b.replace(" ", ""), "Kreis-Bahn fehlt"
    assert "dir<0&&band.scrollLeft<=8)return" in b.replace(" ", ""), \
        "Position 1 darf NICHT nach links (07.08.)"
    assert "function tvSeitenMalen" in quelle and ".tv-seiten" in quelle
    i = quelle.index("function tvSeitenMalen")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "%W" in b, "Striche rechnen modulo (Kreis)"
    assert "passt" in b and "tv-pfeil" in b, \
        "ohne Ueberlauf keine Pfeile/Striche (07.08.)"
    assert "tv-pfeil.links" in b, "der <-Pfeil verschwindet am echten Anfang"
    # Pause-Schirm (07.08.): Text liegt UEBER dem stehenden Bild - das
    # Extra-Standbild gibt es NUR in der Huelle mit VLC.
    i = quelle.index("function tvpIdleTick")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "huelleVlc" in b and "window.pywebview" in b, \
        "Standbild-Ersatz nur in der Huelle (Browser zeigt das <video> selbst)"
    # Pause-Standbild:
    i = quelle.index("function tvpIdleTick")
    assert "vlc_standbild" in quelle[i:_funktionsende(quelle, i)]
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    # Seit Gesamtprüfung Y7: die Route hat eigene Methoden (Routentabelle ROUTEN).
    import inspect
    b = "".join(inspect.getsource(getattr(app.Handler, n)) for n in (
        app.ROUTEN[("GET", "/api/filme/direkt")], "_film_transkodiert_senden", "_film_strom_durchreichen"))
    # fm.stream_url: das filme-Modul des anfragenden Profils (25.11.2026).
    assert "fm.stream_url" in b and '"Range"' in b and "_letzter_stream" in b, \
        "Proxy: Token am PC, Range durchreichen, Neustart-Ruhe pflegen"
    assert '"standbild"' in src and "video_take_snapshot" in src
    fs = open(os.path.join(MODUL_DIR, "filme.py"), encoding="utf-8").read()
    assert '("Primary", "Backdrop", "Thumb", "Logo", "Banner")' in fs, \
        "bild_holen: Art-Whitelist (kommt vom Client)"


def test_bibliothek_auswahl_ordner_und_autosync():
    # Der Besitzer 07.08.: (1) mehrere Markierte wandern GESAMT in die Playlist, mit
    # Zahl im Menue; (2) Strg+A waehlt die GEFILTERTE Sicht, auch als
    # Rechtsklick-Punkt; (3) Zielordner kam im HINTERGRUND hoch (Windows
    # verweigert Hintergrundprozessen den Vordergrund -> ShellExecute-Weg);
    # (4) Auto-Sync als Option, im BESTEHENDEN Ticker (Last-Budget).
    quelle = _oberflaeche_html()
    i = quelle.index("function plAddListe")
    b = quelle[i:_funktionsende(quelle, i)]
    assert "libAuswahl" in b and "for(const k of keys)" in b and "wieViele" in b, \
        "Playlist-Menue muss die ganze Auswahl nehmen und sie zaehlen"
    assert "function libAllesWaehlen" in quelle
    i = quelle.index("function libAllesWaehlen")
    assert "libGefiltert()" in quelle[i:_funktionsende(quelle, i)], \
        "Strg+A darf nur die GEFILTERTE Sicht waehlen"
    i = quelle.index("function libItemMenu")
    assert "Alles auswählen" in quelle[i:_funktionsende(quelle, i)], \
        "Rechtsklick braucht den Alles-auswaehlen-Punkt"
    assert "sync-auto" in quelle and "sync_auto" in quelle, "Auto-Sync-Schalter fehlt"
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    assert "def ordner_zeigen" in src and "os.startfile" in src, \
        "Explorer muss ueber ShellExecute in den Vordergrund"
    assert 'subprocess.Popen(["explorer", ziel_ordner()])' not in src, \
        "kein direkter Popen-Explorer mehr (Hintergrund-Falle)"
    assert "def auto_sync_pruefen" in src
    i = src.index("def ticker_schleife")
    tick = src[i:i + 1600]
    assert "auto_sync_pruefen" in tick, \
        "Auto-Sync gehoert in den BESTEHENDEN Ticker (kein neuer Zeitplan)"
    # Fund 07.08. (Besitzer-Spiegel-Sync lief nie): ein Fehler in EINER
    # Ticker-Aufgabe riss die ganze Schleife mit - jede Aufgabe einzeln
    # kapseln, sonst sterben Neustart/Queue/Film-Abzug stillschweigend mit.
    assert "except Exception" in tick and "aufgabe()" in tick, \
        "Ticker muss jede Aufgabe einzeln kapseln (Herzschlag stirbt sonst)"
    i = src.index("def auto_sync_pruefen")
    b = src[i:src.index("def ticker_schleife")]
    assert "os.path.isdir" in b and "_auto_sync_stand" in b, \
        "nur bei Aenderung und erreichbarem Ziel"
    # Aufruf statt Erwaehnung (SCHEMA-Regel): der Kommentar DARF .values()
    # nennen, der CODE nicht — _playlists ist eine Liste.
    assert "_playlists.values()" not in b, \
        "_playlists ist eine LISTE (AttributeError-Falle)"


def test_routen_inventur_und_aussen_gates(monkeypatch):
    # Nachtprüfung 06.08. (Riegel-Regel "Externe nur mit Zugangsdaten"):
    # /api/status verriet den Fernsteuerungs-Code, /api/config war von
    # aussen beschreibbar, /api/biblio loeschte, /api/vlc spielte beliebige
    # URLs (SSRF). Die Inventur mit Handliste und die Quelltext-Stichproben
    # (»_ist_lokal steht in den 300 Zeichen nach der Route«) sind seit dem
    # 25.09.2026 (Gesamtprüfung S10, Entscheid 7a Punkt 2) ersetzt: die
    # Routen stehen in LAN_ERLAUBT/NUR_PC, und tests/test_wlan_rechte.py liest
    # sie aus dem Syntaxbaum des Routers und schickt JEDE mit LAN-Adresse und
    # gültigem Code durch den echten Handler (Status, Config, Biblio und VLC
    # inklusive). Hier bleibt die Stichprobe, die dort nicht vorkommt: die
    # Live-Adresse kommt nur aus der Senderliste, auch vom PC.
    import email.message
    import io
    import json as _json
    monkeypatch.setattr(app.live_tv, "kanaele", lambda: [{"url": "https://sender.example/a.m3u8"}])
    aufrufe = []
    monkeypatch.setattr(app, "vlc_kommando", lambda d: aufrufe.append(d) or {"ok": True})
    rumpf = _json.dumps({"url": "file:///C:/Windows/win.ini", "name": "x"}).encode()
    h = object.__new__(app.Handler)
    h.path, h.command, h.request_version = "/api/live/play", "POST", "HTTP/1.1"
    h.requestline = "POST /api/live/play HTTP/1.1"
    h.client_address = ("127.0.0.1", 50000)
    h.headers = email.message.Message()
    h.headers["Content-Length"] = str(len(rumpf))
    h.rfile, h.wfile = io.BytesIO(rumpf), io.BytesIO()
    h.do_POST()
    assert h.wfile.getvalue().split(b" ")[1] == b"403" and aufrufe == [], \
        "Live-URL nur aus der Kanal-Liste"


def test_worker_stirbt_nie_und_eigene_urls_gesperrt():
    # Fund 06.08. (live): ein gezogenes Cover der EIGENEN Oberflaeche
    # (http://127.0.0.1:8776/api/cover?...) wurde als Pseudo-Download
    # eingereiht; die Ausnahme in herunterladen() riss dann den Worker-
    # Thread mit in den Tod - der Eintrag blieb fuer immer "laeuft" und
    # blockierte den Selbst-Neustart (der auf Leerlauf wartet).
    src = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()

    def _py_block(name):
        i = src.index(name)
        naechste = [k for k in (src.find("\ndef ", i + 1), src.find("\n    def ", i + 1))
                    if k > 0]
        return src[i:min(naechste) if naechste else len(src)]
    block = _py_block("def worker_schleife")
    assert "except Exception" in block and '"fehler"' in block, \
        "der Worker muss Ausnahmen ueberleben und den Eintrag ehrlich melden"
    # „Eigene Adressen dürfen nie in die Download-Queue“: seit dem 25.09.2026
    # am Verhalten geprüft (tests/test_wlan_rechte.py, jede Schreibweise von
    # 127.0.0.1, 0.0.0.0, ::1, .localhost, Namen und die eigene LAN-Adresse).


def test_info_kopf_netflix_fluss():
    # Fund: der Filmtitel verdeckte den Fortschrittsbalken (absolute
    # Stapel). Jetzt Netflix-Fluss: Titel/Balken/Knoepfe als Flex-Spalte
    # von unten; Kopfbild 16:9; Mehr-wie-Karten mit Dauer-Ecke; in der
    # HUELLE meldet der Film-Player die Bildflaeche bis zur Leiste.
    quelle = _oberflaeche_html()
    i = quelle.index("#tv-info .info-kopf-inhalt{")
    assert "flex-direction:column" in quelle[i:i + 220], "Kopf muss stapeln, nicht ueberlappen"
    i = quelle.index("#tv-info .info-kopf{")
    assert "16/9" in quelle[i:i + 120], "Kopfbild ist 16:9 (Netflix)"
    assert "tv-dauer" in quelle, "Dauer-Ecke auf Mehr-wie-Karten fehlt"
    i = quelle.index("async function tvpTick")
    assert "video_rect" in quelle[i:_funktionsende(quelle, i)], \
        "Huelle: Bedienung IM Player braucht die Flaechen-Meldung"


def test_lade_spinner():
    # Freigabe: Spinner deckt den langsamen Index-/Seek-Anlauf ehrlich ab -
    # 'Springt zu H:MM ...' bei Resume/Seek, 'Laedt ...' beim Kaltstart;
    # weg, sobald der Film WIRKLICH spielt (Pause blendet ihn nicht ein).
    quelle = _oberflaeche_html()
    i = quelle.index("function tvFilmPlayer")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "tvp-lade" in block and "Springt zu " in block and "tvp-spin" in block
    i = quelle.index("async function tvpTick")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "tvpLief&&s.zustand==='pause'" in block, "Pause darf keinen Spinner zeigen"
    assert "function tvpLadeZeigen" in quelle
    i = quelle.index("function tvpRel")
    assert "tvpLadeZeigen(" in quelle[i:_funktionsende(quelle, i)], "Seek zeigt den Sprung"


def test_transcode_befehl_startet_ein_programm():
    """cmd[0] der Transcode-Weiche muss ein PROGRAMM sein, nie ein Ordner.

    Blocker, gefunden am 13.08.2026 beim ersten Lauf gegen die echte
    Bibliothek: `_ffmpeg_pfad()` lieferte den bin-ORDNER, die Route übergab ihn
    als cmd[0] an Popen — `PermissionError: [WinError 5] Zugriff verweigert`,
    und zwar für 18 von 20 gemessenen Titeln (alles mit AC3/E-AC3/DTS/HEVC
    braucht den Transcode). Die Route hat keinen Auffang-Block: der Browser
    bekam gar keine Antwort, das Bild blieb schwarz.

    Zwei Jahre lang unsichtbar, weil der Befehl mitten in `do_GET` entstand und
    kein Test ihn ansehen konnte — deshalb prüft dieser Wächter das ERGEBNIS
    der jetzt herausgezogenen reinen Funktion, nicht die Schreibweise."""
    cmd = app._transcode_befehl("http://beispiel/strom", start=90, vcopy=False)
    ff = cmd[0]
    assert ff, "kein ffmpeg im Befehl"
    assert not os.path.isdir(ff), (
        f"cmd[0] ist ein ORDNER, kein Programm: {ff} — Popen stirbt hier mit WinError 5")
    assert os.path.isfile(ff), f"cmd[0] zeigt auf keine Datei: {ff}"
    assert ff.lower().endswith(".exe"), f"cmd[0] ist kein Programm: {ff}"
    # Die beiden Namen beantworten verschiedene Fragen und dürfen nie dasselbe liefern
    assert app._ffmpeg_ordner() != app._ffmpeg_exe(), \
        "_ffmpeg_ordner() und _ffmpeg_exe() liefern dasselbe — der Unterschied ist der Fix"
    assert os.path.isdir(app._ffmpeg_ordner()), "_ffmpeg_ordner() muss ein Ordner sein"
    # yt-dlp will den Ordner: diese Zuordnung darf nicht kippen
    quelle = open(os.path.join(MODUL_DIR, "youtube_app.py"), encoding="utf-8").read()
    i = quelle.index('opts["ffmpeg_location"]')
    zeile_davor = quelle[:i].rsplit("\n", 3)[1:]
    assert any("_ffmpeg_ordner()" in z for z in zeile_davor), \
        "yt-dlp braucht den ORDNER als ffmpeg_location, nicht die exe"
    # Inhaltliche Form: Seek vor dem Input (schnell), fragmentiertes MP4 in die Pipe
    assert cmd.index("-ss") < cmd.index("-i"), "Seek muss VOR dem Input stehen"
    assert cmd[-1] == "pipe:1" and "frag_keyframe+empty_moov+default_base_moof" in cmd


def test_genre_reihen_zeigen_das_beste_nicht_den_anfang_des_alphabets():
    """Genre-Reihen sortieren nach Score und deckeln JE TYP (Befunde 13.08.2026).

    Drei Fehler mit einer Wurzel, alle erst mit Film-Server-echten 4885 Titeln sichtbar:
    1. `[:100]` ohne sort schnitt aus dem alphabetisch sortierten Spiegel den
       ANFANG DES ALPHABETS heraus — „Action" reichte von „2 Fast 2 Furious" bis
       „Bee and PuppyCat"; Interstellar, Matrix und Terminator kamen in KEINER
       Genre-Reihe vor.
    2. Der Deckel griff VOR dem Typ-Filter der Oberfläche: aus 100 gemischten
       wurden im Serien-Tab 7 von 41 Horror-Serien.
    3. Film-Server-Bibliothek ist zweisprachig getaggt — „Comedy" und „Komödie" standen
       als zwei Reihen nebeneinander (neun solcher Paare).

    Mit einer 3-Eintrag-Attrappe nimmt `[:100]` alles und alle drei Fehler sind
    unsichtbar — deshalb prüft dieser Wächter mit genug Eintragen, dass der
    Deckel überhaupt greift (Lehrbuch L19: die Attrappe muss den Unterschied
    modellieren)."""
    import filme
    # 260 Filme + 260 Serien in EINEM Genre, absichtlich alphabetisch aufsteigend
    # angelegt und mit FALLENDER Bewertung — wer alphabetisch schneidet, erwischt
    # genau die schlechtesten.
    eintraege = []
    for i in range(260):
        for typ in ("film", "serie"):
            eintraege.append({
                "id": f"{typ}{i:03d}", "titel": f"{chr(65 + i // 26)}{i:03d} {typ}",
                "typ": typ, "jahr": 2000, "genres": ["Comedy" if i % 2 else "Komödie"],
                "fsk": "", "rating": 9.9 - i * 0.03, "laufzeit_min": 90,
                "imdb": "", "tmdb": "", "video_codec": "", "audio_codec": "",
                "bild_tag": "", "hinzugefuegt": "2026-01-01T00:00:00.0000000Z",
                "position_s": 0, "gesehen": False})
    alt_lesen, alt_merk = filme.katalog_lesen, filme.merkliste_lesen
    alt_http, alt_meta, alt_keys = filme._http, filme._meta_cache, filme._meta_keys
    try:
        filme.katalog_lesen = lambda: {"stand": 0, "server_version": "?", "eintraege": eintraege}
        filme.merkliste_lesen = lambda profil="standard": []
        filme._meta_cache = lambda: {}
        filme._meta_keys = lambda: {"tmdb": "", "omdb": ""}   # nie Besitzer-Schlüsselbund (Prüfung Runde 3)
        filme._http = lambda *a, **k: (_ for _ in ()).throw(AssertionError("kein Netz"))
        g = filme.reihen()["genres"]
    finally:
        filme.katalog_lesen, filme.merkliste_lesen = alt_lesen, alt_merk
        filme._http, filme._meta_cache, filme._meta_keys = alt_http, alt_meta, alt_keys

    assert "Comedy" not in g, "englische und deutsche Schreibweise wurden nicht zusammengeführt"
    assert "Komödie" in g, f"erwartete Reihe 'Komödie', bekam {list(g)}"
    reihe = g["Komödie"]
    filme_ = [e for e in reihe if e["typ"] == "film"]
    serien = [e for e in reihe if e["typ"] == "serie"]
    assert len(filme_) == filme.GENRE_JE_TYP and len(serien) == filme.GENRE_JE_TYP, (
        f"je Typ muss gedeckelt werden, bekam {len(filme_)} Filme / {len(serien)} Serien — "
        "sonst halbiert der Typ-Filter der Oberfläche jede Reihe")
    # Die BESTEN müssen drin sein, nicht die alphabetisch ersten
    noten = [e["rating"] for e in reihe]
    assert min(noten) > 6.0, f"schwache Titel in der Reihe (min {min(noten):.2f}) — wird noch alphabetisch geschnitten?"
    assert reihe[0]["rating"] == max(noten), "Reihe ist nicht nach Score sortiert"


def test_tv_suche_durchsucht_den_ganzen_katalog():
    """Die TV-Suche darf nicht im Reihen-Ausschnitt suchen (Befund 13.08.2026).

    Gemessen: der Korpus kam aus top+neu+genres und deckte 1864 von 4885 Titeln
    ab. „tatort" fand 0 von 1, „matrix" 1 von 4. Wer seinen Film nicht findet,
    wünscht ihn über Jellyseerr nochmal — obwohl er auf den Film-Server liegt."""
    quelle = _oberflaeche_html()
    i = quelle.index("if(tvTab==='suche')")
    block = quelle[i:i + 1400]
    assert "tvKatalog||" in block, \
        "Such-Korpus muss den vollen tvKatalog nutzen (Reihen nur als Übergang beim Laden)"
    assert "tvKatalogLaden()" in block, "Suche muss den Katalog nachladen, wenn er fehlt"


def test_ausfall_ist_in_der_oberflaeche_sichtbar():
    """Beide Ansichten zeigen einen Ausfall — und schweigen, wenn alles gut ist.

    Sieben Tage lang (06.–13.08.2026) zeigte der Fernsehmodus eine völlig
    normale Netflix-Oberfläche, während der Film-Server mit 403 antwortete; der
    Filme-Tab zeigte nur ein graues Datum ohne jede Alterswarnung. Ein alter
    Spiegel sah exakt aus wie ein frischer.

    Calm-Design (der Besitzer) heißt „nur bei Handlungsbedarf anzeigen" — hier geprüft in
    BEIDE Richtungen: ein einzelner Fehlversuch bei frischem Spiegel bleibt
    still, ein gerissener 6-Stunden-Rhythmus nicht."""
    quelle = _oberflaeche_html()
    assert "function filmWarnung" in quelle
    i = quelle.index("function filmWarnung")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "z.zugang" in block, "fehlender Zugang muss anders klingen als ein Ausfall"
    assert "8*3600" in block, "ein einzelner Fehlversuch darf nicht schon warnen"
    assert "24*3600" in block, "ein veralteter Spiegel ohne Fehler braucht einen Hinweis"
    # Beide Anzeige-Orte holen den Zustand und nutzen dieselbe Funktion (eine Quelle)
    i = quelle.index("async function tvLaden")
    assert "/api/filme/zustand" in quelle[i:_funktionsende(quelle, i)], \
        "Fernsehmodus lädt den Zustand nicht"
    i = quelle.index("function tvKopfMalen")
    assert "filmWarnung(" in quelle[i:_funktionsende(quelle, i)], \
        "Fernsehmodus zeigt die Warnung nicht"
    i = quelle.index("async function filmeLaden")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "filmWarnung(" in block and "/api/filme/zustand" in block, \
        "Filme-Fenster zeigt die Warnung nicht"
    assert "/api/filme/katalog" not in block, \
        "der Stand darf nicht mehr den ganzen 2,4-MB-Katalog laden"
    assert "#tv-warnung{" in quelle, "die Warnung braucht ein sichtbares Aussehen"


def test_esc_ist_attribut_sicher():
    """esc() muss Anführungszeichen maskieren — Titel sind FREMDE Daten.

    Gefunden 13.08.2026: `textContent→innerHTML` maskiert < > &, aber keine
    Anführungszeichen. In `title="${esc(t)}"` bricht ein " aus dem Attribut aus.
    Kein Grenzfall — die echte Bibliothek enthält »Der Fall "Air Cocaine" -
    Schmuggler in 10000 Meter Höhe«; im Browser gemessen zerfiel das Tag damit
    in ACHT fremde Attribute (air, cocaine", schmuggler …) und der Tooltip
    endete nach »Der Fall «. Mit einem präparierten Titel landete `onmouseover`
    als echtes Event-Attribut im DOM: ausführbarer Code aus einem Filmtitel.
    Die Titel kommen von einem Server, den der Besitzer nicht kontrolliert.

    Zusätzlich die BAUFORM (Lehrbuch: nicht nur den Einzelfall prüfen): In
    JS-Strings innerhalb von Attributen — `onclick="tvInfo('${esc(x)}')"` —
    darf nur eine ID stehen, nie ein Titel. Dort greift eine zweite Auswertung
    (HTML entschlüsselt &#39; zurück zu ', das den JS-String bricht), gegen die
    HTML-Maskierung allein nicht schützt."""
    import re as _re
    quelle = _oberflaeche_html()
    i = quelle.index("function esc(t)")
    block = quelle[i:i + 400]
    assert "&quot;" in block and "&#39;" in block, \
        "esc() maskiert keine Anführungszeichen — Attribute sind ausbrechbar"

    js_in_attribut = _re.findall(r"on[a-z]+=\"[^\"]*'\$\{esc\(([^)]*)\)\}'", quelle)
    erlaubt = _re.compile(r"(^|\.)(id|fid|key|sid)$")
    verdaechtig = [a for a in js_in_attribut if not erlaubt.search(a.strip())]
    assert not verdaechtig, (
        "In einem JS-String innerhalb eines Attributs steht etwas anderes als eine ID: "
        f"{verdaechtig} — dort wird zweimal ausgewertet, HTML-Maskierung reicht nicht.")


def test_fehler_objekt_gilt_nie_als_meta():
    """`{"fehler": …}` ist in JS wahr — der Player darf darauf nicht weiterlaufen.

    Genau daran hingen bis 13.08.2026 alle Serien-Folgen: leerer Titel, tote
    Zeitleiste, schwerster Transcode. Die Info-Seite prüfte `d.fehler` schon
    richtig, `filmePlay` und der Hero nicht."""
    quelle = _oberflaeche_html()
    i = quelle.index("async function filmePlay")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "meta.fehler" in block, "filmePlay hält ein Fehler-Objekt für gültige Meta"
    i = quelle.index("tvHeroDaten=d;")
    assert "!a.fehler" in quelle[i - 400:i], "der Hero übernimmt ein Fehler-Objekt als Meta"


def test_medientasten_steuern_den_player_auch_im_hintergrund():
    """Die Medientasten der Tastatur steuern SyncYouTube systemweit.

    Gemessen am 23.09.2026 an der laufenden Oberfläche: `mediaSession.metadata`
    war `null` und `playbackState` stand auf `none` — Windows kannte SyncYouTube
    also gar nicht als Medienquelle. Folge: Läuft nebenbei Spotify, gewinnt
    Spotify jeden Tastendruck, und „Titel weiter/zurück" wirkte NIE, auch nicht
    im Vordergrund. Der Grund ist eine Eigenheit des Webs: Medientasten kommen
    nicht als normale Tastendrücke in der Seite an, sie sind ausschließlich über
    die Media Session API erreichbar. Play/Pause ist die Ausnahme, die Chrome
    für jedes spielende Medienelement selbst übernimmt.

    Geprüft wird das ERGEBNIS (welche Aktion hängt an welchem Handler), nicht
    die bloße Erwähnung der API."""
    quelle = _oberflaeche_html()
    assert "navigator.mediaSession" in quelle, \
        "ohne Media Session API erreichen die Medientasten die Seite nie"

    # Jeder Handler muss die RICHTIGE Weiche rufen. Seit 23.09.2026 (Film-Player
    # + Gerät VLC) laufen alle über dieselbe Weiche; WOHIN sie im Musik-, Film-
    # und VLC-Fall führt, prüft test_medientasten_verhalten.py durch echtes
    # Ausführen (u. a. nexttrack -> playerNext, solange kein Film offen ist).
    i = quelle.index("function medienTastenAnmelden")
    block = quelle[i:_funktionsende(quelle, i)]
    for aktion, funktion in (("nexttrack", "_msWeiter"),
                             ("previoustrack", "_msZurueck"),
                             ("play", "_msPlay"),
                             ("pause", "_msPause"),
                             ("stop", "_msPause"),
                             ("seekto", "medienSpringe")):
        j = block.find("'" + aktion + "'")
        assert j > 0, f"kein Handler für '{aktion}'"
        assert funktion in block[j:j + 200], \
            f"Handler '{aktion}' ruft nicht {funktion}"

    # Metadaten müssen beim TITELWECHSEL gesetzt werden, nicht einmalig
    i = quelle.index("function renderPlayerMedia")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "medienInfoSetzen(" in block, \
        "ohne Aufruf im Titelwechsel zeigt Windows dauerhaft den ersten Titel"

    # Titel, Interpret und Cover gehören ins Windows-Overlay
    i = quelle.index("function medienInfoSetzen")
    block = quelle[i:_funktionsende(quelle, i)]
    for feld in ("title", "artist", "artwork"):
        assert feld in block, f"Metadaten ohne {feld}"
    assert "x.kuenstler" in block and "x.uploader" in block, \
        "Interpret: Künstler-Feld mit Kanal als Rückfall (wie in der Bibliothek)"
    assert "/api/cover?id=" in block, "Cover fehlt im Overlay"

    # Der Zustand muss Windows folgen, sonst zeigt das Overlay Play, wenn pausiert ist
    i = quelle.index("function renderPlayerMedia")
    block = quelle[i:_funktionsende(quelle, i)]
    assert "medienZustand('playing')" in block or "medienZustand(" in block, \
        "playbackState wird nie gepflegt"


if __name__ == "__main__":
    # Prüfweg ist pytest (Fixtures, Wachen aus conftest.py). Der Direkt-Lauf
    # übergibt deshalb an pytest und fährt ALLE Tests dieser Datei; weitere
    # Argumente gehen mit (z. B. -k name). Bis zur Gesamtprüfung Gruppe 7 lief
    # hier ein eigener Runner mitten in der Datei: Er sah nur die Tests vor sich
    # (25.09.2026: 59 von 213) und hatte die Wachen der conftest nicht.
    import pytest
    sys.exit(pytest.main([os.path.abspath(__file__), "-p", "no:cacheprovider", *sys.argv[1:]]))
