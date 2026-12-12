# -*- coding: utf-8 -*-
"""Werkstatt: Wie laut kommt es im echten Browser an? (12.12.2026)

Startet eine eigene Instanz im Testmodus (Port 8790, Wegwerf-Ordner, kein Netz)
mit Testtönen von 15 LU Abstand, spielt sie in einem unsichtbaren Chromium ab,
nimmt den Ton des Tabs auf und misst ihn mit ffmpeg. Die laufende App und die
Bibliothek bleiben unberührt, zu hören ist nichts.

Aufruf:  python System/tools/lautheit_probe.py <leerer Ordner>
Braucht Playwrights Chromium und das Paket websockets (nur Werkstatt)."""
import base64
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

SYSTEM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG = os.path.join(SYSTEM, "bin", "ffmpeg.exe")
URL = "http://127.0.0.1:8790"
SEKUNDEN = 12
# Schlüssel -> (Pegel in dB, Endung). Rosa Rauschen: zu jedem Zeitpunkt gleich laut.
# Opus und VP8, weil Playwrights Chromium kein AAC und kein H.264 kann.
TOENE = {"lautlautlau|audio": (4, ".opus"), "leiseleisel|audio": (-11, ".opus"), "videolautvi|beste": (4, ".webm"),
         "videoleisev|beste": (-11, ".webm"), "neuneuneune|audio": (4, ".opus")}
LAUT, LEISE, V_LAUT, V_LEISE, NEU = TOENE

AUFNAHME = """async () => {
  const s = await navigator.mediaDevices.getDisplayMedia({video: true, preferCurrentTab: true,
    audio: {echoCancellation: false, noiseSuppression: false, autoGainControl: false,
            suppressLocalAudioPlayback: true}});
  s.getVideoTracks().forEach(t => t.enabled = false);
  const r = window._rec = new MediaRecorder(new MediaStream(s.getAudioTracks()),
    {mimeType: 'audio/webm;codecs=opus', audioBitsPerSecond: 256000});
  window._teile = []; r.ondataavailable = e => window._teile.push(e.data); r.start(); }"""
ENDE = """async () => { const r = window._rec;
  await new Promise(f => { r.onstop = f; r.stop(); });
  document.getElementById('pl-el')?.pause();      // erst still, dann die Tab-Aufnahme lösen: sonst wäre es zu hören
  await new Promise(f => setTimeout(f, 300));
  r.stream.getTracks().forEach(t => t.stop());
  const b = new Uint8Array(await new Blob(window._teile).arrayBuffer());
  let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768));
  return btoa(s); }"""


def ton(pfad, db):
    bild = ["-f", "lavfi", "-i", f"color=s=160x90:r=10:d={SEKUNDEN}"] if pfad.endswith(".webm") else []
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"anoisesrc=color=pink:seed=3:duration={SEKUNDEN}:sample_rate=48000,"
                    f"volume={db}dB,alimiter=limit=0.97:level=false", *bild, "-ac", "2", "-c:a", "libopus",
                    "-b:a", "256k", *(["-c:v", "libvpx", "-b:v", "100k"] if bild else []), pfad], check=True)


def lufs(pfad, ab=0.0, dauer=None):
    """Integrierte Lautheit eines Ausschnitts."""
    aus = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-ss", str(ab), *(["-t", str(dauer)] if dauer else []),
                          "-i", pfad, "-map", "0:a:0", "-af", "ebur128=framelog=verbose", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    return float(re.findall(r"I:\s*(-?[\d.]+) LUFS", aus)[-1])


def verlauf(pfad):
    """[(Sekunde, Lautheit der letzten 0,4 s)] alle 0,1 s."""
    aus = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", pfad, "-af",
                          "ebur128=metadata=1,ametadata=print:key=lavfi.r128.M:file=-", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    zeiten = [float(x) for x in re.findall(r"pts_time:([\d.]+)", aus)]
    werte = [float(x) for x in re.findall(r"r128\.M=(-?[\d.]+|nan)", aus)]
    return list(zip(zeiten, werte))


