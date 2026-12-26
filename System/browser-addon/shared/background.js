// Hintergrund-Skript: Kontextmenü + Nachrichten vom Hover-Knopf -> POST an die App.
// Der fetch läuft bewusst HIER (privilegierter Erweiterungs-Kontext mit host_permissions),
// nicht im Content-Skript — so gibt es keine CORS-Probleme mit der YouTube-Seite.
const api = (typeof browser !== "undefined") ? browser : chrome;
const APP = "http://127.0.0.1:8776/api/add";
const APP_STATUS = "http://127.0.0.1:8776/api/status";
const APP_SEITE = "http://127.0.0.1:8776";

// App-läuft-Ping mit Cache (22.07.): das Content-Skript fragt vor dem
// Einblenden des Hover-Knopfs — läuft der Downloader nicht, gibt es keinen Knopf.
let appOk = false, appOkTs = 0;
async function appLebt() {
  const now = Date.now();
  if (now - appOkTs < 20000) return appOk;         // 20-s-Cache, kein Dauerfeuer
  appOkTs = now;
  try {
    const r = await fetch(APP_STATUS, { method: "GET" });
    appOk = !!r.ok;
  } catch (e) { appOk = false; }
  return appOk;
}

// ---- App starten (v1.3.0, der Besitzer 26.12.) ------------------------------
// Firefox startet dafür das Programm, das sich unter diesem Namen angemeldet hat
// (System/browser_start.py, bei jedem Programmstart). Die Antwort kommt, wenn die
// App bereit ist. false = nicht möglich: nie angemeldet, kam nicht hoch, oder ein
// Browser ohne diese Berechtigung (Chrome und Edge: dort fehlt die Funktion).
const HOST = "syncyoutube";
let startLauf = null;                              // Klicks während des Starts teilen ihn sich
function appStarten() {
  if (!api.runtime.sendNativeMessage) return Promise.resolve(false);
  startLauf = startLauf || api.runtime.sendNativeMessage(HOST, {})
    .then((a) => !!(a && a.ok), () => false)
    .then((ok) => {
      startLauf = null;
      if (ok) { appOk = true; appOkTs = Date.now(); }
      return ok;
    });
  return startLauf;
}

// Der eine Weg zu /api/add. Wirft einen Fehler mit .http, wenn die App ablehnt, und
// einen ohne, wenn sie nicht läuft. War sie eben erst aus (Ping beim Einblenden des
// Knopfs), wird nicht noch einmal gefragt: Firefox wartet sonst Sekunden auf den
// geschlossenen Port, und der Start merkt selbst, ob sie inzwischen läuft.
// BEWUSST ohne Content-Type-Header: so ist es ein "einfacher" Request ohne
// CORS-Preflight — funktioniert auch dann, wenn Firefox die Host-Erlaubnis
// (MV3 = opt-in!) nicht erteilt hat. Der Server parst den Body ohnehin als JSON.
async function anApp(body) {
  if (api.runtime.sendNativeMessage && !appOk && Date.now() - appOkTs < 20000) throw new Error("App aus");
  const r = await fetch(APP, { method: "POST", body: JSON.stringify(body) });
  if (!r.ok) { const err = new Error("HTTP " + r.status); err.http = true; throw err; }
  appOk = true; appOkTs = Date.now();                // Erfolg zählt als frischer Ping
}

// ---- Offline-Merkliste (v1.2.0, der Besitzer 05.08.) --------------------------------
// Klicks ohne laufende App gehen NICHT verloren: sie landen persistent in
// storage.local (übersteht Firefox-Neustarts) und werden eingereiht, sobald
// App UND Browser gleichzeitig laufen. Der Minuten-Wecker (alarms) weckt auch
// die schlafende Event-Page/den Service-Worker.
async function merkLesen() {
  try { const o = await api.storage.local.get("ytdl_merk"); return (o && o.ytdl_merk) || {}; }
  catch (e) { return {}; }
}
async function merkSchreiben(liste) {
  try { await api.storage.local.set({ ytdl_merk: liste }); } catch (e) { /* voll/aus */ }
}
// Video-Id aus watch?v=, /shorts/ oder youtu.be/ — EINE Stelle für alle Wege
// (Merkliste, Entfernen, „hab"-Cache); bis 1.2.0 stand derselbe Ausdruck dreimal hier.
const VIDEO_ID = /(?:v=|shorts\/|youtu\.be\/)([\w-]{6,})/;
function videoId(url) {
  const m = (url || "").match(VIDEO_ID);
  return m ? m[1] : "";
}

