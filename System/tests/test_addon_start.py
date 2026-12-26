# -*- coding: utf-8 -*-
"""SyncYouTube aus der Firefox-Erweiterung starten, die Seite der Erweiterung (1.3.0).

Ausgeführt wird das echte JavaScript der Erweiterung mit deno, gegen eine Attrappe
der Browser-Schnittstelle und eine Attrappe der App.
"""
import json
import os
import re
import subprocess
import sys

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
MODUL_DIR = os.path.dirname(HIER)
if MODUL_DIR not in sys.path:
    sys.path.insert(0, MODUL_DIR)

import browser_start  # noqa: E402

ADDON = os.path.join(MODUL_DIR, "browser-addon")
DENO = os.path.join(MODUL_DIR, "bin", "deno.exe")

# app.an: läuft das Programm? app.start: was der Startversuch bringt
# (true = kommt hoch, false = kommt nicht, "fehlt" = nie bei Firefox angemeldet).
UMGEBUNG = r"""
const aus=o=>console.log(JSON.stringify(o));
const app={an:false,start:true,http:200,langsam:0,startet:0,post:[],vergeblich:[],zuDauer:0,vorStartEnde:null};
const speicher={}, meldungen=[], tabs=[]; let empfang=null, menue=null;
const antwort=(status,d)=>({ok:status<400,status,json:async()=>d});
globalThis.fetch=async(url,o)=>{
  if(!app.an){app.vergeblich.push(url.split('/api/')[1]); const d=app.zuDauer; if(d)await new Promise(r=>setTimeout(r,d)); if(!app.an)throw new TypeError('NetworkError');}
  if(o&&o.method==='POST'){await new Promise(r=>setTimeout(r,app.langsam)); app.post.push([url.split('/api/')[1],JSON.parse(o.body)]); return antwort(app.http,{});}
  return antwort(200,{da:false,db:{gesamt:7}});
};
const horcher={addListener(){}};
globalThis.browser={
  runtime:{
    getURL:p=>p, getManifest:()=>({version:'1.3.0'}), onInstalled:horcher,
    onMessage:{addListener(f){empfang=f;}},
    sendNativeMessage:async(host)=>{app.startet++; app.host=host;
      if(app.start==='fehlt')throw new Error('No such native application '+host);
      await new Promise(r=>setTimeout(r,30)); if(app.vorStartEnde)await app.vorStartEnde();
      app.an=app.an||app.start; return {ok:app.start};},
  },
  storage:{local:{get:async k=>structuredClone({[k]:speicher[k]}), set:async o=>{Object.assign(speicher,structuredClone(o));}}},
  alarms:{create(){},onAlarm:horcher}, notifications:{create(o){meldungen.push(o.message);}},
  contextMenus:{removeAll(f){f();},create(){},onClicked:{addListener(f){menue=f;}}},
  tabs:{create(o){tabs.push(o.url);}},
};
const schick=msg=>new Promise(r=>{empfang(msg,{},r);});
const gemerkt=()=>Object.keys(speicher.ytdl_merk||{});
const V='https://www.youtube.com/watch?v=abcdefghijk', W='https://www.youtube.com/watch?v=lmnopqrstuv';
const adds=()=>app.post.filter(p=>p[0]==='add').map(p=>p[1]);
"""


def _datei(name):
    with open(os.path.join(ADDON, "shared", name), encoding="utf-8") as f:
        return f.read()


def _lauf(tmp_path, *teile):
    if not os.path.exists(DENO):
        pytest.skip("deno fehlt in System/bin")
    skript = tmp_path / "lauf.mjs"
    # Der Minuten-Wecker der Attrappe schlägt nie; am Ende hart beenden.
    skript.write_text("\n".join((UMGEBUNG, *teile, "Deno.exit(0);")), encoding="utf-8")
    lauf = subprocess.run([DENO, "run", "--quiet", str(skript)], capture_output=True,
                          text=True, encoding="utf-8", timeout=120)
    assert lauf.returncode == 0, (lauf.stderr or lauf.stdout)[-1500:]
    return [json.loads(z) for z in lauf.stdout.splitlines() if z.startswith(("{", "["))]


def _hintergrund(tmp_path, ablauf, vorher=""):
    return _lauf(tmp_path, vorher, _datei("background.js"), ablauf)[-1]