class Browser:
    """Unsichtbares Chromium über das DevTools-Protokoll. Ohne Playwright dazwischen:
    das hält jede Seite künstlich „sichtbar“, und um das verdeckte Fenster geht es."""

    def __init__(self, ordner, stumm=False):
        from websockets.sync.client import connect
        exe = glob.glob(os.path.expanduser(r"~\AppData\Local\ms-playwright\chromium-*\chrome-win*\chrome.exe"))[-1]
        profil = tempfile.mkdtemp(dir=ordner)
        self.p = subprocess.Popen([
            exe, "--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + profil, "--no-first-run",
            "--no-default-browser-check", "--disable-background-networking", "--disable-component-update",
            "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
            "--auto-accept-this-tab-capture", "--autoplay-policy=no-user-gesture-required",
            *(["--mute-audio"] if stumm else []), "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        datei = os.path.join(profil, "DevToolsActivePort")
        while not os.path.exists(datei) or not open(datei).read().strip():
            time.sleep(0.1)
        port = open(datei).read().split()[0]
        seiten = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
        self.ws = connect(next(x for x in seiten if x["type"] == "page")["webSocketDebuggerUrl"], max_size=None)
        self.n, self.skript = 0, None
        self.rufen("Page.enable")

    def rufen(self, methode, **felder):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": methode, "params": felder}))
        while True:
            r = json.loads(self.ws.recv(timeout=60))
            if r.get("id") == self.n:
                if "error" in r:
                    raise RuntimeError(r["error"])
                return r["result"]

    def js(self, text):
        r = self.rufen("Runtime.evaluate", expression=text, returnByValue=True, awaitPromise=True, userGesture=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")

    def laden(self, url, vorher):
        if self.skript:
            self.rufen("Page.removeScriptToEvaluateOnNewDocument", identifier=self.skript)
        self.skript = self.rufen("Page.addScriptToEvaluateOnNewDocument", source=vorher)["identifier"]
        self.rufen("Page.navigate", url=url)

    def fenster(self, zustand):
        w = self.rufen("Browser.getWindowForTarget")["windowId"]
        self.rufen("Browser.setWindowBounds", windowId=w, bounds={"windowState": zustand})

    def schliessen(self):
        try:
            self.rufen("Browser.close")
        except Exception:                             # noqa: BLE001 — die Verbindung endet dabei
            pass
        self.p.wait(20)


def messlauf(b, ordner, name, keys, art="normal", verdeckt=False, norm=None, sprung=None, vol=100, ohne_werte=False):
    speicher = {"ytdl_uebergang": art, "ytdl_crossfade": "4", "ytdl_vol": str(vol)}
    if norm is not None:
        speicher["ytdl_norm"] = norm
    b.laden(URL, "if(location.port==='8790'){localStorage.clear();"
            f"Object.entries({json.dumps(speicher)}).forEach(([k,v])=>localStorage.setItem(k,v));"
            + ("window.requestAnimationFrame=()=>0;" if verdeckt else "")
            + ("const f=fetch; window.fetch=(u,o)=>u==='/api/lautheit'?"
               "Promise.resolve(new Response('{}')):f(u,o);" if ohne_werte else "") + "}")
    while not b.js("typeof libdaten!=='undefined'&&libdaten.length>=5"):
        time.sleep(0.2)
    time.sleep(0.5)
    b.js(f"({AUFNAHME})()")
    b.js(f"void playerPlay({json.dumps(keys)},0)")
    if sprung:
        time.sleep(sprung)
        b.js("void playerNext()")
        time.sleep(sprung)
    else:
        time.sleep(2 * SEKUNDEN - 4)
    info = b.js("({regler:plVol,idx:playerState.idx})")
    webm = os.path.join(ordner, re.sub(r"\W+", "_", name) + ".webm")
    with open(webm, "wb") as f:
        f.write(base64.b64decode(b.js(f"({ENDE})()")))
    m = [(t, x) for t, x in verlauf(webm) if x > -60]
    if not m or info["idx"] != 1:
        print(f"FEHLER {name:30} still oder kein Titelwechsel: {info}")
        return False
    blende = 4 if art in ("crossfade", "automix") else 0
    start = m[0][0] + 0.5                             # die ersten 0,4 s füllen nur das Messfenster
    wechsel = start - 0.5 + (sprung or SEKUNDEN - blende)
    ende = m[-1][0] - 0.5
    eins = [x for t, x in m if start <= t < wechsel - 0.5]
    zwei = [x for t, x in m if wechsel + blende + 1 <= t < ende]
    a, z = sum(eins) / len(eins), sum(zwei) / len(zwei)
    spitze = max(x for t, x in m if start <= t < ende)
    # In der Blende addieren sich zwei gleiche Titel: bei p=0,5 wieder genau einer. Kein Moment ragt heraus.
    gut = abs(a - z) > 13 if norm == "0" else abs(a - z) < 1 and spitze - max(a, z) < 1
    print(f"{'ok    ' if gut else 'FEHLER'} {name:30} Titel 1 {a:6.1f}  Titel 2 {z:6.1f}  lautester Moment {spitze:6.1f}"
          f"  (Regler: {info['regler']})")
    return gut


def minimiert(b, art):
    """Wirklich verdecktes Fenster, der Bildtakt ruht. Aufnehmen geht dort nicht
    (ein aufgenommener Tab gilt als sichtbar), darum steht hier der eingestellte
    Pegel jedes Titels gegen sein Soll."""
    b.laden(URL, "if(location.port==='8790'){localStorage.clear();"
            f"localStorage.setItem('ytdl_uebergang','{art}');localStorage.setItem('ytdl_crossfade','4');}}")
    while not b.js("typeof libdaten!=='undefined'&&libdaten.length>=5&&lautDb.size>=4"):
        time.sleep(0.2)
    b.js("window._bilder=0;"
         "(function z(){window._bilder++;requestAnimationFrame(z);})()")
    pegel = ("(()=>{const e=document.getElementById('pl-el');return [playerState.idx,document.hidden,window._bilder,"
             "20*Math.log10(e.volume*(e._normGain?e._normGain.gain.value:1)*(vizGain?vizGain.gain.value:1)),"
             "lautDb.get(e._lautKey),e.paused,e.currentTime]})()")
    # Sichtbar starten, dann zudecken: Eine Seite, die noch nie gespielt hat, lässt
    # Chromium im verdeckten Fenster gar nicht erst anfangen.
    b.js(f"void playerPlay({json.dumps([LEISE, LAUT])},0)")
    time.sleep(1)
    b.fenster("minimized")
    time.sleep(1)
    bilder = b.js("window._bilder")
    time.sleep(2)
    eins = b.js(pegel)
    time.sleep(SEKUNDEN + 1)
    zwei = b.js(pegel)
    b.js("document.getElementById('pl-el').pause()")
    b.fenster("normal")
    gut = (eins[0] == 0 and zwei[0] == 1 and all(x[1] and x[2] - bilder < 3 and not x[5] and x[6] > 1
                                                and abs(x[3] - x[4]) < 0.1 for x in (eins, zwei)))
    print(f"{'ok    ' if gut else 'FEHLER'} minimiert, {art:19} Titel 1 {eins[3]:+.1f} dB (Soll {eins[4]:+.1f})  "
          f"Titel 2 {zwei[3]:+.1f} dB (Soll {zwei[4]:+.1f})  (verdeckt: {zwei[1]}, Bilder: {zwei[2] - bilder})")
    return gut


def main(ordner):
    os.makedirs(os.path.join(ordner, "Downloads"), exist_ok=True)
    db = {}
    for key, (pegel, endung) in TOENE.items():
        pfad = os.path.join(ordner, "Downloads", f"{key.split('|')[0]}{endung}")
        ton(pfad, pegel)
        db[key] = {"pfad": pfad, "name": os.path.basename(pfad), "titel": key, "ts": 1, "dauer": SEKUNDEN,
                   "kategorie": "MP3" if endung == ".opus" else "Video", "fp": "", "idtag": False, "acodec": "opus",
                   "vcodec": "" if endung == ".opus" else "vp8"}
    with open(os.path.join(ordner, "geladen_log.json"), "w", encoding="utf-8") as f:
        json.dump(db, f)
    umgebung = dict(os.environ, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9", NO_PROXY="127.0.0.1")
    server = subprocess.Popen([sys.executable, os.path.join(SYSTEM, "youtube_app.py"), "--testmodus", ordner],
                              env=umgebung, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    b = None
    gut = []
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(URL + "/api/status", timeout=1).read()
                break
            except OSError:
                time.sleep(0.2)
        b = Browser(ordner)

        def lauf(*a, **k):
            gut.append(messlauf(b, ordner, *a, **k))
        # Zuerst, solange der Server noch nichts gemessen hat:
        lauf("neuer Titel ohne Messwert", [NEU, LEISE], ohne_werte=True)
        for key in (LAUT, LEISE, V_LAUT, V_LEISE):
            d = json.load(urllib.request.urlopen(URL + "/api/lautheit?id=" + urllib.request.quote(key)))
            print(f"       Datei {key:20} {lufs(db[key]['pfad']):6.1f} LUFS, Server sagt {d['db']:+.1f} dB")
        lauf("Schalter aus (Gegenprobe)", [LEISE, LAUT], norm="0")
        lauf("leise, dann laut", [LEISE, LAUT])
        lauf("laut, dann leise", [LAUT, LEISE])
        lauf("Wechsel mit der Weiter-Taste", [LEISE, LAUT], sprung=5)
        lauf("Gapless", [LEISE, LAUT], art="gapless")
        lauf("Crossfade 4 s", [LEISE, LAUT], art="crossfade")
        lauf("ohne Bildtakt", [LEISE, LAUT], verdeckt=True)
        lauf("ohne Bildtakt, Gapless", [LAUT, LEISE], art="gapless", verdeckt=True)
        lauf("ohne Bildtakt, Crossfade 4 s", [LEISE, LAUT], art="crossfade", verdeckt=True)
        lauf("Videos", [V_LEISE, V_LAUT])
        lauf("Regler auf 30", [LEISE, LAUT], vol=30)
        b.schliessen()
        b = Browser(ordner, stumm=True)               # ohne Aufnahme käme der Ton sonst aus dem Lautsprecher
        for art in ("normal", "gapless", "crossfade"):
            gut.append(minimiert(b, art))
    finally:
        if b:
            b.schliessen()
        server.terminate()
        server.wait(10)
    print("Alles im Rahmen." if all(gut) else "Mindestens ein Lauf liegt daneben.")
    return 0 if all(gut) else 1


if __name__ == "__main__":
    sys.exit(main(os.path.abspath(sys.argv[1])))