function merkKey(eintrag) {
  // Review v1.2.0 (3 Funde, ein Kern): der Listen-Schlüssel darf das
  // Startvideo NICHT enthalten — bei Mixen wechselt v= laufend, dann zeigte
  // die Anzeige (Präfix) gelb, aber das Entfernen (exakter Schlüssel aus der
  // AKTUELLEN URL) löschte ins Leere. Die Einreih-URL (watch-Form!) bleibt
  // im EINTRAG gespeichert; ein Mix = eine Vormerkung, die letzte gewinnt.
  if (eintrag.art === "liste") {
    return "liste:" + ((eintrag.url || "").match(/[?&]list=([\w-]+)/) || [, ""])[1];
  }
  // Video: Id + Qualität — sonst überschreibt „Nur Audio" per Rechtsklick
  // stumm die vorgemerkte Standard-Qualität (Review-Fund 10).
  return (videoId(eintrag.url) || eintrag.url || "") + "|" + (eintrag.qualitaet || "std");
}
// Review-Fund 7: merken/unmerken sind Lesen-Ändern-Schreiben auf DEMSELBEN
// storage-Objekt — zwei Klicks in zwei Tabs verschränkten sich an den
// await-Lücken und der zweite Schreiber verschluckte den ersten. Eine
// Promise-Kette serialisiert alle Änderungen.
let merkSperre = Promise.resolve();
function merkAendern(fn) {
  const p = merkSperre.then(async () => {
    const liste = await merkLesen();
    fn(liste);
    await merkSchreiben(liste);
  });
  merkSperre = p.catch(() => {});
  return p;
}
function merken(eintrag) {
  return merkAendern((liste) => {
    liste[merkKey(eintrag)] = Object.assign({ ts: Date.now() }, eintrag);
  });
}
function unmerken(msg) {
  // Video: ALLE Qualitäten dieser Id entfernen (ein Klick = weg);
  // Liste: der eine Listen-Schlüssel.
  return merkAendern((liste) => {
    if (msg.art === "liste") { delete liste[merkKey(msg)]; return; }
    const id = videoId(msg.url) || msg.url || "";
    for (const k of Object.keys(liste)) {
      if (k.indexOf(id + "|") === 0) delete liste[k];
    }
  });
}
async function gemerktVideo(id) {
  const l = await merkLesen();
  return Object.keys(l).some((k) => k.indexOf(id + "|") === 0);
}
async function gemerktListe(lid) {
  const l = await merkLesen();
  return !!l["liste:" + lid];
}

// Review-Fund 6: der Lauf muss VOR den awaits vermerkt sein — sonst lesen Alarm
// und Ping im selben Fenster denselben Stand und reihen alles doppelt ein.
let flushLauf = null;
const eingereiht = new Set();                      // Schlüssel, die irgendein Durchgang zugestellt hat
function merkFlush() {
  flushLauf = flushLauf || merkFlushLauf().finally(() => { flushLauf = null; });
  return flushLauf;
}
async function merkFlushLauf() {
  let ok = 0;
  const liste = await merkLesen();
  const keys = Object.keys(liste);
  if (!keys.length) return;
  if (!(await appLebt())) return;
  for (const k of keys.sort((a, b) => (liste[a].ts || 0) - (liste[b].ts || 0))) {
    const e = liste[k];
    const body = { urls: e.url };
    if (e.art === "liste") {
      body.ganze_liste = true;
      if (e.von) body.von = e.von;
      if (e.bis) { body.bis = e.bis; body.limit = e.bis; }
    }
    if (e.qualitaet) body.qualitaet = e.qualitaet;
    try {
      const r = await fetch(APP, { method: "POST", body: JSON.stringify(body) });
      if (!r.ok) continue;                       // App-Fehler: Eintrag bleibt für später
      ok += 1;
      eingereiht.add(k);
      await merkAendern((l) => { delete l[k]; });   // genau DIESEN Schlüssel abhaken
      if (e.art !== "liste") {
        const id = k.split("|")[0];              // Schlüssel = "<id>|<qualitaet>"
        if (id.length >= 6) habCache.set(id, { da: true, ts: Date.now() });
      }
    } catch (err) { break; }                     // App wieder weg -> Rest wartet weiter
  }
  if (ok) {
    // Die App zeigt die Info selbst („x vorgemerkte Downloads werden geholt").
    try {
      await fetch("http://127.0.0.1:8776/api/addon_nachschub",
                  { method: "POST", body: JSON.stringify({ n: ok }) });
    } catch (e) { /* Info ist Kür, das Einreihen war die Pflicht */ }
    melden("⬇ " + ok + " vorgemerkte Downloads eingereiht", "");
  }
}