def test_klick_ohne_laufende_app_startet_sie_und_laedt_sofort(tmp_path):
    d = _hintergrund(tmp_path, """
      const r=await schick({typ:'add',url:V,qualitaet:'audio'});
      aus({r,adds:adds(),gemerkt:gemerkt(),startet:app.startet,host:app.host});""")
    assert d["r"] == {"ok": True}, "der Knopf zeigt ✓, nicht das gelbe „…“"
    assert d["adds"] == [{"urls": "https://www.youtube.com/watch?v=abcdefghijk", "qualitaet": "audio"}]
    assert d["gemerkt"] == [] and d["startet"] == 1 and d["host"] == browser_start.HOST


@pytest.mark.parametrize("start", ["'fehlt'", "false"])
def test_gelingt_der_start_nicht_bleibt_der_klick_vorgemerkt(tmp_path, start):
    d = _hintergrund(tmp_path, f"""
      app.start={start}; const r=await schick({{typ:'add',url:V}});
      aus({{r,adds:adds(),gemerkt:gemerkt()}});""")
    assert d == {"r": {"ok": True, "gemerkt": True}, "adds": [], "gemerkt": ["abcdefghijk|std"]}


def test_ohne_die_schnittstelle_bleibt_alles_wie_bisher(tmp_path):
    """Chrome und Edge bekommen die Berechtigung nicht; dort fehlt die Funktion."""
    d = _hintergrund(tmp_path, "const r=await schick({typ:'add',url:V}); aus({r,gemerkt:gemerkt()});",
                     vorher="delete browser.runtime.sendNativeMessage;")
    assert d == {"r": {"ok": True, "gemerkt": True}, "gemerkt": ["abcdefghijk|std"]}


def test_klicks_waehrend_des_starts_loesen_nur_einen_start_aus(tmp_path):
    d = _hintergrund(tmp_path, """
      const [a,b]=await Promise.all([schick({typ:'add',url:V}),schick({typ:'add',url:W})]);
      aus({a,b,adds:adds().map(x=>x.urls.slice(-11)).sort(),startet:app.startet,gemerkt:gemerkt()});""")
    assert d == {"a": {"ok": True}, "b": {"ok": True}, "adds": ["abcdefghijk", "lmnopqrstuv"],
                 "startet": 1, "gemerkt": []}


def test_vorher_vorgemerktes_geht_beim_start_gleich_mit(tmp_path):
    d = _hintergrund(tmp_path, """
      app.start='fehlt'; await schick({typ:'add',url:V}); app.start=true;
      const r=await schick({typ:'add',url:W});
      aus({r,adds:adds().map(x=>x.urls.slice(-11)),gemerkt:gemerkt()});""")
    assert d == {"r": {"ok": True}, "adds": ["abcdefghijk", "lmnopqrstuv"], "gemerkt": []}


def test_klick_waehrend_schon_eingereiht_wird_geht_nicht_unter(tmp_path):
    """Der Klick kam noch bei ausgeschalteter App, seine Vormerkung aber erst, als der
    laufende Durchgang die Liste schon gelesen hatte."""
    d = _hintergrund(tmp_path, """
      app.langsam=120; let zweiter; const setzen=browser.storage.local.set;
      app.vorStartEnde=()=>{app.vorStartEnde=null;
        browser.storage.local.set=async o=>{browser.storage.local.set=setzen; await new Promise(r=>setTimeout(r,20)); return setzen(o);};
        zweiter=schick({typ:'add',url:W});};
      const a=await schick({typ:'add',url:V}), b=await zweiter;
      aus({a,b,adds:adds().map(x=>x.urls.slice(-11)),gemerkt:gemerkt()});""")
    assert d == {"a": {"ok": True}, "b": {"ok": True}, "adds": ["abcdefghijk", "lmnopqrstuv"], "gemerkt": []}


def test_ein_anderer_durchgang_hat_den_klick_schon_eingereiht(tmp_path):
    """Gemessen mit Firefox 162: Firefox wartet Sekunden auf einen geschlossenen Port.
    Kommt die App in dieser Zeit hoch, geht der zweite Klick direkt durch und nimmt
    die Vormerkung des ersten mit. Der meldete dann ✗, obwohl alles eingereiht war."""
    d = _hintergrund(tmp_path, """
      app.zuDauer=60; const w=schick({typ:'add',url:W}); app.zuDauer=0;
      app.vorStartEnde=async()=>{app.an=true; await w; await new Promise(r=>setTimeout(r,30));};
      const r=await schick({typ:'add',url:V});
      aus({r,adds:adds().map(x=>x.urls.slice(-11)).sort(),gemerkt:gemerkt()});""")
    assert d == {"r": {"ok": True}, "adds": ["abcdefghijk", "lmnopqrstuv"], "gemerkt": []}


