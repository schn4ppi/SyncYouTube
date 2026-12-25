# -*- coding: utf-8 -*-
"""Werkstatt: Spielt die Handy-Seite in WebKit die ausgeglichenen Kopien? (25.12.2026)

Startet eine eigene Instanz im Testmodus (Port 8790, Wegwerf-Ordner, kein Netz)
mit Testtönen von rund 16 LU Abstand und bedient die echte Handy-Seite in
Playwrights WebKit in iPhone-Größe. `volume` ist dort setzbar, am iPhone nicht;
das stellt ein Vorspann nach, samt dem Rücksprung einen Augenblick später.
Media Session und Web Audio fehlen Playwrights WebKit unter Windows; die Knöpfe
des Sperrbildschirms und die große Oberfläche laufen darum mit demselben
Vorspann in Chromium. Der Ton ist stumm. Die laufende App und die Bibliothek
bleiben unberührt.

Nur am echten iPhone zeigt sich: Weiterspielen bei gesperrtem Bildschirm, wie
die Anzeige dort aussieht und die Regel, dass Ton nur nach einem Fingertipp
startet.

Aufruf:  python System/tools/handy_webkit_probe.py <leerer Ordner>
Braucht Playwrights WebKit und Chromium (nur Werkstatt)."""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import lautheit  # noqa: E402

SYSTEM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = os.path.join(SYSTEM, "bin", "ffmpeg.exe")
URL = "http://127.0.0.1:8790"
SEKUNDEN = 14
# Schlüssel -> (Pegel in dB, Endung), in der Reihenfolge der Liste am Handy
TOENE = {"lautlautlau|audio": (4, ".mp3"), "leiseleisel|audio": (-12, ".m4a"), "opusopusopu|audio": (0, ".opus"),
         "letzterletz|audio": (-8, ".mp3")}
LAUT, LEISE, OPUS, LETZTER = TOENE

STUMM = """for(const t of ['loadstart','play'])document.addEventListener(t,e=>{e.target.muted=true;},true);
const _play=HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play=function(){this.muted=true; return _play.call(this);};"""
WIE_IOS = """{const w=new WeakMap();
Object.defineProperty(HTMLMediaElement.prototype,'volume',{configurable:true,
  get(){return w.has(this)?w.get(this):1;}, set(v){w.set(this,v); Promise.resolve().then(()=>w.delete(this));}});}"""
GRIFFE = """window._griffe={}; {const m=navigator.mediaSession, alt=m.setActionHandler.bind(m);
m.setActionHandler=(n,f)=>{window._griffe[n]=f; alt(n,f);};}"""
STAND = """()=>{const e=document.getElementById('el'), q=new URLSearchParams(e.src.split('?')[1]||'');
  return {id:q.get('id'),kopie:q.get('kopie'),zeit:e.currentTime,dauer:e.duration,spielt:!e.paused&&!e.ended,
          fehler:e.error&&e.error.code,vol:e.volume};}"""

FEHLER = []


def pruefe(gut, text):
    print(("ok     " if gut else "FEHLER ") + text)
    if not gut:
        FEHLER.append(text)


def summe(pfad):
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def holen(weg):
    return urllib.request.urlopen(URL + weg, timeout=20).read()


def bestand(ordner):
    db = {}
    for i, (key, (pegel, endung)) in enumerate(TOENE.items()):
        pfad = os.path.join(ordner, "Downloads", key.split("|")[0] + endung)
        subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        f"anoisesrc=color=pink:seed=3:duration={SEKUNDEN}:sample_rate=48000,"
                        f"volume={pegel}dB,alimiter=limit=0.97:level=false", "-ac", "2", "-b:a", "192k", pfad], check=True)
        db[key] = {"pfad": pfad, "name": os.path.basename(pfad), "titel": key.split("|")[0], "ts": 100 - i,
                   "dauer": SEKUNDEN, "kategorie": "MP3", "fp": "", "idtag": False, "acodec": "", "vcodec": ""}
    with open(os.path.join(ordner, "geladen_log.json"), "w", encoding="utf-8") as f:
        json.dump(db, f)
    return {k: e["pfad"] for k, e in db.items()}


def seite_oeffnen(browser, geraet, vorspann, weg):
    kontext = browser.new_context(**geraet)
    kontext.route("**/*", lambda r: r.continue_() if r.request.url.startswith(URL) else r.abort())
    kontext.add_init_script(STUMM + vorspann)
    seite = kontext.new_page()
    seite.goto(URL + weg)
    return seite


def bis(seite, bedingung, text, sekunden=15):
    """Warten, bis `bedingung(stand)` gilt; der letzte Stand."""
    ende = time.monotonic() + sekunden
    while True:
        s = seite.evaluate(STAND)
        if bedingung(s):
            pruefe(True, text)
            return s
        if time.monotonic() > ende:
            pruefe(False, f"{text}: {s}")
            return s
        time.sleep(0.05)


