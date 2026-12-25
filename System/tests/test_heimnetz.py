# -*- coding: utf-8 -*-
"""„Im Heimnetz freigeben…“ am QR-Code (Entscheide 25.09.2026, gebaut 25.12.2026).

Anlass: Der QR-Code war abfotografiert, und am Handy passierte nichts, weil die
Windows-Firewall SyncYouTube im privaten Netz nicht durchließ. Dazu: Der QR-Code
erscheint erst, wenn der Server wirklich im WLAN lauscht.

Kein Test fasst die echte Firewall an: nicht lesen, nicht schreiben, keine
Admin-Abfrage. Die vier Stellen, die Windows berühren, sperrt die conftest
(`_keine_echte_firewall`); hier stehen Attrappen davor.
"""
import json
import os
import re
import sys

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import heimnetz as hn  # noqa: E402
import youtube_app as app  # noqa: E402
from test_medientasten_verhalten import _js_funktion, _lauf, _pc, _pc_helfer  # noqa: E402
from test_zugang_und_vertrauen import _anfrage  # noqa: E402

PROG = r"C:\Programme\SyncYouTube.exe"
PC = {"Host": "127.0.0.1:8776"}


def regel(**kw):
    return dict({"name": "R", "erlaubt": True, "profile": hn.PRIVAT, "protokoll": 6, "ports": "8776",
                 "programm": PROG, "dienst": "", "paket": "", "besitzer": "", "ferne": "*", "gesichert": 0}, **kw)


def stand(*regeln, **kw):
    return dict({"an": True, "alles_zu": False, "offen": False, "regeln": list(regeln)}, **kw)


def urteil(*regeln, profil=hn.PRIVAT, **kw):
    return hn.bewerten(stand(*regeln, **kw), profil, PROG, 8776)


# ---------------------------------------------------------------- Bewertung

def test_ohne_regel_ist_gesperrt():
    assert urteil() == ("gesperrt", "")


@pytest.mark.parametrize("abweichung", [
    {}, {"protokoll": 256, "ports": ""}, {"ports": "*"}, {"ports": "80, 8000-9000"}, {"programm": ""},
    {"programm": PROG.upper()}, {"ferne": "LocalSubnet"}, {"profile": 0x7FFFFFFF}])
def test_passende_regel_gibt_frei(abweichung):
    assert urteil(regel(**abweichung)) == ("frei", "")


@pytest.mark.parametrize("abweichung", [
    {"profile": hn.OEFFENTLICH},             # genau der Anlass: nur für Öffentlich freigegeben
    {"protokoll": 17}, {"ports": "8778"}, {"ports": "80,443"}, {"ports": "RPC"}, {"programm": r"C:\x\python.exe"},
    {"dienst": "Dnscache"}, {"paket": "S-1-15-2-1"}, {"ferne": "192.168.1.5"}, {"gesichert": 1}])
def test_unpassende_regel_gibt_nicht_frei(abweichung):
    assert urteil(regel(**abweichung)) == ("gesperrt", "")


def test_regeln_von_store_apps_geben_uns_nicht_frei():
    """Gemessen 25.12.2026: 30 solche Regeln auf einem gewöhnlichen PC, jedes
    Protokoll, jede Gegenstelle, ohne Programm. Die Schnittstelle nennt weder Paket
    noch Programm, nur den Besitzer. Ohne diese Unterscheidung hieße es immer „frei“."""
    app_regel = regel(programm="", protokoll=256, ports="", besitzer="S-1-5-21-1-2-3-1001")
    assert urteil(app_regel) == ("gesperrt", "")
    assert urteil(regel(besitzer="S-1-5-21-1-2-3-1001")) == ("frei", ""), "mit Programm zählt sie"


def test_sperr_regel_gewinnt_immer_und_wird_benannt():
    assert urteil(regel(), regel(name="pythonw.exe", erlaubt=False)) == ("sperrregel", "pythonw.exe")


def test_sperr_regel_fuer_ein_anderes_profil_zaehlt_nicht():
    assert urteil(regel(), regel(erlaubt=False, profile=hn.OEFFENTLICH)) == ("frei", "")