// Klick bei ausgeschalteter App (v1.3.0): erst sicher vormerken, dann die App
// starten und alles Vorgemerkte einreihen. Klappt der Start nicht, bleibt die
// Vormerkung stehen und der Minuten-Wecker holt sie nach, wie seit v1.2.0.
async function merkenUndStarten(eintrag) {
  const key = merkKey(eintrag);
  eingereiht.delete(key);
  await merken(eintrag);
  if (await appStarten()) {
    await merkFlush();
    // Noch einmal: ein schon laufender Durchgang kann vor dieser Vormerkung gelesen haben.
    if (!eingereiht.has(key)) await merkFlush();
  }
  if (eingereiht.has(key)) return { ok: true };
  if ((await merkLesen())[key]) return { ok: true, gemerkt: true };
  return { ok: false, fehler: "Vormerkung zurückgenommen" };
}
try {
  api.alarms.create("ytdl-merk", { periodInMinutes: 1 });
  api.alarms.onAlarm.addListener((a) => { if (a && a.name === "ytdl-merk") merkFlush(); });
} catch (e) { setInterval(merkFlush, 60000); }      // Rückfall, falls alarms fehlt

const QUALITAETEN = [
  ["default", "Standard-Qualität"],
  ["beste", "Beste verfügbare"],
  ["2160p", "4K (2160p)"],
  ["1080p", "1080p"],
  ["720p", "720p"],
  ["audio", "Nur Audio (MP3)"],
];

function menusBauen() {
  api.contextMenus.removeAll(() => {
    api.contextMenus.create({
      id: "ytdl-parent", title: "Zur Download-Warteschlange",
      contexts: ["link", "video", "page"],
      documentUrlPatterns: ["*://*.youtube.com/*"],
    });
    for (const [q, label] of QUALITAETEN) {
      api.contextMenus.create({
        id: "ytdl:" + q, parentId: "ytdl-parent", title: label,
        contexts: ["link", "video", "page"],
        documentUrlPatterns: ["*://*.youtube.com/*"],
      });
    }
  });
}
api.runtime.onInstalled.addListener(menusBauen);
menusBauen();

function istYoutube(u) {
  return !!u && /(?:youtube\.com\/(?:watch\?|shorts\/)|youtu\.be\/)/.test(u);
}

api.contextMenus.onClicked.addListener((info) => {
  if (typeof info.menuItemId !== "string" || !info.menuItemId.startsWith("ytdl:")) return;
  const q = info.menuItemId.slice(5);
  const url = [info.linkUrl, info.srcUrl, info.pageUrl].find(istYoutube);
  // Review-Fund 11: der Kontextmenü-Weg hat keinen Knopf, der gelb werden
  // könnte — beim Vormerken MUSS die System-Meldung kommen (sichtbar=true).
  if (url) senden(url, q === "default" ? null : q, true);
});

