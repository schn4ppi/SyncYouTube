# -*- coding: utf-8 -*-
"""Lautstärke angleichen in der PC-Oberfläche und auf der Handy-Seite (12.12.2026).

Ausgeführt wird das echte JavaScript mit deno, auf der Attrappe aus
test_uebergaenge_verhalten.py. `pegel(el)` ist, was am Lautsprecher ankommt:
Lautstärke des Elements mal eigener Verstärker. Wie es im echten Browser klingt,
misst tools/lautheit_probe.py."""
import os
import re
import sys

import pytest

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

from test_medientasten_verhalten import _handy, _js_funktion, _js_zeile, _lauf, _pc  # noqa: E402
from test_uebergaenge_verhalten import _kern  # noqa: E402

GRAPH = r"""
// Web-Audio-Attrappe: zählt, wer angeschlossen ist
let _ketten=0;
globalThis.AudioContext=function(){return {state:'running',destination:{},
  createMediaElementSource(el){if(el._quelle)throw new Error('zweite Quelle'); el._quelle=1; _ketten++; return {connect(){},disconnect(){}};},
  createGain(){return {gain:{value:1},connect(){},disconnect(){}};}};};
globalThis.window=globalThis;
const pegel=el=>r3(el.volume*(el._normGain?el._normGain.gain.value:1));
const db=x=>Math.pow(10,x/20);
document.querySelectorAll=()=>[];
// Server: antwortet erst, wenn der Test es will
const _anfragen=[];
globalThis.fetch=u=>{u=String(u); if(!u.startsWith('/api/lautheit?'))return Promise.resolve({ok:true,json:async()=>({})});
  const id=decodeURIComponent(u.split('id=')[1]);
  return new Promise(r=>_anfragen.push({id,antwort:d=>r({ok:true,json:async()=>Object.assign({id,db:null,laeuft:false},d)})}));};
const ruhe=async()=>{for(let i=0;i<20;i++)await Promise.resolve(); await new Promise(r=>setTimeout(r,0));};
"""


def _seite(*extra):
    return _kern(_pc(), "normSetzen", "plbVol", laut=True) + [GRAPH, *extra]


# --------------------------------------------------------------- Schalter

@pytest.mark.parametrize("gespeichert, an", [(None, True), ("1", True), ("0", False)])
def test_schalter_ist_ab_werk_an_und_aus_bleibt_aus(tmp_path, gespeichert, an):
    js = "null" if gespeichert is None else f"'{gespeichert}'"
    for q in (_pc(), _handy()):
        (e,) = _lauf(tmp_path, f"function lsLesen(k){{return k==='ytdl_norm'?{js}:null;}}",
                     _js_zeile(q, "let normAn="), "aus({normAn});")
        assert e["normAn"] is an


# ------------------------------------------------- Faktor vor dem ersten Ton

def test_bekannter_titel_startet_sofort_mit_seinem_faktor(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
lautDb.set('a',-9); lautDb.set('b',6);
const html=[]; const m=_els['pl-media']; const alt=Object.getOwnPropertyDescriptor(m,'innerHTML').set;
Object.defineProperty(m,'innerHTML',{set(h){html.push(h); alt.call(m,h);}});
plVol=40; const a=starte(0); const pa=pegel(a);
const b=starte(1); const pb=pegel(b);
aus({pa,sollA:r3(.4*db(-9)),pb,sollB:r3(.4*db(6)),autoplay:html.map(h=>/ autoplay /.test(h)),
     regler:plVol,anfragen:_anfragen.map(x=>x.id)});
"""))
    assert e["pa"] == e["sollA"], "laut nach unten"
    assert e["pb"] == e["sollB"], "leise nach oben, mit eigenem Verstärker"
    assert e["autoplay"] == [True, True]
    assert e["regler"] == 40, "der Regler zeigt den Wert des Nutzers"
    assert e["anfragen"] == ["c"], "nur der nächste, noch unbekannte Titel wird vorab erfragt"


def test_unbekannter_titel_wartet_auf_seinen_messwert(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
const html=[]; const m=_els['pl-media']; const alt=Object.getOwnPropertyDescriptor(m,'innerHTML').set;
Object.defineProperty(m,'innerHTML',{set(h){html.push(h); alt.call(m,h);}});
plVol=100; playerState.idx=0; renderPlayerMedia(); const el=_els['pl-el']; el.paused=true;
let beimStart=null; el.play=function(){beimStart=pegel(this); this.paused=false; return Promise.resolve();};
await ruhe(); const vorher=el.paused;
_anfragen.find(x=>x.id==='a').antwort({db:-12}); await ruhe();
aus({autoplay:/ autoplay /.test(html[0]),vorher,beimStart,soll:r3(db(-12))});
"""))
    assert e == {"autoplay": False, "vorher": True, "beimStart": e["soll"], "soll": e["soll"]}