def test_firewall_aus_offen_oder_alles_zu():
    assert urteil(an=False) == ("frei", "")
    assert urteil(offen=True) == ("frei", "")
    assert urteil(regel(), alles_zu=True) == ("alles_zu", "")


# ---------------------------------------------------------------- Lage

def _windows(monkeypatch, profil, *regeln, **kw):
    monkeypatch.setattr(hn, "_netzprofil", lambda ip: profil)
    monkeypatch.setattr(hn, "_firewall_lesen", lambda p: stand(*regeln, **kw))
    monkeypatch.setattr(hn, "programm", lambda: PROG)


def test_oeffentliches_netz_wird_nie_geoeffnet_sondern_gemeldet(monkeypatch):
    _windows(monkeypatch, hn.OEFFENTLICH)
    assert hn.lage("192.168.1.2", 8776)["zustand"] == "oeffentlich"
    _windows(monkeypatch, hn.OEFFENTLICH, regel(profile=hn.OEFFENTLICH))
    assert hn.lage("192.168.1.2", 8776)["zustand"] == "frei", "wer schon durchkommt, bekommt keinen Hinweis"


def test_firmennetz_und_unbekanntes(monkeypatch):
    _windows(monkeypatch, hn.DOMAENE)
    assert hn.lage("10.0.0.2", 8776)["zustand"] == "firmennetz"
    _windows(monkeypatch, None)
    assert hn.lage("10.0.0.2", 8776)["zustand"] == "unbekannt"

    def kaputt(_ip):
        raise OSError("COM")
    monkeypatch.setattr(hn, "_netzprofil", kaputt)
    assert hn.lage("10.0.0.2", 8776)["zustand"] == "unbekannt", "im Zweifel kein falscher Alarm"


# ---------------------------------------------------------------- die eine Regel

def test_die_regel_ist_so_eng_wie_beschlossen():
    r = hn.soll(PROG, 8776, "25.12.2026")
    assert r["name"] == "SyncYouTube Heimnetz (TCP 8776)" and r["gruppe"] == "SyncYouTube"
    assert (r["programm"], r["protokoll"], r["ports"]) == (PROG, 6, "8776")
    assert (r["profile"], r["ferne"]) == (hn.PRIVAT, "LocalSubnet")
    assert "25.12.2026" in r["beschreibung"]
    assert hn.bewerten(stand(r | {"erlaubt": True, "dienst": "", "paket": "", "besitzer": "", "gesichert": 0}),
                       hn.PRIVAT, PROG, 8776) == ("frei", ""), "die eigene Regel heilt den Befund"


def test_schalter_legt_genau_diese_regel_an_und_endet(monkeypatch):
    geschrieben = []
    monkeypatch.setattr(hn, "_regel_schreiben", geschrieben.append)
    monkeypatch.setattr(hn, "programm", lambda: PROG)
    monkeypatch.setattr(sys, "argv", ["SyncYouTube.exe", hn.SCHALTER, "8776"])
    with pytest.raises(SystemExit) as e:
        hn.nur_freigeben()
    assert e.value.code == 0 and [r["name"] for r in geschrieben] == ["SyncYouTube Heimnetz (TCP 8776)"]


@pytest.mark.parametrize("rest", [[], ["0"], ["70000"], ["8776;calc"], ["-1"]])
def test_schalter_nimmt_nur_einen_echten_port(monkeypatch, rest):
    monkeypatch.setattr(sys, "argv", ["SyncYouTube.exe", hn.SCHALTER, *rest])
    with pytest.raises(SystemExit) as e:
        hn.nur_freigeben()                              # _regel_schreiben ist gesperrt: ein Aufruf fiele auf
    assert e.value.code == 2


def test_ohne_schalter_geht_der_start_weiter(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["SyncYouTube.exe", "--no-tray"])
    assert hn.nur_freigeben() is None