def iphone(browser, geraet, ordner):
    seite = seite_oeffnen(browser, geraet, WIE_IOS, "/m")
    seite.locator("#dev-handy").tap()
    zeilen = seite.locator(".row")
    zeilen.nth(3).wait_for()
    pruefe(seite.locator("#norm").is_visible() and seite.locator("#norm").is_checked()
           and seite.locator("#normhinweis").is_visible() and not seite.locator("#vol").is_visible(),
           "Schalter und Hinweis sind da, der wirkungslose Regler nicht")

    zeilen.nth(0).tap()
    s = bis(seite, lambda s: s["spielt"] and s["zeit"] > 0.3, "erstes Antippen spielt")
    pruefe(s["id"] == LAUT and s["kopie"] is None, "beim ersten Mal das Original, ohne auf die Kopie zu warten")
    seite.wait_for_function(f"()=>kopien[{json.dumps(LAUT)}]&&kopien[{json.dumps(LEISE)}]", timeout=15000)
    s = bis(seite, lambda s: s["zeit"] > 2.5, "der laufende Titel spielt weiter, während die Kopien entstehen")
    pruefe(s["id"] == LAUT and s["kopie"] is None, "seine Quelle hat nicht gewechselt")

    seite.get_by_text("⏭").tap()
    s = bis(seite, lambda s: s["id"] == LEISE and s["spielt"] and s["zeit"] > 0.3, "der nächste Titel spielt")
    pruefe(bool(s["kopie"]), "und zwar aus der vorbereiteten Kopie")
    pruefe(abs(s["dauer"] - SEKUNDEN) < 0.2, f"die Kopie ist gleich lang ({s['dauer']:.2f} s)")
    seite.evaluate("()=>{document.getElementById('el').currentTime=9;}")
    bis(seite, lambda s: s["spielt"] and s["zeit"] > 9.3, "vorspulen auf 9 s, es spielt dort weiter", 5)
    seite.evaluate("()=>{document.getElementById('el').currentTime=3;}")
    bis(seite, lambda s: s["spielt"] and 3.3 < s["zeit"] < 6, "zurückspulen auf 3 s, es spielt dort weiter", 5)
    seite.evaluate("()=>{document.getElementById('el').currentTime=13;}")
    s = bis(seite, lambda s: s["id"] == OPUS and s["spielt"] and s["zeit"] > 0.3, "am Titelende geht es von selbst weiter", 8)
    pruefe(bool(s["kopie"]), "auch dieser Titel spielt aus der Kopie")

    zeilen.nth(0).tap()
    s = bis(seite, lambda s: s["id"] == LAUT and s["spielt"] and s["zeit"] > 0.3, "der erste Titel noch einmal")
    pruefe(bool(s["kopie"]), "diesmal aus der Kopie")
    werte = {}
    for key in (LAUT, LEISE, OPUS):
        k = seite.evaluate(f"()=>kopien[{json.dumps(key)}]")
        ziel = os.path.join(ordner, "geholt.m4a")
        with open(ziel, "wb") as f:
            f.write(holen("/media?id=" + urllib.parse.quote(key) + "&kopie=" + k))
        werte[key] = lautheit.messen(FFMPEG, ziel)["lufs"]
    pruefe(max(werte.values()) - min(werte.values()) < 1, "die Kopien sind gleich laut: "
           + ", ".join(f"{k.split('|')[0]} {v:.1f} LUFS" for k, v in werte.items()))

    seite.locator("#norm").tap()
    s = seite.evaluate(STAND)
    pruefe(s["id"] == LAUT and bool(s["kopie"]) and s["spielt"], "Schalter aus: der laufende Titel bleibt, wie er ist")
    zeilen.nth(1).tap()
    s = bis(seite, lambda s: s["id"] == LEISE and s["spielt"] and s["zeit"] > 0.3, "der nächste Titel spielt")
    pruefe(s["kopie"] is None, "mit ausgeschaltetem Schalter das Original")
    seite.locator("#norm").tap()

    seite.evaluate("()=>{document.getElementById('el').pause();}")
    time.sleep(0.5)
    for name in os.listdir(os.path.join(ordner, "lautheitskopien")):
        os.remove(os.path.join(ordner, "lautheitskopien", name))
    zeilen.nth(0).tap()
    s = bis(seite, lambda s: s["id"] == LAUT and s["spielt"] and s["zeit"] > 0.3, "Kopie verdrängt: es spielt trotzdem")
    pruefe(s["kopie"] is None, "nämlich das Original")
    seite.context.close()