def test_nicht_messbarer_titel_spielt_unveraendert(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
plVol=50; playerState.idx=0; renderPlayerMedia(); const el=_els['pl-el']; el.paused=true;
el.play=function(){this.paused=false; return Promise.resolve();};
_anfragen[0].antwort({db:null,laeuft:false}); await ruhe();
aus({spielt:!el.paused,p:pegel(el)});
"""))
    assert e == {"spielt": True, "p": 0.5}


@pytest.mark.parametrize("tat, spielt", [
    ("el.currentTime=30;", True),                                     # gespult (Kapitel, Merker): startet trotzdem
    ("el.paused=false; feuer(el,'play'); el.paused=true; n=0;", False),   # selbst gestartet und angehalten: bleibt stehen
])
def test_bedienung_waehrend_der_messung(tmp_path, tat, spielt):
    (e,) = _lauf(tmp_path, *_seite(r"""
let n=0; playerState.idx=0; renderPlayerMedia(); const el=_els['pl-el']; el.paused=true;
el.play=function(){n++; this.paused=false; return Promise.resolve();};
""" + tat + r"""
_anfragen[0].antwort({db:-6}); await ruhe(); aus({n});
"""))
    assert e["n"] == int(spielt)


def test_lange_messung_haelt_den_start_nicht_auf_und_gleitet_nach(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
const takte=[]; globalThis.setInterval=f=>{takte.push(f); return takte.length;}; globalThis.clearInterval=()=>{takte.length=0;};
lautDb.set('x',-4); lautDb.set('y',-8); lautDb.set('z',-10);
plVol=100; playerState.idx=0; renderPlayerMedia(); const el=_els['pl-el']; el.paused=true;
el.play=function(){this.paused=false; return Promise.resolve();};
_anfragen[0].antwort({db:null,laeuft:true}); await ruhe();
const start={spielt:!el.paused,p:pegel(el)};
_anfragen.filter(x=>x.id==='a').at(-1).antwort({db:-14}); await ruhe();
const p=[pegel(el)]; while(takte.length){takte[0](); p.push(pegel(el));}
aus({start,ueblich:r3(db(-8)),p,ziel:r3(db(-14))});
"""))
    assert e["start"] == {"spielt": True, "p": e["ueblich"]}, "Anfang mit dem Üblichen dieser Bibliothek"
    assert e["p"][0] == e["ueblich"] and e["p"][-1] == e["ziel"]
    assert len(e["p"]) > 10 and e["p"] == sorted(e["p"], reverse=True), "ohne Sprung"


# --------------------------------------------------------------- Übergänge