def test_aufruf_mit_adminrechten_als_exe_und_als_quellstart(monkeypatch):
    gerufen = []
    monkeypatch.setattr(hn, "_erhoeht_ausfuehren", lambda d, a: gerufen.append((d, a)) or 0)
    monkeypatch.setattr(hn, "programm", lambda: r"C:\Python\pythonw.exe")
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert hn.freigeben(8776) == "ok"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", PROG)
    assert hn.freigeben(8776) == "ok"
    (quell, qa), (exe, ea) = gerufen
    assert quell == r"C:\Python\pythonw.exe" and "heimnetz.py" in qa and qa.endswith(hn.SCHALTER + " 8776")
    assert (exe, ea) == (PROG, hn.SCHALTER + " 8776")


@pytest.mark.parametrize("code,erwartet", [(0, "ok"), (None, "abgelehnt"), (1, "fehler")])
def test_antwort_auf_die_admin_abfrage(monkeypatch, code, erwartet):
    monkeypatch.setattr(hn, "_erhoeht_ausfuehren", lambda d, a: code)
    monkeypatch.setattr(hn, "programm", lambda: PROG)
    assert hn.freigeben(8776) == erwartet


# ---------------------------------------------------------------- Routen

def _get(pfad):
    status, _k, roh = _anfrage(pfad, kopf=PC)
    return status, json.loads(roh)


@pytest.fixture
def im_wlan(monkeypatch):
    monkeypatch.setitem(app.CFG, "fernsteuerung", True)
    monkeypatch.setitem(app.CFG, "fernsteuerung_code", "ABCDEFGHJK")
    monkeypatch.setattr(app, "_lan_ip", lambda: "192.168.1.2")
    monkeypatch.setattr(app, "_lauscht_an", "0.0.0.0")


def test_adresse_erst_wenn_der_server_im_wlan_lauscht(monkeypatch, im_wlan):
    assert app.fernsteuerung_info()["url"] == "http://192.168.1.2:8776/m"
    assert _get("/api/geraete")[1]["lauscht"] is True
    monkeypatch.setattr(app, "_lauscht_an", "127.0.0.1")
    f = app.fernsteuerung_info()
    assert f["aktiv"] is True and f["lauscht"] is False and f["url"] == ""
    assert _get("/api/geraete")[1]["lauscht"] is False
    assert _anfrage("/api/geraet_qr", kopf=PC)[0] == 409, "kein QR-Code auf eine tote Adresse"


def test_lage_route(monkeypatch, im_wlan):
    monkeypatch.setattr(hn, "lage", lambda ip, port: {"zustand": "gesperrt", "regel": "", "wo": (ip, port)})
    status, d = _get("/api/heimnetz")
    assert status == 200 and d["zustand"] == "gesperrt" and d["wo"] == ["192.168.1.2", 8776]


def test_lage_wird_ohne_wlan_gar_nicht_erst_gelesen(monkeypatch, im_wlan):
    monkeypatch.setattr(app, "_lauscht_an", "127.0.0.1")
    assert _get("/api/heimnetz")[1]["zustand"] == "unbekannt"      # hn._firewall_lesen ist gesperrt


def test_freigeben_route_liest_danach_neu(monkeypatch, im_wlan):
    monkeypatch.setattr(hn, "freigeben", lambda port: "ok")
    monkeypatch.setattr(hn, "lage", lambda ip, port: {"zustand": "frei", "regel": ""})
    status, _k, roh = _anfrage("/api/heimnetz_freigeben", methode="POST", rumpf={}, kopf=PC)
    assert status == 200 and json.loads(roh) == {"ergebnis": "ok", "zustand": "frei", "regel": ""}


def test_eine_probe_fragt_nie_nach_adminrechten(monkeypatch, im_wlan):
    monkeypatch.setattr(app, "TESTMODUS", True)
    status, _k, roh = _anfrage("/api/heimnetz_freigeben", methode="POST", rumpf={}, kopf=PC)
    assert status == 200 and json.loads(roh)["ergebnis"] == "fehler"   # hn._erhoeht_ausfuehren ist gesperrt


