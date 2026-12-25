# -*- coding: utf-8 -*-
"""Gelöschte und entfernte Titel bleiben als Erinnerung (JN58).

Vorgabe 29.09.2026 (E34), wörtlich: „Aus Playlist entfernen löscht keinen Titel
von der Platte, endgültiges Löschen ist ok, in beidem bauen. Doch in der Historie
soll erkennbar sein, dass wir diese Datei mal hatten.“ Dazu die Absicht dahinter:
Gelöschtes taucht nicht wieder auf. Umfang (EV39): nur diese zwei Wege, kein
Abo-Aufräumen.

Zwei Gründe, zwei Bedeutungen (wie in SyncFindus, `datei_gedaechtnis`):
  geloescht  in den Papierkorb gelegt: „Neues entdecken“ schlägt den Titel nicht
             mehr vor.
  playlist   nur aus einer Playlist genommen: ein Eintrag im Verlauf, keine Sperre.
"""
import json
import os
import sys

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import titel_gedaechtnis as tg  # noqa: E402
import youtube_app as app  # noqa: E402
from test_medientasten_verhalten import _js_funktion, _lauf, _pc, _pc_helfer  # noqa: E402
from test_zugang_und_vertrauen import _anfrage  # noqa: E402

LIED = "abcDEF12345"


@pytest.fixture
def lied(tmp_path, monkeypatch):
    """Ein Titel in der Bibliothek samt Datei; der Papierkorb ist eine Attrappe."""
    datei = tmp_path / "Lied.mp3"
    datei.write_bytes(b"x" * 2048)
    weg = []

    def in_den_korb(pfad):
        weg.append(pfad)
        os.remove(pfad)
        return "papierkorb"
    monkeypatch.setattr(app, "_rueckholbar_entfernen", in_den_korb)
    app._geladen[LIED + "|audio"] = {"name": "Lied.mp3", "titel": "Ein Lied", "uploader": "Die Band",
                                     "groesse": 2048, "pfad": str(datei), "qualitaet": "audio"}
    return weg


def _loeschen(key):
    return _anfrage("/api/biblio", methode="POST", rumpf={"id": key, "art": "loeschen"},
                    kopf={"Host": "127.0.0.1:8776"})


# ---------------------------------------------------------------- merken

def test_geloeschter_titel_bleibt_als_erinnerung(lied):
    _loeschen(LIED + "|audio")
    assert lied, "die Datei ging in den Papierkorb"
    assert LIED + "|audio" not in app._geladen
    (z,) = app._entfernt
    assert (z["id"], z["titel"], z["kanal"], z["grund"]) == (LIED, "Ein Lied", "Die Band", "geloescht")
    assert z["datei"] == "Lied.mp3" and z["groesse"] == 2048 and z["ts"] > 0


def test_die_erinnerung_steht_als_textdatei_auf_der_platte(lied):
    _loeschen(LIED + "|audio")
    with open(app.ENTFERNT_PFAD, encoding="utf-8") as f:
        assert "Ein Lied" in f.read()
    assert app._json_laden(app.ENTFERNT_PFAD, []) == app._entfernt


def test_aus_playlist_genommen_steht_im_verlauf_und_die_datei_bleibt(lied):
    app._playlists.append({"id": "p1", "name": "Rock", "items": [LIED + "|audio"], "ts": 1})
    app.playlist_aktion({"art": "remove", "id": "p1", "key": LIED + "|audio"})
    assert not lied and LIED + "|audio" in app._geladen, "Datei und Bibliothek bleiben"
    (z,) = app._entfernt
    assert (z["grund"], z["playlist"], z["titel"]) == ("playlist", "Rock", "Ein Lied")


def test_was_nicht_in_der_liste_war_erzeugt_keinen_eintrag(lied):
    app._playlists.append({"id": "p1", "name": "Rock", "items": [], "ts": 1})
    app.playlist_aktion({"art": "remove", "id": "p1", "key": LIED + "|audio"})
    assert app._entfernt == []


def test_abo_aufraeumen_merkt_nichts(lied):
    """EV39: Das Löschen eines Abos samt Videos läuft über `_datei_loeschen` und
    gehört nicht zum bestätigten Umfang."""
    app._datei_loeschen(LIED + "|audio")
    assert lied and app._entfernt == []


def test_ein_geloeschter_ausschnitt_ist_kein_geloeschter_titel(lied, tmp_path):
    clip = tmp_path / "Clip.mp3"
    clip.write_bytes(b"x" * 2048)
    app._geladen[LIED + "|clip0a1b2c"] = {"name": "Clip.mp3", "titel": "Ein Lied (Ausschnitt)",
                                          "pfad": str(clip), "groesse": 2048}
    _loeschen(LIED + "|clip0a1b2c")
    assert lied and app._entfernt == []


def test_eine_von_zwei_fassungen_geloescht_der_titel_ist_noch_da(lied, tmp_path):
    """Video und Tonspur desselben Titels: Wer eine Fassung löscht, hat ihn noch."""
    video = tmp_path / "Lied.mp4"
    video.write_bytes(b"x" * 2048)
    app._geladen[LIED + "|beste"] = {"name": "Lied.mp4", "titel": "Ein Lied", "pfad": str(video),
                                     "groesse": 2048, "qualitaet": "beste"}
    _loeschen(LIED + "|audio")
    assert lied and app._entfernt == []
    _loeschen(LIED + "|beste")
    assert [z["datei"] for z in app._entfernt] == ["Lied.mp4"], "erst mit der letzten ist er weg"