def test_crossfade_jeder_titel_mit_eigenem_faktor(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
lautDb.set('a',-12); lautDb.set('b',3); lautDb.set('c',0);
plVol=50; const el=starte(0); el.currentTime=96; feuer(el,'timeupdate');
const nx=xfNext; const anfang={alt:pegel(el),neu:pegel(nx)};
bild(2000); const mitte={alt:pegel(el),neu:pegel(nx)};
bild(2000); feuer(el,'ended');
aus({anfang,mitte,ende:pegel(nx),uebernommen:_els['pl-el']===nx,a:r3(.5*db(-12)),b:r3(.5*db(3)),_ketten});
"""))
    halb = lambda x: pytest.approx(x / 2, abs=0.002)  # noqa: E731
    assert e["anfang"] == {"alt": e["a"], "neu": 0}
    assert e["mitte"] == {"alt": halb(e["a"]), "neu": halb(e["b"])}
    assert e["uebernommen"] and e["ende"] == e["b"]


def test_gapless_nachfolger_hat_seinen_faktor_schon_beim_puffern(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
lautDb.set('a',5); lautDb.set('b',-10); lautDb.set('c',0); uebergang='gapless';
plVol=100; const el=starte(0); el.currentTime=90; feuer(el,'timeupdate');
const nx=xfNext, gepuffert=pegel(nx);
let beimStart=null; nx.play=function(){beimStart=pegel(this); this.paused=false; return Promise.resolve();};
feuer(el,'ended'); aus({gepuffert,beimStart,danach:pegel(nx),soll:r3(db(-10))});
"""))
    assert e["gepuffert"] == e["beimStart"] == e["danach"] == e["soll"]


# ------------------------------------------------------- Regler und Schalter