// Schon-geladen-Abfrage mit Cache (v1.0.6, Vorgabe: Knopf wird gruen, wenn das
// Video bereits in der Bibliothek liegt). 60-s-Cache je Video-Id; nach einem
// erfolgreichen "add" wird die Id sofort als vorhanden gemerkt.
const habCache = new Map();
async function habVideo(id) {
  if (!id) return false;
  const c = habCache.get(id);
  if (c && Date.now() - c.ts < 60000) return c.da;
  let da = false;
  try {
    const r = await fetch("http://127.0.0.1:8776/api/addon_hab?id=" + encodeURIComponent(id));
    da = !!(r.ok && (await r.json()).da);
  } catch (e) { da = false; }
  habCache.set(id, { da, ts: Date.now() });
  return da;
}

// v1.1.2: dasselbe fuer ganze Listen — „schon komplett eingereiht?".
const listenCache = new Map();
async function habListe(id) {
  if (!id) return false;
  const c = listenCache.get(id);
  if (c && Date.now() - c.ts < 60000) return c.da;
  let da = false;
  try {
    const r = await fetch("http://127.0.0.1:8776/api/addon_hab_liste?id=" + encodeURIComponent(id));
    da = !!(r.ok && (await r.json()).da);
  } catch (e) { da = false; }
  listenCache.set(id, { da, ts: Date.now() });
  return da;
}

// v1.1.2: KOMPLETT eingereiht (ohne von/bis) -> sofort als „hab" merken.
function listeKomplett(body) {
  const lm = (body.urls || "").match(/[?&]list=([\w-]+)/);
  if (lm && !body.von && !body.bis) listenCache.set(lm[1], { da: true, ts: Date.now() });
}

api.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.typ === "ping") {
    appLebt().then((ok) => { if (ok) merkFlush(); sendResponse({ ok }); });
    return true;                                   // Antwort kommt asynchron
  }
  if (msg && msg.typ === "starten") {
    // v1.3.0: Knopf im kleinen Fenster. Die Seite öffnet HIER, denn Firefox
    // schließt das Fenster, sobald ein Tab aufgeht.
    appStarten().then((ok) => {
      if (ok) { api.tabs.create({ url: APP_SEITE }); merkFlush(); }
      sendResponse({ ok });
    });
    return true;
  }
  if (msg && msg.typ === "hab") {
    // v1.2.0: gemerkt reist mit — der Knopf zeigt Vorgemerktes gelb mit „…".
    Promise.all([habVideo(msg.id), gemerktVideo(msg.id)])
      .then(([da, gemerkt]) => sendResponse({ da, gemerkt }));
    return true;
  }
  if (msg && msg.typ === "hab_liste") {
    // v1.1.2: wurde diese Playlist schon komplett eingereiht? (60-s-Cache)
    Promise.all([habListe(msg.id), gemerktListe(msg.id)])
      .then(([da, gemerkt]) => sendResponse({ da, gemerkt }));
    return true;
  }
  if (msg && msg.typ === "unmerken") {
    // v1.2.0 (der Besitzer): Klick auf das gelbe „…" nimmt die Vormerkung zurück
    // (Video: alle Qualitäten der Id; Liste: über die list-Id, v=-fest).
    unmerken({ art: msg.art, url: msg.url }).then(() => sendResponse({ ok: true }));
    return true;
  }
  if (msg && msg.typ === "add_liste") {
    // Review-Finding 1/5: Mixe kommen als watch?v=…&list=RD… (die
    // playlist?list=RD…-Form ist bei YouTube „unviewable") — beide Formen
    // zulassen; und bei einer fremden URL EHRLICH antworten statt den
    // Dialog ohne Antwort haengen zu lassen.
    if (!/youtube\.com\/(?:playlist\?list=|watch\?\S*[?&]list=)/.test(msg.url || "")) {
      sendResponse({ ok: false, fehler: "keine Playlist-Adresse" });
      return true;
    }
    // v1.1.1 (der Besitzer): ganze Playlist/Mix — von/bis reisen bis zur App
    // (/api/add versteht sie seit v1.1.1 als playliststart/playlistend).
    const body = { urls: msg.url, ganze_liste: true };
    if (msg.von) body.von = msg.von;
    if (msg.bis) { body.bis = msg.bis; body.limit = msg.bis; }
    if (msg.qualitaet) body.qualitaet = msg.qualitaet;
    anApp(body)
      .then(() => {
        listeKomplett(body);
        melden("Playlist in die Warteschlange ✓", "");
        merkFlush();                                   // App lebt -> Rückstau mitnehmen
        sendResponse({ ok: true }); })
      .catch(async (e) => { appOk = false; appOkTs = Date.now();
        if (!e.http) {
          // v1.3.0: App aus -> starten und einreihen, sonst samt von/bis vormerken.
          const res = await merkenUndStarten({ art: "liste", url: msg.url, von: msg.von || null,
                                               bis: msg.bis || null, qualitaet: msg.qualitaet || null });
          if (res.gemerkt) melden("Playlist vorgemerkt — lädt beim nächsten App-Start", "");
          else if (res.ok) listeKomplett(body);
          sendResponse(res);
          return;
        }
        sendResponse({ ok: false, fehler: String((e && e.message) || e) }); });
    return true;
  }
  if (msg && msg.typ === "add" && istYoutube(msg.url)) {
    senden(msg.url, msg.qualitaet || null).then((res) => {
      // v1.2.0: NUR echtes Einreihen zählt als „hab" — Vorgemerktes bleibt „…".
      if (res && res.ok && !res.gemerkt) {
        const id = videoId(msg.url);
        if (id) habCache.set(id, { da: true, ts: Date.now() });
      }
      sendResponse(res);
    });
    return true;                                   // Antwort kommt asynchron -> Knopf zeigt ✓/✗
  }
});

