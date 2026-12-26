const api = (typeof browser !== "undefined") ? browser : chrome;
const APP = "http://127.0.0.1:8776";

const sel = document.getElementById("quali");
const status = document.getElementById("status");

// gespeicherte Qualität laden
api.storage.local.get("ytdl_quali").then((o) => {
  if (o && o.ytdl_quali) sel.value = o.ytdl_quali;
});
sel.addEventListener("change", () => {
  api.storage.local.set({ ytdl_quali: sel.value });
});

// Hover-Knopf an/aus (v1.0.5, Standard AN) — Rechtsklick-Menü bleibt immer.
const hover = document.getElementById("hover");
api.storage.local.get("ytdl_hover").then((o) => { hover.checked = !(o && o.ytdl_hover === false); });
hover.addEventListener("change", () => {
  api.storage.local.set({ ytdl_hover: hover.checked });
});

// Erfolgs-Benachrichtigung (Standard aus) — v1.0.5: die Checkbox fehlte im
// HTML, der Zugriff auf null brach das ganze Popup-Skript ab (Status blieb
// bei "prüfe Verbindung…", der Öffnen-Knopf tat nichts).
const notify = document.getElementById("notify");
api.storage.local.get("ytdl_notify").then((o) => { notify.checked = !!(o && o.ytdl_notify); });
notify.addEventListener("change", () => {
  api.storage.local.set({ ytdl_notify: notify.checked });
});

// EIN Knopf (v1.3.0): öffnet die Warteschlange, oder startet SyncYouTube, solange
// es nicht läuft. Starten kann nur Firefox; anderswo fehlt die Funktion.
const knopf = document.getElementById("oeffnen");
const startbar = !!api.runtime.sendNativeMessage;
let appAn = false;                                   // erst true, wenn sie geantwortet hat
function zeige(gut, text) {
  status.className = "status " + (gut ? "ok" : "bad");
  status.textContent = text;
  knopf.textContent = !appAn && startbar ? "SyncYouTube starten" : "Warteschlange öffnen";
}
knopf.addEventListener("click", () => {
  if (appAn || !startbar) { api.tabs.create({ url: APP }); return; }
  knopf.disabled = true;
  zeige(true, "SyncYouTube startet …");
  // Das Hintergrundskript startet und öffnet danach die Seite; dieses Fenster
  // schließt Firefox dabei von selbst.
  api.runtime.sendMessage({ typ: "starten" }).then((r) => !!(r && r.ok), () => false).then((ok) => {
    knopf.disabled = false;
    if (ok) verbinden();
    else zeige(false, "✗ Der Start hat nicht geklappt. Bitte SyncYouTube einmal von Hand starten, danach geht es von hier.");
  });
});

// Verbindung testen. Höchstens 1,5 s: Firefox wartet auf einen geschlossenen Port
// länger, und wer starten will, soll nicht so lange raten.
function verbinden() {
  fetch(APP + "/api/status", { signal: AbortSignal.timeout(1500) })
    .then((r) => r.json())
    .then((d) => {
      appAn = true;
      zeige(true, "✓ Verbunden — " + ((d.db && d.db.gesamt) || 0) + " Downloads insgesamt");
    })
    .catch(() => {
      appAn = false;
      zeige(false, startbar ? "SyncYouTube läuft nicht" : "✗ App nicht erreichbar — bitte SyncYouTube starten");
    });
}
verbinden();

// v1.1.1 (der Besitzer): aktive Version unten zeigen + Update-Stand mit 1-Klick.
// Die APP holt die Kanal-updates.json (/api/addon_update) — das Addon braucht
// so keine neue Host-Berechtigung für github.com. Der Klick öffnet die
// signierte xpi; Firefox fragt dann selbst „installieren?".
(function () {
  const vEl = document.getElementById("version");
  const uBtn = document.getElementById("update");
  const aktiv = api.runtime.getManifest().version;
  vEl.textContent = "Add-on v" + aktiv + " — prüfe auf Updates…";
  const neuer = (a, b) => {                            // ist b neuer als a?
    const pa = String(a).split(".").map(Number), pb = String(b).split(".").map(Number);
    for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
      if ((pb[i] || 0) > (pa[i] || 0)) return true;
      if ((pb[i] || 0) < (pa[i] || 0)) return false;
    }
    return false;
  };
  fetch(APP + "/api/addon_update")
    .then((r) => r.json())
    .then((d) => {
      if (d && d.version && neuer(aktiv, d.version)) {
        vEl.textContent = "Add-on v" + aktiv + " — Update v" + d.version + " verfügbar";
        if (d.link) {
          uBtn.style.display = "";
          uBtn.onclick = () => api.tabs.create({ url: d.link });
        }
      } else if (d && d.version) {
        vEl.textContent = "Add-on v" + aktiv + " — auf dem neuesten Stand ✓";
      } else {
        vEl.textContent = "Add-on v" + aktiv;
      }
    })
    .catch(() => { vEl.textContent = "Add-on v" + aktiv; });
})();