def test_regler_und_schalter_wirken_sofort(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
lautDb.set('a',-6); lautDb.set('b',0); plVol=100; const el=starte(0);
plbVol(20); const leiser=pegel(el); normSetzen(false); const aus1=pegel(el), gemerkt=lsLesen('ytdl_norm');
normSetzen(true); const an=pegel(el);
_vlc=true; calls.length=0; normSetzen(false);
aus({leiser,soll:r3(.2*db(-6)),aus1,gemerkt,an,plVol,vlc:calls});
"""))
    assert e["leiser"] == e["soll"] == e["an"]
    assert e["aus1"] == 0.2 and e["gemerkt"] == "0" and e["plVol"] == 20
    assert e["vlc"] == ["vlc:norm"]


def test_ohne_web_audio_bleibt_das_absenken(tmp_path):
    (e,) = _lauf(tmp_path, *_seite(r"""
delete globalThis.AudioContext; lautDb.set('a',-9); lautDb.set('b',6); plVol=50;
const a=pegel(starte(0)), b=pegel(starte(1)); aus({a,soll:r3(.5*db(-9)),b,sollB:r3(.5*db(6))});
"""))
    assert e["a"] == e["soll"] and e["b"] == e["sollB"], "Luft im Regler ersetzt den Verstärker"


@pytest.mark.parametrize("nimmt_an, danach", [(False, 1), (True, 0.5)])
def test_iphone_in_der_grossen_oberflaeche(tmp_path, nimmt_an, danach):
    """Der QR-Code zum Koppeln führt hierher. iOS nimmt `volume` nicht an; ein
    Tontitel läuft auf dieser Seite aber immer durch den eigenen Verstärker
    (vizVerbinde), also trägt der dort den ganzen Faktor. Wie iOS sich beim
    Nachsehen verhält: erst wie geändert, einen Augenblick später wieder 1."""
    probe = _js_zeile(_pc(), "let volGeht=")
    (e,) = _lauf(tmp_path, *_seite(r"""
vizVerbinde=el=>{tonKette(el);};
const p={volume:1}, alt=document.createElement; document.createElement=()=>p;
{ """ + probe.replace("let volGeht=true;", "volGeht=true;") + r""" }
document.createElement=alt; const gleich=volGeht; p.volume=%s; await new Promise(r=>setTimeout(r,5));
lautDb.set('a',-9); lautDb.set('b',6); lautDb.set('c',0); plVol=100;
const g=el=>r3(el._normGain.gain.value), a=starte(0), laut=g(a); normSetzen(false); const aus1=g(a); normSetzen(true);
aus({gleich,volGeht,laut,aus1,wieder:g(a),leise:g(starte(1)),m9:r3(db(-9)),p6:r3(db(6))});
""" % danach))
    assert e["gleich"] is True and e["volGeht"] is nimmt_an
    assert e["leise"] == e["p6"] and e["aus1"] == 1
    assert e["laut"] == e["wieder"] == (1 if nimmt_an else e["m9"]), "leiser stellt sonst der Regler"


def test_nichts_regelt_mehr_im_bildtakt_nach():
    q = _pc()
    assert "normGain" not in _js_funktion(q, "vizLoop") and "normAn" not in _js_funktion(q, "vizLoop")


def test_automix_misst_die_datei_nicht_den_faktor(tmp_path):
    """Das Outro gilt als leise, wenn die DATEI leise wird; ein abgesenkter Titel ist es nicht."""
    (e,) = _lauf(tmp_path, *_seite(r"""
uebergang='automix'; crossfadeSek=4; lautDb.set('a',-12); lautDb.set('b',0); lautDb.set('c',0);
const pegelDatei=0.15; const el=starte(0);
vizAnalyser={fftSize:64,getByteTimeDomainData(b){for(let i=0;i<b.length;i++)b[i]=128+128*pegelDatei*db(-12)*(i%2?1:-1);}};
el.currentTime=88; feuer(el,'timeupdate'); const frueh=!!xfNext;
el.currentTime=96.5; feuer(el,'timeupdate'); aus({frueh,spaet:!!xfNext});
"""))
    assert e == {"frueh": False, "spaet": True}


def test_vlc_befehle_tragen_den_schalter():
    q = _pc()
    rufe = re.findall(r"vlcBefehl\('play',\{[^}]*\}", q)
    assert len(rufe) == 2 and all("norm:normAn" in r for r in rufe), rufe


# ---------------------------------------------------------------- Handy-Seite

HANDY = r"""
const _el={volume:1,src:'',paused:true,play(){_starts.push([this.src,r3(this.volume)]); this.paused=false; return Promise.resolve();}};
const _starts=[], r3=v=>Math.round(v*1000)/1000, db=x=>Math.pow(10,x/20);
_els['el']=_el; ['nowtitel','nowsub','pp'].forEach(k=>_els[k]={});
var dev='handy', aktuell=null, VOL_GEHT=true;
const _bib={}; function libFind(id){return _bib[id]=_bib[id]||{id,titel:id};} function mitCode(u){return u;} function handyMedienInfo(){} function remote(){}
const _anfragen=[]; function api(u){return new Promise(r=>_anfragen.push({u,antwort:d=>r({ok:true,json:async()=>d})}));}
const ruhe=async()=>{for(let i=0;i<40;i++)await Promise.resolve();};
let _liste=[]; function aktuelleListe(){return _liste;}
"""


def _handy_teile(*extra):
    q = _handy()
    return ["function lsLesen(){return null;} function lsSchreiben(){}", _js_zeile(q, "let normAn="),
            _js_zeile(q, "let kopien="), HANDY] + [_js_funktion(q, n) for n in (
                "lautLaden", "lautSetzen", "lautHolen", "willKopie", "kopieHolen", "kopienVorbereiten",
                "spiel", "setVol", "normSetzen")] + list(extra)


def test_handy_gleicht_vor_dem_ersten_ton_an(tmp_path):
    (e,) = _lauf(tmp_path, *_handy_teile(r"""
lautDb.a=-9; setVol(50); spiel('a'); await ruhe(); const a=_starts.pop();
spiel('neu'); await ruhe(); const wartet=_starts.length===0;
_anfragen[0].antwort({db:-3,laeuft:false}); await ruhe(); const neu=_starts.pop();
lautDb.leise=4; spiel('leise'); await ruhe(); const leise=_starts.pop();
setVol(100); const oben=r3(_el.volume);
aus({a:a[1],sollA:r3(.5*db(-9)),wartet,neu:neu[1],sollNeu:r3(.5*db(-3)),leise:leise[1],sollLeise:r3(.5*db(4)),oben});
"""))
    assert e["a"] == e["sollA"] and e["wartet"] and e["neu"] == e["sollNeu"]
    assert e["leise"] == e["sollLeise"] and e["oben"] == 1, "mehr als voll geht am Handy nicht"


def test_handy_reicht_einen_spaeten_messwert_nach(tmp_path):
    (e,) = _lauf(tmp_path, *_handy_teile(r"""
globalThis.setTimeout=f=>{f(); return 0;};
spiel('lang'); await ruhe(); _anfragen[0].antwort({db:null,laeuft:true}); await ruhe();
const start=[_starts.length,r3(_el.volume)];
_anfragen[1].antwort({db:-12}); await ruhe(); aus({start,danach:r3(_el.volume),soll:r3(db(-12)),n:_starts.length});
"""))
    assert e["start"] == [1, 1] and e["danach"] == e["soll"] and e["n"] == 1


def test_handy_ueberholter_titel_startet_nicht_mehr(tmp_path):
    (e,) = _lauf(tmp_path, *_handy_teile(r"""
lautDb.b=0; spiel('a'); await ruhe(); spiel('b'); await ruhe();
_anfragen[0].antwort({db:-3}); await ruhe(); aus({n:_starts.length,src:_el.src});
"""))
    assert e["n"] == 1 and e["src"].endswith("id=b")


# ------------------------------- Handy-Seite: ausgeglichene Kopien (25.12.2026)

IPHONE = r"""
VOL_GEHT=false; Object.defineProperty(_el,'volume',{get:()=>1,set(){}});
const quelle=()=>_starts.length?_starts.at(-1)[0]:null, wuensche=()=>_anfragen.map(x=>x.u.split('?')[1]);
"""


def test_iphone_wartet_nie_und_spielt_beim_naechsten_mal_die_kopie(tmp_path):
    """iOS nimmt `volume` nicht an: Dort trägt die Kopie vom Server den Angleich.
    Fehlt sie, spielt sofort das Original; mitten im Titel wechselt nichts."""
    (e,) = _lauf(tmp_path, *_handy_teile(IPHONE, r"""
globalThis.setTimeout=f=>{f(); return 0;}; _liste=['a','b'];
spiel('a'); const sofort=quelle(); await ruhe();
const erst=wuensche(); _anfragen[0].antwort({db:5,kopie:null,laeuft:true}); await ruhe();
_anfragen[1].antwort({db:-9,kopie:'ka',laeuft:false}); await ruhe();
_anfragen[2].antwort({db:5,kopie:'kb',laeuft:false}); await ruhe();
const mitten=[_starts.length,_el.src], fragen=wuensche();
spiel('b'); const b=quelle(); spiel('a'); aus({sofort,erst,fragen,mitten,b,a:quelle()});
"""))
    assert e["sofort"] == "/media?id=a", "im Fingertipp selbst gestartet, ohne auf den Server zu warten"
    assert e["erst"] == ["kopie=1&id=b"], "der nächste Titel der Liste wird zuerst vorbereitet"
    assert e["fragen"] == ["kopie=1&id=b", "kopie=1&id=a", "kopie=1&id=b"], "nachgefragt wird nur, was noch rechnet"
    assert e["mitten"] == [1, "/media?id=a"], "die Quelle wechselt nie mitten im Titel"
    assert e["b"] == "/media?id=b&kopie=kb" and e["a"] == "/media?id=a&kopie=ka"


def test_iphone_kennt_die_fertigen_kopien_vom_start_an(tmp_path):
    (e,) = _lauf(tmp_path, *_handy_teile(IPHONE, r"""
lautLaden(); await ruhe(); _anfragen[0].antwort({werte:{a:-9},kopien:{a:'ka'}}); await ruhe();
spiel('a'); aus({q:quelle()});
"""))
    assert e["q"] == "/media?id=a&kopie=ka"


def test_iphone_schalter_wirkt_ab_dem_naechsten_titel(tmp_path):
    (e,) = _lauf(tmp_path, *_handy_teile(IPHONE, r"""
kopien.a='ka'; lautDb.a=-9; spiel('a'); await ruhe(); _anfragen.length=0;
normSetzen(false); const laeuft=[_starts.length,_el.src];
spiel('a'); await ruhe(); const aus1=quelle(), fragen=wuensche();
normSetzen(true); await ruhe(); const an=wuensche(); spiel('a'); aus({laeuft,aus1,fragen,an,wieder:quelle()});
"""))
    assert e["laeuft"] == [1, "/media?id=a&kopie=ka"]
    assert e["aus1"] == "/media?id=a" and e["fragen"] == [], "ausgeschaltet entsteht auch keine Kopie"
    assert e["an"] == ["kopie=1&id=a"] and e["wieder"] == "/media?id=a&kopie=ka"


def test_verdraengte_kopie_heisst_original_spielen(tmp_path):
    q = _handy()
    (fehler,) = re.findall(r"_el\.addEventListener\('error',(\w+)\);", q)
    (e,) = _lauf(tmp_path, *_handy_teile(IPHONE, _js_funktion(q, fehler), r"""
kopien.a='ka'; spiel('a'); await ruhe();
_el.error={code:2}; %(f)s(); const netz=_starts.length;           // Netz weg: nicht von vorn anfangen
_el.error={code:4}; %(f)s(); const danach=[_starts.length,quelle()];
%(f)s(); aus({netz,danach,ende:_starts.length});
""" % {"f": fehler}))
    assert e["netz"] == 1
    assert e["danach"] == [2, "/media?id=a"]
    assert e["ende"] == 2, "das Original wird nicht endlos neu versucht"


def test_vorbereiten_endet_mit_dem_titel(tmp_path):
    (e,) = _lauf(tmp_path, *_handy_teile(IPHONE, r"""
globalThis.setTimeout=f=>{f(); return 0;}; _liste=['a'];
spiel('a'); await ruhe(); dev='pc'; _anfragen[0].antwort({db:null,kopie:null,laeuft:true}); await ruhe();
aus({n:_anfragen.length});
"""))
    assert e["n"] == 1


def test_android_nimmt_die_kopie_nur_fuer_leise_titel(tmp_path):
    """Leiser stellt dort der Regler; lauter als die Datei kann nur die Kopie."""
    (e,) = _lauf(tmp_path, *_handy_teile(r"""
_liste=['leise','laut']; lautDb.leise=6; lautDb.laut=-9; Object.assign(kopien,{leise:'kl',laut:'kx'});
spiel('laut'); const laut=_starts.at(-1); spiel('leise'); await ruhe(); const leise=_starts.at(-1);
const fragen=_anfragen.map(x=>x.u.split('?')[1]); normSetzen(false); const aus1=r3(_el.volume);
normSetzen(true); aus({laut,leise,fragen,aus1,soll:r3(db(-6)),laut_soll:r3(db(-9)),an:_el.volume});
"""))
    assert e["laut"] == ["/media?id=laut", e["laut_soll"]]
    assert e["leise"] == ["/media?id=leise&kopie=kl", 1], "der Angleich steckt schon in der Kopie"
    assert e["fragen"] == ["kopie=1&id=leise"]
    assert e["aus1"] == e["soll"] and e["an"] == 1, "ausschalten wirkt sofort: wieder so leise wie aufgenommen"


def test_schalter_steht_auf_jedem_handy_und_der_hinweis_nur_am_iphone(tmp_path):
    q = _handy()
    (e,) = _lauf(tmp_path, *_handy_teile(_js_funktion(q, "normMalen"), r"""
['vol','normzeile','normhinweis'].forEach(k=>_els[k]={style:{}});
const sicht=()=>['vol','normzeile','normhinweis'].filter(k=>_els[k].style.display==='');
normMalen(); const android=sicht(); VOL_GEHT=false; normMalen(); const iphone=sicht();
dev='pc'; normMalen(); aus({android,iphone,pc:sicht()});
"""))
    assert e == {"android": ["vol", "normzeile"], "iphone": ["normzeile", "normhinweis"], "pc": []}
    assert "normMalen()" in _js_funktion(q, "setDev")
    hinweis = re.search(r'id="normhinweis">(.*?)</div>', q, re.S).group(1)
    assert "nächsten Titel" in hinweis and "nicht ändern" not in hinweis


def test_handy_seite_bleibt_ohne_web_audio():
    """Ein Verstärker könnte die Wiedergabe bei gesperrtem Bildschirm anhalten."""
    assert not re.search(r"AudioContext|createGain|createMediaElementSource", _handy())