def test_ist_die_app_gerade_als_aus_bekannt_startet_der_klick_sie_sofort(tmp_path):
    """Der Knopf fragt beim Einblenden nach der App. Der Klick kurz darauf wartet
    nicht noch einmal Sekunden auf den geschlossenen Port."""
    d = _hintergrund(tmp_path, """
      await schick({typ:'ping'}); const vor=app.vergeblich.length;
      const a=await schick({typ:'add',url:V}); app.an=false; await schick({typ:'add',url:W});
      aus({a,vor,adds:adds().length,vergeblich:app.vergeblich.slice(vor)});""")
    assert d["a"] == {"ok": True} and d["adds"] == 2 and d["vor"] == 1
    # Nur der zweite Klick versucht es direkt: Da galt die App noch als laufend.
    assert d["vergeblich"] == ["add"], d


def test_zurueckgenommen_waehrend_des_starts_laedt_nichts(tmp_path):
    d = _hintergrund(tmp_path, """
      app.vorStartEnde=()=>schick({typ:'unmerken',art:'video',url:V});
      const r=await schick({typ:'add',url:V}); aus({ok:r.ok,adds:adds()});""")
    assert d == {"ok": False, "adds": []}


def test_ganze_liste_startet_die_app_samt_von_bis(tmp_path):
    d = _hintergrund(tmp_path, """
      const r=await schick({typ:'add_liste',url:'https://www.youtube.com/playlist?list=PL123456',von:3,bis:9});
      aus({r,adds:adds(),gemerkt:gemerkt()});""")
    assert d["r"] == {"ok": True} and d["gemerkt"] == []
    assert d["adds"] == [{"urls": "https://www.youtube.com/playlist?list=PL123456",
                          "ganze_liste": True, "von": 3, "bis": 9, "limit": 9}]


def test_lehnt_die_laufende_app_ab_wird_nichts_gestartet(tmp_path):
    d = _hintergrund(tmp_path, """
      app.an=true; app.http=500; const r=await schick({typ:'add',url:V});
      aus({ok:r.ok,startet:app.startet,gemerkt:gemerkt()});""")
    assert d == {"ok": False, "startet": 0, "gemerkt": []}


def test_rechtsklick_meldet_den_start_sichtbar(tmp_path):
    """Der Rechtsklick hat keinen Knopf, der sich verfärbt; ohne Meldung sähe man
    die Sekunden bis zum Laden nichts."""
    d = _hintergrund(tmp_path, """
      menue({menuItemId:'ytdl:audio',linkUrl:V}); await new Promise(r=>setTimeout(r,300));
      aus({adds:adds().length,meldungen});""")
    assert d["adds"] == 1 and len(d["meldungen"]) == 1 and "gestartet" in d["meldungen"][0], d


def test_starten_aus_dem_fenster_oeffnet_die_warteschlange(tmp_path):
    """Im Hintergrundskript, weil Firefox das kleine Fenster schließt, sobald ein
    Tab aufgeht."""
    d = _hintergrund(tmp_path, """
      const gut=await schick({typ:'starten'}); app.an=false; app.start=false;
      const schlecht=await schick({typ:'starten'}); aus({gut,schlecht,tabs});""")
    assert d == {"gut": {"ok": True}, "schlecht": {"ok": False}, "tabs": ["http://127.0.0.1:8776"]}


# ------------------------------------------------------------ das kleine Fenster

SEITE = r"""
const teile={}; const teil=id=>teile[id]||(teile[id]={id,style:{},hoerer:{},textContent:'',className:'',disabled:false,
  addEventListener(n,f){this.hoerer[n]=f;}});
globalThis.document={getElementById:teil};
teil('oeffnen').textContent='Warteschlange öffnen';
const gesendet=[]; browser.runtime.sendMessage=async m=>{gesendet.push(m.typ); app.an=app.an||app.start===true; return {ok:app.start===true};};
const ruhe=()=>new Promise(r=>setTimeout(r,60));
const stand=()=>({knopf:teil('oeffnen').textContent,status:teil('status').textContent,aus:teil('oeffnen').disabled});
"""


def _fenster(tmp_path, ablauf, vorher=""):
    return _lauf(tmp_path, SEITE, vorher, _datei("popup.js"), "await ruhe();", ablauf)[-1]