async function senden(url, qualitaet, sichtbarMelden) {
  const body = { urls: url };
  if (qualitaet) body.qualitaet = qualitaet;
  try {
    await anApp(body);
    melden("In die Warteschlange ✓", kurz(url));   // Erfolg: nur wenn eingeschaltet
    merkFlush();                                          // App lebt -> evtl. Rückstau mitnehmen
    return { ok: true };
  } catch (e) {
    const grund = String((e && e.message) || e);
    appOk = false; appOkTs = Date.now();
    if (!e.http) {
      // App aus -> der Klick geht NICHT verloren (v1.2.0): vormerken, die App
      // starten und einreihen (v1.3.0); geht das nicht, beim nächsten App-Start.
      const res = await merkenUndStarten({ art: "video", url, qualitaet: qualitaet || null });
      if (res.ok) {
        melden(res.gemerkt ? "Vorgemerkt — lädt beim nächsten App-Start" : "SyncYouTube gestartet, lädt jetzt",
               kurz(url), !!sichtbarMelden);
      }
      return res;
    }
    // App LÄUFT, lehnte aber ab (HTTP-Fehler): ehrlich melden, nicht horten.
    melden("Fehlgeschlagen: " + grund, "Läuft SyncYouTube?");
    return { ok: false, fehler: grund };
  }
}

function kurz(u) {
  const m = u.match(/[?&]v=([\w-]+)/) || u.match(/shorts\/([\w-]+)/) || u.match(/youtu\.be\/([\w-]+)/);
  return m ? "Video " + m[1] : u;
}

async function melden(titel, text, erzwingen) {
  // v1.0.7 („bitte unterbinden"): ALLE Firefox-Meldungen haengen am
  // Popup-Schalter (ytdl_notify, Standard AUS) — auch Fehler; der Knopf
  // selbst zeigt ✓/✗ direkt am Video, die System-Meldung war doppelt.
  // v1.2.0 (Review-Fund 11): erzwingen=true übergeht den Schalter — für den
  // Kontextmenü-Weg, der KEINE andere Rückmeldung hat (sonst passiert
  // sichtbar NICHTS, obwohl vorgemerkt wurde).
  if (!erzwingen) {
    try {
      const o = await api.storage.local.get("ytdl_notify");
      if (!(o && o.ytdl_notify)) return;
    } catch (e) { return; }
  }
  try {
    // icon128.png — das alte icon.svg existiert im Build nicht mehr; ein kaputtes
    // Icon ließ die Meldung in Firefox STILL scheitern (Fehler blieben unsichtbar).
    api.notifications.create({
      type: "basic",
      iconUrl: api.runtime.getURL("icons/icon128.png"),
      title: "SyncYouTube",
      message: titel + (text ? " — " + text : ""),
    });
  } catch (e) { /* Benachrichtigungen optional */ }
}