def android(browser, geraet):
    seite = seite_oeffnen(browser, geraet, "", "/m")
    seite.locator("#dev-handy").tap()
    zeilen = seite.locator(".row")
    zeilen.nth(3).wait_for()
    zeilen.nth(0).tap()
    s = bis(seite, lambda s: s["id"] == LAUT and s["spielt"], "Lautstärke setzbar (Android): lauter Titel")
    pruefe(s["kopie"] is None and s["vol"] < 0.7, f"leiser macht ihn der Regler ({s['vol']:.2f}), ohne Kopie")
    seite.wait_for_function(f"()=>kopien[{json.dumps(LEISE)}]", timeout=15000)
    seite.get_by_text("⏭").tap()
    s = bis(seite, lambda s: s["id"] == LEISE and s["spielt"] and s["zeit"] > 0.3, "leiser Titel")
    pruefe(bool(s["kopie"]) and s["vol"] == 1, "lauter macht ihn die Kopie")
    seite.context.close()


def sperrbildschirm(browser, geraet):
    """Titelangaben und Knöpfe, während eine Kopie spielt."""
    seite = seite_oeffnen(browser, geraet, WIE_IOS + GRIFFE, "/m")
    seite.locator("#dev-handy").tap()
    seite.wait_for_function(f"()=>daten.length>3&&kopien[{json.dumps(LEISE)}]", timeout=15000)
    seite.locator(".row").nth(0).tap()
    bis(seite, lambda s: s["id"] == LAUT and s["spielt"], "Sperrbildschirm (Chromium): Titel spielt")
    seite.evaluate("()=>_griffe.nexttrack()")
    s = bis(seite, lambda s: s["id"] == LEISE and s["spielt"] and s["zeit"] > 0.3, "Knopf Weiter: der nächste Titel spielt")
    m = seite.evaluate("()=>[navigator.mediaSession.metadata.title,navigator.mediaSession.playbackState]")
    pruefe(bool(s["kopie"]) and m == [LEISE.split("|")[0], "playing"], f"aus der Kopie, mit seinen Angaben ({m})")
    seite.evaluate("()=>_griffe.seekto({seekTime:9})")
    bis(seite, lambda s: s["spielt"] and s["zeit"] > 9.2, "Zeitleiste auf 9 s, es spielt dort weiter", 5)
    seite.evaluate("()=>_griffe.pause()")
    bis(seite, lambda s: not s["spielt"], "Knopf Pause", 5)
    seite.evaluate("()=>_griffe.play()")
    bis(seite, lambda s: s["spielt"] and s["kopie"], "Knopf Weiterspielen, dieselbe Kopie", 5)
    seite.context.close()


def grosse_oberflaeche(browser, geraet):
    seite = seite_oeffnen(browser, geraet, WIE_IOS, "/")
    seite.wait_for_function("()=>typeof libdaten!=='undefined'&&libdaten.length>=4&&lautDb.size>=4", timeout=15000)
    for key in (LAUT, LEISE):
        seite.evaluate("k=>{playerPlay([k],0);}", key)
        seite.wait_for_function("k=>{const e=document.getElementById('pl-el');"
                                "return e&&e._lautKey===k&&e.currentTime>0.3;}", arg=key, timeout=15000)
        ist, soll = seite.evaluate("k=>{const e=document.getElementById('pl-el');"
                                   "return [20*Math.log10(e._normGain.gain.value),lautDb.get(k)];}", key)
        pruefe(abs(ist - soll) < 0.1, f"große Oberfläche, {key.split('|')[0]}: Verstärker {ist:+.1f} dB, Soll {soll:+.1f} dB")
    seite.context.close()


def main(ordner):
    sys.stdout.reconfigure(encoding="utf-8")
    from playwright.sync_api import sync_playwright
    os.makedirs(os.path.join(ordner, "Downloads"), exist_ok=True)
    dateien = bestand(ordner)
    vorher = {p: (summe(p), os.stat(p).st_mtime_ns) for p in dateien.values()}
    umgebung = dict(os.environ, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9", NO_PROXY="127.0.0.1")
    server = subprocess.Popen([sys.executable, os.path.join(SYSTEM, "youtube_app.py"), "--testmodus", ordner],
                              env=umgebung, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                holen("/api/status")
                break
            except OSError:
                time.sleep(0.2)
        while len(json.loads(holen("/api/lautheit"))["werte"]) < len(TOENE):
            time.sleep(0.2)
        with sync_playwright() as pw:
            browser = pw.webkit.launch()
            geraet = pw.devices["iPhone 13"]
            iphone(browser, geraet, ordner)
            android(browser, geraet)
            browser.close()
            browser = pw.chromium.launch()
            sperrbildschirm(browser, geraet)
            grosse_oberflaeche(browser, geraet)
            browser.close()
    finally:
        server.terminate()
        server.wait(10)
    pruefe({p: (summe(p), os.stat(p).st_mtime_ns) for p in dateien.values()} == vorher,
           "alle Originale sind byteweise unverändert")
    print("Alles im Rahmen." if not FEHLER else f"{len(FEHLER)} Prüfung(en) daneben.")
    return 1 if FEHLER else 0


if __name__ == "__main__":
    sys.exit(main(os.path.abspath(sys.argv[1])))