def test_fenster_bietet_den_start_an_solange_die_app_aus_ist(tmp_path):
    d = _fenster(tmp_path, """
      const vor=stand(); teil('oeffnen').hoerer.click(); const mitte=stand(); await ruhe();
      aus({vor,mitte,nach:stand(),gesendet,tabs});""")
    assert d["vor"]["knopf"] == "SyncYouTube starten" and not d["vor"]["aus"]
    assert d["mitte"]["aus"] and "startet" in d["mitte"]["status"], "kein zweiter Klick während des Starts"
    assert d["nach"]["knopf"] == "Warteschlange öffnen" and "Verbunden" in d["nach"]["status"]
    assert d["gesendet"] == ["starten"] and d["tabs"] == [], "den Tab öffnet das Hintergrundskript"


def test_klick_bevor_klar_ist_ob_die_app_laeuft_startet_sie(tmp_path):
    """Vorher öffnete der Knopf in diesen Sekunden eine tote Seite."""
    d = _fenster(tmp_path, """
      const vor=stand(); teil('oeffnen').hoerer.click(); await ruhe(); aus({vor,gesendet,tabs});""",
                 vorher="app.zuDauer=5000;")
    assert d["vor"]["knopf"] == "Warteschlange öffnen"
    assert d["gesendet"] == ["starten"] and d["tabs"] == []


def test_fenster_wartet_nicht_sekundenlang_auf_die_absage(tmp_path):
    d = _fenster(tmp_path, "await new Promise(r=>setTimeout(r,2200)); aus(stand());",
                 vorher="""app.zuDauer=9000; {const f=globalThis.fetch; globalThis.fetch=(u,o)=>Promise.race([f(u,o),
                   new Promise((_,n)=>o&&o.signal&&o.signal.addEventListener('abort',()=>n(o.signal.reason)))]);}""")
    assert d["knopf"] == "SyncYouTube starten", d


def test_fenster_sagt_was_zu_tun_ist_wenn_der_start_scheitert(tmp_path):
    d = _fenster(tmp_path, """
      app.start='fehlt'; teil('oeffnen').hoerer.click(); await ruhe(); aus(stand());""")
    assert d["knopf"] == "SyncYouTube starten" and not d["aus"] and "von Hand" in d["status"], d


def test_fenster_mit_laufender_app_oeffnet_wie_bisher(tmp_path):
    d = _fenster(tmp_path, "const s=stand(); teil('oeffnen').hoerer.click(); aus({s,gesendet,tabs});",
                 vorher="app.an=true;")
    assert d["s"]["knopf"] == "Warteschlange öffnen" and d["tabs"] == ["http://127.0.0.1:8776"]
    assert d["gesendet"] == []


def test_fenster_ohne_die_schnittstelle_bietet_keinen_start_an(tmp_path):
    d = _fenster(tmp_path, "aus(stand());", vorher="delete browser.runtime.sendNativeMessage;")
    assert d["knopf"] == "Warteschlange öffnen" and "bitte SyncYouTube starten" in d["status"]


# ------------------------------------------------------------------- das Paket

def test_nur_firefox_bekommt_die_berechtigung(tmp_path, monkeypatch):
    """Chrome und Edge verlangen eine eigene Anmeldung je Store-Kennung, die es nicht
    gibt; dort wäre die Berechtigung nur eine unnötige Rückfrage."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("addon_bau", os.path.join(ADDON, "build.py"))
    bau = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bau)
    monkeypatch.setattr(bau, "DIST", str(tmp_path))
    rechte, kennung = {}, None
    for browser, extra in bau.VARIANTEN.items():
        bau.baue(browser, extra)
        with open(tmp_path / browser / "manifest.json", encoding="utf-8") as f:
            m = json.load(f)
        rechte[browser] = m["permissions"]
        if browser == "firefox":
            kennung = m["browser_specific_settings"]["gecko"]["id"]
    assert "nativeMessaging" in rechte["firefox"] and "storage" in rechte["firefox"]
    assert "nativeMessaging" not in rechte["chrome"] + rechte["edge"]
    assert kennung == browser_start.ADDON, "Firefox ließe sonst den Start nicht zu"


def test_name_und_port_stimmen_auf_beiden_seiten():
    bg = _datei("background.js")
    assert re.search(r'const HOST = "([^"]+)"', bg).group(1) == browser_start.HOST
    assert f"127.0.0.1:{browser_start.PORT}/" in bg