def test_neustart_route_startet_neu_ohne_zweiten_browser_tab(monkeypatch):
    gerufen, uhr = [], []
    monkeypatch.setattr(app.neustart, "neu_starten", gerufen.append)
    monkeypatch.setattr(app.Q, "speichern", lambda: None)
    monkeypatch.setattr(app.sys, "argv", ["youtube_app.py"])
    monkeypatch.setattr(app.sys, "frozen", False, raising=False)
    monkeypatch.setattr(app, "_neustart_geplant", False)

    class Uhr:
        def __init__(self, sek, was):
            uhr.append(sek)
            self.was = was

        def start(self):
            self.was()
    monkeypatch.setattr(app.threading, "Timer", Uhr)
    for _ in range(2):                                   # Doppelklick: trotzdem ein Neustart
        assert _anfrage("/api/neustart", methode="POST", rumpf={}, kopf=PC)[0] == 200
    assert gerufen == [[sys.executable, "youtube_app.py", "--no-browser"]]
    assert uhr and uhr[0] > 0, "erst antworten, dann neu starten"


def test_alles_nur_am_pc():
    for r in (("GET", "/api/heimnetz"), ("POST", "/api/heimnetz_freigeben"), ("POST", "/api/neustart")):
        assert r in app.NUR_PC, r


# ---------------------------------------------------------------- Oberfläche

GRUND = [
    "function esc(t){return String(t==null?'':t);} const _sp=[]; let NUR_FERN=false;",
    "function toast(t){_sp.push(t);} async function laden(){} function fernInfoMalen(){}",
]


def _dialog(tmp_path, geraete, lage):
    q = _pc()
    (e,) = _lauf(
        tmp_path, *GRUND,
        "_els['gerdlg-body']={innerHTML:''}; _els['heimnetz']={innerHTML:''};",
        "globalThis.fetch=async(url)=>{_sp.push(url); return {ok:true,status:200,json:async()=>url==='/api/geraete'?"
        + json.dumps(geraete) + ":url==='/api/heimnetz'?" + json.dumps(lage) + ":{items:[]}};};",
        *_pc_helfer(), _js_funktion(q, "heimnetzHinweis"), _js_funktion(q, "heimnetzPruefen"),
        _js_funktion(q, "geraeteMalen"),
        "await geraeteMalen(); await new Promise(r=>setTimeout(r,20));",
        "aus({html:_els['gerdlg-body'].innerHTML, hinweis:_els['heimnetz'].innerHTML, sp:_sp});")
    return e


def test_qr_code_erst_wenn_erreichbar(tmp_path):
    e = _dialog(tmp_path, {"items": [], "url": "http://x/koppeln", "wlan": True, "lauscht": False}, {})
    assert "geraet_qr" not in e["html"] and "http://x/koppeln" not in e["html"]
    assert "appNeustart()" in e["html"] and "Neustart" in e["html"]
    assert "/api/heimnetz" not in e["sp"], "ohne Lauschen gibt es nichts zu prüfen"


def test_kein_hinweis_wenn_alles_frei_oder_unklar(tmp_path):
    for zustand in ("frei", "unbekannt"):
        e = _dialog(tmp_path, {"items": [], "url": "http://x/koppeln", "wlan": True, "lauscht": True},
                    {"zustand": zustand, "regel": ""})
        assert "geraet_qr" in e["html"] and e["hinweis"] == "", (zustand, e)


def test_hinweis_und_knopf_nur_wenn_es_klemmt(tmp_path):
    e = _dialog(tmp_path, {"items": [], "url": "http://x/koppeln", "wlan": True, "lauscht": True},
                {"zustand": "gesperrt", "regel": ""})
    assert "Dein Handy kommt vermutlich nicht durch: Die Windows-Firewall lässt SyncYouTube im Heimnetz nicht zu." \
        in e["hinweis"]
    assert "Im Heimnetz freigeben…" in e["hinweis"] and "heimnetzFreigeben(" in e["hinweis"]


@pytest.mark.parametrize("zustand,text", [
    ("oeffentlich", "Windows stuft dieses Netz als öffentlich ein, bitte auf Privat stellen"),
    ("sperrregel", "pythonw.exe"), ("alles_zu", "alle eingehenden"), ("firmennetz", "Firmennetz")])