def test_scheitert_das_merken_wird_trotzdem_geloescht(lied, monkeypatch):
    """Der Verlauf ist Beiwerk: Ein Schreibfehler dort darf das Löschen nicht
    halb fertig stehen lassen (Datei weg, Eintrag noch da)."""
    echt = app._json_speichern

    def kaputt(pfad, daten):
        if pfad == app.ENTFERNT_PFAD:
            raise OSError("Platte voll")
        return echt(pfad, daten)
    monkeypatch.setattr(app, "_json_speichern", kaputt)
    _loeschen(LIED + "|audio")
    assert LIED + "|audio" not in app._geladen
    assert app._json_laden(app.GELADEN_PFAD, None) == {}


# ---------------------------------------------------------------- nicht wieder vorschlagen

def _entdecken(monkeypatch):
    app._geladen["seedA000001|audio"] = {"name": "a.mp3", "uploader": "X"}
    monkeypatch.setattr(app, "_abo_flach", lambda url, limit=60, mit_cookies=True: {"entries": [
        {"id": LIED, "title": "Ein Lied"}, {"id": "neuFund0001", "title": "Neu"}]})
    return app.entdecken("", seeds=1, je_seed=5)


def test_entdecken_schlaegt_geloeschtes_nicht_wieder_vor(lied, monkeypatch):
    _loeschen(LIED + "|audio")
    d = _entdecken(monkeypatch)
    assert [f["id"] for f in d["funde"]] == ["neuFund0001"]
    assert d["ausgeblendet"] == 1, "die Oberfläche sagt, dass etwas fehlt"


def test_nur_aus_der_playlist_genommen_sperrt_nicht(lied, monkeypatch):
    app._entfernt.append({"id": LIED, "titel": "Ein Lied", "grund": "playlist", "ts": 1})
    del app._geladen[LIED + "|audio"]
    d = _entdecken(monkeypatch)
    assert LIED in [f["id"] for f in d["funde"]] and d["ausgeblendet"] == 0


def test_kunst_ids_importierter_dateien_sperren_nichts():
    assert tg.gesperrt([{"id": "lokal-abcdef12345", "grund": "geloescht"},
                        {"id": LIED, "grund": "geloescht"}, "Müll", {"grund": "geloescht"}]) == {LIED}


# ---------------------------------------------------------------- Verlauf zeigen

def test_verlauf_neueste_zuerst_mit_stand(lied):
    app._entfernt[:] = [{"id": "alt00000001", "titel": "Alt", "grund": "geloescht", "ts": 10},
                        {"id": LIED, "titel": "Ein Lied", "grund": "geloescht", "ts": 20}]
    status, _k, roh = _anfrage("/api/entfernte_titel", kopf={"Host": "127.0.0.1:8776"})
    assert status == 200
    d = json.loads(roh)
    assert [z["titel"] for z in d["items"]] == ["Ein Lied", "Alt"]
    assert [z["da"] for z in d["items"]] == [True, False], "wieder geladene Titel sind erkennbar"
    assert [z["holbar"] for z in d["items"]] == [False, True]


def test_importierte_datei_ist_nicht_holbar():
    (z,) = tg.verlauf([{"id": "lokal-abcdef12345", "grund": "geloescht", "ts": 1}], set())
    assert z["holbar"] is False, "keine YouTube-Adresse, nichts neu zu laden"


def test_verlauf_nur_am_pc():
    assert ("GET", "/api/entfernte_titel") in app.NUR_PC


def test_kaputte_datei_bringt_den_start_nicht_um():
    assert tg.lesbar({"keine": "liste"}) == [] and tg.lesbar(None) == []


VERLAUF_JS = [
    "function esc(t){return String(t==null?'':t);} const _sp=[];",
    "function toast(t){_sp.push(t);} async function laden(){}",
]


def test_fenster_nennt_titel_grund_und_laedt_auf_wunsch_neu(tmp_path):
    q = _pc()
    (e,) = _lauf(
        tmp_path, *VERLAUF_JS, _js_funktion(q, "entfernteZeile"),
        "aus({weg:entfernteZeile({id:'abcDEF12345',titel:'Ein Lied',kanal:'Die Band',grund:'geloescht',ts:1766700000,da:false,holbar:true}),"
        " liste:entfernteZeile({id:'abcDEF12345',titel:'B',grund:'playlist',playlist:'Rock',ts:1766700000,da:true}),"
        " fremd:entfernteZeile({id:'lokal-abc',titel:'C',grund:'geloescht',ts:1766700000,da:false})});")
    assert "Ein Lied" in e["weg"] and "Die Band" in e["weg"] and "gelöscht" in e["weg"]
    assert "entfernteHolen(" in e["weg"], "zurückholen heißt: neu laden"
    assert "aus „Rock“" in e["liste"] and "entfernteHolen(" not in e["liste"], "die Datei ist noch da"
    assert "entfernteHolen(" not in e["fremd"], "eine importierte Datei hat keine YouTube-Adresse"


def test_neu_laden_reiht_den_titel_ein(tmp_path):
    q = _pc()
    (e,) = _lauf(
        tmp_path, *VERLAUF_JS,
        "globalThis.fetch=async(url,o)=>{_sp.push([url,o&&o.body]); return {ok:true,status:200,json:async()=>({ok:true})};};",
        *_pc_helfer(), _js_funktion(q, "entfernteHolen"),
        "const _k={textContent:'⬇',disabled:false,dataset:{vid:'abcDEF12345'}};",
        "await entfernteHolen(_k,'abcDEF12345'); aus({sp:_sp,zu:_k.disabled});")
    assert e["sp"][0][0] == "/api/add" and "watch?v=abcDEF12345" in e["sp"][0][1] and e["zu"] is True