def test_wo_der_knopf_nichts_hilft_steht_nur_der_grund(tmp_path, zustand, text):
    e = _dialog(tmp_path, {"items": [], "url": "http://x/koppeln", "wlan": True, "lauscht": True},
                {"zustand": zustand, "regel": "pythonw.exe"})
    assert text in e["hinweis"] and "heimnetzFreigeben(" not in e["hinweis"], e


def test_knopf_meldet_das_ergebnis_ehrlich(tmp_path):
    q = _pc()
    texte = []
    for antwort in ({"ergebnis": "ok", "zustand": "frei"}, {"ergebnis": "ok", "zustand": "gesperrt"},
                    {"ergebnis": "abgelehnt", "zustand": "gesperrt"}, {"ergebnis": "fehler", "zustand": "gesperrt"}):
        (e,) = _lauf(
            tmp_path, *GRUND, "_els['heimnetz']={innerHTML:''};",
            "globalThis.fetch=async(url,o)=>{_sp.push(url); return {ok:true,status:200,json:async()=>("
            + json.dumps(antwort) + ")};};",
            *_pc_helfer(), _js_funktion(q, "heimnetzHinweis"), _js_funktion(q, "heimnetzFreigeben"),
            "const k={disabled:false,textContent:''}; await heimnetzFreigeben(k);",
            "aus({sp:_sp,hinweis:_els['heimnetz'].innerHTML});")
        assert e["sp"][0] == "/api/heimnetz_freigeben"
        texte.append((e["sp"][-1], e["hinweis"] == ""))
    assert "Freigegeben" in texte[0][0] and texte[0][1] is True
    assert all("Freigegeben" not in t and hinweis_weg is False for t, hinweis_weg in texte[1:]), texte
    assert len({t for t, _ in texte}) == 4, "vier Ausgänge, vier Meldungen"


def test_einschalten_bietet_den_neustart_an_statt_ihn_zu_verlangen(tmp_path):
    q = _pc()
    laeufe = []
    for lauscht in (False, True):
        (e,) = _lauf(
            tmp_path, *GRUND[:1], "function toast(t){_sp.push('toast');} function fernInfoMalen(){}",
            "globalThis.alert=()=>_sp.push('alert'); let daten={fernsteuerung:{aktiv:false}};",
            "function frageModal(t,ja,on){_sp.push('frage:'+ja); on();} async function appNeustart(){_sp.push('neustart');}",
            "async function laden(){daten={fernsteuerung:{aktiv:true,lauscht:" + json.dumps(lauscht) + "}};}",
            "async function api(p){_sp.push(p);}",
            _js_funktion(q, "fernToggle"), "await fernToggle(); aus({sp:_sp});")
        laeufe.append(e["sp"])
    assert laeufe[0] == ["/api/config", "frage:🔄 Jetzt neu starten", "neustart"], laeufe
    assert "neustart" not in laeufe[1] and "alert" not in laeufe[1], "lauscht er schon, ist nichts zu tun"


def test_nach_dem_neustart_laedt_die_seite_neu(tmp_path):
    q = _pc()
    (e,) = _lauf(
        tmp_path, *GRUND, "let n=0; globalThis.location={reload(){_sp.push('reload');}};",
        "const _st=globalThis.setTimeout; globalThis.setTimeout=(f,ms)=>_st(f,0);",
        "globalThis.fetch=async(url,o)=>{_sp.push(url); if(url==='/api/neustart')return {ok:true,status:200,json:async()=>({ok:true,start:1})};",
        " n++; if(n===1)return {ok:true,status:200,json:async()=>({start:1})}; if(n===2)throw new Error('weg');",
        " return {ok:true,status:200,json:async()=>({start:2})};};",
        *_pc_helfer(), _js_funktion(q, "appNeustart"), "await appNeustart(); aus({sp:_sp});")
    assert e["sp"][0] == "/api/neustart" and e["sp"][-1] == "reload"
    assert e["sp"].count("/api/status") == 3, "erst der NEUE Prozess zählt, nicht die letzte Antwort des alten"


def test_kein_alert_mehr_zum_einschalten():
    assert not re.search(r"\balert\(", _js_funktion(_pc(), "fernToggle"))
